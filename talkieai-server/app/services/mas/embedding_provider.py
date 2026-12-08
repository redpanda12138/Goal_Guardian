"""Bounded Zhipu embedding adapter for reviewed knowledge chunks."""

import math
import os
import time
from typing import List, Optional, Sequence

import requests


_ENDPOINT = "https://open.bigmodel.cn/api/paas/v4/embeddings"


class EmbeddingError(RuntimeError):
    pass


class ZhipuEmbeddingProvider:
    def __init__(self, api_key: Optional[str] = None, session: Optional[requests.Session] = None,
                 dimensions: int = 1024, model: str = "embedding-3") -> None:
        self.api_key = api_key or os.getenv("RAG_EMBEDDING_API_KEY") or os.getenv("ZHIPU_AI_API_KEY")
        if not self.api_key:
            raise EmbeddingError("Embedding API key is not configured")
        if dimensions != 1024:
            raise ValueError("This index requires 1024-dimensional embeddings")
        if model != "embedding-3":
            raise ValueError("This index requires embedding-3")
        self.dimensions = dimensions
        self.model = model
        self.session = session or requests.Session()

    def embed_batch(self, texts: Sequence[str]) -> List[List[float]]:
        if isinstance(texts, (str, bytes)) or not 1 <= len(texts) <= 32:
            raise ValueError("Embed between one and 32 strings per request")
        if any(not isinstance(text, str) or not text.strip() or len(text) > 4000 for text in texts):
            raise ValueError("Embedding text must be nonempty and at most 4000 characters")
        payload = {"model": self.model, "input": list(texts), "dimensions": self.dimensions}
        for attempt in range(3):
            try:
                response = self.session.post(
                    _ENDPOINT, json=payload,
                    headers={"Authorization": "Bearer " + self.api_key},
                    timeout=(5, 30),
                )
            except requests.RequestException as exc:
                if attempt == 2:
                    raise EmbeddingError("Embedding service unavailable") from exc
                time.sleep(2 ** attempt)
                continue
            if response.status_code == 429 or 500 <= response.status_code < 600:
                if attempt == 2:
                    raise EmbeddingError("Embedding service unavailable")
                time.sleep(2 ** attempt)
                continue
            if response.status_code != 200:
                raise EmbeddingError("Embedding request rejected")
            try:
                body = response.json()
                data = body["data"]
                if not isinstance(data, list) or len(data) != len(texts):
                    raise ValueError("Embedding count mismatch")
                by_index = {item["index"]: item["embedding"] for item in data}
                if len(by_index) != len(texts) or set(by_index) != set(range(len(texts))):
                    raise ValueError("Embedding indices mismatch")
                vectors = [by_index[index] for index in range(len(texts))]
                for vector in vectors:
                    if (not isinstance(vector, list) or len(vector) != self.dimensions
                            or any(isinstance(value, bool) or not isinstance(value, (int, float))
                                   or not math.isfinite(value) for value in vector)):
                        raise ValueError("Invalid embedding vector")
                return vectors
            except (KeyError, TypeError, ValueError) as exc:
                raise EmbeddingError("Embedding response is invalid") from exc
        raise EmbeddingError("Embedding service unavailable")
