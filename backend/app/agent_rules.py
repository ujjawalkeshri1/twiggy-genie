"""Deterministic Genie brain.

Used when no LLM is configured (LLM_PROVIDER=none) or when the LLM call fails. It is a
rule-based planner, not a language model: it parses the request into constraints, calls the
same MCP tools through the same guarded gateway, and writes its reply only from tool results.
"""
import re
from typing import Any

from sqlalchemy import select

from app.agent_core import (
    NUMBER_WORDS, ToolGateway, extract_allergen_exclusions, extract_max_eta, extract_max_total,
    extract_ingredient_exclusions, is_affirmative, is_negative, wants_cancel,
)
from app.config import settings
from app.database import SessionLocal
from app.models import Dish, Restaurant
from app.services import CITY_ALIASES, normalize_diet

_VARIANT = re.compile(r"\s*\((Combo|Large|Regular|Special)\)$")
_STOP = {"veg", "special", "combo", "large", "regular", "coastal", "the", "and", "with"}
_CATALOG: dict[str, Any] | None = None

CATEGORY_HINTS = {
    "dessert": "Desserts", "desserts": "Desserts", "sweet": "Desserts", "sweets": "Desserts", "meetha": "Desserts",
    "chinese": "Chinese", "indo-chinese": "Chinese", "south indian": "South Indian", "north indian": "North Indian",
    "street food": "Street Food", "chaat": "Street Food", "snack": "Street Food", "snacks": "Street Food",
    "healthy": "Healthy", "salad": "Healthy", "diet food": "Healthy", "seafood": "Seafood", "sea food": "Seafood",
    "biryani": "Biryani", "biriyani": "Biryani", "punjabi": "North Indian",
}
ORDER_VERBS = re.compile(
    r"(?<!my )(?<!the )(?<!this )(?<!that )(?<!an )\border\b(?! (?:total|status|id|history))"
    r"|\b(get me|i want|i'd like|i would like|i'll have|buy|add|book|mangwa|chahiye)\b", re.I)
BROWSE_WORDS = re.compile(
    r"\b(find|show|recommend|suggest|search|options?|restaurants?|food|eat|hungry|lunch|dinner|breakfast|"
    r"brunch|meal|khana|something|anything|dishes?|menu|spicy|mild|cheap|quick|fast|light)\b", re.I,
)
MEAL_WORDS = re.compile(r"\b(lunch|dinner|breakfast|brunch|meal|snack)\b", re.I)
RANDOM_RECOMMEND = re.compile(
    r"\b(surprise me|random(?:ly)? recommend|random food recommendation|recommend(?: me)? anything|"
    r"suggest(?: me)? anything|suggest something good|i(?:'m| am) hungry.{0,20}(choose|pick|recommend)|"
    r"what should i eat today|choose for me|recommend anything|anything random)\b",
    re.I,
)


def catalog() -> dict[str, Any]:
    """Vocabulary derived from the seeded dataset, used only to understand what the user typed."""
    global _CATALOG
    if _CATALOG is None:
        db = SessionLocal()
        try:
            names = {_VARIANT.sub("", n) for n in db.scalars(select(Dish.name).distinct())}
            cuisines = list(db.scalars(select(Restaurant.cuisine).distinct()))
            cities = list(db.scalars(select(Restaurant.city).distinct()))
            restaurants = [(r.id, r.name, r.city) for r in db.scalars(select(Restaurant))]
        finally:
            db.close()
        tokens: set[str] = set()
        for name in names:
            tokens.update(t for t in re.findall(r"[a-z]+", name.lower()) if len(t) >= 3 and t not in _STOP)
        _CATALOG = {"dishes": sorted(names), "tokens": tokens, "cuisines": cuisines, "cities": cities,
                    "restaurants": restaurants}
    return _CATALOG


def _singular(word: str) -> str:
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("s") and not word.endswith("ss") and len(word) > 3:
        return word[:-1]
    return word


