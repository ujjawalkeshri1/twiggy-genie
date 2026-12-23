import copy
import json

import httpx
import pytest

from app import agent_llm
from app.agent_core import DEFAULT_STATE, ToolGateway


async def _emit(_event):
    pass


def _client_factory(monkeypatch, handler):
    original = httpx.AsyncClient
    monkeypatch.setattr(agent_llm.httpx, "AsyncClient", lambda **kwargs: original(
        transport=httpx.MockTransport(handler), **kwargs,
    ))
    monkeypatch.setattr(agent_llm, "_pacer", agent_llm.ProviderPacer())
    monkeypatch.setattr(agent_llm.settings, "llm_max_retries", 1)
    monkeypatch.setattr(agent_llm.settings, "llm_max_wait_seconds", 2)
    monkeypatch.setattr(agent_llm.random, "uniform", lambda *_args: 0)


async def _run():
    return await agent_llm.run_llm(
        {"api_key": "test-key", "base_url": "https://example.test", "model": "test", "provider": "custom"},
        ToolGateway(None, copy.deepcopy(DEFAULT_STATE), "hello", _emit),
        [], {}, copy.deepcopy(DEFAULT_STATE), [], "hello", _emit, None,
    )


@pytest.mark.asyncio
async def test_rate_limit_retries_after_required_delay(monkeypatch):
    calls = []

    def handler(_request):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "0"})
        return httpx.Response(200, text='data: {"choices":[{"delta":{"content":"ok"}}]}\n\ndata: [DONE]\n\n')

    _client_factory(monkeypatch, handler)
    text, _ = await _run()
    assert text == "ok"
    assert len(calls) == 2


@pytest.mark.asyncio
async def test_daily_quota_long_retry_after_does_not_retry(monkeypatch):
    calls = []

    def handler(_request):
        calls.append(1)
        return httpx.Response(429, headers={
            "Retry-After": "3600", "x-ratelimit-remaining-requests": "0",
            "x-ratelimit-reset-requests": "1h",
        })

    _client_factory(monkeypatch, handler)
    with pytest.raises(agent_llm.LlmUnavailable, match="daily request quota"):
        await _run()
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_partial_stream_is_not_treated_as_complete(monkeypatch):
    _client_factory(monkeypatch, lambda _request: httpx.Response(
        200, text='data: {"choices":[{"delta":{"content":"partial"}}]}\n\n',
    ))
    with pytest.raises(agent_llm.LlmUnavailable, match="incomplete provider stream"):
        await _run()


@pytest.mark.asyncio
async def test_timeout_has_bounded_retries(monkeypatch):
    calls = []

    def handler(request):
        calls.append(1)
        raise httpx.ReadTimeout("timeout", request=request)

    _client_factory(monkeypatch, handler)
    with pytest.raises(agent_llm.LlmUnavailable, match="provider timeout"):
        await _run()
    assert len(calls) == 2


@pytest.mark.asyncio
async def test_unknown_mutation_is_not_replayed_after_a_read():
    class Client:
        def __init__(self):
            self.names = []

        async def call(self, name, _args):
            self.names.append(name)
            if name == "place_order":
                raise ConnectionError("response lost")
            return {"items": [], "total": 0}

    state = copy.deepcopy(DEFAULT_STATE)
    state.update(turn=2, pending={"confirmation_id": "preview", "turn": 1})
    client = Client()
    gateway = ToolGateway(client, state, "yes", _emit, lambda _confirmation: None)
    result = await gateway.call("place_order", {"confirmation_id": "preview"})
    assert "unknown" in result["error"]
    await gateway.call("view_cart", {})
    retry = await gateway.call("place_order", {"confirmation_id": "preview"})
    assert retry["blocked_by_guardrail"]
    assert client.names == ["place_order", "view_cart"]


@pytest.mark.asyncio
async def test_lost_order_response_is_reconciled_without_replay():
    class Client:
        async def call(self, _name, _args):
            raise ConnectionError("response lost")

    state = copy.deepcopy(DEFAULT_STATE)
    state.update(turn=2, pending={"confirmation_id": "preview", "turn": 1})
    gateway = ToolGateway(Client(), state, "yes", _emit, lambda confirmation: (
        {"order_id": "order-1", "status": "PLACED"} if confirmation == "preview" else None
    ))
    result = await gateway.call("place_order", {"confirmation_id": "preview"})
    assert result["order_id"] == gateway.flags["order_id"] == "order-1"
    assert not gateway.uncertain_mutation
    assert (await gateway.call("place_order", {"confirmation_id": "preview"}))["blocked_by_guardrail"]


