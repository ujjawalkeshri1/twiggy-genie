"""Genie agent core: conversation state, language helpers and the code-level tool gateway.

The gateway sits between *any* brain (LLM or the deterministic fallback) and the MCP tools.
It is where "ask versus act" is decided in code:

* place_order only runs with the confirmation_id of a preview the user has already seen,
  and only when the user's current message is an explicit yes.
* an order above the high-value threshold needs a second explicit yes before the
  extra-confirmed preview is even requested.
* add_to_cart only accepts dish ids that came back from get_menu in this conversation
  (no invented ids) and respects limits the user stated in chat ("under 300", "no peanuts").
* cancel_order only runs when the user's message actually asks to cancel.
"""
import json
import logging
import re
import time
from typing import Any, Awaitable, Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import AgentState, ChatMessage
from app.services import normalize_allergen

TOOL_NAMES = [
    "search_restaurants", "get_menu", "add_to_cart", "view_cart",
    "preview_order", "place_order", "track_order", "cancel_order",
]

# --------------------------------------------------------------------------- language helpers

_AFFIRM = re.compile(
    r"^\s*(yes|yep|yeah|yup|ya|haan|han|ha|ji|ok|okay|sure|confirm(ed)?|go ahead|proceed|do it|"
    r"place( it| the order| my order| order)?|order it|book it|looks good|sounds good|kar do|theek hai|"
    r"thik hai|i confirm|please do|absolutely|definitely)\b",
    re.IGNORECASE,
)
_NEGATE = re.compile(
    r"\b(no|nope|nah|don'?t|do not|not now|wait|stop|hold on|nahi|mat|cancel|change|instead|remove|different)\b",
    re.IGNORECASE,
)
_CANCEL = re.compile(r"\b(cancel|call off|abort)\b", re.IGNORECASE)

NUMBER_WORDS = {
    "a": 1, "an": 1, "one": 1, "single": 1, "two": 2, "couple": 2, "double": 2, "three": 3, "four": 4,
    "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "dozen": 12, "ek": 1, "do": 2, "teen": 3,
}


def is_affirmative(text: str) -> bool:
    return bool(_AFFIRM.search(text or "")) and not _NEGATE.search(text or "")


def is_negative(text: str) -> bool:
    return bool(re.match(r"^\s*(no|nope|nah|don'?t|do not|cancel that|stop|nahi|not now)\b", text or "", re.I))


def wants_cancel(text: str) -> bool:
    return bool(_CANCEL.search(text or ""))


def extract_max_total(text: str) -> float | None:
    m = re.search(
        r"(?:under|below|less than|within|max(?:imum)?(?: of)?|upto|up to|at most|not more than|budget(?: of| is)?)"
        r"\s*(?:rs\.?|inr|₹)?\s*(\d{1,6})(?!\d)(?!\s*(?:min|minutes|mins))",
        text or "", re.I,
    )
    return float(m.group(1)) if m else None


def extract_max_eta(text: str) -> int | None:
    m = re.search(r"(\d{1,3})\s*(?:-\s*)?(?:min|mins|minutes)\b", text or "", re.I)
    if m:
        return int(m.group(1))
    if re.search(r"\bhalf an hour\b", text or "", re.I):
        return 30
    return None


def extract_allergen_exclusions(text: str) -> list[str]:
    found: list[str] = []
    words = r"(peanuts?|groundnuts?|tree[ _-]?nuts?|nuts?|dairy|milk|lactose|gluten|wheat|soya?|eggs?|shellfish|prawns?|crab)"
    patterns = [
        rf"(?:no|without|avoid|skip|free of|minus)\s+{words}",
        rf"allergic to\s+{words}",
        rf"{words}\s*(?:-|\s)?(?:free|allergy)",
    ]
    for pattern in patterns:
        for m in re.finditer(pattern, text or "", re.I):
            allergen = normalize_allergen(m.group(1))
            if allergen not in found:
                found.append(allergen)
    return found


