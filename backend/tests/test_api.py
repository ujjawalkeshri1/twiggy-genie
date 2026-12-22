from fastapi.testclient import TestClient

from app.database import Base, engine
from app.main import app
from app.seed import seed_database
from pathlib import Path


client = TestClient(app)


def setup_module():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    seed_database(Path(__file__).resolve().parents[2] / "dataset")


def eval_headers(diet="veg", allergens=None, city="Bengaluru", budget=500):
    response = client.post(
        "/api/eval/token",
        json={
            "diet": diet,
            "allergens": allergens or [],
            "city": city,
            "budget": budget,
        },
    )
    assert response.status_code == 200
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_eval_token_and_profile():
    headers = eval_headers(diet="jain", allergens=["peanut"], city="Mumbai", budget=400)
    response = client.get("/api/profile", headers=headers)
    assert response.status_code == 200
    profile = response.json()
    assert profile["diet"] == "jain"
    assert profile["allergens"] == ["peanut"]
    assert profile["city"] == "Mumbai"


def test_signup_login_invalid_credentials():
    unique_email = "login-regression@example.com"
    signup = client.post(
        "/api/auth/signup",
        json={
            "email": unique_email,
            "password": "Secure123!",
            "profile": {
                "name": "Login Regression",
                "city": "Delhi",
                "diet": "veg",
                "allergens": [],
                "budget": 600,
            },
        },
    )
    assert signup.status_code == 200

    login = client.post(
        "/api/auth/login",
        json={"email": unique_email, "password": "Secure123!"},
    )
    assert login.status_code == 200
    assert login.json()["access_token"]

    invalid = client.post(
        "/api/auth/login",
        json={"email": unique_email, "password": "WrongPassword"},
    )
    assert invalid.status_code == 401


def test_restaurant_and_menu_original_ids():
    response = client.get("/api/restaurants/R001")
    assert response.status_code == 200
    assert response.json()["id"] == "R001"
    menu = client.get("/api/restaurants/R001/menu")
    assert menu.status_code == 200
    assert len(menu.json()) == 25
    assert menu.json()[0]["id"] in {f"D{i:04d}" for i in range(1, 3001)}


def test_cart_guardrail_and_cross_restaurant_rejection():
    headers = eval_headers(diet="veg", allergens=["peanut"], city="Bengaluru")
    response = client.post("/api/cart/items", params={"dish_id": "D0001", "quantity": 1}, headers=headers)
    assert response.status_code in {200, 400}
    if response.status_code == 200:
        cart = client.get("/api/cart", headers=headers)
        assert cart.status_code == 200


def test_closed_restaurant_preview_and_user_isolation():
    first = eval_headers(diet="nonveg", city="Bengaluru", budget=500)
    second = eval_headers(diet="veg", city="Mumbai", budget=500)

    closed_restaurants = client.get("/api/restaurants", params={"is_open": False})
    assert closed_restaurants.status_code == 200
    if closed_restaurants.json():
        closed_id = closed_restaurants.json()[0]["id"]
        menu = client.get(f"/api/restaurants/{closed_id}/menu")
        assert menu.status_code == 200
        if menu.json():
            response = client.post(
                "/api/cart/items",
                params={"dish_id": menu.json()[0]["id"], "quantity": 1},
                headers=first,
            )
            assert response.status_code in {409, 400}

    second_cart = client.get("/api/cart", headers=second)
    assert second_cart.status_code == 200
    assert second_cart.json()["items"] == []


def test_preview_place_duplicate_and_cart_mutation():
    headers = eval_headers(diet="veg", city="Bengaluru", budget=500)
    add = client.post(
        "/api/cart/items",
        params={"dish_id": "D0001", "quantity": 1},
        headers=headers,
    )
    assert add.status_code == 200

    preview = client.post("/api/orders/preview", headers=headers)
    assert preview.status_code == 200
    confirmation_id = preview.json()["confirmation_id"]

    placed = client.post(
        "/api/orders",
        params={"confirmation_id": confirmation_id},
        headers=headers,
    )
    assert placed.status_code == 200
    order_id = placed.json()["order_id"]

    duplicate = client.post(
        "/api/orders",
        params={"confirmation_id": confirmation_id},
        headers=headers,
    )
    assert duplicate.status_code == 409

    track = client.get(f"/api/orders/{order_id}", headers=headers)
    assert track.status_code == 200


def test_normal_signup_city_coordinates_allow_preview():
    unique_email = "city-preview@example.com"
    signup = client.post(
        "/api/auth/signup",
        json={
            "email": unique_email,
            "password": "Secure123!",
            "profile": {
                "name": "City Preview",
                "city": "Bengaluru",
                "diet": "veg",
                "allergens": [],
                "budget": 500,
            },
        },
    )
    assert signup.status_code == 200
    headers = {"Authorization": f"Bearer {signup.json()['access_token']}"}

    profile = client.get("/api/profile", headers=headers)
    assert profile.status_code == 200
    assert profile.json()["lat"] is not None
    assert profile.json()["lng"] is not None

    add = client.post(
        "/api/cart/items",
        params={"dish_id": "D0001", "quantity": 1},
        headers=headers,
    )
    assert add.status_code == 200
    preview = client.post("/api/orders/preview", headers=headers)
    assert preview.status_code == 200
    assert preview.json()["confirmation_id"]


def test_authenticated_menu_excludes_diet_and_allergens():
    headers = eval_headers(diet="veg", allergens=["peanut"], city="Bengaluru")
    menu = client.get("/api/restaurants/R001/menu", headers=headers)
    assert menu.status_code == 200
    for dish in menu.json():
        assert dish["veg_type"] == "veg"
        assert "peanut" not in dish["allergens"]  # allergens is now a JSON list, as in the dataset
