import httpx

from app.services.adapters.base import BaseAdapter, InferenceResult


class OllamaAdapter(BaseAdapter):
    async def generate(
        self,
        model_name: str,
        prompt: str,
        timeout: int,
        attachments: list[dict] | None = None,
        max_tokens: int | None = None,
    ) -> InferenceResult:
        base = self.base_url or "http://ollama.shopno-apps.svc.cluster.local:11434"
        images = []
        for attachment in attachments or []:
            mime_type = str(attachment.get("mime_type") or "")
            data = attachment.get("data")
            if not data:
                continue
            if not mime_type.startswith("image/"):
                raise RuntimeError(f"Ollama adapter does not accept attachment type '{mime_type}'")
            images.append(data)

        payload = {"model": model_name, "prompt": prompt, "stream": False}
        if images:
            payload["images"] = images
        if max_tokens is not None:
            payload["options"] = {"num_predict": max_tokens}

        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(f"{base}/api/generate", json=payload)
            response.raise_for_status()
            data = response.json()
        prompt_tokens = int(data.get("prompt_eval_count") or 0)
        completion_tokens = int(data.get("eval_count") or 0)
        return InferenceResult(
            text=data.get("response", ""),
            tokens_used=prompt_tokens + completion_tokens,
            raw=data,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )

    async def list_models(self, timeout: int = 10) -> list[dict] | None:
        base = self.base_url or "http://ollama.shopno-apps.svc.cluster.local:11434"
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.get(f"{base}/api/tags")
            response.raise_for_status()
            payload = response.json()
        return [
            {"id": item.get("name") or item.get("model"),
             "display_name": item.get("name") or item.get("model"),
             "capabilities": {"chat": True, "local": True}}
            for item in payload.get("models", [])
            if item.get("name") or item.get("model")
        ]

    async def health_check(self, timeout: int = 5) -> bool:
        base = self.base_url or "http://ollama.shopno-apps.svc.cluster.local:11434"
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.get(f"{base}/api/tags")
        return response.status_code == 200