def extract_ingredient_exclusions(text: str) -> list[str]:
    """Return explicit ingredient exclusions that the dataset cannot verify as complete ingredients."""
    found: list[str] = []
    allergen_words = {
        "dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "egg", "shellfish",
        "milk", "wheat", "nuts", "prawn", "crab",
    }
    pattern = (
        r"\b(?:no|without|avoid|skip|minus|excluding|exclude)\s+"
        r"(?:any\s+)?([a-z][a-z_-]*(?:\s+(?:and|or)\s+[a-z][a-z_-]*)?)"
        r"\b|([a-z][a-z_-]*)[- ]free\b"
    )
    for m in re.finditer(pattern, text or "", re.I):
        phrase = m.group(1) or m.group(2) or ""
        for raw in re.split(r"\s+(?:and|or)\s+|,\s*", phrase):
            word = raw.strip().lower().replace("-", "_")
            if not word:
                continue
            if word.endswith("oes") and word not in {"potatoes"}:
                word = word[:-2]
            elif word.endswith("s") and len(word) > 3:
                word = word[:-1]
            normalized = normalize_allergen(word)
            if normalized in allergen_words:
                continue
            if word not in found:
                found.append(word)
    return found


# --------------------------------------------------------------------------- state + history

DEFAULT_STATE: dict[str, Any] = {
    "turn": 0,
    "known_dishes": {},
    "last_suggestions": [],
    "pending": None,             # {"confirmation_id", "total", "turn"}
    "pending_high_value": None,  # {"total", "turn"}
    "last_order_id": None,
    "last_added": None,
    "constraints": {},           # {"max_total", "max_eta", "exclude_allergens", "exclude_ingredients"}
}


def load_state(db: Session, user_id: str) -> dict[str, Any]:
    row = db.get(AgentState, user_id)
    state = json.loads(json.dumps(DEFAULT_STATE))
    if row:
        try:
            state.update(json.loads(row.state))
        except json.JSONDecodeError:
            pass
    return state


def save_state(db: Session, user_id: str, state: dict[str, Any]) -> None:
    known = state.get("known_dishes", {})
    if len(known) > 400:  # keep the most recently seen dishes
        state["known_dishes"] = dict(list(known.items())[-400:])
    row = db.get(AgentState, user_id)
    payload = json.dumps(state, ensure_ascii=False)
    if row:
        row.state = payload
    else:
        db.add(AgentState(user_id=user_id, state=payload))
    db.commit()


def reset_conversation(db: Session, user_id: str) -> None:
    for row in db.scalars(select(ChatMessage).where(ChatMessage.user_id == user_id)).all():
        db.delete(row)
    row = db.get(AgentState, user_id)
    if row:
        db.delete(row)
    db.commit()


def add_message(db: Session, user_id: str, role: str, content: str, meta: dict | None = None) -> None:
    db.add(ChatMessage(user_id=user_id, role=role, content=content, meta=json.dumps(meta or {}, ensure_ascii=False)))
    db.commit()


def history(db: Session, user_id: str, limit: int = 40) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(ChatMessage).where(ChatMessage.user_id == user_id).order_by(ChatMessage.id.desc()).limit(limit)
    ).all()
    return [
        {
            "id": row.id,
            "role": row.role,
            "content": row.content,
            "meta": json.loads(row.meta or "{}"),
            "created_at": row.created_at.isoformat() + "Z",
        }
        for row in reversed(rows)
    ]


# --------------------------------------------------------------------------- tool gateway

Emit = Callable[[dict[str, Any]], Awaitable[None]]


def summarize(name: str, result: dict[str, Any]) -> str:
    if result.get("error"):
        return f"Refused: {result['error']}"
    if name == "search_restaurants":
        return f"{result.get('count', 0)} restaurant(s) in {result.get('city') or 'all cities'}"
    if name == "get_menu":
        hidden = result.get("hidden_for_safety") or 0
        extra = f", {hidden} hidden for your safety" if hidden else ""
        return f"{len(result.get('dishes', []))} dish(es) from {result.get('restaurant_name')}{extra}"
    if name in {"add_to_cart", "view_cart"}:
        return f"{sum(i['quantity'] for i in result.get('items', []))} item(s), total ₹{result.get('total', 0):g}"
    if name == "preview_order":
        return f"Preview ready, total ₹{result['cart']['total']:g}, ETA {result.get('delivery_eta_minutes')} min"
    if name == "place_order":
        return f"Order placed ({result.get('status')})"
    if name in {"track_order", "cancel_order"}:
        return f"Order is {result.get('status')}"
    return "Done"


