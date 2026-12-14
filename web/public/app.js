const $ = (id) => document.getElementById(id);
let controller = null;

function renderMarkdown(text) {
  $("report").innerHTML = DOMPurify.sanitize(marked.parse(text));
}

function setMsg(text, isError = false) {
  $("formMsg").textContent = text;
  $("formMsg").className = isError ? "err" : "muted";
}

async function loadConfig() {
  const cfg = await (await fetch("/api/config")).json();
  $("model").textContent = cfg.model;
  $("tickers").value = cfg.tickers.join("\n");
  const engine = $("engine");
  engine.textContent = cfg.engineOnline ? "engine: online" : "engine: offline";
  engine.className = "pill " + (cfg.engineOnline ? "ok" : "err");
  engine.title = cfg.engineUrl;
}

async function loadReports() {
  const files = await (await fetch("/api/reports")).json();
  const list = $("reports");
  list.replaceChildren();
  if (!files.length) {
    list.innerHTML = '<li class="muted">No reports yet.</li>';
    return;
  }
  for (const f of files) {
    const li = document.createElement("li");
    li.textContent = f;
    if (f.endsWith("_ERROR.txt")) li.classList.add("error");
    li.onclick = () => openReport(f, li);
    list.append(li);
  }
}

async function openReport(name, li) {
  document.querySelectorAll(".reports li").forEach((x) => x.classList.remove("active"));
  li?.classList.add("active");
  // Reports written by the old Python version on Windows use CRLF.
  const text = (await (await fetch(`/api/reports/${encodeURIComponent(name)}`)).text()).replace(/\r\n/g, "\n");
  $("viewerTitle").textContent = name;
  $("viewerMeta").textContent = "";
  $("thinkingBox").hidden = true;
  // Strip the "====" banner the file format adds around the report.
  const body = text.replace(/^={60}\n[\s\S]*?\n={60}\n\n/, "").replace(/\n\n={60}\nGenerated using Claude API\n={60}\n?$/, "");
  if (name.endsWith("_ERROR.txt")) {
    $("report").innerHTML = "";
    const pre = document.createElement("pre");
    pre.className = "raw";
    pre.textContent = text;
    $("report").append(pre);
  } else {
    const header = text.match(/Prediction range: (.*)\nAnalysis date: (.*)/);
    if (header) $("viewerMeta").textContent = `${header[1]} · ${header[2]}`;
    renderMarkdown(body);
  }
}

function progressItem(symbol, index, total) {
  const li = document.createElement("li");
  li.className = "status-run";
  li.innerHTML = `<strong></strong> <span class="state">analyzing…</span><div class="tools"></div>`;
  li.querySelector("strong").textContent = `${symbol} (${index}/${total})`;
  $("progress").append(li);
  return li;
}

async function run() {
  const days = Number($("days").value || 30);
  if (!Number.isInteger(days) || days <= 0) return setMsg("The number of days must be a positive integer.", true);
  const tickers = $("tickers").value.split(/\r?\n/).map((t) => t.trim().toUpperCase()).filter(Boolean);
  if (!tickers.length) return setMsg("Add at least one ticker.", true);

  controller = new AbortController();
  $("run").disabled = true;
  $("stop").hidden = false;
  $("progress").replaceChildren();
  setMsg("");

  let res;
  try {
    res = await fetch("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ apiKey: $("apiKey").value, days, tickers }),
      signal: controller.signal,
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error || `HTTP ${res.status}`);
    }
    await readEvents(res.body);
  } catch (err) {
    if (err.name !== "AbortError") setMsg(err.message, true);
    else setMsg("Stopped.");
  } finally {
    controller = null;
    $("run").disabled = false;
    $("stop").hidden = true;
    loadReports();
  }
}

async function readEvents(body) {
  const reader = body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  const items = {};
  let text = "";
  let thinking = "";

  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    const lines = buffer.split("\n");
    buffer = lines.pop();
    for (const line of lines) {
      if (!line) continue;
      const e = JSON.parse(line);
      const li = items[e.symbol];
      switch (e.type) {
        case "start":
          items[e.symbol] = progressItem(e.symbol, e.index, e.total);
          text = thinking = "";
          $("viewerTitle").textContent = `${e.symbol} — in progress`;
          $("viewerMeta").textContent = `${$("days").value || 30} days`;
          $("thinkingBox").hidden = false;
          $("thinking").textContent = "";
          $("report").innerHTML = '<p class="muted">Claude is collecting data…</p>';
          break;
        case "tool": {
          const args = Object.keys(e.input || {}).length ? JSON.stringify(e.input) : "";
          li.querySelector(".tools").textContent += `→ ${e.name} ${args}\n`;
          break;
        }
        case "thinking":
          thinking += e.delta;
          $("thinking").textContent = thinking;
          break;
        case "text":
          text += e.delta;
          renderMarkdown(text);
          break;
        case "retry":
          li.querySelector(".tools").textContent += `↻ retrying: ${e.message}\n`;
          break;
        case "done":
          li.className = "status-ok";
          li.querySelector(".state").textContent = `✓ ${e.file}`;
          $("viewerTitle").textContent = e.file;
          renderMarkdown(e.report);
          break;
        case "error":
          li.className = "status-err";
          li.querySelector(".state").textContent = `✗ ${e.message}`;
          break;
        case "summary":
          setMsg(`Done: ${e.successful} succeeded, ${e.failed.length} failed${e.failed.length ? ` (${e.failed.join(", ")})` : ""}.`, e.failed.length > 0);
          break;
      }
    }
  }
}

async function saveTickers() {
  const res = await fetch("/api/tickers", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text: $("tickers").value }),
  });
  const data = await res.json();
  if (!res.ok) return setMsg(data.error, true);
  $("tickers").value = data.tickers.join("\n");
  setMsg(`Saved ${data.tickers.length} tickers to stocks.txt.`);
}

$("run").onclick = run;
$("stop").onclick = () => controller?.abort();
$("save").onclick = saveTickers;
$("refresh").onclick = loadReports;
$("days").oninput = () => ($("daysWarn").hidden = !(Number($("days").value) > 365));

loadConfig();
loadReports();