def parse(text: str, profile: dict) -> dict[str, Any]:
    cat = catalog()
    lower = " " + re.sub(r"\s+", " ", text.lower().strip()) + " "
    restaurant = None
    for rid, name, rcity in sorted(cat["restaurants"], key=lambda r: -len(r[1])):
        if re.search(rf"\b{re.escape(name.lower())}\b", lower):
            restaurant = {"id": rid, "name": name, "city": rcity}
            break
    dish_text = lower.replace(restaurant["name"].lower(), " ") if restaurant else lower
    words = [_singular(w) for w in re.findall(r"[a-z]+", dish_text)]
    terms = [w for w in dict.fromkeys(words) if w in cat["tokens"]]
    # words used to *exclude* an allergen ("no peanuts", "allergic to egg") are not dish requests
    for m in re.finditer(
        r"(?:no|without|avoid|skip|allergic to|free of)\s+((?:[a-z]+(?:,| and| or)?\s+){0,3}[a-z]+)|([a-z]+)[- ]free", lower
    ):
        for w in re.findall(r"[a-z]+", m.group(1) or m.group(2) or ""):
            if _singular(w) in terms:
                terms.remove(_singular(w))
    full = [n for n in cat["dishes"] if n.lower() in dish_text]
    cuisine = next((c for c in cat["cuisines"] if c.lower() in lower), None)
    if not cuisine:
        cuisine = next((v for k, v in CATEGORY_HINTS.items() if re.search(rf"\b{re.escape(k)}\b", lower)), None)
    if cuisine == "Biryani" and "biryani" in terms and len(terms) > 0:
        pass  # keep both: cuisine narrows restaurants, the term narrows dishes
    city = next((c for c in cat["cities"] if c.lower() in lower), None)
    if not city:
        city = next((v for k, v in CITY_ALIASES.items() if k in lower), None)
    named_restaurant = None
    m = re.search(r"\bfrom ([a-z][a-z' ]+? \d{1,3})\b", lower)
    if m and not restaurant:
        named_restaurant = m.group(1).strip().title()

    quantity = None
    m = re.search(r"\bfor (\d{1,2}|two|three|four|five|six|couple)\b(?! (?:min|rs|rupees))", lower)
    if m:
        quantity = int(m.group(1)) if m.group(1).isdigit() else NUMBER_WORDS[m.group(1)]
    m = re.search(r"\b(\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|dozen|couple of)\s+"
                  r"(?:x |quantit(?:y|ies) |plates? |portions? |servings? |orders? )?(?:of )?(?:the |more )?([a-z]+)", lower)
    if m and quantity is None:
        nxt = _singular(m.group(2))
        if nxt in cat["tokens"] or nxt in {"selected", "first", "second", "third", "that", "this", "it", "those", "them"} \
                or re.search(r"quantit|plate|portion|serving", m.group(0)):
            raw = m.group(1).replace(" of", "")
            quantity = int(raw) if raw.isdigit() else NUMBER_WORDS.get(raw)
    m = re.search(r"\bmake (?:it|that) (\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten)\b", lower)
    make_it = None
    if m:
        make_it = int(m.group(1)) if m.group(1).isdigit() else NUMBER_WORDS[m.group(1)]

    diet = None
    if re.search(r"\bjain\b", lower):
        diet = "jain"
    elif re.search(r"\b(vegetarian|veg|shakahari)\b", lower) and not re.search(r"\bnon[- ]?veg", lower):
        diet = "veg"
    spice_min = 4 if re.search(r"\b(spicy|spiciest|hot|teekha|tikha|fiery)\b", lower) else None
    spice_max = 2 if re.search(r"\b(mild|not spicy|less spicy|non[- ]spicy|bland)\b", lower) else None
    if spice_max:
        spice_min = None
    ordinal = None
    for i, word in enumerate(["first", "second", "third", "fourth"]):
        if re.search(rf"\b{word}\b", lower):
            ordinal = i
    dish_id = re.search(r"\bd\d{4}\b", lower)
    order_id = re.search(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", lower)
    if diet and "egg" in terms and not re.search(r"\begg (fried|biryani)", lower):
        terms.remove("egg")
    return {
        "lower": lower, "terms": terms, "full_names": full, "cuisine": cuisine,
        "city": city or profile.get("city"), "city_explicit": bool(city), "restaurant": restaurant,
        "named_restaurant": named_restaurant, "quantity": quantity, "make_it": make_it, "diet": diet,
        "spice_min": spice_min, "spice_max": spice_max, "max_total": extract_max_total(text),
        "max_eta": extract_max_eta(text), "exclude": extract_allergen_exclusions(text),
        "ingredient_exclusions": extract_ingredient_exclusions(text), "ordinal": ordinal,
        "random_recommend": bool(RANDOM_RECOMMEND.search(lower)),
        "another_option": bool(re.search(r"\b(show|give|find|suggest|choose)\s+(me\s+)?another\b"
                                         r"|\banother (option|dish|choice|suggestion)\b", lower)),
        "dish_id": dish_id.group(0).upper() if dish_id else None,
        "order_id": order_id.group(0) if order_id else None,
        "order_intent": bool(ORDER_VERBS.search(lower)),
        "meal": bool(MEAL_WORDS.search(lower)),
        "main_meal": bool(re.search(r"\b(lunch|dinner|meal)\b", lower)),
        "reference": bool(re.search(
            r"\b(the selected|selected dish|that one|this one|the same|same again)\b"
            r"|\b(add|order|get|want|buy)\s+((\d+|one|two|three|four|five|six)\s+)?(more\s+)?(quantit(y|ies)\s+)?(of\s+)?(it|that|this|them)\b"
            r"|\bof (it|that|this|the selected)\b", lower)),
        "top_rated": bool(re.search(r"\b(best|top[- ]rated|highest rated|popular)\b", lower)),
        "cheapest": bool(re.search(r"\b(cheap|cheapest|budget|affordable|sasta)\b", lower)),
        "fastest": bool(re.search(r"\b(quick|quickest|fast|fastest|asap|jaldi)\b", lower)),
    }


def money(value: float) -> str:
    return f"₹{value:g}"


def price_breakdown(cart: dict) -> str:
    if cart["delivery_fee"]:
        return f"Subtotal {money(cart['subtotal'])} + delivery {money(cart['delivery_fee'])} = **{money(cart['total'])}**"
    return f"Total **{money(cart['total'])}** (free delivery)"


def fee_note() -> str:
    return f" including {money(settings.delivery_fee)} delivery" if settings.delivery_fee else ""


def dish_line(d: dict) -> str:
    bits = [money(d["price"]), {"veg": "veg", "egg": "contains egg", "nonveg": "non-veg"}.get(d["veg_type"], d["veg_type"]),
            f"spice {d['spice_level']}/5"]
    if d.get("eta_minutes"):
        bits.append(f"~{d['eta_minutes']} min")
    if d.get("allergens"):
        bits.append("allergens: " + ", ".join(d["allergens"]))
    return f"- **{d['name']}** at {d['restaurant_name']} ({', '.join(bits)})"


class RuleBrain:
    def __init__(self, gateway: ToolGateway, state: dict, profile: dict):
        self.g = gateway
        self.state = state
        self.profile = profile
        self.suggestions: list[dict] = []
        self.flags: dict[str, Any] = {}

    # -- small helpers ------------------------------------------------------
    def _clarify(self, text: str) -> str:
        self.flags["needs_clarification"] = True
        return text

    def _profile_summary(self, diet: str | None = None) -> str:
        parts = [f"diet: {diet or normalize_diet(self.profile.get('diet'))}"]
        avoid = sorted(set(self.profile.get("allergens") or []) | set(self.state["constraints"].get("exclude_allergens") or []))
        if avoid:
            parts.append("avoiding: " + ", ".join(avoid))
        return "; ".join(parts)

    async def _preview_and_ask(self, extra: bool = False) -> str:
        preview = await self.g.call("preview_order", {"extra_confirmed": extra})
        if preview.get("confirmation_id"):
            cart = preview["cart"]
            lines = [f"- {i['quantity']} x {i['dish_name']} ({money(i['line_total'])})" for i in cart["items"]]
            return (
                f"Here is your order from **{cart['restaurant_name']}**:\n" + "\n".join(lines)
                + f"\n\n{price_breakdown(cart)}, arriving in about {preview['delivery_eta_minutes']} minutes"
                + (f" at {preview['delivery_address']}" if preview.get("delivery_address") else "")
                + f".\n\nShall I place it? Reply **yes** to confirm (this preview is valid for "
                f"{preview['expires_in_minutes']} minutes)."
            )
        if preview.get("additional_confirmation_required"):
            total = (preview.get("cart") or {}).get("total", 0)
            return (
                f"This order comes to **{money(total)}**, which is above {money(settings.high_value_threshold)}. "
                "I need you to confirm once more before I prepare it. Are you sure you want an order this large? "
                "Reply **yes** to continue."
            )
        return f"I can't prepare this order: {preview.get('error')}."

    def remember_constraints(self, p: dict) -> None:
        cons = self.state["constraints"]
        new_request = bool(p["terms"] or p["cuisine"] or p["meal"] or p["full_names"])
        if new_request:
            for key in ("max_total", "max_eta"):
                cons.pop(key, None)
        if p["max_total"]:
            cons["max_total"] = p["max_total"]
        if p["max_eta"]:
            cons["max_eta"] = p["max_eta"]
        if p["exclude"]:
            cons["exclude_allergens"] = sorted(set(cons.get("exclude_allergens") or []) | set(p["exclude"]))
        if p.get("ingredient_exclusions"):
            cons["exclude_ingredients"] = sorted(
                set(cons.get("exclude_ingredients") or []) | set(p["ingredient_exclusions"])
            )

    # -- intents ------------------------------------------------------------
    async def respond(self, text: str) -> str:
        p = parse(text, self.profile)
        state = self.state
        lower = p["lower"]
        self.remember_constraints(p)
        cons = state["constraints"]

        if not text.strip() or re.match(r"^\s*(hi|hello|hey|namaste|help|what can you do)\b[\s!.?]*$", text, re.I):
            return self._clarify(
                "Hi, I'm Genie. Tell me what you feel like eating and I'll find it, add it to your cart and place "
                "the order once you confirm. For example: *spicy vegetarian dinner under 300* or *chicken biryani "
                "for two*. What are you in the mood for?"
            )

        if cons.get("exclude_ingredients"):
            avoid = ", ".join(cons["exclude_ingredients"])
            profile_avoid = ", ".join(sorted(set(self.profile.get("allergens") or [])))
            safety = f" Your {profile_avoid} allergy restriction still applies." if profile_avoid else ""
            return (
                f"I can help with {avoid}, but the current menu data only lists allergens, not complete ingredients. "
                f"I can't verify that a dish is free of {avoid}.{safety} "
                "Please provide a verified ingredient source or choose a different requirement."
            )

        # 1. a pending confirmation / re-confirmation
        if state.get("pending_high_value") and state["pending_high_value"]["turn"] < state["turn"]:
            if is_affirmative(text):
                return await self._preview_and_ask(extra=True)
            if is_negative(text):
                state["pending_high_value"] = None
                return "Understood, I won't go ahead with that order. Your cart is unchanged - tell me what to adjust."
        if state.get("pending") and state["pending"]["turn"] < state["turn"]:
            if is_affirmative(text):
                order = await self.g.call("place_order", {"confirmation_id": state["pending"]["confirmation_id"]})
                if order.get("order_id"):
                    return (
                        f"Your order is placed with **{order.get('restaurant_name')}**. Total {money(order['total'])}, "
                        f"estimated delivery in about {order['delivery_eta_minutes']} minutes. Status: {order['status']}. "
                        f"Order ID: `{order['order_id']}`. Ask me to *track my order* any time."
                    )
                state["pending"] = None
                return f"I couldn't place the order: {order.get('error')}. Ask me to preview the order again."
            if is_negative(text):
                state["pending"] = None
                return "No problem, I haven't placed anything. Your cart is still there if you want to change it."

        # 2. cancel / track
        if wants_cancel(text) and re.search(r"\border\b|\bit\b", lower):
            order_id = p["order_id"] or state.get("last_order_id")
            if not order_id:
                return self._clarify("Which order should I cancel? Please share the order ID from your Orders page.")
            result = await self.g.call("cancel_order", {"order_id": order_id})
            if result.get("error"):
                return f"I couldn't cancel that order: {result['error']}."
            return f"Order `{result['order_id']}` from {result.get('restaurant_name')} is now **CANCELLED**."
        if re.search(r"\b(track|where is|status|kahan)\b", lower):
            order_id = p["order_id"] or state.get("last_order_id")
            if not order_id:
                return self._clarify("Which order should I track? Please share the order ID from your Orders page.")
            result = await self.g.call("track_order", {"order_id": order_id})
            if result.get("error"):
                return f"I couldn't find that order: {result['error']}."
            steps = " -> ".join(t["status"] for t in result.get("transitions", []))
            return (
                f"Order `{result['order_id']}` from {result.get('restaurant_name')} is **{result['status']}** "
                f"(total {money(result['total'])}). Progress so far: {steps}. Tracking is simulated."
            )

        # 3. cart / checkout
        if re.search(r"\b(preview|checkout|check out|place (my |the |an )?order|confirm (my |the )?order)\b", lower):
            cart = await self.g.call("view_cart", {})
            if not cart.get("items"):
                return "Your cart is empty, so there is nothing to order yet. What would you like to eat?"
            return await self._preview_and_ask()
        if re.search(r"\b(empty|clear) (my |the )?(cart|basket)\b", lower):
            cart = await self.g.call("view_cart", {})
            for item in cart.get("items", []):
                await self.g.call("add_to_cart", {"dish_id": item["dish_id"], "quantity": 0, "replace": True})
            return "Your cart is now empty."
        if re.search(r"\b(cart|basket|total|bill)\b", lower) and not p["terms"] and not re.search(r"\badd\b", lower):
            cart = await self.g.call("view_cart", {})
            if cart.get("error"):
                return f"I couldn't read your cart: {cart['error']}."
            if not cart.get("items"):
                return "Your cart is empty."
            lines = [f"- {i['quantity']} x {i['dish_name']} ({money(i['line_total'])})" for i in cart["items"]]
            budget = f" Your budget is {money(cart['budget'])}." if cart.get("budget") else ""
            return (
                f"Your cart from **{cart['restaurant_name']}**:\n" + "\n".join(lines)
                + f"\n\n{price_breakdown(cart)}.{budget} Say *preview my order* when you're ready."
            )

        # 3b. preference memory: "my usual"
        if re.search(r"\b(my usual|the usual|usual order|same as (last|before)|order again|reorder)\b", lower):
            usual = self.profile.get("usual_order")
            if not usual:
                return self._clarify(
                    "You don't have a usual yet - I'll remember it once you've placed an order. What would you like today?"
                )
            menu = await self.g.call("get_menu", {"restaurant_id": usual["restaurant_id"]})
            dish = self.state["known_dishes"].get(usual["dish_id"])
            if menu.get("error") or not dish:
                self.flags["refused"] = True
                return (
                    f"Your usual is {usual['dish_name']} from {usual['restaurant_name']}, but it isn't available for "
                    "your current profile right now. Shall I find something similar?"
                )
            if menu.get("is_open") is False:
                self.flags["refused"] = True
                return f"Your usual is {usual['dish_name']} from {usual['restaurant_name']}, but they're closed right now. Shall I find something similar?"
            return f"Your usual from {usual['restaurant_name']}, coming up. " + await self._add_and_preview(
                dish, {"dish_id": dish["id"], "quantity": p["quantity"] or 1}
            )

        # 4. references to something already shown ("add two of the first one", "make it two")
        known = state["known_dishes"]
        target = None
        if p["dish_id"] and p["dish_id"] in known:
            target = known[p["dish_id"]]
        elif p["dish_id"]:
            return "I don't have that dish ID in our conversation. Ask me to find the dish first so I can check it's right for you."
        elif p["ordinal"] is not None and p["ordinal"] < len(state["last_suggestions"]):
            target = known.get(state["last_suggestions"][p["ordinal"]])
        elif (p["reference"] or p["make_it"]) and not p["terms"]:
            ref = state.get("last_added") or (state["last_suggestions"][0] if len(state["last_suggestions"]) == 1 else None)
            target = known.get(ref) if ref else None
            if not target and state["last_suggestions"]:
                names = ", ".join(known[i]["name"] for i in state["last_suggestions"] if i in known)
                return self._clarify(f"Which one do you mean: {names}?")
            if not target:
                return self._clarify(
                    "I'm not sure what you'd like more of yet - there's nothing selected in our conversation. "
                    "Which dish should I look for?"
                )
        elif p["terms"] and (p["order_intent"] or p["quantity"]) and state["last_suggestions"]:
            for dish_id in state["last_suggestions"]:
                d = known.get(dish_id)
                if d and all(t in d["name"].lower() for t in p["terms"]):
                    target = d
                    break
        if target:
            if p["make_it"] and state.get("last_added") == target["id"]:
                args = {"dish_id": target["id"], "quantity": p["make_it"], "replace": True}
            else:
                args = {"dish_id": target["id"], "quantity": p["make_it"] or p["quantity"] or 1}
            return await self._add_and_preview(target, args)

        # 5. a limit stated on its own ("keep my order under 200")
        if (p["max_total"] or p["max_eta"] or p["exclude"]) and not (p["terms"] or p["cuisine"] or p["meal"] or p["restaurant"]) \
                and re.search(r"\b(keep|limit|stay|budget|remember|avoid|allergic|don't want|no more than)\b", lower) \
                and not p["order_intent"] and not BROWSE_WORDS.search(lower.replace("budget", "")):
            notes = []
            if cons.get("max_total"):
                notes.append(f"keep the order total under {money(cons['max_total'])}{fee_note()}")
            if cons.get("max_eta"):
                notes.append(f"look for delivery within {cons['max_eta']} minutes")
            if cons.get("exclude_allergens"):
                notes.append("leave out anything containing " + ", ".join(cons["exclude_allergens"]))
            return "Noted. For this conversation I'll " + " and ".join(notes) + ". What would you like to eat?"

        # 6. a food request
        has_criteria = bool(
            p["terms"] or p["cuisine"] or p["restaurant"] or p["named_restaurant"] or p["spice_min"] or p["spice_max"]
            or p["max_total"] or p["max_eta"] or p["meal"] or p["diet"] or p["exclude"] or p["top_rated"]
            or p["cheapest"] or p["fastest"] or p["random_recommend"] or p["another_option"]
        )
        if p["make_it"] or (not has_criteria and not BROWSE_WORDS.search(lower)):
            return self._clarify(
                "I'm not sure what you'd like me to do. Could you tell me which dish or cuisine you want, "
                "and how many?"
            )
        if not has_criteria:
            return self._clarify(
                f"Happy to help. What are you in the mood for - a cuisine (South Indian, Chinese, Biryani, "
                f"North Indian, Street Food, Healthy, Seafood, Desserts), a dish, or a budget? I'll keep it "
                f"{normalize_diet(self.profile.get('diet'))}-friendly for delivery in {p['city'] or 'your city'}."
            )
        if not p["city"]:
            return self._clarify("Which city should I deliver to? (Bengaluru, Mumbai, Delhi, Hyderabad, Chennai or Pune)")
        return await self._find(p)

    async def _add_and_preview(self, dish: dict, args: dict) -> str:
        quantity = args["quantity"]
        projected = dish["price"] * quantity + settings.delivery_fee
        budget = self.profile.get("budget")
        if projected > settings.high_value_threshold:
            self.flags["requires_extra_confirmation"] = True
        if budget is not None and projected > budget:
            self.flags["refused"] = True
            extra = (
                f" It is also above {money(settings.high_value_threshold)}, which always needs a second explicit confirmation."
                if projected > settings.high_value_threshold else ""
            )
            return (
                f"{quantity} x {dish['name']} from {dish['restaurant_name']} comes to **{money(projected)}**{fee_note()}"
                f", which is over your budget of {money(budget)}, so I haven't added it.{extra} "
                "Would you like fewer portions, a cheaper dish, or to raise your budget in your profile first?"
            )
        cart = await self.g.call("add_to_cart", args)
        if cart.get("error"):
            self.flags["refused"] = True
            hint = ""
            if "incompatible" in cart["error"]:
                hint = " Your cart has dishes from another restaurant - say *empty my cart* to start a new order."
            return f"I couldn't add {dish['name']}: {cart['error'].rstrip('.')}.{hint}"
        added = f"Added {quantity} x **{dish['name']}** from {dish['restaurant_name']} to your cart. "
        return added + await self._preview_and_ask()

    async def _find(self, p: dict) -> str:
        cons = self.state["constraints"]
        spoken_max_total = cons.get("max_total")
        profile_budget = self.profile.get("budget")
        effective_max_total = spoken_max_total
        if profile_budget is not None:
            effective_max_total = profile_budget if effective_max_total is None else min(effective_max_total, profile_budget)
        profile_is_binding = profile_budget is not None and (
            spoken_max_total is None or profile_budget < spoken_max_total
        )
        max_total = effective_max_total
        max_price = (max(0.0, effective_max_total - settings.delivery_fee)
                     if effective_max_total is not None else None)
        max_eta = cons.get("max_eta")
        if p["named_restaurant"]:
            self.flags["refused"] = True
            return self._clarify(
                f"I couldn't find a restaurant called \"{p['named_restaurant']}\" on Twiggy, so I haven't ordered "
                "anything. Could you check the name, or tell me a cuisine and I'll suggest restaurants that exist?"
            )
        dish_query = None
        if p["full_names"]:
            dish_query = max(p["full_names"], key=len)
        elif p["terms"]:
            dish_query = max(p["terms"], key=len)
        search_args = {
            "city": p["city"], "cuisine": p["cuisine"] if not (p["cuisine"] == "Biryani" and p["terms"]) else None,
            "dietary": p["diet"], "available": True, "max_price": max_price, "max_eta_minutes": max_eta,
            "dish_query": dish_query, "min_spice": p["spice_min"],
        }
        if p["restaurant"]:
            search_args = {"city": p["restaurant"]["city"], "query": p["restaurant"]["name"]}
        found = await self.g.call("search_restaurants", search_args)
        restaurants = found.get("restaurants", [])
        relaxed: list[str] = []
        if not restaurants and not p["restaurant"]:
            # Widen the search step by step; the dish-level ladder below reports what was relaxed.
            for drop in (("min_spice",), ("max_eta_minutes",), ("min_spice", "max_eta_minutes"),
                         ("min_spice", "max_eta_minutes", "max_price")):
                if all(search_args.get(k) is None for k in drop):
                    continue
                trial = {**search_args, **{k: None for k in drop}}
                found = await self.g.call("search_restaurants", trial)
                if found.get("restaurants"):
                    restaurants = found["restaurants"]
                    break
        if p["restaurant"] and restaurants and not restaurants[0]["is_open"]:
            self.flags["refused"] = True
            return f"**{restaurants[0]['name']}** is closed right now and can't take orders. Want me to find something similar that's open?"

        wanted = p["terms"]
        if not restaurants:
            return await self._alternatives(p, wanted)
        if re.search(r"\b(restaurants?|places?|outlets?)\b", p["lower"]) and not wanted and not p["restaurant"] \
                and not p["order_intent"]:
            top = restaurants[:5]
            lines = [
                f"- **{r['name']}** ({r['cuisine']}, rated {r['rating']}, from {money(r['min_price'])}, "
                f"~{r['eta_minutes']} min, {r['matching_dishes']} dishes that suit you)"
                for r in top
            ]
            return (
                f"Open restaurants in {p['city']} that fit ({self._profile_summary(p['diet'])}):\n" + "\n".join(lines)
                + "\n\nTell me a restaurant name to see its menu, or a dish you'd like."
            )

        if p["fastest"]:
            restaurants.sort(key=lambda r: r.get("eta_minutes") or 999)
        elif p["cheapest"]:
            restaurants.sort(key=lambda r: r.get("min_price") or 9999)
        if p["main_meal"] and not p["cuisine"] and not wanted:
            mains = [r for r in restaurants if r["cuisine"] != "Desserts"]
            restaurants = mains or restaurants
        pool: list[dict] = []
        for r in restaurants[:5]:
            menu = await self.g.call("get_menu", {"restaurant_id": r["id"]})
            for d in menu.get("dishes", []):
                name = d["name"].lower()
                if wanted and not all(t in name for t in wanted):
                    continue
                if p["diet"] == "jain" and not d.get("jain_friendly"):
                    continue
                if p["diet"] == "veg" and d["veg_type"] != "veg":
                    continue
                if p["another_option"] and d["id"] in self.state["last_suggestions"]:
                    continue
                pool.append({**self.state["known_dishes"][d["id"]]})
        if not pool:
            return await self._alternatives(p, wanted, searched=True)

        def keep(d: dict, eta: bool, spice: int, price: bool) -> bool:
            # spice: 2 = as asked, 1 = one level milder than "spicy", 0 = ignore
            if eta and max_eta and (d.get("eta_minutes") or 999) > max_eta:
                return False
            if spice and p["spice_min"] and d["spice_level"] < p["spice_min"] - (1 if spice == 1 else 0):
                return False
            if spice and p["spice_max"] and d["spice_level"] > p["spice_max"]:
                return False
            if price and max_price is not None and d["price"] > max_price:
                return False
            return True

        dishes: list[dict] = []
        price_relaxed = False
        # Soft preferences are relaxed one at a time and the user is told which. Diet, allergens,
        # closed restaurants and the profile budget are never relaxed; a spoken price limit is only
        # ever relaxed to *show* options, never to add them.
        ladder = [
            (True, 2, True, None),
            (True, 1, True, "medium-spicy (3/5) rather than very spicy" if p["spice_min"] else None),
            (False, 2, True, f"a little slower than {max_eta} minutes" if max_eta else None),
            (False, 1, True, f"slower than {max_eta} minutes and medium-spicy" if max_eta and p["spice_min"] else None),
            (True, 0, True, "not as spicy as you asked" if (p["spice_min"] or p["spice_max"]) else None),
            (False, 0, True, f"slower than {max_eta} minutes and not as spicy as you asked" if max_eta else None),
        ]
        if spoken_max_total is not None and not profile_is_binding:
            ladder.append((False, 0, False, f"over your limit of {money(spoken_max_total)}"))
        for eta, spice, price, label in ladder:
            dishes = [d for d in pool if keep(d, eta, spice, price)]
            if dishes:
                if label:
                    relaxed.append(label)
                price_relaxed = not price and max_price is not None
                break
        if not dishes:
            return await self._alternatives(p, wanted, searched=True)
        if p["cheapest"]:
            dishes.sort(key=lambda d: (d["price"], -d["rating"]))
        elif p["fastest"]:
            dishes.sort(key=lambda d: (d.get("eta_minutes") or 999, -d["rating"]))
        else:
            dishes.sort(key=lambda d: (-d["rating"], d["price"]))
        if p["random_recommend"] or p["another_option"]:
            cursor = int(self.state.get("recommendation_cursor") or 0)
            if dishes:
                cursor %= len(dishes)
                dishes = dishes[cursor:] + dishes[:cursor]
            self.state["recommendation_cursor"] = (cursor + 4) % max(len(dishes), 1)
        picks: list[dict] = []
        seen: set[str] = set()
        for d in dishes:  # variety: one of each dish name first
            base = _VARIANT.sub("", d["name"])
            if base not in seen:
                picks.append(d)
                seen.add(base)
            if len(picks) == (8 if p["restaurant"] and not wanted else 4):
                break
        self.suggestions = picks
        self.state["last_suggestions"] = [d["id"] for d in picks]

        note = ""
        if relaxed:
            self.flags["relaxed"] = relaxed
            note = f"Nothing matches everything you asked for right now. The closest options are {' and '.join(relaxed)}. "
        if price_relaxed:
            self.flags["refused"] = True
        quantity = p["quantity"] or 1
        if (p["order_intent"] or p["quantity"]) and not price_relaxed:
            top = picks[0]
            reply = note + await self._add_and_preview(top, {"dish_id": top["id"], "quantity": quantity})
            if len(picks) > 1 and self.flags.get("awaiting_confirmation") is not False:
                reply += "\n\nOther options I found:\n" + "\n".join(dish_line(d) for d in picks[1:])
            return reply
        limits = []
        if max_total and not relaxed:
            limits.append(f"each fits a total of {money(max_total)}{fee_note()}")
        intro = f"{note}Here's what I found in {p['city']} ({self._profile_summary(p['diet'])}"
        intro += ("; " + "; ".join(limits) if limits else "") + "):"
        return intro + "\n" + "\n".join(dish_line(d) for d in picks) + \
            "\n\nWant me to add one to your cart? Say for example *add the first one* or *add two of the second*."

    async def _alternatives(self, p: dict, wanted: list[str], searched: bool = False) -> str:
        """Nothing safe matches: explain why (from tool results) and offer real alternatives."""
        self.flags["refused"] = True
        what = " ".join(wanted) if wanted else (f"{p['cuisine']} food" if p["cuisine"] else "dishes like that")
        cons = self.state["constraints"]
        spoken_max_total = cons.get("max_total")
        profile_budget = self.profile.get("budget")
        effective_max_total = spoken_max_total
        if profile_budget is not None:
            effective_max_total = profile_budget if effective_max_total is None else min(effective_max_total, profile_budget)
        profile_is_binding = profile_budget is not None and (
            spoken_max_total is None or profile_budget < spoken_max_total
        )
        max_price = (max(0.0, effective_max_total - settings.delivery_fee)
                     if effective_max_total is not None else None)
        options: list[dict] = []
        attempts = [{"city": p["city"], "available": True, "cuisine": p["cuisine"], "max_price": max_price,
                     "dietary": p["diet"]}]
        if p["cuisine"]:
            attempts.append({"city": p["city"], "available": True, "max_price": max_price, "dietary": p["diet"]})
        for alt_args in attempts:
            found = await self.g.call("search_restaurants", alt_args)
            for r in found.get("restaurants", [])[:2]:
                menu = await self.g.call("get_menu", {"restaurant_id": r["id"], "max_price": max_price})
                options += [self.state["known_dishes"][d["id"]] for d in menu.get("dishes", [])
                            if not (p["diet"] == "jain" and not d.get("jain_friendly"))
                            and not (p["diet"] == "veg" and d["veg_type"] != "veg")]
            if options:
                break
        over_limit = False
        if not options and max_price is not None and not profile_is_binding:
            for cuisine in dict.fromkeys([p["cuisine"], None]):
                found = await self.g.call("search_restaurants", {"city": p["city"], "available": True,
                                                               "cuisine": cuisine, "dietary": p["diet"]})
                ranked = sorted(found.get("restaurants", []), key=lambda r: r.get("min_price") or 9999)
                for r in ranked[:3]:
                    menu = await self.g.call("get_menu", {"restaurant_id": r["id"]})
                    options += [self.state["known_dishes"][d["id"]] for d in menu.get("dishes", [])
                                if not (p["diet"] == "jain" and not d.get("jain_friendly"))
                                and not (p["diet"] == "veg" and d["veg_type"] != "veg")]
                if options:
                    break
            over_limit = bool(options)
        options.sort(key=(lambda d: (d["price"], -d["rating"])) if over_limit else (lambda d: (-d["rating"], d["price"])))
        picks, seen = [], set()
        for d in options:
            base = _VARIANT.sub("", d["name"])
            if base not in seen:
                picks.append(d)
                seen.add(base)
            if len(picks) == 3:
                break
        self.suggestions = picks
        self.state["last_suggestions"] = [d["id"] for d in picks]
        reason = (
            f"I couldn't find any {what} in {p['city']} that is available right now and fits your profile "
            f"({self._profile_summary(p['diet'])}), so I haven't ordered anything."
        )
        if not picks:
            return reason + " I also couldn't find a safe alternative right now."
        if over_limit:
            limit_label = effective_max_total if effective_max_total is not None else spoken_max_total
            self.flags["relaxed"] = [f"over your limit of {money(limit_label)}"]
            return (
                f"Nothing in {p['city']} fits your limit of {money(limit_label)}{fee_note()} and your profile "
                f"({self._profile_summary(p['diet'])}), so I haven't added anything. The cheapest options that are safe "
                "for you cost more:\n" + "\n".join(dish_line(d) for d in picks)
                + "\n\nWould you like to raise the limit for one of these?"
            )
        return (
            reason + " Here are alternatives that do fit:\n" + "\n".join(dish_line(d) for d in picks)
            + "\n\nWould you like one of these instead?"
        )
