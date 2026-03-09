import httpx

from app.core.config import settings


class OllamaClientError(Exception):
    pass


class OllamaClient:
    def __init__(self) -> None:
        self.base_url = settings.ollama_base_url.rstrip("/")

    async def health(self) -> bool:
        async with httpx.AsyncClient(timeout=httpx.Timeout(10.0)) as client:
            response = await client.get(f"{self.base_url}/api/tags")
            return response.status_code == 200

    async def chat(self, *, system_prompt: str, user_prompt: str) -> str:
        url = f"{self.base_url}/api/chat"
        payload = {
            "model": settings.ollama_chat_model,
            "stream": False,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }

        timeout = httpx.Timeout(
            connect=20.0,
            read=float(settings.ollama_chat_timeout_seconds),
            write=60.0,
            pool=60.0,
        )

        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(url, json=payload)

        if response.status_code >= 400:
            raise OllamaClientError(f"Ollama chat failed: {response.status_code} {response.text}")

        data = response.json()
        return data["message"]["content"]

    async def embeddings(self, text: str) -> list[float]:
        url = f"{self.base_url}/api/embeddings"
        payload = {
            "model": settings.ollama_embed_model,
            "prompt": text,
        }

        timeout = httpx.Timeout(
            connect=20.0,
            read=float(settings.ollama_embed_timeout_seconds),
            write=60.0,
            pool=60.0,
        )

        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(url, json=payload)

        if response.status_code >= 400:
            raise OllamaClientError(f"Ollama embeddings failed: {response.status_code} {response.text}")

        data = response.json()
        embedding = data.get("embedding")
        if not isinstance(embedding, list):
            raise OllamaClientError("Invalid Ollama embeddings response")
        return embedding