@pytest.mark.asyncio
async def test_gemini_thought_signature_is_replayed(monkeypatch):
    calls = []

    def handler(request):
        calls.append(json.loads(request.content))
        if len(calls) == 1:
            return httpx.Response(
                200,
                json={
                    "choices": [{
                        "message": {
                            "tool_calls": [{
                                "index": 0,
                                "id": "call-1",
                                "type": "function",
                                "extra_content": {"google": {"thought_signature": "sig-1"}},
                                "function": {
                                    "name": "search_restaurants",
                                    "arguments": "{\"city\":\"Bengaluru\"}",
                                },
                            }],
                        },
                    }],
                },
            )
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "Found real menu options."}}]},
        )

    _client_factory(monkeypatch, handler)
    class Client:
        async def call(self, name, args):
            assert name == "search_restaurants"
            assert args == {"city": "Bengaluru"}
            return {"restaurants": [], "count": 0, "city": "Bengaluru"}

    gateway = ToolGateway(
        Client(),
        copy.deepcopy(DEFAULT_STATE),
        "hello",
        _emit,
    )
    text, _ = await agent_llm.run_llm(
        {
            "api_key": "test-key",
            "base_url": "https://example.test",
            "model": "gemini-2.5-flash",
            "provider": "gemini",
        },
        gateway,
        [{
            "name": "search_restaurants",
            "description": "Search restaurants",
            "input_schema": {
                "type": "object",
                "properties": {"city": {"type": "string"}},
                "required": [],
            },
        }],
        {"city": "Bengaluru", "diet": "veg", "allergens": ["peanut"], "budget": 300},
        copy.deepcopy(DEFAULT_STATE),
        [],
        "hello",
        _emit,
        None,
    )
    assert text == "Found real menu options."
    assert len(calls) == 2
    assistant_tool_calls = calls[1]["messages"][2]["tool_calls"]
    assert assistant_tool_calls[0]["extra_content"]["google"]["thought_signature"] == "sig-1"


@pytest.mark.asyncio
async def test_gemini_non_stream_429_retries_then_falls_back(monkeypatch):
    calls = []

    def handler(request):
        calls.append(json.loads(request.content))
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "0"})
        return httpx.Response(503)

    _client_factory(monkeypatch, handler)
    monkeypatch.setattr(agent_llm.settings, "llm_provider", "gemini")
    with pytest.raises(agent_llm.LlmUnavailable, match="provider"):
        await agent_llm.run_llm(
            {
                "api_key": "test-key",
                "base_url": "https://example.test",
                "model": "gemini-2.5-flash",
                "provider": "gemini",
            },
            ToolGateway(None, copy.deepcopy(DEFAULT_STATE), "hello", _emit),
            [],
            {"city": "Bengaluru", "diet": "veg", "allergens": [], "budget": 300},
            copy.deepcopy(DEFAULT_STATE),
            [],
            "hello",
            _emit,
            None,
        )
    assert len(calls) == 2


@pytest.mark.asyncio
async def test_gemini_malformed_non_stream_response_is_unavailable(monkeypatch):
    def handler(_request):
        return httpx.Response(200, content=b"not-json")

    _client_factory(monkeypatch, handler)
    monkeypatch.setattr(agent_llm.settings, "llm_provider", "gemini")
    with pytest.raises(agent_llm.LlmUnavailable, match="malformed provider response"):
        await agent_llm.run_llm(
            {
                "api_key": "test-key",
                "base_url": "https://example.test",
                "model": "gemini-2.5-flash",
                "provider": "gemini",
            },
            ToolGateway(None, copy.deepcopy(DEFAULT_STATE), "hello", _emit),
            [],
            {"city": "Bengaluru", "diet": "veg", "allergens": [], "budget": 300},
            copy.deepcopy(DEFAULT_STATE),
            [],
            "hello",
            _emit,
            None,
        )
