// Web server: serves the UI, runs the Claude analysis for each ticker and
// writes the reports to ../predictions.
import express from "express";
import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import Anthropic from "@anthropic-ai/sdk";
import { MODEL, predictStockPrice } from "./agent.js";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const STOCKS_FILE = path.join(ROOT, "stocks.txt");
const RESULTS_DIR = path.join(ROOT, "predictions");
const PORT = Number(process.env.PORT) || 3000;
const ENGINE_URL = process.env.ENGINE_URL || "http://127.0.0.1:8787";
const REPORT_NAME = /^[A-Z0-9.^=-]+_\d{8}_\d{6}(_ERROR)?\.txt$/;
const LINE = "=".repeat(60);

const pad = (n) => String(n).padStart(2, "0");
const stamp = (d) =>
  `${d.getFullYear()}${pad(d.getMonth() + 1)}${pad(d.getDate())}_${pad(d.getHours())}${pad(d.getMinutes())}${pad(d.getSeconds())}`;
const human = (d) =>
  `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;

function parseTickers(text) {
  return text
    .split(/\r?\n/)
    .map((l) => l.replace(/^﻿/, "").trim().toUpperCase())
    .filter(Boolean);
}

async function readTickers() {
  try {
    return parseTickers(await fs.readFile(STOCKS_FILE, "utf8"));
  } catch (err) {
    if (err.code === "ENOENT") return [];
    throw err;
  }
}

async function engineStatus() {
  try {
    const res = await fetch(`${ENGINE_URL}/health`, { signal: AbortSignal.timeout(2000) });
    return res.ok;
  } catch {
    return false;
  }
}

const app = express();
app.use(express.json());
app.use(express.static(path.join(ROOT, "web", "public")));
app.get("/vendor/marked.js", (_req, res) => res.sendFile(path.join(ROOT, "web/node_modules/marked/lib/marked.umd.js")));
app.get("/vendor/purify.js", (_req, res) => res.sendFile(path.join(ROOT, "web/node_modules/dompurify/dist/purify.min.js")));

app.get("/api/config", async (_req, res) => {
  res.json({ model: MODEL, tickers: await readTickers(), engineOnline: await engineStatus(), engineUrl: ENGINE_URL });
});

app.put("/api/tickers", async (req, res) => {
  const tickers = parseTickers(String(req.body?.text ?? ""));
  const bad = tickers.filter((t) => !/^[A-Z0-9.^=-]{1,20}$/.test(t));
  if (bad.length) return res.status(400).json({ error: `Invalid tickers: ${bad.join(", ")}` });
  await fs.writeFile(STOCKS_FILE, tickers.join("\n") + "\n", "utf8");
  res.json({ tickers });
});

app.get("/api/reports", async (_req, res) => {
  let files = [];
  try {
    files = (await fs.readdir(RESULTS_DIR)).filter((f) => REPORT_NAME.test(f));
  } catch (err) {
    if (err.code !== "ENOENT") throw err;
  }
  // Newest first: the timestamp is the part after the symbol.
  const key = (f) => f.match(/_(\d{8}_\d{6})/)[1];
  files.sort((a, b) => key(b).localeCompare(key(a)) || a.localeCompare(b));
  res.json(files);
});

app.get("/api/reports/:name", async (req, res) => {
  const { name } = req.params;
  if (!REPORT_NAME.test(name)) return res.status(400).json({ error: "Invalid report name" });
  try {
    res.type("text/plain; charset=utf-8").send(await fs.readFile(path.join(RESULTS_DIR, name), "utf8"));
  } catch {
    res.status(404).json({ error: "Report not found" });
  }
});

// Runs the analysis and streams progress as newline-delimited JSON events.
app.post("/api/analyze", async (req, res) => {
  const days = Number(req.body?.days ?? 30);
  if (!Number.isInteger(days) || days <= 0) {
    return res.status(400).json({ error: "The number of days must be a positive integer" });
  }
  const tickers = Array.isArray(req.body?.tickers) ? req.body.tickers : await readTickers();
  if (!tickers.length) return res.status(400).json({ error: "stocks.txt is empty: add at least one ticker" });

  const apiKey = String(req.body?.apiKey ?? "").trim();
  let client;
  try {
    // Without a key from the UI, the SDK uses ANTHROPIC_API_KEY or an `ant auth login` profile.
    client = apiKey ? new Anthropic({ apiKey }) : new Anthropic();
  } catch (err) {
    return res.status(400).json({ error: `No Anthropic credentials: ${err.message}` });
  }

  const abort = new AbortController();
  res.on("close", () => abort.abort());
  res.setHeader("Content-Type", "application/x-ndjson; charset=utf-8");
  res.setHeader("Cache-Control", "no-cache");
  const send = (event) => {
    if (!res.writableEnded) res.write(JSON.stringify(event) + "\n");
  };

  await fs.mkdir(RESULTS_DIR, { recursive: true });
  const failed = [];
  for (const [i, symbol] of tickers.entries()) {
    if (abort.signal.aborted) break;
    send({ type: "start", symbol, index: i + 1, total: tickers.length });
    try {
      const report = await predictStockPrice({
        client,
        engineUrl: ENGINE_URL,
        symbol,
        days,
        signal: abort.signal,
        onEvent: (e) => send({ ...e, symbol }),
      });
      const now = new Date();
      const file = `${symbol}_${stamp(now)}.txt`;
      await fs.writeFile(
        path.join(RESULTS_DIR, file),
        `${LINE}\nPREDICTION FOR STOCK ${symbol}\nPrediction range: ${days} days\n` +
          `Analysis date: ${human(now)}\n${LINE}\n\n${report}\n\n${LINE}\nGenerated using Claude API\n${LINE}\n`,
        "utf8",
      );
      send({ type: "done", symbol, file, report });
    } catch (err) {
      if (abort.signal.aborted) break;
      const now = new Date();
      const file = `${symbol}_${stamp(now)}_ERROR.txt`;
      await fs.writeFile(
        path.join(RESULTS_DIR, file),
        `ERROR DURING ANALYSIS OF STOCK ${symbol}\nDate: ${human(now)}\nError: ${err.message}\n`,
        "utf8",
      );
      failed.push(symbol);
      send({ type: "error", symbol, file, message: err.message });
    }
  }
  send({ type: "summary", successful: tickers.length - failed.length, failed });
  res.end();
});

app.listen(PORT, "127.0.0.1", async () => {
  console.log(`Stock Price Predictor UI: http://localhost:${PORT}`);
  if (!(await engineStatus())) {
    console.warn(`Warning: the data engine is not reachable at ${ENGINE_URL}. Start it with "cargo run --release" in engine/.`);
  }
});
