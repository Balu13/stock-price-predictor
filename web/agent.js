// Claude agent loop: asks Claude to analyze a stock and runs the tools it
// requests against the Rust data engine.
import Anthropic from "@anthropic-ai/sdk";

export const MODEL = "claude-opus-5-5";

// Output limit per request (thinking + text). Requests are streamed, so a
// high value is safe; the model writes only as much as it needs. Thinking is
// always on for this model and counts toward this limit.
const MAX_TOKENS = 64000;

const PERIODS = ["1d", "5d", "1mo", "3mo", "6mo", "1y", "2y", "5y", "10y", "ytd", "max"];
const SYMBOL_RE = /^[A-Za-z0-9.^=-]{1,20}$/;

// eager_input_streaming streams tool inputs as they are generated; the API
// then no longer validates them, so validateInput() checks them before use.
const TOOLS = [
  {
    name: "get_stock_data",
    description: "Gets historical stock data, including prices, volumes, and company information",
    eager_input_streaming: true,
    input_schema: {
      type: "object",
      properties: {
        symbol: { type: "string", description: "Stock symbol (e.g., 'AAPL', 'GOOGL')" },
        period: {
          type: "string",
          description: "Data period: '1d', '5d', '1mo', '3mo', '6mo', '1y', '2y', '5y', '10y'",
          default: "1y",
        },
      },
      required: ["symbol"],
    },
  },
  {
    name: "get_market_indicators",
    description: "Gets general market indicators and indices",
    eager_input_streaming: true,
    input_schema: { type: "object", properties: {}, required: [] },
  },
  {
    name: "calculate_technical_indicators",
    description: "Calculates technical indicators for a stock (RSI, MACD, Bollinger Bands)",
    eager_input_streaming: true,
    input_schema: {
      type: "object",
      properties: {
        symbol: { type: "string", description: "Stock symbol (e.g., 'AAPL', 'GOOGL')" },
      },
      required: ["symbol"],
    },
  },
];

function validateInput(name, input) {
  if (typeof input !== "object" || input === null) return "input must be an object";
  if (name === "get_market_indicators") return null;
  if (typeof input.symbol !== "string" || !SYMBOL_RE.test(input.symbol)) {
    return "symbol must be a ticker such as 'AAPL'";
  }
  if (name === "get_stock_data" && input.period !== undefined && !PERIODS.includes(input.period)) {
    return `period must be one of ${PERIODS.join(", ")}`;
  }
  return null;
}

async function callEngine(engineUrl, name, input) {
  const sym = encodeURIComponent(input.symbol ?? "");
  const path = {
    get_stock_data: `/stock/${sym}?period=${encodeURIComponent(input.period ?? "1y")}`,
    get_market_indicators: "/market",
    calculate_technical_indicators: `/technical/${sym}`,
  }[name];
  if (!path) return { error: `Unknown function: ${name}` };
  try {
    const res = await fetch(engineUrl + path);
    return await res.json();
  } catch (err) {
    return { error: `Data engine unavailable at ${engineUrl}: ${err.message}` };
  }
}

/**
 * Runs the analysis for one ticker and returns Claude's report text.
 * Progress is reported through onEvent({type, ...}): "tool", "thinking", "text".
 * Throws if the response is cut off, declined, or has no text.
 */
export async function predictStockPrice({ client, engineUrl, symbol, days, onEvent = () => {}, signal }) {
  const prompt = `
I need to analyze the stock ${symbol} and make a price prediction for the next ${days} days.

For this analysis, I need the following data:
1. Historical stock price data and company information
2. General market indicators
3. Technical indicators for the stock
`;
  const messages = [{ role: "user", content: prompt }];
  let retries = 0;

  while (true) {
    const stream = client.beta.messages.stream(
      {
        model: MODEL,
        max_tokens: MAX_TOKENS,
        thinking: { type: "adaptive", display: "summarized" },
        output_config: { effort: "medium" },
        // If a safety classifier declines, the API retries on a fallback model.
        betas: ["server-side-fallback-2026-07-01"],
        fallbacks: "default",
        tools: TOOLS,
        messages,
      },
      { signal },
    );
    stream.on("thinking", (delta) => onEvent({ type: "thinking", delta }));
    stream.on("text", (delta) => onEvent({ type: "text", delta }));

    let message;
    try {
      message = await stream.finalMessage();
      retries = 0;
    } catch (err) {
      // API errors and cancellation are final. A tool input that couldn't be
      // parsed or a dropped connection is retried a couple of times.
      if (err instanceof Anthropic.APIError || signal?.aborted || retries++ >= 2) throw err;
      onEvent({ type: "retry", message: err.message });
      continue;
    }

    if (message.stop_reason === "max_tokens") {
      throw new Error(`Claude's response was cut off at the ${MAX_TOKENS}-token limit`);
    }
    if (message.stop_reason === "refusal") {
      throw new Error("Claude declined to complete this analysis");
    }

    messages.push({ role: "assistant", content: message.content });

    if (message.stop_reason === "pause_turn") continue;
    if (message.stop_reason !== "tool_use") {
      const text = message.content
        .filter((b) => b.type === "text")
        .map((b) => b.text)
        .join("");
      if (!text.trim()) {
        throw new Error(`Claude returned no analysis text (stop_reason: ${message.stop_reason})`);
      }
      return text;
    }

    // All tool results for one assistant turn go back in a single user message.
    const toolUses = message.content.filter((b) => b.type === "tool_use");
    const results = await Promise.all(
      toolUses.map(async (tool) => {
        onEvent({ type: "tool", name: tool.name, input: tool.input });
        const problem = validateInput(tool.name, tool.input);
        if (problem) {
          return { type: "tool_result", tool_use_id: tool.id, is_error: true, content: `Invalid input: ${problem}` };
        }
        const result = await callEngine(engineUrl, tool.name, tool.input);
        return { type: "tool_result", tool_use_id: tool.id, content: JSON.stringify(result) };
      }),
    );
    messages.push({ role: "user", content: results });
  }
}
