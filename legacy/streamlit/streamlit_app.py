import os
from pathlib import Path

import httpx
import streamlit as st

API_URL = os.getenv("TWIGGY_API_URL", "http://127.0.0.1:8000")
PUBLIC_DIR = Path(__file__).resolve().parent / "public"

CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"]
CUISINE_IMAGES = {
    "South Indian": "south-indian.jpg",
    "North Indian": "north-indian.jpg",
    "Chinese": "chinese.jpg",
    "Desserts": "dessert.jpg",
    "Street Food": "street-food.jpg",
    "Biryani": "biryani.jpg",
}


def cuisine_image(cuisine: str) -> str:
    filename = CUISINE_IMAGES.get(cuisine, "street-food.jpg")
    path = PUBLIC_DIR / "images" / "banners" / filename
    return str(path) if path.exists() else ""


def dish_image(dish: dict) -> str:
    name = dish["name"].lower()
    if "biryani" in name:
        filename = "biryani.jpg"
    elif "dosa" in name or "idli" in name or "vada" in name or "upma" in name:
        filename = "south-indian.jpg"
    elif "chicken" in name or "curry" in name or "paneer" in name:
        filename = "north-indian.jpg"
    elif "chinese" in name or "rice" in name:
        filename = "chinese.jpg"
    elif "dessert" in name or "sweet" in name or "cake" in name:
        filename = "dessert.jpg"
    else:
        filename = "street-food.jpg"
    path = PUBLIC_DIR / "images" / "banners" / filename
    return str(path) if path.exists() else ""


st.set_page_config(
    page_title="Twiggy Genie",
    page_icon=":material/restaurant:",
    layout="wide",
)

st.html("""
<style>
[data-testid="stAppViewContainer"] { background: #F5F0E7; }
[data-testid="stHeader"] { background: rgba(245,240,231,.92); }
[data-testid="stSidebar"] { background: #243B32; }
[data-testid="stSidebar"] * { color: #F8F5ED; }
[data-testid="stSidebar"] input, [data-testid="stSidebar"] [data-baseweb="select"] { color: #30332F; }
.twiggy-hero { background:#243B32; color:#F8F5ED; padding:32px 36px; border-radius:18px; margin-bottom:16px; }
.twiggy-hero h1 { margin:0; font-size:42px; letter-spacing:-1px; }
.twiggy-hero p { color:#DDD4C2; max-width:620px; font-size:16px; }
.twiggy-kicker { color:#D8B875; font-size:12px; font-weight:700; letter-spacing:1.6px; text-transform:uppercase; }
</style>
""")

st.session_state.setdefault("token", "")
st.session_state.setdefault("messages", [])
st.session_state.setdefault("restaurants", [])
st.session_state.setdefault("cart", {})
st.session_state.setdefault("orders", [])
st.session_state.setdefault("preview", None)
st.session_state.setdefault("selected_menu", [])
st.session_state.setdefault("selected_restaurant", None)

with st.sidebar:
    st.markdown("## Twiggy Genie")
    st.caption("Your local food assistant")
    mode = st.segmented_control("Account", ["Login", "Sign up", "Eval token"], default="Eval token")
    email = st.text_input("Email", key="account_email")
    password = st.text_input("Password", type="password", key="account_password")
    city = st.selectbox("City", CITIES, index=0, key="account_city")
    diet = st.selectbox("Diet", ["veg", "jain", "vegetarian", "nonveg"], key="account_diet")
    allergens = st.text_input("Allergens", placeholder="peanut,dairy", key="account_allergens")
    budget = st.number_input("Budget ₹", min_value=0, value=500, step=50, key="account_budget")

    if st.button("Connect", type="primary", key="connect"):
        allergen_list = [item.strip().lower() for item in allergens.split(",") if item.strip()]
        try:
            effective_mode = "Eval token" if not email and not password else mode
            if effective_mode == "Eval token":
                response = httpx.post(
                    f"{API_URL}/api/eval/token",
                    json={"diet": diet, "allergens": allergen_list, "city": city, "budget": budget},
                    timeout=15,
                )
            elif mode == "Login":
                response = httpx.post(
                    f"{API_URL}/api/auth/login",
                    json={"email": email, "password": password},
                    timeout=15,
                )
            else:
                response = httpx.post(
                    f"{API_URL}/api/auth/signup",
                    json={
                        "email": email,
                        "password": password,
                        "profile": {
                            "name": email.split("@")[0] if email else "Guest",
                            "city": city,
                            "diet": diet,
                            "allergens": allergen_list,
                            "budget": budget,
                        },
                    },
                    timeout=15,
                )
            response.raise_for_status()
            st.session_state.token = response.json()["access_token"]
            st.toast("Connected", icon=":material/check_circle:")
            st.rerun()
        except httpx.HTTPStatusError as exc:
            try:
                detail = exc.response.json().get("detail", "Authentication failed")
            except Exception:
                detail = "Authentication failed"
            st.error(detail)
        except Exception as exc:
            st.error(f"Could not connect: {exc}")

    if st.session_state.token:
        if st.button("Log out", icon=":material/logout:", key="logout"):
            st.session_state.token = ""
            st.session_state.cart = {}
            st.session_state.preview = None
            st.session_state.orders = []
            st.rerun()

