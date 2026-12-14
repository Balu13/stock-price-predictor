//! Minimal Yahoo Finance client: daily price history from the chart API and
//! company details from quoteSummary (which needs a cookie + crumb).

use reqwest::Client;
use serde_json::Value;
use tokio::sync::Mutex;

const USER_AGENT: &str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 \
    (KHTML, like Gecko) Chrome/131.0 Safari/537.36";

pub const VALID_RANGES: &[&str] = &[
    "1d", "5d", "1mo", "3mo", "6mo", "1y", "2y", "5y", "10y", "ytd", "max",
];

/// One daily bar. Prices are split/dividend adjusted, like yfinance's
/// default `auto_adjust=True`.
#[derive(Debug, Clone)]
pub struct Bar {
    pub date: String,
    pub open: f64,
    pub high: f64,
    pub low: f64,
    pub close: f64,
    pub volume: f64,
}

#[derive(Debug, Default)]
pub struct CompanyInfo {
    pub name: Option<String>,
    pub sector: Option<String>,
    pub industry: Option<String>,
    pub market_cap: Option<f64>,
    pub pe_ratio: Option<f64>,
    pub beta: Option<f64>,
}

pub struct Yahoo {
    http: Client,
    crumb: Mutex<Option<String>>,
}

impl Yahoo {
    pub fn new() -> reqwest::Result<Self> {
        let http = Client::builder()
            .user_agent(USER_AGENT)
            .cookie_store(true)
            .timeout(std::time::Duration::from_secs(30))
            .build()?;
        Ok(Self { http, crumb: Mutex::new(None) })
    }

    pub async fn history(&self, symbol: &str, range: &str) -> Result<Vec<Bar>, String> {
        let url = format!(
            "https://query1.finance.yahoo.com/v8/finance/chart/{}",
            urlencode(symbol)
        );
        let resp = self
            .http
            .get(&url)
            .query(&[("range", range), ("interval", "1d"), ("includePrePost", "false")])
            .send()
            .await
            .map_err(|e| e.to_string())?;
        let body: Value = resp.json().await.map_err(|e| e.to_string())?;

        if let Some(err) = body["chart"]["error"].as_object() {
            let msg = err.get("description").and_then(Value::as_str).unwrap_or("unknown error");
            return Err(msg.to_string());
        }
        let result = &body["chart"]["result"][0];
        let ts = result["timestamp"].as_array().ok_or("no price data returned")?;
        let q = &result["indicators"]["quote"][0];
        let adj = result["indicators"]["adjclose"][0]["adjclose"].as_array();
        let offset = result["meta"]["gmtoffset"].as_i64().unwrap_or(0);

        let col = |name: &str, i: usize| q[name][i].as_f64();
        let mut bars = Vec::with_capacity(ts.len());
        for (i, t) in ts.iter().enumerate() {
            let (Some(o), Some(h), Some(l), Some(c)) =
                (col("open", i), col("high", i), col("low", i), col("close", i))
            else {
                continue; // Yahoo sometimes returns empty bars; yfinance drops them too
            };
            let factor = adj
                .and_then(|a| a[i].as_f64())
                .filter(|a| c != 0.0 && a.is_finite())
                .map_or(1.0, |a| a / c);
            let secs = t.as_i64().unwrap_or(0) + offset;
            let date = chrono::DateTime::from_timestamp(secs, 0)
                .map(|d| d.format("%Y-%m-%d").to_string())
                .unwrap_or_default();
            bars.push(Bar {
                date,
                open: o * factor,
                high: h * factor,
                low: l * factor,
                close: c * factor,
                volume: col("volume", i).unwrap_or(0.0),
            });
        }
        if bars.is_empty() {
            return Err(format!("no price data found for {symbol}"));
        }
        Ok(bars)
    }

    /// Company details. Any field Yahoo doesn't return stays `None`.
    pub async fn company_info(&self, symbol: &str) -> Result<CompanyInfo, String> {
        let mut body = self.quote_summary(symbol).await;
        if body.is_err() {
            // The crumb may have expired; get a fresh one and retry once.
            *self.crumb.lock().await = None;
            body = self.quote_summary(symbol).await;
        }
        let body = body?;
        let r = &body["quoteSummary"]["result"][0];
        let raw = |v: &Value| v["raw"].as_f64();
        let text = |v: &Value| v.as_str().map(str::to_string);
        Ok(CompanyInfo {
            name: text(&r["price"]["longName"]).or_else(|| text(&r["price"]["shortName"])),
            sector: text(&r["assetProfile"]["sector"]),
            industry: text(&r["assetProfile"]["industry"]),
            market_cap: raw(&r["price"]["marketCap"]),
            pe_ratio: raw(&r["summaryDetail"]["trailingPE"]),
            beta: raw(&r["summaryDetail"]["beta"]).or_else(|| raw(&r["defaultKeyStatistics"]["beta"])),
        })
    }

    async fn quote_summary(&self, symbol: &str) -> Result<Value, String> {
        let crumb = self.crumb().await?;
        let url = format!(
            "https://query2.finance.yahoo.com/v10/finance/quoteSummary/{}",
            urlencode(symbol)
        );
        let resp = self
            .http
            .get(&url)
            .query(&[
                ("modules", "price,assetProfile,summaryDetail,defaultKeyStatistics"),
                ("crumb", crumb.as_str()),
            ])
            .send()
            .await
            .map_err(|e| e.to_string())?;
        if !resp.status().is_success() {
            return Err(format!("quoteSummary returned HTTP {}", resp.status()));
        }
        resp.json().await.map_err(|e| e.to_string())
    }

    async fn crumb(&self) -> Result<String, String> {
        let mut guard = self.crumb.lock().await;
        if let Some(c) = guard.as_ref() {
            return Ok(c.clone());
        }
        // This request only sets the session cookie; its status doesn't matter.
        let _ = self.http.get("https://fc.yahoo.com").send().await;
        let crumb = self
            .http
            .get("https://query1.finance.yahoo.com/v1/test/getcrumb")
            .send()
            .await
            .map_err(|e| e.to_string())?
            .text()
            .await
            .map_err(|e| e.to_string())?;
        if crumb.is_empty() || crumb.contains('<') || crumb.contains(' ') {
            return Err("could not obtain a Yahoo Finance crumb".into());
        }
        *guard = Some(crumb.clone());
        Ok(crumb)
    }
}

fn urlencode(s: &str) -> String {
    s.bytes()
        .map(|b| match b {
            b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'.' | b'_' | b'~' => (b as char).to_string(),
            _ => format!("%{b:02X}"),
        })
        .collect()
}
