//! The three data functions Claude can call. Each returns a JSON object and
//! reports failures as `{"error": ...}` instead of failing the request.

use serde_json::{Value, json};

use crate::indicators::*;
use crate::yahoo::{Bar, VALID_RANGES, Yahoo};

fn closes(bars: &[Bar]) -> Vec<f64> {
    bars.iter().map(|b| b.close).collect()
}

fn last(x: &[f64]) -> f64 {
    x.last().copied().unwrap_or(f64::NAN)
}

fn or_na<T: Into<Value>>(v: Option<T>) -> Value {
    v.map_or_else(|| json!("N/A"), Into::into)
}

pub async fn get_stock_data(y: &Yahoo, symbol: &str, period: &str) -> Value {
    match stock_data(y, symbol, period).await {
        Ok(v) => v,
        Err(e) => json!({ "error": format!("Error fetching data for {symbol}: {e}") }),
    }
}

async fn stock_data(y: &Yahoo, symbol: &str, period: &str) -> Result<Value, String> {
    if !VALID_RANGES.contains(&period) {
        return Err(format!("invalid period '{period}', expected one of {VALID_RANGES:?}"));
    }
    let (bars, info) = tokio::join!(y.history(symbol, period), y.company_info(symbol));
    let bars = bars?;
    // Company details are a bonus: if Yahoo refuses them, report N/A rather
    // than failing the whole tool call.
    let info = info.unwrap_or_default();

    let close = closes(&bars);
    let volume: Vec<f64> = bars.iter().map(|b| b.volume).collect();
    let ret = pct_change(&close);
    let vol20 = rolling_std(&ret, 20);
    let sma20 = rolling_mean(&close, 20);
    let sma50 = rolling_mean(&close, 50);

    let start = bars.len().saturating_sub(100); // last 100 trading days
    let records: Vec<Value> = (start..bars.len())
        .map(|i| {
            let b = &bars[i];
            json!({
                "Date": b.date, "Open": b.open, "High": b.high, "Low": b.low,
                "Close": b.close, "Volume": b.volume,
                "Daily_Return": ret[i], "Volatility": vol20[i],
                "SMA_20": sma20[i], "SMA_50": sma50[i],
            })
        })
        .collect();

    Ok(json!({
        "symbol": symbol,
        "current_price": last(&close),
        "historical_data": records,
        "company_info": {
            "name": or_na(info.name),
            "sector": or_na(info.sector),
            "industry": or_na(info.industry),
            "market_cap": or_na(info.market_cap),
            "pe_ratio": or_na(info.pe_ratio),
            "beta": or_na(info.beta),
        },
        "statistics": {
            "avg_volume": mean(&volume),
            "volatility": sample_std(&ret),
            "max_price_52w": bars.iter().map(|b| b.high).fold(f64::NAN, f64::max),
            "min_price_52w": bars.iter().map(|b| b.low).fold(f64::NAN, f64::min),
        }
    }))
}

pub async fn get_market_indicators(y: &Yahoo) -> Value {
    match market_indicators(y).await {
        Ok(v) => v,
        Err(e) => json!({ "error": format!("Error fetching market data: {e}") }),
    }
}

async fn market_indicators(y: &Yahoo) -> Result<Value, String> {
    let (sp, nq, vix) = tokio::join!(
        y.history("^GSPC", "5d"),
        y.history("^IXIC", "5d"),
        y.history("^VIX", "5d")
    );
    let (sp, nq, vix) = (closes(&sp?), closes(&nq?), closes(&vix?));
    let change = |c: &[f64]| -> Result<f64, String> {
        match c {
            [.., prev, cur] => Ok((cur / prev - 1.0) * 100.0),
            _ => Err("not enough index data".into()),
        }
    };
    let vix_now = last(&vix);
    Ok(json!({
        "sp500_current": last(&sp),
        "sp500_change": change(&sp)?,
        "nasdaq_current": last(&nq),
        "nasdaq_change": change(&nq)?,
        "vix_current": vix_now,
        "market_sentiment": if vix_now > 25.0 { "High Volatility" } else { "Normal Volatility" },
    }))
}

pub async fn calculate_technical_indicators(y: &Yahoo, symbol: &str) -> Value {
    match technical(y, symbol).await {
        Ok(v) => v,
        Err(e) => json!({ "error": format!("Error calculating technical indicators: {e}") }),
    }
}

async fn technical(y: &Yahoo, symbol: &str) -> Result<Value, String> {
    let close = closes(&y.history(symbol, "6mo").await?);

    let rsi = rsi(&close, 14);
    let ema12 = ewm_mean(&close, 12.0);
    let ema26 = ewm_mean(&close, 26.0);
    let macd: Vec<f64> = ema12.iter().zip(&ema26).map(|(a, b)| a - b).collect();
    let signal = ewm_mean(&macd, 9.0);
    let sma20 = last(&rolling_mean(&close, 20));
    let std20 = last(&rolling_std(&close, 20));
    let (upper, lower) = (sma20 + 2.0 * std20, sma20 - 2.0 * std20);
    let price = last(&close);

    Ok(json!({
        "rsi": last(&rsi),
        "macd": last(&macd),
        "macd_signal": last(&signal),
        "bollinger_upper": upper,
        "bollinger_lower": lower,
        "bollinger_position": (price - lower) / (upper - lower),
        "sma_20": sma20,
        "price_vs_sma20": (price / sma20 - 1.0) * 100.0,
    }))
}
