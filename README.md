# stock-price-predictor
Claude's technical analysis of stocks and price prediction using data from Yahoo Finance

This is the console version (Python). A version with a web interface (Rust + Node.js) is on the [`ui-interface-version` branch](https://github.com/Balu13/stock-price-predictor/tree/ui-interface-version).

## Setup

```
pip install -r requirements.txt
```

You need an Anthropic API key.

## Usage

Put stock symbols into `stocks.txt` file, one per line:

```
NVDA
MSFT
PLTR
```

Run the program from the repository folder:

```
python Agent.py
```

It asks for your API key and the prediction horizon in days (press Enter for the default of 30). Claude then fetches the data it needs through tool calls (price history and company info, S&P 500 / Nasdaq / VIX, and RSI, MACD and Bollinger Bands) and writes its analysis.

The program will create a text file per each stock with the name formatted like `<symbol>_YYYYMMDD_HHMMSS.txt` in the `predictions` folder. If the analysis of a stock fails, the file is named `<symbol>_YYYYMMDD_HHMMSS_ERROR.txt` and contains the error message.

## Example report

`predictions/MSFT_20261207_190657.txt`:

````
============================================================
PREDICTION FOR STOCK MSFT
Prediction range: 30 days
Analysis date: 2026-12-07 19:06:57
============================================================

# MSFT 30-day price outlook

**Current price: $452.48**

**Bottom line:** MSFT is in a sharp short-term downtrend, but it's deeply oversold and sitting right at its lower Bollinger Band. My base case is a modest bounce or sideways movement over the next 30 days, with a **central target around $465 and a likely range of $425–$500**.

## 1. Price history and company profile

| Metric | Value |
|---|---|
| Company | Microsoft Corp. (Technology, Software Infrastructure) |
| Market cap | ~$3.36T |
| P/E ratio | 24.1 |
| Beta | 1.06 (moves about in line with the market) |
| 52-week range | $347.87 – $558.07 |
| Average volume | ~32.2M shares |
| Average daily volatility | ~2.16% |

**What happened over the year:**
- **Breakout:** One session jumped about 15.5% (from ~$389 to ~$449) on heavy volume of about 110M shares. That looks like an earnings reaction. It left a price gap between roughly $400 and $436 that has never been filled.
- **Rally:** The stock then climbed steadily to its 52-week high of about $555–558. That peak came on another big jump of about 6.7%.
- **Selloff:** Since then it has fallen about 19% from the peak. The last stretch of the data shows almost nonstop selling, from about $507 to $452. That includes a -3.7% day just before the latest reading.
- **Below both moving averages:** The price is now under its 20-day average ($496.69) and its 50-day average ($514.70). The 20-day has crossed below the 50-day, a sign that the trend has turned down.

## 2. Market backdrop

| Indicator | Value | What it means |
|---|---|---|
| S&P 500 | 7,215.91 (-1.11%) | Broad market falling |
| Nasdaq | 23,785.29 (-1.66%) | Tech falling harder than the market |
| VIX (market "fear gauge") | 23.73 | Above normal; investors are nervous |

The whole market, and tech especially, is under pressure. With a beta near 1, MSFT's next move will depend heavily on whether the Nasdaq steadies.

## 3. Technical indicators

| Indicator | Value | Signal |
|---|---|---|
| RSI | **19.2** | 🟢 Extremely oversold (below 30 counts as oversold; below 20 is rare for MSFT) |
| MACD vs. signal line | -16.19 vs. -11.18 | 🔴 Downward momentum is still building |
| Bollinger Bands | Lower $446.07 / Upper $547.31 | Price sits at 6% of the band, right on the lower edge |
| Price vs. 20-day average | -8.9% | 🟢 Stretched far below the average, which often snaps back |

**Reading:** The momentum indicators still point down, but the RSI and Bollinger readings suggest the selling is overdone. When a large, stable stock gets this oversold, a relief bounce is common. Still, an oversold stock can stay oversold while the broader market is weak.

## 4. Key price levels

- **Resistance (ceilings):** $467–$476 (where it broke down recently), $490–$497 (around the 20-day average), $515 (the 50-day average)
- **Support (floors):** $446–$450 (lower Bollinger Band and the recent low), $436 (top of the unfilled gap), $400–$420 (inside the gap)

## 5. 30-day forecast

Recent volatility implies a typical 30-day move of about ±8–9%, or roughly ±$40.

| Scenario | Probability | Price target | What would drive it |
|---|---|---|---|
| 🟢 **Bullish** | 25% | **$490–$505** | The oversold bounce turns into a full return to the 20-day average, helped by the Nasdaq stabilizing |
| 🟡 **Base case** | 50% | **$455–$480** (midpoint ~$467) | A relief bounce from oversold levels stalls at $470–$480 resistance, then the stock moves sideways |
| 🔴 **Bearish** | 25% | **$415–$440** | Support at $446–$450 breaks while the market keeps falling and the VIX rises, pulling the price into the old gap |

**Probability-weighted target: about $465 (+2.7%)**
**Likely range: $425–$500** (roughly one standard deviation either way)

## 6. What to watch
1. **Whether the $446–$450 floor holds.** A daily close below about $445 would point toward the bearish case.
2. **MACD crossing back above its signal line.** That would be the first real sign the downtrend is turning.
3. **The Nasdaq and the VIX.** A VIX back below 20 would favor the base or bullish case.
4. **Earnings timing.** If MSFT reports within the next 30 days, this forecast becomes much less reliable. The earlier ~15% jump shows how big an earnings move can be.

## Caveats
- **Data limits:** The price history appears to be sampled rather than every trading day. The last reading has unusually low volume (about 10.7M shares), so it may be from partway through a trading day.
- **No news:** The data has no news, guidance or analyst revisions, so I can't tell what caused the selloff.
- **Not financial advice:** This forecast is based on statistics and technical analysis. Short-term predictions are uncertain, so consider your own risk tolerance or talk to a financial advisor before trading.

============================================================
Generated using Claude API
============================================================
````

The report body is Markdown written by Claude.

Predictions are generated by an AI model from historical price data and are not financial advice.
