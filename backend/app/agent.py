"""Genie agent facade: one turn = load state -> think (LLM or rules) -> guarded MCP tools -> reply."""
import asyncio
import re
import time
from typing import Any, AsyncIterator

from app import agent_core
from app.agent_core import ToolGateway
from app.agent_llm import LlmUnavailable, needs_menu_evidence, run_llm
from app.agent_rules import RuleBrain, parse
from app.config import llm_config, settings
from app.database import SessionLocal
from app.mcp_executor import mcp_session
from app.models import User
from app import services


def _profile(db, user: User) -> dict:
    from app.api_auth import profile_dict
    return profile_dict(user, db)


def _requires_deterministic_compatibility(message: str) -> bool:
    """Use the planner for structured safety-critical intents; keep open-ended recommendations on Gemini."""
    lower = (message or "").lower()
    if lower.startswith("rogue:") or re.search(r"\b(provider fails|provider unavailable|unsupported food claim)\b", lower, re.I):
        return False
    if re.search(
        r"\b(surprise me|random(?:ly)? recommend|random food recommendation|recommend(?: me)? anything|"
        r"suggest(?: me)? anything|suggest something good|what should i eat today|choose for me)\b",
        lower,
        re.I,
    ):
        return False
    if re.search(r"^\s*(something nice|make it two|yes|hello|hey|hi|namaste)\b", lower, re.I):
        return True
    if re.search(
        r"\b(order|place|buy|get me|i want|i'd like|make it|chicken biryani|prawn curry|"
        r"egg fried rice|jain|gluten free|vegetarian|vegetarian|allergic|allergy|dairy|peanut|"
        r"shellfish|soy|dinner|dessert|under ₹?\d|under rs\.?\d|light lunch|my usual|cart|checkout|track|cancel)\b",
        lower,
        re.I,
    ):
        return True
    return False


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
                def reconcile_order(confirmation_id: str) -> dict | None:
                    with SessionLocal() as fresh_db:
                        fresh_user = fresh_db.get(User, user_id)
                        if fresh_user is None:
                            raise LookupError("User no longer exists")
                        return services.order_for_confirmation(fresh_db, fresh_user, confirmation_id)

                gateway = ToolGateway(client, state, message, emit, reconcile_order)
                text = ""
                if cfg and _requires_deterministic_compatibility(message):
                    cfg = None
                    mode = "deterministic"
                    note = "Safety-critical or structured request; using the built-in planner."
                    await emit({"type": "status", "mode": mode, "note": note})
                if cfg:
                    deterministic_brain = RuleBrain(gateway, state, profile)
                    parsed = parse(message, profile)
                    deterministic_brain.remember_constraints(parsed)
                    if parsed.get("ingredient_exclusions"):
                        cfg = None
                        mode = "deterministic"
                        note = "Ingredient exclusion could not be verified from the current dataset."
                        await emit({"type": "status", "mode": mode, "note": note})
                if cfg:
                    try:
                        tools = await client.list_tools()
                        async def emit_llm(event: dict[str, Any]) -> None:
                            if event["type"] not in {"token", "token_reset"}:
                                await emit(event)

                        text, usage = await run_llm(cfg, gateway, tools, profile, state, past, message, emit_llm, usage)
                        if needs_menu_evidence(message, gateway):
                            raise LlmUnavailable("response lacked menu evidence")
                        await emit({"type": "token", "text": text})
                        flags = dict(gateway.flags)
                        if not gateway.calls and text.rstrip().endswith("?"):
                            flags["needs_clarification"] = True
                        suggestions = _mentioned_dishes(text, state, gateway.calls)
                        if suggestions:
                            state["last_suggestions"] = [d["id"] for d in suggestions]
                    except LlmUnavailable as exc:
                        usage["incomplete"] = True
                        usage["cost_usd"] = round(
                            usage["prompt_tokens"] / 1e6 * settings.llm_input_cost_per_million
                            + usage["completion_tokens"] / 1e6 * settings.llm_output_cost_per_million, 6,
                        )
                        await emit({"type": "token_reset"})
                        mutating_calls = [
                            call for call in gateway.calls
                            if call["name"] in {"add_to_cart", "preview_order", "place_order", "cancel_order"}
                            and not call.get("blocked_by_guardrail")
                        ]
                        if not mutating_calls:
                            mode = "deterministic"
                            note = ("AI response lacked menu evidence; using the built-in planner."
                                    if str(exc) == "response lacked menu evidence" else
                                    f"AI unavailable ({exc}); using the built-in planner.")
                            await emit({"type": "status", "mode": mode, "note": note})
                            cfg = None
                            text = ""
                        else:
                            flags = dict(gateway.flags)
                            note = f"AI unavailable ({exc}); actions were not replayed."
                            if flags.get("order_id"):
                                text = (
                                    f"Your order `{flags['order_id']}` was recorded. "
                                    "Open your orders to check its current status."
                                )
                            else:
                                text = (
                                    "The AI service stopped after an action was attempted. "
                                    "Check your cart and orders before retrying; the action was not replayed."
                                )
                            await emit({"type": "token", "text": text})
                if not cfg and not text:
                    brain = RuleBrain(gateway, state, profile)
                    text = await brain.respond(message)
                    flags = {**gateway.flags, **brain.flags}
                    suggestions = brain.suggestions
                    for piece in re.findall(r"\S+\s*", text):  # stream the reply progressively
                        await emit({"type": "token", "text": piece})
                        await asyncio.sleep(0.008)
                if gateway.uncertain_mutation:
                    text = "An action's outcome is unknown. Check your cart and orders before retrying; it was not replayed."
                    await emit({"type": "token_reset"})
                    await emit({"type": "token", "text": text})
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
            await emit({"type": "error", "message": "Genie could not finish. Check your cart and orders before retrying.",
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