headers = {"Authorization": f"Bearer {st.session_state.token}"} if st.session_state.token else {}

tab_home, tab_restaurants, tab_cart, tab_orders, tab_account = st.tabs(
    ["Discover", "Restaurants", "Cart", "Orders", "Account"]
)

with tab_home:
    st.markdown(
        '<div class="twiggy-hero"><div class="twiggy-kicker">Indian food, thoughtfully ordered</div>'
        '<h1>What are you craving?</h1>'
        '<p>Find real restaurants, compare actual menus and let Genie help you order safely.</p></div>',
        unsafe_allow_html=True,
    )
    prompt = st.chat_input("Ask Genie for a meal...")
    if prompt:
        st.session_state.messages.append({"role": "user", "content": prompt})
        if not st.session_state.token:
            response_text = "Please connect with an Eval token or account before chatting."
            traces = []
        else:
            chat_response = httpx.post(
                f"{API_URL}/api/chat",
                json={"message": prompt},
                headers=headers,
                timeout=30,
            )
            if chat_response.status_code == 200:
                payload = chat_response.json()
                response_text = payload["message"]
                traces = payload.get("tool_traces", [])
            else:
                response_text = chat_response.json().get("detail", "Chat request failed.")
                traces = []
        st.session_state.messages.append({"role": "assistant", "content": response_text})
        st.rerun()

    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.write(message["content"])

    st.subheader("Popular cuisines")
    cuisine_cols = st.columns(3)
    for index, cuisine in enumerate(["South Indian", "North Indian", "Chinese"]):
        with cuisine_cols[index]:
            image = cuisine_image(cuisine)
            if image:
                st.image(image, width="stretch")
            st.markdown(f"**{cuisine}**")

    st.subheader("Restaurants near you")
    try:
        response = httpx.get(f"{API_URL}/api/restaurants", params={"city": city}, timeout=15)
        response.raise_for_status()
        restaurants = response.json()[:6]
    except Exception as exc:
        restaurants = []
        st.error(f"Could not load restaurants: {exc}")
    cols = st.columns(3)
    for index, restaurant in enumerate(restaurants):
        with cols[index % 3]:
            image = cuisine_image(restaurant["cuisine"])
            if image:
                st.image(image, width="stretch")
            with st.container(border=True):
                st.markdown(f"**{restaurant['name']}**")
                st.caption(
                    f"{restaurant['cuisine']} · {restaurant['city']} · "
                    f"{restaurant['rating']} rating · {'Open' if restaurant['is_open'] else 'Closed'}"
                )

