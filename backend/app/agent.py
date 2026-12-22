"""Genie agent facade: one turn = load state -> think (LLM or rules) -> guarded MCP tools -> reply."""
import asyncio
import re
import time
from typing import Any, AsyncIterator

from app import agent_core
from app.agent_core import ToolGateway
from app.agent_llm import LlmUnavailable, run_llm
from app.agent_rules import RuleBrain
from app.config import llm_config, settings
from app.database import SessionLocal
from app.mcp_executor import mcp_session
from app.models import User


def _profile(db, user: User) -> dict:
    from app.api_auth import profile_dict
    return profile_dict(user, db)


def _mentioned_dishes(text: str, state: dict, calls: list[dict]) -> list[dict]:
    """Dishes the reply talks about, so the UI can render them as cards (LLM mode)."""
    lower = text.lower()
    out = []
    for dish in reversed(list(state["known_dishes"].values())):
        if dish["id"].lower() in lower or (dish["name"].lower() in lower and (dish.get("restaurant_name") or "").lower() in lower):
            out.append(dish)
        if len(out) == 4:
            break
    return out


async def run_turn(user_id: str, token: str, message: str) -> AsyncIterator[dict[str, Any]]:
    """Yield agent events: status, tool_call, tool_result, token, cart_changed, done."""
    queue: asyncio.Queue = asyncio.Queue()

    async def emit(event: dict[str, Any]) -> None:
        await queue.put(event)

    async def work() -> None:
        started = time.perf_counter()
        db = SessionLocal()
        try:
            user = db.get(User, user_id)
            profile = _profile(db, user)
            state = agent_core.load_state(db, user_id)
            past = agent_core.history(db, user_id, limit=12)
            state["turn"] += 1
            agent_core.add_message(db, user_id, "user", message)
            cfg = llm_config(settings)
            mode = "llm" if cfg else "deterministic"
            await emit({"type": "status", "mode": mode, "model": cfg["model"] if cfg else None})
            usage: dict[str, Any] = {"prompt_tokens": 0, "completion_tokens": 0, "llm_calls": 0, "cost_usd": 0.0}
            flags: dict[str, Any] = {}
            suggestions: list[dict] = []
            note = None
            async with mcp_session(settings.resolved_mcp_base_url, token) as client:
                gateway = ToolGateway(client, state, message, emit)
                text = ""
                if cfg:
                    try:
                        tools = await client.list_tools()
                        text, usage = await run_llm(cfg, gateway, tools, profile, state, past, message, emit)
                        flags = dict(gateway.flags)
                        if not gateway.calls and text.rstrip().endswith("?"):
                            flags["needs_clarification"] = True
                        suggestions = _mentioned_dishes(text, state, gateway.calls)
                        if suggestions:
                            state["last_suggestions"] = [d["id"] for d in suggestions]
                    except LlmUnavailable as exc:
                        if gateway.calls:
                            text = "The AI service stopped responding midway. Nothing was ordered. Please try again."
                            await emit({"type": "token_reset"})
                            await emit({"type": "token", "text": text})
                        else:
                            mode, note = "deterministic", f"LLM unavailable, used the built-in planner ({exc})"[:300]
                            await emit({"type": "status", "mode": mode, "note": note})
                            cfg = None
                if not cfg and not text:
                    brain = RuleBrain(gateway, state, profile)
                    text = await brain.respond(message)
                    flags = {**gateway.flags, **brain.flags}
                    suggestions = brain.suggestions
                    for piece in re.findall(r"\S+\s*", text):  # stream the reply progressively
                        await emit({"type": "token", "text": piece})
                        await asyncio.sleep(0.008)
                calls = gateway.calls
            flags.pop("preview", None)
            meta = {
                "mode": mode, "tool_calls": calls, "flags": flags, "suggestions": suggestions, "usage": usage,
                "latency_ms": round((time.perf_counter() - started) * 1000), "note": note,
            }
            agent_core.save_state(db, user_id, state)
            agent_core.add_message(db, user_id, "assistant", text, meta)
            await emit({"type": "done", "message": text, **meta})
        except Exception as exc:  # never leak internals; never pretend something happened
            await emit({"type": "error", "message": "Genie hit a problem and did not complete that request. Nothing was ordered.",
                        "detail": type(exc).__name__})
            import logging
            logging.getLogger("twiggy.agent").exception("agent turn failed")
        finally:
            db.close()
            await emit({"type": "_end"})

    task = asyncio.create_task(work())
    try:
        while True:
            event = await queue.get()
            if event["type"] == "_end":
                break
            yield event
    finally:
        if not task.done():
            task.cancel()
