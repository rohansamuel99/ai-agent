import json
import os
from pathlib import Path

BASE_DIR = Path(__file__).parent.resolve()
REPORTS_DIR = BASE_DIR / "reports"

from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from agent import run_agent

limiter = Limiter(key_func=get_remote_address)
app = FastAPI(title="Research Agent")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

allowed_origins = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173,http://localhost:5174").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


class ResearchRequest(BaseModel):
    topic: str = Field(..., max_length=500)


RATE_LIMIT = os.getenv("RATE_LIMIT", "3/day")


@app.post("/research")
@limiter.limit(RATE_LIMIT)
def research(request: Request, req: ResearchRequest):
    """Stream research progress as Server-Sent Events."""

    def event_stream():
        try:
            for event in run_agent(req.topic):
                yield f"data: {json.dumps(event)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@app.get("/reports/{filename}")
def download_report(filename: str):
    """Download a saved report as a markdown file."""
    # Prevent path traversal
    path = (REPORTS_DIR / Path(filename).name).resolve()
    if not path.exists() or not str(path).startswith(str(REPORTS_DIR)):
        raise HTTPException(status_code=404, detail="Report not found")
    return FileResponse(path, media_type="text/markdown", filename=filename)


# Serve the frontend — must be last so API routes take priority
app.mount("/", StaticFiles(directory="static", html=True), name="static")