class ToolGateway:
    def __init__(self, client, state: dict[str, Any], user_message: str, emit: Emit, reconcile_order=None):
        self.client = client
        self.state = state
        self.user_message = user_message
        self.emit = emit
        self.calls: list[dict[str, Any]] = []
        self.cart: dict[str, Any] | None = None
        self.flags: dict[str, Any] = {}
        self.reconcile_order = reconcile_order
        self.uncertain_mutation = False
        self._affirmative = is_affirmative(user_message)

    # -- guardrails ---------------------------------------------------------
    def _session_exclusions(self) -> set[str]:
        return set(self.state["constraints"].get("exclude_allergens") or [])

    async def _precheck(self, name: str, args: dict[str, Any]) -> str | None:
        state = self.state
        if name not in TOOL_NAMES:
            return f"Unknown tool '{name}'"
        if self.uncertain_mutation and name in {"add_to_cart", "preview_order", "place_order", "cancel_order"}:
            return "Guardrail: an earlier action has an unknown outcome; check the cart and orders before retrying."
        if name == "add_to_cart":
            dish = state["known_dishes"].get(str(args.get("dish_id")))
            if not dish:
                return "Guardrail: unknown dish id. Use get_menu first and only add dish ids it returned."
            clash = self._session_exclusions().intersection(dish.get("allergens") or [])
            if clash:
                return f"Guardrail: the user asked to avoid {', '.join(sorted(clash))} and {dish['name']} contains it."
            limit = state["constraints"].get("max_total")
            quantity = args.get("quantity", 1)
            if isinstance(quantity, bool) or not isinstance(quantity, int) or not 0 <= quantity <= 99:
                return "Guardrail: quantity must be an integer between 0 and 99."
            if limit and quantity > 0:
                if self.cart is None:
                    self.cart = await self.client.call("view_cart", {})
                existing = sum(
                    i["line_total"] for i in self.cart.get("items", [])
                    if not (args.get("replace") and i["dish_id"] == dish["id"])
                )
                projected = existing + dish["price"] * quantity + settings.delivery_fee
                if projected > limit:
                    return (
                        f"Guardrail: the user set a limit of ₹{limit:g} for this order and the total would be "
                        f"₹{projected:g}"
                        + (f" including ₹{settings.delivery_fee:g} delivery" if settings.delivery_fee else "")
                    )
        if name == "preview_order" and args.get("extra_confirmed"):
            pending = state.get("pending_high_value")
            if not (pending and pending["turn"] < state["turn"] and self._affirmative):
                return (
                    "Guardrail: extra_confirmed may only be set after the user has been shown the total above "
                    f"₹{settings.high_value_threshold:g} and replied with an explicit yes in a later message."
                )
        if name == "place_order":
            pending = state.get("pending")
            if not pending or args.get("confirmation_id") != pending["confirmation_id"]:
                return "Guardrail: place_order needs the confirmation_id from the latest preview_order shown to the user."
            if pending["turn"] >= state["turn"]:
                return "Guardrail: show the order preview and wait for the user's explicit confirmation in their next message."
            if not self._affirmative:
                return "Guardrail: the user's message is not an explicit confirmation. Ask them to confirm."
        if name == "cancel_order" and not wants_cancel(self.user_message):
            return "Guardrail: the user did not ask to cancel an order."
        if name in {"track_order", "cancel_order"} and not args.get("order_id") and state.get("last_order_id"):
            args["order_id"] = state["last_order_id"]
        return None

    def _postprocess(self, name: str, args: dict[str, Any], result: dict[str, Any]) -> None:
        state = self.state
        if name == "get_menu" and not result.get("error"):
            excluded = self._session_exclusions()
            if excluded:
                before = len(result.get("dishes", []))
                result["dishes"] = [d for d in result["dishes"] if not excluded.intersection(d.get("allergens") or [])]
                result["hidden_for_safety"] = (result.get("hidden_for_safety") or 0) + before - len(result["dishes"])
            for dish in result.get("dishes", []):
                state["known_dishes"].pop(dish["id"], None)
                state["known_dishes"][dish["id"]] = {
                    "id": dish["id"], "name": dish["name"], "price": dish["price"],
                    "restaurant_id": result.get("restaurant_id"), "restaurant_name": result.get("restaurant_name"),
                    "veg_type": dish["veg_type"], "jain_friendly": dish.get("jain_friendly"),
                    "spice_level": dish["spice_level"], "allergens": dish.get("allergens") or [],
                    "eta_minutes": dish.get("eta_minutes"), "prep_minutes": dish.get("prep_minutes"),
                    "rating": dish.get("rating"),
                }
        if name in {"add_to_cart", "view_cart"}:
            self.cart = {k: v for k, v in result.items() if k != "error"}
            if name == "add_to_cart" and not result.get("error"):
                state["last_added"] = args.get("dish_id")
                state["pending"] = None  # the cart changed: any earlier preview is stale
                state["pending_high_value"] = None
        if name == "preview_order":
            if result.get("confirmation_id"):
                state["pending"] = {
                    "confirmation_id": result["confirmation_id"],
                    "total": result["cart"]["total"],
                    "turn": state["turn"],
                }
                state["pending_high_value"] = None
                self.flags["awaiting_confirmation"] = True
                self.flags["confirmation_id"] = result["confirmation_id"]
                self.flags["preview"] = result
            elif result.get("additional_confirmation_required"):
                total = (result.get("cart") or {}).get("total")
                if not state.get("pending_high_value") or state["pending_high_value"].get("total") != total:
                    state["pending_high_value"] = {"total": total, "turn": state["turn"]}
                self.flags["requires_extra_confirmation"] = True
        if name == "place_order" and result.get("order_id"):
            state["last_order_id"] = result["order_id"]
            state["pending"] = None
            state["pending_high_value"] = None
            self.cart = None
            self.flags["order_id"] = result["order_id"]
            self.flags.pop("awaiting_confirmation", None)
        if name in {"track_order", "cancel_order"} and result.get("order_id"):
            self.flags["order_id"] = result["order_id"]

    # -- execution ----------------------------------------------------------
    async def call(self, name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
        args = {k: v for k, v in (args or {}).items() if v is not None}
        call_id = len(self.calls) + 1
        await self.emit({"type": "tool_call", "id": call_id, "name": name, "arguments": args})
        started = time.perf_counter()
        blocked = await self._precheck(name, args)
        if blocked:
            result: dict[str, Any] = {"error": blocked, "blocked_by_guardrail": True}
        else:
            try:
                result = await self.client.call(name, args)
            except Exception:  # the operation may have committed before its response was lost
                logging.getLogger("twiggy.agent").exception("MCP tool call failed: %s", name)
                if name in {"add_to_cart", "preview_order", "place_order", "cancel_order"}:
                    self.uncertain_mutation = True
                result = None
                if name == "place_order" and self.reconcile_order:
                    try:
                        result = self.reconcile_order(args.get("confirmation_id"))
                    except Exception:
                        logging.getLogger("twiggy.agent").exception("Order reconciliation failed")
                if result:
                    self.uncertain_mutation = False
                else:
                    result = {"error": "Tool outcome is unknown. Check your cart and orders before retrying."}
            self._postprocess(name, args, result)
        elapsed = round((time.perf_counter() - started) * 1000)
        record = {
            "id": call_id, "name": name, "arguments": args, "ok": not result.get("error"),
            "summary": summarize(name, result), "ms": elapsed,
            "blocked_by_guardrail": bool(result.get("blocked_by_guardrail")),
        }
        self.calls.append(record)
        await self.emit({"type": "tool_result", **record, "result": result})
        if name in {"add_to_cart", "view_cart", "place_order"} and not result.get("blocked_by_guardrail"):
            await self.emit({"type": "cart_changed"})
        return result
