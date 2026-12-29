import pytest

from app.services.adapters.anthropic_adapter import AnthropicAdapter
from app.services.adapters.google_adapter import GoogleAdapter
from app.services.adapters.ollama_adapter import OllamaAdapter
from app.services.adapters.openai_adapter import OpenAIAdapter


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class FakeClient:
    payload = {}
    captured = None

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, url, **kwargs):
        type(self).captured = {"url": url, **kwargs}
        return FakeResponse(type(self).payload)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("adapter_type", "module", "provider_payload", "assert_request"),
    [
        (
            OpenAIAdapter,
            "app.services.adapters.openai_adapter",
            {"choices": [{"message": {"content": "ok"}}], "usage": {"prompt_tokens": 2, "completion_tokens": 3, "total_tokens": 5}},
            lambda request: request["json"]["max_tokens"] == 123,
        ),
        (
            GoogleAdapter,
            "app.services.adapters.google_adapter",
            {"candidates": [{"content": {"parts": [{"text": "ok"}]}}], "usageMetadata": {"promptTokenCount": 2, "candidatesTokenCount": 3, "totalTokenCount": 5}},
            lambda request: request["json"]["generationConfig"]["maxOutputTokens"] == 123,
        ),
        (
            AnthropicAdapter,
            "app.services.adapters.anthropic_adapter",
            {"content": [{"type": "text", "text": "ok"}], "usage": {"input_tokens": 2, "output_tokens": 3}},
            lambda request: request["json"]["max_tokens"] == 123,
        ),
        (
            OllamaAdapter,
            "app.services.adapters.ollama_adapter",
            {"response": "ok", "prompt_eval_count": 2, "eval_count": 3},
            lambda request: request["json"]["options"]["num_predict"] == 123,
        ),
    ],
)
async def test_requested_max_tokens_reaches_provider(monkeypatch, adapter_type, module, provider_payload, assert_request):
    import importlib

    adapter_module = importlib.import_module(module)
    FakeClient.payload = provider_payload
    FakeClient.captured = None
    monkeypatch.setattr(adapter_module.httpx, "AsyncClient", FakeClient)

    adapter = adapter_type(api_key="test-key", base_url=None, extra_config={})
    await adapter.generate("test-model", "hello", timeout=5, max_tokens=123)

    assert FakeClient.captured is not None
    assert assert_request(FakeClient.captured)