with tab_restaurants:
    search_city = st.selectbox("City", CITIES, index=CITIES.index(city), key="search_city")
    search_cuisine = st.text_input("Cuisine", placeholder="South Indian, Chinese, North Indian")
    open_only = st.toggle("Open restaurants only", value=True)

    if st.button("Search", icon=":material/search:", type="primary", key="search_restaurants"):
        params = {"city": search_city, "cuisine": search_cuisine or None, "is_open": True if open_only else None}
        params = {key: value for key, value in params.items() if value is not None}
        try:
            response = httpx.get(f"{API_URL}/api/restaurants", params=params, timeout=15)
            response.raise_for_status()
            st.session_state.restaurants = response.json()
        except Exception as exc:
            st.error(f"Could not search restaurants: {exc}")

    if not st.session_state.restaurants:
        try:
            response = httpx.get(
                f"{API_URL}/api/restaurants",
                params={"city": search_city, "is_open": True if open_only else None},
                timeout=15,
            )
            response.raise_for_status()
            st.session_state.restaurants = response.json()
        except Exception as exc:
            st.error(f"Could not load restaurants: {exc}")

    for restaurant in st.session_state.restaurants:
        left, right = st.columns([1, 3])
        with left:
            image = cuisine_image(restaurant["cuisine"])
            if image:
                st.image(image, width="stretch")
        with right:
            with st.container(border=True):
                st.subheader(restaurant["name"])
                st.caption(
                    f"{restaurant['cuisine']} · {restaurant['city']} · "
                    f"{restaurant['rating']} rating · {'Open' if restaurant['is_open'] else 'Closed'}"
                )
                st.write(restaurant["description"])
                if st.button("View menu", key=f"menu_{restaurant['id']}"):
                    menu_response = httpx.get(
                        f"{API_URL}/api/restaurants/{restaurant['id']}/menu",
                        headers=headers,
                        timeout=15,
                    )
                    if menu_response.status_code == 200:
                        st.session_state.selected_menu = menu_response.json()
                        st.session_state.selected_restaurant = restaurant
                    else:
                        st.error(menu_response.json().get("detail", "Menu could not be loaded"))

    if st.session_state.selected_menu:
        st.subheader(f"Menu · {st.session_state.selected_restaurant['name']}")
        for dish in st.session_state.selected_menu[:50]:
            left, right = st.columns([1, 4])
            with left:
                image = dish_image(dish)
                if image:
                    st.image(image, width="stretch")
            with right:
                with st.container(border=True):
                    top, action = st.columns([4, 1])
                    with top:
                        st.markdown(f"**{dish['name']}**")
                        allergen_text = dish["allergens"]
                        if allergen_text in {"[]", ""}:
                            allergen_text = "Allergen data not listed"
                        st.caption(
                            f"{dish['veg_type']} · ₹{dish['price']} · "
                            f"{dish['prep_minutes']} min · {allergen_text}"
                        )
                    with action:
                        quantity = st.number_input(
                            "Quantity",
                            min_value=1,
                            max_value=99,
                            value=1,
                            key=f"qty_{dish['id']}",
                        )
                        if st.button("Add", key=f"add_{dish['id']}", disabled=not st.session_state.token):
                            add_response = httpx.post(
                                f"{API_URL}/api/cart/items",
                                params={"dish_id": dish["id"], "quantity": quantity},
                                headers=headers,
                                timeout=15,
                            )
                            if add_response.status_code == 200:
                                st.session_state.cart = add_response.json()
                                st.toast("Added to cart", icon=":material/check_circle:")
                            else:
                                st.error(add_response.json().get("detail", "Could not add item"))

with tab_cart:
    if st.button("Refresh cart", icon=":material/refresh:", disabled=not st.session_state.token):
        cart_response = httpx.get(f"{API_URL}/api/cart", headers=headers, timeout=15)
        if cart_response.status_code == 200:
            st.session_state.cart = cart_response.json()
        else:
            st.error(cart_response.json().get("detail", "Could not load cart"))

    cart = st.session_state.cart
    if not cart.get("items"):
        st.info("Your cart is empty.")
    for item in cart.get("items", []):
        left, right = st.columns([1, 4])
        with left:
            image = dish_image({"name": item["dish_name"]})
            if image:
                st.image(image, width="stretch")
        with right:
            with st.container(border=True):
                top, controls = st.columns([4, 2])
                with top:
                    st.markdown(f"**{item['dish_name']}**")
                    st.caption(f"{item['restaurant_name']} · ₹{item['unit_price']} each")
                with controls:
                    minus, plus, remove = st.columns(3)
                    if minus.button("−", key=f"minus_{item['dish_id']}"):
                        quantity = item["quantity"] - 1
                        if quantity <= 0:
                            operation = httpx.delete(
                                f"{API_URL}/api/cart/items/{item['dish_id']}",
                                headers=headers,
                                timeout=15,
                            )
                        else:
                            operation = httpx.patch(
                                f"{API_URL}/api/cart/items/{item['dish_id']}",
                                params={"quantity": quantity},
                                headers=headers,
                                timeout=15,
                            )
                        if operation.status_code == 200:
                            st.session_state.cart = operation.json()
                            st.rerun()
                    if plus.button("+", key=f"plus_{item['dish_id']}"):
                        operation = httpx.patch(
                            f"{API_URL}/api/cart/items/{item['dish_id']}",
                            params={"quantity": item["quantity"] + 1},
                            headers=headers,
                            timeout=15,
                        )
                        if operation.status_code == 200:
                            st.session_state.cart = operation.json()
                            st.rerun()
                    if remove.button("×", key=f"remove_{item['dish_id']}"):
                        operation = httpx.delete(
                            f"{API_URL}/api/cart/items/{item['dish_id']}",
                            headers=headers,
                            timeout=15,
                        )
                        if operation.status_code == 200:
                            st.session_state.cart = operation.json()
                            st.rerun()

    metric_left, metric_mid, metric_right = st.columns(3)
    metric_left.metric("Subtotal", f"₹{cart.get('subtotal', 0):.2f}")
    metric_mid.metric("Delivery", f"₹{cart.get('delivery_fee', 0):.2f}")
    metric_right.metric("Total", f"₹{cart.get('total', 0):.2f}")

    if st.button("Preview order", disabled=not st.session_state.token or not cart.get("items")):
        preview_response = httpx.post(
            f"{API_URL}/api/orders/preview",
            params={"extra_confirmed": cart.get("total", 0) > 2000},
            headers=headers,
            timeout=15,
        )
        if preview_response.status_code == 200:
            st.session_state.preview = preview_response.json()
        else:
            st.error(preview_response.json().get("detail", "Preview failed"))

    if st.session_state.preview:
        preview = st.session_state.preview
        with st.container(border=True):
            st.subheader("Confirm your order")
            st.write(f"Confirmation ID: `{preview['confirmation_id']}`")
            st.write(f"Total: **₹{preview['cart']['total']:.2f}**")
            st.write(f"Estimated delivery: **{preview['delivery_eta_minutes']} minutes**")
            if st.button("Place order", type="primary", key="place_order"):
                place_response = httpx.post(
                    f"{API_URL}/api/orders",
                    params={"confirmation_id": preview["confirmation_id"]},
                    headers=headers,
                    timeout=15,
                )
                if place_response.status_code == 200:
                    st.session_state.cart = {}
                    st.session_state.preview = None
                    st.success(f"Order placed: {place_response.json()['order_id']}")
                    st.rerun()
                else:
                    st.error(place_response.json().get("detail", "Order failed"))

