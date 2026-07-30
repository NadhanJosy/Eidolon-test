from __future__ import annotations

import json

import httpx
import pytest

from app.llm.base import LLMProviderUnavailable
from app.llm.ollama import OllamaProvider


async def test_ollama_generate_uses_mocked_http() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/generate"
        assert json.loads(request.content)["options"] == {"num_predict": 1200}
        return httpx.Response(200, json={"response": "mocked ollama"})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = OllamaProvider(
        base_url="http://ollama.test",
        model="llama3.1:8b",
        timeout_seconds=5,
        client=client,
    )

    try:
        assert (await provider.generate("hello")).content == "mocked ollama"
    finally:
        await client.aclose()


async def test_ollama_stream_uses_mocked_http() -> None:
    async def handler(_: httpx.Request) -> httpx.Response:
        lines = b'{"response":"hel","done":false}\n{"response":"lo","done":true}\n'
        return httpx.Response(200, content=lines)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = OllamaProvider(
        base_url="http://ollama.test",
        model="llama3.1:8b",
        timeout_seconds=5,
        client=client,
    )

    try:
        chunks = [event.content async for event in provider.stream("hello")]
        assert chunks == ["hel", "lo"]
    finally:
        await client.aclose()


@pytest.mark.parametrize(
    ("status", "body", "failure_type"),
    (
        (401, "unauthorized", "authentication"),
        (404, "model missing", "model_unavailable"),
        (413, "context window too large", "context_overflow"),
        (429, "busy", "rate_limited"),
        (503, "offline", "provider_unavailable"),
    ),
)
async def test_ollama_normalizes_http_failures(
    status: int,
    body: str,
    failure_type: str,
) -> None:
    async def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status, text=body)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = OllamaProvider(
        base_url="http://ollama.test",
        model="llama3.1:8b",
        timeout_seconds=5,
        client=client,
    )

    try:
        with pytest.raises(LLMProviderUnavailable) as failure:
            await provider.generate("private prompt")
    finally:
        await client.aclose()

    assert failure.value.failure_type == failure_type
    assert body not in failure.value.safe_detail


async def test_ollama_health_verifies_configured_model_is_available() -> None:
    responses = (
        httpx.Response(200, json={"models": [{"name": "llama3.1:8b"}]}),
        httpx.Response(200, json={"models": [{"name": "another-model"}]}),
    )
    call = 0

    async def handler(_: httpx.Request) -> httpx.Response:
        nonlocal call
        response = responses[call]
        call += 1
        return response

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = OllamaProvider(
        base_url="http://ollama.test",
        model="llama3.1:8b",
        timeout_seconds=5,
        client=client,
    )

    try:
        available = await provider.health()
        missing = await provider.health()
    finally:
        await client.aclose()

    assert available["status"] == "ok"
    assert available["readiness"] == "reachable"
    assert missing["status"] == "degraded"
    assert missing["readiness"] == "degraded"
