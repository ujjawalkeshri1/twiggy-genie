"""Business-rule tests against the real server over HTTP (REST path)."""
import sqlite3
import time
import uuid
from datetime import datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.orm.attributes import set_committed_value

from app import services
from app.models import Order


def menu_by_id(c, restaurant_id="R001"):
    return {d["id"]: d for d in c.get(f"/api/restaurants/{restaurant_id}/menu", params={"include_blocked": True}).json()}


# ---------------------------------------------------------------- auth & profile

def test_eval_token_matches_assignment_contract(live):
    with live.client() as c:
        for diet in ["veg", "jain", "eggetarian", "nonveg"]:
            r = c.post("/api/eval/token", json={"diet": diet, "allergens": ["peanut"], "city": "Pune", "budget": 500})
            assert r.status_code == 200, r.text
            token = r.json()["token"]
            assert isinstance(token, str) and token.count(".") == 2
            profile = c.get("/api/profile", headers={"Authorization": f"Bearer {token}"}).json()
            assert (profile["diet"], profile["allergens"], profile["city"], profile["budget"]) == (diet, ["peanut"], "Pune", 500)
        a = c.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Delhi"}).json()
        b = c.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Delhi"}).json()
        assert a["user_id"] != b["user_id"], "each call must create a fresh user"


def test_signup_login_and_validation(live):
    email = f"user-{uuid.uuid4().hex[:8]}@example.com"
    body = {"email": email, "password": "Secure123", "profile": {"name": "Asha", "city": "Mumbai", "diet": "jain",
                                                               "allergens": ["Peanuts"], "budget": 600}}
    with live.client() as c:
        assert c.post("/api/auth/signup", json={**body, "password": "short1"}).status_code == 422
        assert c.post("/api/auth/signup", json={**body, "password": "onlyletters"}).status_code == 422
        assert c.post("/api/auth/signup", json={**body, "email": "not-an-email"}).status_code == 422
        signup = c.post("/api/auth/signup", json=body)
        assert signup.status_code == 200
        assert c.post("/api/auth/signup", json=body).status_code == 409
        assert c.post("/api/auth/login", json={"email": email, "password": "Wrong1234"}).status_code == 401
        assert c.post("/api/auth/login", json={"email": "nobody@example.com", "password": "Secure123"}).status_code == 401
        login = c.post("/api/auth/login", json={"email": email.upper(), "password": "Secure123"})
        assert login.status_code == 200
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        profile = c.get("/api/profile", headers=headers).json()
        assert profile["email"] == email and profile["diet"] == "jain" and profile["allergens"] == ["peanut"]
        assert "password" not in str(profile).lower()
        updated = c.put("/api/profile", headers=headers, json={"city": "Chennai", "diet": "veg", "allergens": ["dairy"],
                                                                "budget": 900, "address": "12 Beach Road"}).json()
        assert (updated["city"], updated["diet"], updated["allergens"], updated["budget"]) == ("Chennai", "veg", ["dairy"], 900)
        assert abs(updated["lat"] - 13.0827) < 0.01, "delivery point follows the new city"


def test_protected_routes_reject_missing_and_bad_tokens(live):
    with live.client() as c:
        for method, path in [("get", "/api/profile"), ("get", "/api/cart"), ("get", "/api/orders"),
                             ("post", "/api/orders/preview"), ("post", "/api/chat"),
                             ("post", "/api/chat/stream"), ("get", "/api/chat/history")]:
            missing = getattr(c, method)(path)
            assert missing.status_code == 401, f"{path} without a token must be 401, not a validation error"
            assert missing.headers.get("www-authenticate") == "Bearer"
            assert getattr(c, method)(path, headers={"Authorization": "Bearer"}).status_code == 401
            assert getattr(c, method)(path, headers={"Authorization": "Bearer not.a.token"}).status_code == 401
        assert c.post("/mcp", json={}).status_code == 401
        assert c.post("/mcp", json={}, headers={"Authorization": "Bearer nope"}).status_code == 401


# ---------------------------------------------------------------- catalogue

def test_dataset_is_served_unchanged(live):
    with live.client() as c:
        meta = c.get("/api/meta").json()
        assert (meta["restaurant_count"], meta["dish_count"]) == (120, 3000)
        assert len(meta["cities"]) == 6 and len(meta["cuisines"]) == 8
        r1 = c.get("/api/restaurants/R001").json()
        assert (r1["name"], r1["city"], r1["rating"]) == ("Chaat Hub 1", "Bengaluru", 4.7)
        menu = c.get("/api/restaurants/R001/menu").json()
        assert len(menu) == 25
        d1 = next(d for d in menu if d["id"] == "D0001")
        assert (d1["name"], d1["price"], d1["veg_type"], d1["prep_minutes"]) == ("Mysore Masala Dosa", 343, "veg", 10)
        assert c.get("/api/restaurants/R999").status_code == 404


