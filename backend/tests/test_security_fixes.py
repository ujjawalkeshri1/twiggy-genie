from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import api_auth, main
from app.config import Settings
from app.security import decode_access_token


def test_eval_token_limiter_enforces_and_expires_the_window():
    now = [100.0]
    limiter = api_auth.EvaluationTokenLimiter(limit=2, window_seconds=60, clock=lambda: now[0])

    assert limiter.retry_after("client-a") is None
    assert limiter.retry_after("client-a") is None
    assert limiter.retry_after("client-a") == 60
    assert limiter.retry_after("client-b") is None

    now[0] += 60
    assert limiter.retry_after("client-a") is None


def test_eval_token_endpoint_returns_retry_after_when_limited(monkeypatch):
    monkeypatch.setattr(api_auth, "_eval_token_limiter", api_auth.EvaluationTokenLimiter(limit=1))
    payload = {"diet": "veg", "allergens": [], "city": "Bengaluru"}
    with TestClient(main.app) as client:
        first = client.post("/api/eval/token", json=payload)
        second = client.post("/api/eval/token", json=payload)

    assert first.status_code == 200
    assert decode_access_token(first.json()["token"]) == first.json()["user_id"]
    assert second.status_code == 429
    assert second.headers["Retry-After"].isdigit()
    assert "limit" in second.json()["detail"].lower()


def test_eval_token_endpoint_can_be_disabled(monkeypatch):
    monkeypatch.setattr(api_auth.settings, "eval_token_enabled", False)
    client = TestClient(main.app)
    response = client.post("/api/eval/token", json={"city": "Bengaluru"})
    assert response.status_code == 404


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "secret",
    [
        "change-this-local-development-secret",
        "replace-with-a-long-random-secret",
        "local-compose-development-secret-change-me",
        "too-short",
    ],
)
async def test_postgres_startup_rejects_default_or_short_jwt_secrets(monkeypatch, secret):
    config = Settings(
        _env_file=None,
        database_url="postgresql://user:password@localhost/twiggy",
        jwt_secret=secret,
    )
    monkeypatch.setattr(main, "settings", config)

    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        async with main.lifespan(main.app):
            pytest.fail("unsafe PostgreSQL configuration must fail before database initialization")


def test_compose_requires_an_operator_provided_jwt_secret():
    compose = (Path(__file__).resolve().parents[2] / "docker-compose.yml").read_text(encoding="utf-8")

    assert 'JWT_SECRET: "${JWT_SECRET:?' in compose
    assert "local-compose-development-secret-change-me" not in compose


def test_confirmation_id_cannot_place_two_concurrent_orders(live):
    headers = live.headers(diet="veg")
    with live.client(headers) as client:
        assert client.post("/api/cart/items", params={"dish_id": "D0001"}).status_code == 200
        preview = client.post("/api/orders/preview")
        assert preview.status_code == 200
        confirmation_id = preview.json()["confirmation_id"]

    def place():
        with live.client(headers) as client:
            return client.post("/api/orders", params={"confirmation_id": confirmation_id})

    with ThreadPoolExecutor(max_workers=2) as executor:
        responses = list(executor.map(lambda _: place(), range(2)))

    assert sorted(response.status_code for response in responses) == [200, 409]
    with live.client(headers) as client:
        orders = client.get("/api/orders").json()
    assert len(orders) == 1
