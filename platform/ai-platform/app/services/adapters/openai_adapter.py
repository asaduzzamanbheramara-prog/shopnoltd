import httpx

from app.services.adapters.base import BaseAdapter, InferenceResult

DEFAULT_BASE_URL = "https://api.openai.com/v1"


class OpenAIAdapter(BaseAdapter):
    async def generate(self, model_name: str, prompt: str, timeout: int,
                       attachments: list[dict] | None = None, max_tokens: int | None = None) -> InferenceResult:
        api_key = self.require_api_key("OpenAI-compatible")
        base = self.base_url or DEFAULT_BASE_URL
        headers = {"Authorization": f"Bearer {api_key}"}
        content = [{"type": "text", "text": prompt}]
        for attachment in attachments or []:
            mime_type = str(attachment.get("mime_type") or "")
            data = attachment.get("data")
            if not data:
                continue
            if not mime_type.startswith("image/"):
                raise RuntimeError(f"OpenAI-compatible adapter does not accept attachment type '{mime_type}'")
            content.append({"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{data}"}})
        payload = {"model": model_name, "messages": [{"role": "user", "content": content}]}
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(f"{base}/chat/completions", headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()
        usage = data.get("usage") or {}
        prompt_tokens = int(usage.get("prompt_tokens") or 0)
        completion_tokens = int(usage.get("completion_tokens") or 0)
        text = data["choices"][0]["message"]["content"]
        return InferenceResult(text=text, tokens_used=prompt_tokens + completion_tokens,
                               raw=data, prompt_tokens=prompt_tokens, completion_tokens=completion_tokens)

    async def list_models(self, timeout: int = 10) -> list[dict] | None:
        api_key = self.require_api_key("OpenAI-compatible")
        base = self.base_url or DEFAULT_BASE_URL
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.get(f"{base}/models", headers={"Authorization": f"Bearer {api_key}"})
            response.raise_for_status()
            payload = response.json()
        return [{"id": item.get("id"), "display_name": item.get("name") or item.get("id"),
                 "context_window": item.get("context_length"), "pricing": item.get("pricing"),
                 "capabilities": item.get("capabilities") or {}}
                for item in payload.get("data", []) if item.get("id")]

    async def health_check(self, timeout: int = 5) -> bool:
        api_key = self.require_api_key("OpenAI-compatible")
        base = self.base_url or DEFAULT_BASE_URL
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.get(f"{base}/models", headers={"Authorization": f"Bearer {api_key}"})
        return response.status_code == 200
