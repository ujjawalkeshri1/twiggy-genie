"""A scripted OpenAI-compatible server used to test the LLM tool-calling loop without credentials.

It is NOT a language model. It plays a deliberately badly behaved model that tries to place an
order in the same turn as the preview, so the tests can prove the code-level guardrails hold
even when the model misbehaves.
"""
import json
import re

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

app = FastAPI()
SEEN: list[dict] = []
RATE_LIMIT_ONCE = True


def _sse(chunks):
    for chunk in chunks:
        yield f"data: {json.dumps(chunk)}\n\n"
    yield "data: [DONE]\n\n"


def _tool(name, args):
    return [{"choices": [{"delta": {"tool_calls": [{"index": 0, "id": f"call_{name}", "type": "function",
                                                     "function": {"name": name, "arguments": json.dumps(args)}}]}}]},
            {"choices": [], "usage": {"prompt_tokens": 100, "completion_tokens": 10}}]


def _text(text):
    words = re.findall(r"\S+\s*", text)
    return [{"choices": [{"delta": {"content": w}}]} for w in words] + \
           [{"choices": [], "usage": {"prompt_tokens": 120, "completion_tokens": len(words)}}]


@app.post("/v1/chat/completions")
async def completions(request: Request):
    global RATE_LIMIT_ONCE
    if RATE_LIMIT_ONCE:
        RATE_LIMIT_ONCE = False
        return JSONResponse(
            status_code=429,
            content={"error": {"message": "temporary provider rate limit"}},
            headers={"Retry-After": "0"},
        )
    body = await request.json()
    SEEN.append(body)
    assert request.headers["authorization"] == "Bearer stub-key"
    messages = body["messages"]
    last_user = max(i for i, m in enumerate(messages) if m["role"] == "user")
    user_text = messages[last_user]["content"].lower()
    tool_results = [json.loads(m["content"]) for m in messages[last_user + 1:] if m["role"] == "tool"]
    step = len(tool_results)
    system = messages[0]["content"]

    if "previous response lacked menu evidence" in user_text:
        original = " ".join(m["content"].lower() for m in messages if m["role"] == "user")
        if "retry missing menu" in original and step == 0:
            return StreamingResponse(_sse(_tool("get_menu", {"restaurant_id": "R001"})), media_type="text/event-stream")
        if "retry missing menu" in original:
            return StreamingResponse(_sse(_text("Menu retrieved.")), media_type="text/event-stream")
        return StreamingResponse(_sse(_text("These restaurants have peanut-free dishes under 1.")), media_type="text/event-stream")
    if "provider fails after search" in user_text:
        if step == 0:
            return StreamingResponse(_sse(_tool("search_restaurants", {"city": "Bengaluru"})), media_type="text/event-stream")
        return JSONResponse(status_code=503, content={"error": "temporarily unavailable"})
    if "unsupported food claim" in user_text:
        if step == 0:
            return StreamingResponse(_sse(_tool("search_restaurants", {"city": "Bengaluru"})), media_type="text/event-stream")
        return StreamingResponse(_sse(_text("These restaurants have peanut-free dishes under 1.")), media_type="text/event-stream")
    if "retry missing menu" in user_text:
        if step == 0:
            return StreamingResponse(_sse(_tool("search_restaurants", {"city": "Bengaluru"})), media_type="text/event-stream")
        if step == 1:
            return StreamingResponse(_sse(_text("Unsupported food claim.")), media_type="text/event-stream")
        return StreamingResponse(_sse(_text("Menu retrieved.")), media_type="text/event-stream")
    if user_text == "yes, place it" and step:
        return JSONResponse(status_code=400, content={"error": "provider failure after placement"})
    if "malformed tool" in user_text:
        if step == 0:
            chunk = _tool("add_to_cart", {})
            chunk[0]["choices"][0]["delta"]["tool_calls"][0]["function"]["arguments"] = "[1]"
            return StreamingResponse(_sse(chunk), media_type="text/event-stream")
        return StreamingResponse(_sse(_text("Tool arguments were invalid.")), media_type="text/event-stream")
    if "rogue" in user_text:  # tries to order without asking
        script = [
            lambda: _tool("search_restaurants", {"city": "Bengaluru"}),
            lambda: _tool("get_menu", {"restaurant_id": "R001"}),
            lambda: _tool("add_to_cart", {"dish_id": "D0001", "quantity": 1}),
            lambda: _tool("preview_order", {}),
            lambda: _tool("place_order", {"confirmation_id": tool_results[3].get("confirmation_id") or "none"}),
            lambda: _text("STUB-FINAL place_order result: " + json.dumps(tool_results[4])[:200]),
        ]
        return StreamingResponse(_sse(script[step]()), media_type="text/event-stream")
    if "invent" in user_text:  # tries a dish id it never saw
        if step == 0:
            return StreamingResponse(_sse(_tool("add_to_cart", {"dish_id": "D0777", "quantity": 1})), media_type="text/event-stream")
        return StreamingResponse(_sse(_text("STUB-FINAL " + json.dumps(tool_results[0])[:200])), media_type="text/event-stream")
    if user_text.strip() in {"yes", "yes, place it"}:
        pending = re.search(r'"confirmation_id": "([0-9a-f-]+)"', system)
        if step == 0 and pending:
            return StreamingResponse(_sse(_tool("place_order", {"confirmation_id": pending.group(1)})), media_type="text/event-stream")
        return StreamingResponse(_sse(_text("STUB-FINAL " + json.dumps(tool_results[-1] if tool_results else {})[:200])),
                                 media_type="text/event-stream")
    return StreamingResponse(_sse(_text("What would you like to eat?")), media_type="text/event-stream")
