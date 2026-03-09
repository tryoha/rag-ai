from abc import ABC, abstractmethod

from app.services.ollama_client import OllamaClient


class EmbeddingProvider(ABC):
    @abstractmethod
    async def embed_text(self, text: str) -> list[float]:
        raise NotImplementedError

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [await self.embed_text(text) for text in texts]


class OllamaEmbeddingProvider(EmbeddingProvider):
    def __init__(self, client: OllamaClient) -> None:
        self.client = client

    async def embed_text(self, text: str) -> list[float]:
        return await self.client.embeddings(text=text)
