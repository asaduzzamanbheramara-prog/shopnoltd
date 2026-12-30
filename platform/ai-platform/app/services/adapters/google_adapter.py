"""Google Gemini adapter using the public Generative Language REST API."""
from __future__ import annotations

import httpx

from app.services.adapters.base import BaseAdapter, InferenceResult


class GoogleAdapter(BaseAdapter):
    def __init__(self, api_key: str | None, base_url: str | None, extra_config: dict):
        super().__init__(api_key, base_url, extra_config)
        self.base_url = (base_url or "https://generativelanguage.googleapis.com/v1beta").rstrip("/")

    async def generate(self, model_name: str, prompt: str, timeout: int,
                       attachments: list[dict] | None = None, max_tokens: int | None = None) -> InferenceResult:
        if not self.api_key:
            raise RuntimeError("Google/Gemini provider has no API key configured")
        parts = [{"text": prompt}]
        for attachment in attachments or []:
            mime_type = str(attachment.get("mime_type") or "")
            data = attachment.get("data")
            if not data:
                continue
            if not mime_type.startswith("image/"):
                raise RuntimeError(f"Gemini adapter does not accept attachment type '{mime_type}'")
            parts.append({"inline_data": {"mime_type": mime_type, "data": data}})
        payload = {"contents": [{"role": "user", "parts": parts}]}
        if max_tokens is not None:
            payload["generationConfig"] = {"maxOutputTokens": max_tokens}
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(f"{self.base_url}/models/{model_name}:generateContent",
                                         params={"key": self.api_key}, json=payload)
            response.raise_for_status()
            data = response.json()
        candidates = data.get("candidates") or []
        if not candidates:
            raise RuntimeError("Google Gemini returned no candidates")
        text = "".join(str(part.get("text", "")) for part in candidates[0].get("content", {}).get("parts", []))
        usage = data.get("usageMetadata") or {}
        prompt_tokens = int(usage.get("promptTokenCount") or 0)
        output_tokens = int(usage.get("candidatesTokenCount") or 0)
        return InferenceResult(text=text, tokens_used=prompt_tokens + output_tokens, raw=data,
                               prompt_tokens=prompt_tokens, completion_tokens=output_tokens)

    async def list_models(self, timeout: int = 10) -> list[dict] | None:
        if not self.api_key:
            raise RuntimeError("Google/Gemini provider has no API key configured")
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.get(f"{self.base_url}/models", params={"key": self.api_key})
            response.raise_for_status()
            payload = response.json()
        models = []
        for item in payload.get("models", []):
            name = str(item.get("name") or "")
            if not name:
                continue
            methods = item.get("supportedGenerationMethods") or []
            models.append({"id": name.removeprefix("models/"),
                           "display_name": item.get("displayName") or name,
                           "input_token_limit": item.get("inputTokenLimit"),
                           "output_token_limit": item.get("outputTokenLimit"),
                           "capabilities": {"chat": "generateContent" in methods,
                                            "supports_vision": "vision" in str(item).lower()}})
        return models

    async def health_check(self, timeout: int = 5) -> bool:
        if not self.api_key:
            raise RuntimeError("Google/Gemini provider has no API key configured")
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.get(f"{self.base_url}/models", params={"key": self.api_key})
        return response.status_code == 200
