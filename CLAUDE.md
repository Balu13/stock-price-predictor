# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A web app that asks Claude to analyze stocks and predict their price, using Yahoo Finance data that Claude fetches through tool use. It has two processes:

- `engine/`: a Rust HTTP service (axum + reqwest) that fetches Yahoo Finance data and computes the indicators.
- `web/`: a Node.js server (Express + `@anthropic-ai/sdk`) that serves the browser UI, runs the Claude tool-use loop and writes the reports.

Tickers come from `stocks.txt`, one per line. Each ticker gets its own report at `predictions/<SYMBOL>_YYYYMMDD_HHMMSS.txt`, or `..._ERROR.txt` if its analysis fails. The Python version this replaced is on the `main` branch.

## Running

```
cd engine && cargo run --release   # listens on 127.0.0.1:8787 (ENGINE_PORT)
cd web && npm install && npm start  # http://localhost:3000 (PORT); finds the engine via ENGINE_URL
cd engine && cargo test             # unit tests for the indicator math
```

There is no linter and no tests for the Node.js part. The web server resolves `stocks.txt` and `predictions/` relative to the repo root, so it can be started from any folder. The API key is entered in the page; if it's empty, the SDK falls back to `ANTHROPIC_API_KEY` or an `ant auth login` profile.

## Architecture

### engine/ (Rust)

- `yahoo.rs`: Yahoo Finance client. Daily bars come from the v8 chart API and are adjusted with `adjclose`, like yfinance's `auto_adjust=True`. Company details come from v10 quoteSummary, which needs a session cookie (from `fc.yahoo.com`) and a crumb; the crumb is cached and refreshed once on failure. If company details fail, the fields become `"N/A"` and the tool call still succeeds.
- `indicators.rs`: reproduces the pandas semantics the Python version used: `rolling(...).std()` with `ddof=1`, `ewm(span=...)` with `adjust=True`, and RSI as simple 14-day rolling means of gains and losses. NaN values serialize as `null`.
- `analysis.rs`: the three tool functions (`get_stock_data`, `get_market_indicators`, `calculate_technical_indicators`). Each returns a JSON object and reports failures as `{"error": ...}` instead of an HTTP error.
- `main.rs`: routes `GET /stock/{symbol}?period=`, `GET /market`, `GET /technical/{symbol}`, `GET /health`. Binds to localhost only.

### web/ (Node.js, ES modules, no build step)

- `agent.js`: `predictStockPrice()` is a hand-written tool-use loop. `TOOLS` holds the JSON schemas and `callEngine()` maps tool names to engine routes; adding a tool means updating both, plus a route in the engine.
  - Requests are streamed with `client.beta.messages.stream(...).finalMessage()`, `max_tokens: 64000`, adaptive thinking with `display: "summarized"` (shown in the UI) and effort `medium`. Thinking counts toward `max_tokens`.
  - Server-side refusal fallbacks are on (`betas: ["server-side-fallback-2026-07-01"]`, `fallbacks: "default"`), which is why the beta endpoint is used.
  - Tools use `eager_input_streaming`, so the API doesn't validate tool inputs; `validateInput()` does, and an invalid input goes back as an `is_error` tool result.
  - All `tool_result` blocks for one assistant turn go back together in one `user` message.
  - A `max_tokens` or `refusal` stop reason, or a final answer with no text, throws; the server then writes an `_ERROR.txt` file.
- `server.js`: `GET /api/config`, `PUT /api/tickers` (rewrites `stocks.txt`), `GET /api/reports[/:name]`, and `POST /api/analyze`, which processes tickers one at a time and streams progress to the browser as newline-delimited JSON (`start`, `tool`, `thinking`, `text`, `retry`, `done`, `error`, `summary`). Closing the connection aborts the run.
- `public/`: plain HTML/CSS/JS UI. Markdown reports are rendered with `marked` and sanitized with `DOMPurify`, both served from `node_modules` under `/vendor/`.

`.gitignore` excludes `engine/target/`, `web/node_modules/`, `predictions/` and the Visual Studio files.
