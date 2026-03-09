from dataclasses import dataclass


@dataclass
class ChunkItem:
    chunk_index: int
    text: str
    token_estimate: int


class TextChunker:
    def __init__(self, chunk_size: int, chunk_overlap: int) -> None:
        if chunk_overlap >= chunk_size:
            raise ValueError("chunk_overlap must be less than chunk_size")
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    @staticmethod
    def estimate_tokens(text: str) -> int:
        return max(1, len(text) // 4)

    def chunk_text(self, text: str) -> list[ChunkItem]:
        stripped = text.strip()
        if not stripped:
            return []

        chunks: list[ChunkItem] = []
        start = 0
        index = 0

        while start < len(stripped):
            end = min(len(stripped), start + self.chunk_size)
            chunk_text = stripped[start:end].strip()

            if chunk_text:
                chunks.append(
                    ChunkItem(
                        chunk_index=index,
                        text=chunk_text,
                        token_estimate=self.estimate_tokens(chunk_text),
                    )
                )
                index += 1

            if end >= len(stripped):
                break

            start = max(0, end - self.chunk_overlap)

        return chunks