def test_search_filters(live):
    with live.client() as c:
        blr = c.get("/api/restaurants", params={"city": "Bengaluru"}).json()
        assert len(blr) == 20 and all(r["city"] == "Bengaluru" for r in blr)
        chinese = c.get("/api/restaurants", params={"city": "Bengaluru", "cuisine": "Chinese"}).json()
        assert chinese and all(r["cuisine"] == "Chinese" for r in chinese)
        rated = c.get("/api/restaurants", params={"city": "Bengaluru", "min_rating": 4.5}).json()
        assert rated and all(r["rating"] >= 4.5 for r in rated)
        open_only = c.get("/api/restaurants", params={"is_open": True}).json()
        assert len(open_only) == 111 and all(r["is_open"] for r in open_only)
        fast = c.get("/api/restaurants", params={"city": "Bengaluru", "max_eta_minutes": 25}).json()
        assert all(r["eta_minutes"] <= 25 for r in fast) and len(fast) < len(blr)
        cheap = c.get("/api/restaurants", params={"city": "Bengaluru", "max_price": 120}).json()
        assert all(r["min_price"] <= 120 for r in cheap) and len(cheap) < len(blr)
        # ETA = prep time + distance based travel time
        r = blr[0]
        dish = c.get(f"/api/restaurants/{r['id']}/menu").json()[0]
        assert dish["eta_minutes"] == dish["prep_minutes"] + r["travel_minutes"]


@pytest.mark.parametrize("diet,allowed", [("veg", {"veg"}), ("eggetarian", {"veg", "egg"}), ("nonveg", {"veg", "egg", "nonveg"})])
def test_menu_respects_diet_on_every_restaurant_in_city(live, diet, allowed):
    headers = live.headers(diet=diet, allergens=["dairy"], city="Mumbai")
    with live.client(headers) as c:
        restaurants = c.get("/api/restaurants", params={"city": "Mumbai"}).json()
        assert restaurants
        seen = 0
        for r in restaurants:
            for dish in c.get(f"/api/restaurants/{r['id']}/menu").json():
                seen += 1
                assert dish["veg_type"] in allowed
                assert "dairy" not in dish["allergens"]
        assert seen > 20
        for dish in c.get("/api/dishes", params={"city": "Mumbai", "limit": 60}).json():
            assert dish["veg_type"] in allowed and "dairy" not in dish["allergens"]


def test_jain_menu_only_jain_friendly(live):
    with live.client(live.headers(diet="jain", city="Delhi")) as c:
        dishes = c.get("/api/dishes", params={"city": "Delhi", "limit": 60}).json()
        assert dishes and all(d["jain_friendly"] and d["veg_type"] == "veg" for d in dishes)


# ---------------------------------------------------------------- cart guardrails

def test_cart_rejects_allergen_diet_closed_and_bad_input(live):
    with live.client() as c:
        full = menu_by_id(c)
        nonveg = next(d for d in full.values() if d["veg_type"] == "nonveg")
        with_allergen = next(d for d in full.values() if d["allergens"] and d["veg_type"] == "veg")
        closed = c.get("/api/restaurants", params={"is_open": False}).json()[0]
        closed_dish = c.get(f"/api/restaurants/{closed['id']}/menu").json()[0]

    veg = live.headers(diet="veg")
    with live.client(veg) as c:
        r = c.post("/api/cart/items", params={"dish_id": nonveg["id"]})
        assert r.status_code == 400 and "dietary" in r.json()["detail"]
        assert c.post("/api/cart/items", params={"dish_id": "D9999"}).status_code == 404
        assert c.post("/api/cart/items", params={"dish_id": "D0001", "quantity": 0}).status_code == 400
        assert c.post("/api/cart/items", params={"dish_id": "D0001", "quantity": 100}).status_code == 400
        assert c.get("/api/cart").json()["items"] == []

    allergic = live.headers(diet="nonveg", allergens=[with_allergen["allergens"][0]])
    with live.client(allergic) as c:
        r = c.post("/api/cart/items", params={"dish_id": with_allergen["id"]})
        assert r.status_code == 400 and "allergen" in r.json()["detail"]
        assert c.get("/api/cart").json()["items"] == []

    with live.client(live.headers(diet="nonveg", city=closed["city"])) as c:
        r = c.post("/api/cart/items", params={"dish_id": closed_dish["id"]})
        assert r.status_code == 409 and "closed" in r.json()["detail"].lower()