with tab_orders:
    if st.button("Refresh orders", icon=":material/refresh:", disabled=not st.session_state.token):
        orders_response = httpx.get(f"{API_URL}/api/orders", headers=headers, timeout=15)
        if orders_response.status_code == 200:
            st.session_state.orders = orders_response.json()
        else:
            st.error(orders_response.json().get("detail", "Could not load orders"))
    if not st.session_state.orders:
        st.info("No orders yet.")
    for order in st.session_state.orders:
        with st.container(border=True):
            st.subheader(order["order_id"])
            st.caption(f"{order['status']} · ₹{order['total']:.2f}")
            if st.button(
                "Cancel",
                key=f"cancel_{order['order_id']}",
                disabled=order["status"] not in {"PLACED", "ACCEPTED", "PREPARING"},
            ):
                cancel_response = httpx.post(
                    f"{API_URL}/api/orders/{order['order_id']}/cancel",
                    headers=headers,
                    timeout=15,
                )
                if cancel_response.status_code == 200:
                    st.success("Order cancelled")
                    st.rerun()
                else:
                    st.error(cancel_response.json().get("detail", "Could not cancel"))

with tab_account:
    if not st.session_state.token:
        st.info("Connect an account or Eval token to manage preferences.")
    else:
        try:
            profile_response = httpx.get(f"{API_URL}/api/profile", headers=headers, timeout=15)
            profile_response.raise_for_status()
            profile = profile_response.json()
        except Exception as exc:
            profile = {}
            st.error(f"Could not load profile: {exc}")
        with st.form("profile_form"):
            name = st.text_input("Name", value=profile.get("name") or "")
            address = st.text_input("Address", value=profile.get("address") or "")
            profile_city = st.selectbox(
                "City",
                CITIES,
                index=CITIES.index(profile.get("city")) if profile.get("city") in CITIES else 0,
            )
            profile_diet = st.selectbox(
                "Diet",
                ["veg", "jain", "vegetarian", "nonveg"],
                index=["veg", "jain", "vegetarian", "nonveg"].index(profile.get("diet", "veg")),
            )
            profile_allergens = st.text_input(
                "Allergens",
                value=", ".join(profile.get("allergens", [])),
            )
            profile_budget = st.number_input(
                "Budget ₹",
                min_value=0,
                value=int(profile.get("budget") or 500),
                step=50,
            )
            saved = st.form_submit_button("Save profile", type="primary")
        if saved:
            save_response = httpx.put(
                f"{API_URL}/api/profile",
                headers=headers,
                json={
                    "name": name,
                    "address": address,
                    "city": profile_city,
                    "diet": profile_diet,
                    "allergens": [item.strip().lower() for item in profile_allergens.split(",") if item.strip()],
                    "budget": profile_budget,
                },
                timeout=15,
            )
            if save_response.status_code == 200:
                st.success("Profile updated")
            else:
                st.error(save_response.json().get("detail", "Could not update profile"))
