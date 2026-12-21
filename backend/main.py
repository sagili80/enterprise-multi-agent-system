"""FastAPI wrapper around the SDLC multi-agent system.

Run from the repository root:  uvicorn backend.main:app --reload
"""

import asyncio
import json
import logging
import os

import anyio
from anthropic import AsyncAnthropic
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from backend import sdlc_agents

log = logging.getLogger("sdlc")

# Appended to web prompts only. The UI fills its panels from the reports the
# specialists send back, so those reports need to contain the work itself.
REPORT_INSTRUCTION = (
    "\n\n(When you delegate, ask each specialist to include its complete output "
    "(full code, review findings, or tests and test results) in its report back to you.)"
)

ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if origin.strip()
]

app = FastAPI(title="SDLC Multi-Agent API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

_provision_lock = asyncio.Lock()
_resources: dict[str, str] = {}  # lead_id and environment_id, created once per process
_sessions: set[str] = set()  # sessions this process created; no others are accepted
_busy: set[str] = set()  # sessions with a run in progress
_async_client: AsyncAnthropic | None = None


def get_async_client() -> AsyncAnthropic:
    global _async_client
    if _async_client is None:
        _async_client = AsyncAnthropic()
    return _async_client


class RunRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=20_000, pattern=r"\S")
    session_id: str | None = None


async def new_session() -> str:
    async with _provision_lock:
        if "lead_id" not in _resources:
            lead = await asyncio.to_thread(sdlc_agents.create_sdlc_lead)
            _resources["lead_id"] = lead.id
        if "environment_id" not in _resources:
            env = await asyncio.to_thread(sdlc_agents.create_environment)
            _resources["environment_id"] = env.id
    session = await asyncio.to_thread(
        sdlc_agents.create_session,
        _resources["lead_id"],
        _resources["environment_id"],
    )
    _sessions.add(session.id)
    return session.id


def text_of(content) -> str:
    return "".join(getattr(block, "text", "") for block in content)


def translate(event) -> dict | None:
    """Map a Managed Agents session event to the smaller shape the UI consumes."""
    kind = event.type

    if kind == "agent.message":
        return {"type": "lead_message", "text": text_of(event.content)}
    if kind == "agent.tool_use":
        return {"type": "tool", "name": event.name}
    if kind == "agent.thread_message_sent":
        return {"type": "delegation", "agent": event.to_agent_name, "text": text_of(event.content)}
    if kind == "agent.thread_message_received":
        return {"type": "report", "agent": event.from_agent_name, "text": text_of(event.content)}

    status = {
        "session.thread_created": "delegated",
        "session.thread_status_running": "running",
        "session.thread_status_rescheduled": "running",
        "session.thread_status_idle": "done",
        "session.thread_status_terminated": "stopped",
    }.get(kind)
    if status:
        if kind == "session.thread_status_idle" and event.stop_reason.type != "end_turn":
            status = "blocked"
        return {
            "type": "agent_status",
            "agent": event.agent_name,
            "thread_id": event.session_thread_id,
            "status": status,
        }

    if kind == "session.error":
        # Often retried by the platform, so report it without ending the run.
        return {"type": "warning", "message": getattr(event.error, "message", "Session error")}
    return None


async def run_events(prompt: str, session_id: str | None):
    """Yield UI events for one task, ending with either `done` or `error`."""
    claimed = None
    sent = False
    finished = False
    try:
        if session_id is None:
            yield {"type": "status", "message": "Creating agents and session..."}
            session_id = await new_session()
        elif session_id not in _sessions:
            yield {"type": "error", "message": "Unknown session. Start a new session."}
            return

        if session_id in _busy:
            yield {"type": "error", "message": "This session is already running a task."}
            return
        _busy.add(session_id)
        claimed = session_id
        yield {"type": "session", "session_id": session_id}

        events = get_async_client().beta.sessions.events
        # Open the stream before sending so that no early event is missed.
        async with await events.stream(session_id) as stream:
            await events.send(
                session_id,
                events=[
                    {
                        "type": "user.message",
                        "content": [{"type": "text", "text": prompt + REPORT_INSTRUCTION}],
                    }
                ],
            )
            sent = True

            started = False  # ignore an idle left over from an earlier interrupted run
            open_runs: set[str] = set()
            async for event in stream:
                if event.type in ("user.message", "session.status_running"):
                    started = True
                elif event.type == "workflow_run.created":
                    open_runs.add(event.workflow_run_id)
                elif event.type == "workflow_run.status_ended":
                    open_runs.discard(event.workflow_run_id)
                elif event.type == "session.status_terminated":
                    finished = True
                    _sessions.discard(session_id)
                    yield {"type": "error", "message": "The session was terminated."}
                    return
                elif event.type == "session.status_idle":
                    reason = event.stop_reason.type
                    if not started:
                        continue
                    if reason != "end_turn":
                        yield {"type": "error", "message": f"The run stopped early: {reason}."}
                        return
                    if not open_runs:
                        finished = True
                        yield {"type": "done"}
                        return

                if message := translate(event):
                    yield message

        yield {"type": "error", "message": "The event stream closed before the task finished."}
    except Exception as exc:
        log.exception("Run failed")
        yield {"type": "error", "message": f"{type(exc).__name__}: {exc}"}
    finally:
        # A closed browser tab or a failure must not leave agents running and billing.
        with anyio.CancelScope(shield=True):
            if sent and not finished:
                try:
                    await get_async_client().beta.sessions.events.send(
                        session_id, events=[{"type": "user.interrupt"}]
                    )
                except Exception:
                    log.exception("Could not interrupt session %s", session_id)
        if claimed:
            _busy.discard(claimed)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/run")
async def run(request: RunRequest):
    """Run one SDLC task and stream progress as Server-Sent Events."""

    async def sse():
        async for message in run_events(request.prompt.strip(), request.session_id):
            yield f"data: {json.dumps(message)}\n\n"

    return StreamingResponse(
        sse(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