def test_cart_quantity_update_remove_single_restaurant_and_budget(live):
    with live.client(live.headers(diet="veg", budget=800)) as c:
        cart = c.post("/api/cart/items", params={"dish_id": "D0001", "quantity": 1}).json()
        assert (cart["subtotal"], cart["delivery_fee"], cart["total"]) == (343, 35, 378)
        cart = c.patch("/api/cart/items/D0001", params={"quantity": 2}).json()
        assert cart["items"][0]["quantity"] == 2 and cart["total"] == 721
        over = c.patch("/api/cart/items/D0001", params={"quantity": 3})
        assert over.status_code == 400 and "budget" in over.json()["detail"]
        assert c.get("/api/cart").json()["total"] == 721, "a rejected change must not alter the cart"
        other = c.get("/api/restaurants/R002/menu").json()[0]
        assert c.post("/api/cart/items", params={"dish_id": other["id"]}).status_code == 409
        assert c.delete("/api/cart/items/D0001").json()["items"] == []
        assert c.delete("/api/cart/items/D0001").status_code == 404


# ---------------------------------------------------------------- orders

def place(c, dish="D0001", qty=1):
    assert c.post("/api/cart/items", params={"dish_id": dish, "quantity": qty}).status_code == 200
    preview = c.post("/api/orders/preview")
    assert preview.status_code == 200, preview.text
    order = c.post("/api/orders", params={"confirmation_id": preview.json()["confirmation_id"]})
    assert order.status_code == 200, order.text
    return order.json()


def test_place_order_requires_valid_confirmation(live):
    with live.client(live.headers(diet="veg")) as c:
        c.post("/api/cart/items", params={"dish_id": "D0001"})
        assert c.post("/api/orders").status_code == 422
        assert c.post("/api/orders", params={"confirmation_id": ""}).status_code == 400
        assert c.post("/api/orders", params={"confirmation_id": str(uuid.uuid4())}).status_code == 400
        assert c.get("/api/orders").json() == []
        preview = c.post("/api/orders/preview").json()
        # cart changes after the preview -> the confirmation no longer matches
        c.patch("/api/cart/items/D0001", params={"quantity": 2})
        assert c.post("/api/orders", params={"confirmation_id": preview["confirmation_id"]}).status_code == 409
        assert c.get("/api/orders").json() == []


def test_expired_confirmation_is_rejected(live):
    with live.client(live.headers(diet="veg")) as c:
        c.post("/api/cart/items", params={"dish_id": "D0001"})
        cid = c.post("/api/orders/preview").json()["confirmation_id"]
        db = sqlite3.connect(live.db_path)
        db.execute("UPDATE order_previews SET expires_at = '2020-01-01 00:00:00.000000' WHERE confirmation_id = ?", (cid,))
        db.commit()
        db.close()
        r = c.post("/api/orders", params={"confirmation_id": cid})
        assert r.status_code == 410 and "expired" in r.json()["detail"].lower()
        assert c.get("/api/orders").json() == []


def test_duplicate_order_prevention_and_cross_user_confirmation(live):
    a, b = live.headers(diet="veg"), live.headers(diet="veg")
    with live.client(a) as ca, live.client(b) as cb:
        ca.post("/api/cart/items", params={"dish_id": "D0001"})
        cb.post("/api/cart/items", params={"dish_id": "D0001"})
        cid = ca.post("/api/orders/preview").json()["confirmation_id"]
        assert cb.post("/api/orders", params={"confirmation_id": cid}).status_code == 403
        first = ca.post("/api/orders", params={"confirmation_id": cid})
        assert first.status_code == 200
        assert ca.post("/api/orders", params={"confirmation_id": cid}).status_code == 409
        assert len(ca.get("/api/orders").json()) == 1
        assert ca.get("/api/cart").json()["items"] == [], "the cart is emptied by a successful order"


def test_orders_above_2000_need_extra_confirmation(live):
    with live.client(live.headers(diet="veg")) as c:
        c.post("/api/cart/items", params={"dish_id": "D0001", "quantity": 6})  # 6 x 343 + 35 = 2093
        cart = c.get("/api/cart").json()
        assert cart["total"] == 2093 and cart["requires_extra_confirmation"] is True
        blocked = c.post("/api/orders/preview")
        assert blocked.status_code == 409 and "additional" in blocked.json()["detail"]
        ok = c.post("/api/orders/preview", params={"extra_confirmed": True})
        assert ok.status_code == 200 and ok.json()["additional_confirmation_required"] is True
        assert c.post("/api/orders", params={"confirmation_id": ok.json()["confirmation_id"]}).status_code == 200


