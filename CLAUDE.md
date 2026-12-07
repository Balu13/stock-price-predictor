# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A console Python app that asks Claude to analyze stocks and predict their price, using Yahoo Finance data (via `yfinance`) that Claude fetches through tool use. Tickers come from `stocks.txt`, one per line. Each ticker gets its own report at `predictions/<SYMBOL>_YYYYMMDD_HHMMSS.txt`, or `..._ERROR.txt` if its analysis fails.

## Running

There is no build step, linter or test suite. Dependencies are in `requirements.txt`.

```
pip install -r requirements.txt
python Agent.py      # asks for the API key and the prediction horizon (days, default 30), then processes every ticker in stocks.txt
python Tools.py      # standalone yfinance examples; Agent.py does not use it
```

`Agent.py` reads `stocks.txt` and writes to `predictions/` using relative paths, so run it from the repo root. The API key is entered interactively. Nothing reads it from an environment variable.

The repo is also a Visual Studio Python project (`StockPricePredictor.sln` / `.pyproj`), but `.gitignore` excludes those files along with `.vs/` and `predictions/`.

## Architecture (Agent.py)

`StockPredictionClaude` contains all the logic. Its default model is `claude-opus-5-5`.

- **Data functions:** `get_stock_data`, `get_market_indicators` (S&P 500, NASDAQ, VIX) and `calculate_technical_indicators` (RSI-14, MACD 12/26/9, Bollinger 20/2σ). Each returns a plain dict and catches its own exceptions, returning `{"error": ...}` instead of raising.
- **Tools exposed to Claude:** `create_tools_definition()` holds the JSON schemas, and `execute_tool()` maps tool names to the methods above. Adding a tool means updating both places.
- **Agent loop:** `predict_stock_price()` is a hand-written tool-use loop. It sends the initial prompt, then while `stop_reason == "tool_use"` it runs each requested tool, sends the results back as JSON (`json.dumps(..., default=str)`, because pandas and numpy values aren't JSON-serializable), and calls the API again. When the loop ends, it joins the text blocks of the final response into one string.
  - All `tool_result` blocks for one assistant turn are sent back together in a single `user` message, which the API requires when Claude asks for several tools in parallel.
  - Every call goes through `_create_message()`, which streams the request (`messages.stream` + `get_final_message()`) with `MAX_TOKENS = 64000`. The model always thinks, and thinking counts toward `max_tokens`, so small limits produce empty or truncated reports. A `max_tokens` or `refusal` stop reason, or a final answer with no text, raises `RuntimeError`, and `main()` then writes an `_ERROR.txt` file instead of a report.
- **`main()`:** handles console I/O, reads tickers, processes them one at a time and writes the report files.
