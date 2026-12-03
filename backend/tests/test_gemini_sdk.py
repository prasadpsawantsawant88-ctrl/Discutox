"""Exercises GeminiBackend through the REAL google-genai SDK against a mocked Gemini REST API.

This checks request shape, response parsing, streaming and error mapping without network access.
The JSON below mimics the public REST format; it is a FIXTURE, not a live response.
"""
import json

import httpx
import pytest

from app.ai.errors import LLMError
from app.ai.gemini_client import GeminiBackend, LLMRequest

seen: list[dict] = []


def handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    body = json.loads(request.content or b"{}") if request.content else {}
    seen.append({"path": path, "body": body, "key": request.headers.get("x-goog-api-key")})
    if path.endswith("/models") and request.method == "GET":
        return httpx.Response(200, json={"models": [
            {"name": "models/gemini-2.5-flash", "displayName": "Gemini 2.5 Flash", "supportedActions": ["generateContent"],
             "inputTokenLimit": 1048576, "outputTokenLimit": 65536},
            {"name": "models/gemini-2.5-flash-lite", "supportedActions": ["generateContent"], "inputTokenLimit": 1048576},
            {"name": "models/text-embedding-004", "supportedActions": ["embedContent"]}]})
    if "gemini-quota" in path:
        return httpx.Response(429, json={"error": {"code": 429, "status": "RESOURCE_EXHAUSTED",
            "message": "You exceeded your current quota. Please retry in 21s.",
            "details": [{"@type": "type.googleapis.com/google.rpc.QuotaFailure",
                         "violations": [{"quotaId": "GenerateRequestsPerMinutePerProjectPerModel-FreeTier"}]},
                        {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "21s"}]}})
    if "gemini-badkey" in path:
        return httpx.Response(400, json={"error": {"code": 400, "status": "INVALID_ARGUMENT", "message": "API key not valid. Please pass a valid API key."}})
    if "gemini-9-gone" in path:
        return httpx.Response(404, json={"error": {"code": 404, "status": "NOT_FOUND", "message": "models/gemini-9-gone is not found"}})
    if path.endswith(":streamGenerateContent"):
        chunks = ["Hello ", "world [S1]."]
        sse = "".join("data: " + json.dumps({"candidates": [{"content": {"role": "model", "parts": [{"text": c}]}}],
                                             "usageMetadata": {"promptTokenCount": 12, "candidatesTokenCount": i + 2}}) + "\r\n\r\n"
                      for i, c in enumerate(chunks))
        return httpx.Response(200, text=sse, headers={"content-type": "text/event-stream"})
    if path.endswith(":generateContent"):
        return httpx.Response(200, json={"candidates": [{"content": {"role": "model", "parts": [{"text": '{"primary_category":"career"}'}]},
                                                         "finishReason": "STOP"}],
                                         "usageMetadata": {"promptTokenCount": 40, "candidatesTokenCount": 9, "thoughtsTokenCount": 0}})
    return httpx.Response(404, json={"error": {"code": 404, "message": "not found", "status": "NOT_FOUND"}})


@pytest.fixture
def backend():
    seen.clear()
    return GeminiBackend("AIza" + "x" * 35, http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))


async def test_list_models(backend):
    models = await backend.list_models()
    names = [m.name for m in models]
    assert "models/gemini-2.5-flash" in names
    assert models[0].input_token_limit == 1048576


async def test_generate_structured_request_shape(backend):
    req = LLMRequest(model="gemini-2.5-flash-lite", prompt="Classify", system="rules",
                     json_schema={"type": "object", "properties": {"primary_category": {"type": "string"}}},
                     max_output_tokens=200, thinking="off")
    resp = await backend.generate(req)
    assert json.loads(resp.text)["primary_category"] == "career"
    assert (resp.input_tokens, resp.output_tokens, resp.estimated) == (40, 9, False)
    body = seen[-1]["body"]
    gc = body["generationConfig"]
    assert gc["responseMimeType"] == "application/json" and gc["maxOutputTokens"] == 200
    tc = gc["thinkingConfig"]
    assert tc.get("thinkingBudget", tc.get("thinking_budget")) == 0   # proto JSON accepts either spelling
    assert body["systemInstruction"]["parts"][0]["text"] == "rules"
    assert seen[-1]["key"].startswith("AIza")


async def test_grounding_tool_requested(backend):
    await backend.generate(LLMRequest(model="gemini-2.5-flash", prompt="x", grounding=True))
    assert "googleSearch" in seen[-1]["body"]["tools"][0]


async def test_streaming(backend):
    parts, final = [], None
    async for ch in backend.stream(LLMRequest(model="gemini-2.5-flash", prompt="Answer")):
        if ch.text:
            parts.append(ch.text)
        if ch.final:
            final = ch.final
    assert "".join(parts) == "Hello world [S1]." and final.text == "Hello world [S1]."
    assert final.input_tokens == 12


async def test_sdk_errors_are_classified(backend):
    with pytest.raises(LLMError) as ei:
        await backend.generate(LLMRequest(model="gemini-quota", prompt="x"))
    assert ei.value.kind == "rate_limit" and ei.value.retry_after >= 21
    with pytest.raises(LLMError) as ei:
        await backend.generate(LLMRequest(model="gemini-badkey", prompt="x"))
    assert ei.value.kind == "auth"
    with pytest.raises(LLMError) as ei:
        await backend.generate(LLMRequest(model="gemini-9-gone", prompt="x"))
    assert ei.value.kind == "unavailable"
