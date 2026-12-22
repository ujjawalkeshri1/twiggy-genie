from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel
from app.mcp_executor import execute_mcp_tool
from app.services import current_user
from app.models import User
from app.config import settings

router = APIRouter(prefix="/api", tags=["chat"])


class ChatRequest(BaseModel):
    message: str


@router.post("/chat")
async def chat(
    payload: ChatRequest,
    authorization: str = Header(...),
    user: User = Depends(current_user),
):
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        return {"error": "Bearer authentication required", "tool_traces": []}

    lower = payload.message.lower()
    city = user.city
    for candidate in ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"]:
        if candidate.lower() in lower:
            city = candidate
            break

    traces = []
    search_args = {"city": city}
    if "veg" in lower or user.diet in {"veg", "vegetarian"}:
        search_args["dietary"] = "veg"
    search = await execute_mcp_tool(settings.mcp_base_url, token, "search_restaurants", search_args)
    traces.append({"name": "search_restaurants", "arguments": search_args, "result": search})
    restaurants = search.get("restaurants", [])
    if not restaurants:
        return {
            "message": "I couldn't find an available restaurant for that request.",
            "tool_traces": traces,
        }

    restaurant = restaurants[0]
    menu_args = {"restaurant_id": restaurant["id"]}
    if "spicy" in lower:
        menu_args["spice_level"] = 5
    menu = await execute_mcp_tool(settings.mcp_base_url, token, "get_menu", menu_args)
    traces.append({"name": "get_menu", "arguments": menu_args, "result": menu})
    dishes = menu.get("dishes", [])[:5]
    if not dishes:
        return {
            "message": f"I found {restaurant['name']} but no dishes matched.",
            "tool_traces": traces,
        }
    return {
        "message": "\n".join(
            [f"I found {restaurant['name']} in {restaurant['city']}."]
            + [
                f"- {dish['name']} ({dish['id']}), ₹{dish['price']}, {dish['veg_type']}"
                for dish in dishes
            ]
        ),
        "tool_traces": traces,
    }