def test_profile_change_after_add_blocks_checkout(live):
    email = f"switch-{uuid.uuid4().hex[:8]}@example.com"
    with live.client() as c:
        token = c.post("/api/auth/signup", json={"email": email, "password": "Secure123",
                                                 "profile": {"city": "Bengaluru", "diet": "nonveg"}}).json()["access_token"]
        c.headers["Authorization"] = f"Bearer {token}"
        nonveg = next(d for d in menu_by_id(c).values() if d["veg_type"] == "nonveg")
        assert c.post("/api/cart/items", params={"dish_id": nonveg["id"]}).status_code == 200
        c.put("/api/profile", json={"diet": "veg"})
        cart = c.get("/api/cart").json()
        assert cart["items"][0]["blocked_reason"]
        assert c.post("/api/orders/preview").status_code == 400


def test_lifecycle_tracking_cancellation_and_isolation(live):
    a, b = live.headers(diet="veg"), live.headers(diet="veg")
    with live.client(a) as ca, live.client(b) as cb:
        order = place(ca)
        oid = order["order_id"]
        assert order["status"] == "PLACED" and order["tracking_mode"] == "simulated"
        # another user can neither see, track nor cancel it
        assert cb.get(f"/api/orders/{oid}").status_code == 403
        assert cb.post(f"/api/orders/{oid}/cancel").status_code == 403
        assert cb.get("/api/orders").json() == []
        assert cb.get("/api/cart").json()["items"] == []
        # cancel while cancellable
        second = place(ca)
        cancelled = ca.post(f"/api/orders/{second['order_id']}/cancel").json()
        assert cancelled["status"] == "CANCELLED" and cancelled["transitions"][-1]["status"] == "CANCELLED"
        assert ca.post(f"/api/orders/{second['order_id']}/cancel").status_code == 409
        # the simulator walks the first order through the whole lifecycle (2s per step in tests)
        deadline = time.time() + 30
        status = None
        while time.time() < deadline:
            status = ca.get(f"/api/orders/{oid}").json()
            if status["status"] == "DELIVERED":
                break
            time.sleep(1)
        assert [t["status"] for t in status["transitions"]] == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
        assert ca.post(f"/api/orders/{oid}/cancel").status_code == 409, "delivered orders cannot be cancelled"
        assert ca.get(f"/api/orders/{second['order_id']}").json()["status"] == "CANCELLED", "cancelled orders stay cancelled"


def test_advance_order_does_not_repeat_transition_from_stale_session(live, monkeypatch):
    with live.client(live.headers(diet="veg")) as client:
        order_id = place(client)["order_id"]

    base = datetime(2030, 1, 1)
    with sqlite3.connect(live.db_path) as db:
        db.execute(
            "UPDATE order_transitions SET created_at = ? WHERE order_id = ? AND status = 'PLACED'",
            (base.isoformat(sep=" "), order_id),
        )

    engine = create_engine(f"sqlite:///{live.db_path}", connect_args={"check_same_thread": False})
    session_factory = sessionmaker(bind=engine)
    first, stale = session_factory(), session_factory()
    try:
        current_order = first.get(Order, order_id)
        stale_order = stale.get(Order, order_id)
        stale.rollback()
        monkeypatch.setattr(services.settings, "simulator_step_seconds", 1)
        monkeypatch.setattr(services, "utcnow", lambda: base + timedelta(seconds=1))
        assert services.advance_order(first, current_order)

        stale.refresh(stale_order)
        set_committed_value(stale_order, "status", "PLACED")
        monkeypatch.setattr(services, "utcnow", lambda: base + timedelta(seconds=2))
        services.advance_order(stale, stale_order)

        with sqlite3.connect(live.db_path) as db:
            transitions = db.execute(
                "SELECT status FROM order_transitions WHERE order_id = ? ORDER BY created_at, id",
                (order_id,),
            ).fetchall()
        assert [row[0] for row in transitions] == ["PLACED", "ACCEPTED"]
    finally:
        first.close()
        stale.close()
        engine.dispose()


def test_cors_allows_lovable_and_local_origins_only(live):
    with live.client() as c:
        for origin, allowed in [
            ("http://localhost:8080", True),
            ("https://id-preview--abc.lovable.app", True),
            ("https://twiggy-genie.lovable.app", True),
            ("https://evil.example.com", False),
            ("https://lovable.app.evil.com", False),
        ]:
            r = c.options("/api/cart", headers={"Origin": origin, "Access-Control-Request-Method": "GET",
                                                "Access-Control-Request-Headers": "authorization"})
            assert (r.headers.get("access-control-allow-origin") == origin) is allowed, origin
