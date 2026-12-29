"""Google Gemini adapter using the public Generative Language REST API."""

from __future__ import annotations

import httpx

from app.services.adapters.base import BaseAdapter, InferenceResult


class GoogleAdapter(BaseAdapter):
    def __init__(self, api_key: str | None, base_url: str | None, extra_config: dict):
        super().__init__(api_key, base_url, extra_config)
        self.base_url = (base_url or "https://generativelanguage.googleapis.com/v1beta").rstrip("/")

    async def generate(
        self,
        model_name: str,
        prompt: str,
        timeout: int,
        attachments: list[dict] | None = None,
        max_tokens: int = 512,
    ) -> InferenceResult:
        if not self.api_key:
            raise RuntimeError("Google/Gemini provider has no API key configured")

        url = f"{self.base_url}/models/{model_name}:generateContent"
        parts = [{"text": prompt}]

        for attachment in attachments or []:
            mime_type = str(attachment.get("mime_type") or "")
            data = attachment.get("data")
            if not data:
                continue
            if not mime_type.startswith("image/"):
                raise RuntimeError(f"Gemini adapter does not accept attachment type '{mime_type}'")
            parts.append({
                "inline_data": {
                    "mime_type": mime_type,
                    "data": data,
                }
            })

        payload = {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"maxOutputTokens": max_tokens},
        }

        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(url, params={"key": self.api_key}, json=payload)
            response.raise_for_status()
            data = response.json()
        candidates = data.get("candidates") or []
        if not candidates:
            raise RuntimeError("Google Gemini returned no candidates")
        parts = candidates[0].get("content", {}).get("parts", [])
        text = "".join(str(part.get("text", "")) for part in parts)
        usage = data.get("usageMetadata") or {}
        # Gemini may report auxiliary tool-use prompt and reasoning/thought
        # tokens separately; include these in the billable input/output buckets.
        prompt_raw = usage.get("promptTokenCount")
        candidates_raw = usage.get("candidatesTokenCount")
        if prompt_raw is None or candidates_raw is None:
            prompt_tokens = None
            completion_tokens = None
        else:
            prompt_tokens = int(prompt_raw) + int(usage.get("toolUsePromptTokenCount") or 0)
            completion_tokens = int(candidates_raw) + int(usage.get("thoughtsTokenCount") or 0)
        total_tokens = usage.get("totalTokenCount")
        if total_tokens is None and prompt_tokens is not None and completion_tokens is not None:
            total_tokens = int(prompt_tokens) + int(completion_tokens)
        return InferenceResult(
            text=text,
            tokens_used=int(total_tokens or 0),
            raw=data,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )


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
            models.append({
                "id": name.removeprefix("models/"),
                "display_name": item.get("displayName") or name,
                "input_token_limit": item.get("inputTokenLimit"),
                "output_token_limit": item.get("outputTokenLimit"),
                "capabilities": {
                    "chat": "generateContent" in methods,
                    "supports_vision": "vision" in str(item).lower(),
                },
            })
        return models

    async def health_check(self, timeout: int = 5) -> bool:
        if not self.api_key:
            return False
        # Use the model list endpoint so provider health does not require a
        # billable generation request.
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.get(f"{self.base_url}/models", params={"key": self.api_key})
            return response.is_success
