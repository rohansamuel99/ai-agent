# AI Research Agent

An autonomous research assistant powered by Claude — given a topic, it searches the web, reads sources, and synthesises a structured markdown report with inline citations.

## How It Works

The agent runs on **Claude Sonnet 4.6** in an agentic tool-use loop:

1. Submit a topic via the web UI or API
2. Claude decides what to search and which pages to read — autonomously, in a loop
3. Once it has enough context, it calls `save_report` to produce the final report
4. The report is saved as a `.md` file and served for download

### Tools

| Tool | Type | Description |
|---|---|---|
| `web_search` | Server-side | Claude searches the web |
| `web_fetch` | Server-side | Claude reads individual pages |
| `save_report` | Client-side | Your code saves the final markdown report |

Server-side tools run on Anthropic's infrastructure — no implementation needed. `save_report` is a user-defined tool: Claude requests it, your code executes it, and the result is fed back into the loop.

## Project Structure

```
ai-agent/
├── agent.py          # Core agentic loop (LLM + tools)
├── server.py         # FastAPI server with SSE streaming + rate limiting
├── static/
│   └── index.html    # Standalone web UI (served at /)
├── reports/          # Saved markdown reports
├── .env              # ANTHROPIC_API_KEY (not committed)
└── requirements.txt
```

## Setup

**1. Install dependencies**
```bash
pip install -r requirements.txt
```

**2. Add your API key**

Create a `.env` file:
```
ANTHROPIC_API_KEY=sk-ant-...
```

**3. Run the server**
```bash
uvicorn server:app --reload
```

**4. Open the UI**

Visit [http://localhost:8000](http://localhost:8000), enter a topic, and click **Research**.

## Configuration

Environment variables (`.env` or shell exports):

| Variable | Default | Description |
|---|---|---|
| `ANTHROPIC_API_KEY` | — | Required. Your Anthropic API key. |
| `RATE_LIMIT` | `3/day` | slowapi rate limit string per IP |
| `ALLOWED_ORIGINS` | `http://localhost:5173,http://localhost:5174` | Comma-separated CORS origins |

## API

### `POST /research`
Streams research progress as Server-Sent Events. Rate-limited to `RATE_LIMIT` per IP.

**Request**
```json
{ "topic": "The current state of fusion energy" }
```

**Event stream**
```
data: {"type": "tool_call", "name": "web_search", "input": {"query": "fusion energy 2025"}}
data: {"type": "tool_call", "name": "web_fetch",  "input": {"url": "https://..."}}
data: {"type": "text",      "content": "..."}
data: {"type": "report_saved", "filename": "20250101-120000-fusion-energy.md", "title": "..."}
data: {"type": "done"}
```

### `GET /reports/{filename}`
Downloads a saved report as a `.md` file.

## Challenges & Lessons Learned

**Token costs grow fast in agentic loops.**
Every iteration appends the full conversation to the next API call. A 15-call cap and trimmed system prompt kept costs and latency manageable.

**SSE from a POST endpoint requires `fetch` + `ReadableStream`, not `EventSource`.**
`EventSource` only supports GET — so the frontend streams with `response.body.getReader()` and manually parses the `data:` lines.

**`pause_turn` means the model hit its server-tool iteration cap mid-loop.**
Re-sending the conversation with the partial assistant turn as context lets the agent continue seamlessly. Without this, runs silently stopped early.

**`Path("reports")` resolves relative to the working directory, not the script.**
When the server is launched from a different directory, report downloads 404'd. Fixed with `Path(__file__).parent.resolve()` for an absolute base path.

**`--reload` only watches `.py` files, not `.env`.**
A new API key added to `.env` wasn't picked up until the server was fully restarted — not just hot-reloaded.

**Anthropic Tier 1 rate limit: 30,000 input tokens per minute.**
During rapid testing, back-to-back runs hit the limit. The fix: wait ~1 minute between runs, and avoid manual API tests while a run is in progress.

**API key needed credits, not just validity.**
A 401-like error appeared even with a valid key format. Root cause: the account had no balance. Adding credits resolved it immediately.

## Tech Stack

- **[Anthropic Python SDK](https://github.com/anthropics/anthropic-sdk-python)** — Claude Sonnet 4.6 + tool use
- **[FastAPI](https://fastapi.tiangolo.com/)** — REST API + SSE streaming
- **[slowapi](https://github.com/laurentS/slowapi)** — IP-based rate limiting
- **[Uvicorn](https://www.uvicorn.org/)** — ASGI server
- Plain HTML/JS frontend — no framework, served as static files
