import json
import os
from dataclasses import dataclass
from typing import Callable


@dataclass
class ToolTrace:
    name: str
    arguments: dict
    result: dict


class GenieAgent:
    """Lightweight orchestration with provider abstraction and real backend tool execution."""

    def __init__(self, tool_executor: Callable[[str, dict], dict]):
        self.tool_executor = tool_executor

    def chat(self, text: str, profile: dict) -> tuple[str, list[ToolTrace]]:
        lower = text.lower()
        trace: list[ToolTrace] = []
        city = profile.get("city") or next(
            (city for city in ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"] if city.lower() in lower),
            None,
        )
        if any(word in lower for word in ["restaurant", "food", "biryani", "lunch", "dinner", "chinese", "dessert", "spicy", "jain"]) or city:
            args = {"city": city}
            if "veg" in lower or profile.get("diet") in {"veg", "vegetarian"}:
                args["dietary"] = "veg"
            result = self.tool_executor("search_restaurants", args)
            trace.append(ToolTrace("search_restaurants", args, result))
            restaurants = result.get("restaurants", [])
            if not restaurants:
                return "I couldn't find an available restaurant for that request. Could you add a city or cuisine?", trace
            first = restaurants[0]
            menu_args = {"restaurant_id": first["id"]}
            if "spicy" in lower:
                menu_args["spice_level"] = 5
            menu = self.tool_executor("get_menu", menu_args)
            trace.append(ToolTrace("get_menu", menu_args, menu))
            choices = menu.get("dishes", [])[:3]
            if not choices:
                return f"I found {first['name']} but no dishes matched those filters. Would you like to broaden the request?", trace
            lines = [f"I found {first['name']} in {first['city']}."]
            for dish in choices:
                lines.append(f"- {dish['name']} (₹{dish['price']:g}, {dish['veg_type']}, allergens: {dish['allergens']})")
            lines.append("Reply with the dish ID and quantity to add it to the cart.")
            return "\n".join(lines), trace
        if "cart" in lower or "basket" in lower:
            result = self.tool_executor("view_cart", {})
            trace.append(ToolTrace("view_cart", {}, result))
            if not result.get("items"):
                return "Your cart is empty.", trace
            return f"Your cart has {len(result['items'])} item(s), subtotal ₹{result['subtotal']:.2f}, and total ₹{result['total']:.2f}.", trace
        if "order" in lower and "track" in lower:
            return "Please provide the order ID to track it.", trace
        if "cancel" in lower:
            return "Please provide the order ID you want to cancel.", trace
        return "What would you like to eat, and in which city? Please include cuisine or dietary preferences if they matter.", trace
