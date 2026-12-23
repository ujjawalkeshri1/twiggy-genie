import json

from fastapi import APIRouter, Depends, Header
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app import agent, agent_core
from app.config import llm_config, settings
from app.database import get_db
from app.models import User
from app.schemas import ChatRequest
from app.services import current_user

router = APIRouter(prefix="/api", tags=["chat"])


def _token(authorization: str | None) -> str:
    # current_user has already rejected a missing or malformed header with 401.
    return (authorization or "").partition(" ")[2].strip()


@router.post("/chat")
async def chat(payload: ChatRequest, authorization: str | None = Header(default=None), user: User = Depends(current_user)):
    """One Genie turn, returned as a single JSON document (used by the eval script and simple clients)."""
    traces, final = [], None
    async for event in agent.run_turn(user.id, _token(authorization), payload.message):
        if event["type"] == "tool_result":
            traces.append({"name": event["name"], "arguments": event["arguments"], "result": event["result"],
                           "ok": event["ok"], "ms": event["ms"]})
        elif event["type"] in {"done", "error"}:
            final = event
    if not final or final["type"] == "error":
        return {"message": (final or {}).get("message", "Genie is unavailable."), "error": True, "tool_traces": traces}
    return {
        "message": final["message"], "mode": final["mode"], "flags": final["flags"],
        "suggestions": final["suggestions"], "usage": final["usage"], "latency_ms": final["latency_ms"],
        "note": final.get("note"), "tool_traces": traces,
    }


@router.post("/chat/stream")
async def chat_stream(payload: ChatRequest, authorization: str | None = Header(default=None), user: User = Depends(current_user)):
    """One Genie turn as Server-Sent Events: status, tool_call, tool_result, token, cart_changed, done."""

    async def events():
        async for event in agent.run_turn(user.id, _token(authorization), payload.message):
            yield f"event: {event['type']}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        events(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )


@router.get("/chat/history")
def chat_history(user: User = Depends(current_user), db: Session = Depends(get_db)):
    cfg = llm_config(settings)
    return {
        "mode": "llm" if cfg else "deterministic",
        "model": cfg["model"] if cfg else None,
        "messages": agent_core.history(db, user.id),
    }


@router.delete("/chat/history")
def clear_history(user: User = Depends(current_user), db: Session = Depends(get_db)):
    agent_core.reset_conversation(db, user.id)
    return {"cleared": True}
