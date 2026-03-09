import anthropic
from datetime import datetime
from pathlib import Path
from typing import Iterator

client = anthropic.Anthropic()

REPORTS_DIR = Path("reports")
REPORTS_DIR.mkdir(exist_ok=True)

TOOLS = [
    {"type": "web_search_20260209", "name": "web_search"},
    {"type": "web_fetch_20260209", "name": "web_fetch"},
    {
        "name": "save_report",
        "description": (
            "Save the final synthesized report as a markdown file. "
            "Call this exactly once after you have gathered all information."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": "The report title",
                },
                "content": {
                    "type": "string",
                    "description": "Full markdown body of the report (without the H1 title)",
                },
            },
            "required": ["title", "content"],
        },
    },
]

SYSTEM_PROMPT = """You are a research agent. When given a topic:

1. Run 2–3 focused web searches covering the most important angles.
2. Fetch 2–3 of the most relevant pages for details and citations.
3. Synthesize into a concise, well-structured markdown report with sections,
   bullet points where appropriate, and inline citations as markdown links.
4. Call save_report with the final title and content.

Be concise and fast. Prioritise quality over quantity. Do not fabricate facts."""


def run_agent(topic: str) -> Iterator[dict]:
    """Run the research agent loop, yielding event dicts for SSE."""
    messages = [
        {
            "role": "user",
            "content": f"Research this topic and write a comprehensive report:\n\n{topic}",
        }
    ]

    for _ in range(15):  # hard cap on total API calls
        response = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=4000,
            system=SYSTEM_PROMPT,
            tools=TOOLS,
            messages=messages,
        )

        # Stream visible events for each content block
        for block in response.content:
            if block.type == "text" and block.text.strip():
                yield {"type": "text", "content": block.text}
            elif block.type == "server_tool_use":
                yield {
                    "type": "tool_call",
                    "name": block.name,
                    "input": dict(block.input) if block.input else {},
                }
            elif block.type == "tool_use":
                # Only show the title, not the full report body
                preview = {"title": block.input.get("title", "")}
                yield {"type": "tool_call", "name": block.name, "input": preview}

        if response.stop_reason == "end_turn":
            break

        # Server-side tools hit their iteration cap — re-send to continue
        if response.stop_reason == "pause_turn":
            messages = [
                messages[0],  # original user message
                {"role": "assistant", "content": response.content},
            ]
            continue

        # Handle client-side tool calls (only save_report for now)
        if response.stop_reason == "tool_use":
            tool_results = []
            for block in response.content:
                if block.type == "tool_use" and block.name == "save_report":
                    filename = _save_report(
                        block.input["title"], block.input["content"]
                    )
                    yield {
                        "type": "report_saved",
                        "filename": filename,
                        "title": block.input["title"],
                    }
                    tool_results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": f"Saved as {filename}",
                        }
                    )

            messages.append({"role": "assistant", "content": response.content})
            messages.append({"role": "user", "content": tool_results})
            continue

        break  # unexpected stop_reason — exit gracefully

    yield {"type": "done"}


def _save_report(title: str, content: str) -> str:
    slug = "".join(c if c.isalnum() else "-" for c in title.lower()).strip("-")[:50]
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    filename = f"{timestamp}-{slug}.md"
    (REPORTS_DIR / filename).write_text(f"# {title}\n\n{content}", encoding="utf-8")
    return filename
