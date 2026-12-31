"""Embedding and semantic-dedup helper.

Uses FastEmbed when installed and configured; falls back to a lightweight
token-similarity approximation so the pipeline keeps working without the
downloaded model (e.g. in tests or minimal deployments).
"""

from __future__ import annotations

import logging
import math
import os
import re
from collections.abc import Sequence

from app.core.config import Settings, settings

logger = logging.getLogger(__name__)

_TOKEN_RE = re.compile(r"[a-z0-9]+")


class EmbeddingService:
    def __init__(self, config: Settings = settings) -> None:
        self.config = config
        self._model: object | None = None
        self._model_loaded = False

    def is_available(self) -> bool:
        return self._load_model() is not None

    def _load_model(self) -> object | None:
        if self._model_loaded:
            return self._model
        self._model_loaded = True
        if os.environ.get("EMBEDDING_ENABLED", "true").strip().lower() not in (
            "1",
            "true",
            "yes",
            "on",
        ):
            logger.info("Embedding model loading disabled (EMBEDDING_ENABLED=false)")
            return None
        try:
            from fastembed import TextEmbedding  # type: ignore[import-untyped]

            self._model = TextEmbedding(self.config.embedding_model)
            logger.info("Embedding model loaded: %s", self.config.embedding_model)
        except Exception as error:  # pragma: no cover - model download failures
            logger.warning(
                "FastEmbed unavailable (%s); using token-similarity fallback", error
            )
            self._model = None
        return self._model

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        model = self._load_model()
        if model is not None:
            return [list(model.embed(text)) for text in texts]
        return [self._hash_embedding(text) for text in texts]

    def embed_text(self, text: str) -> list[float]:
        return self.embed_texts([text])[0]

    def _hash_embedding(self, text: str) -> list[float]:
        """Deterministic fallback embedding for dedupe when FastEmbed is absent."""

        dim = self.config.embedding_dimension
        vector = [0.0] * dim
        tokens = _TOKEN_RE.findall(text.casefold())
        for token in tokens:
            vector[hash(token) % dim] += 1.0
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]

    @staticmethod
    def cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
        dot = sum(a * b for a, b in zip(left, right))
        left_norm = math.sqrt(sum(a * a for a in left)) or 1.0
        right_norm = math.sqrt(sum(b * b for b in right)) or 1.0
        return dot / (left_norm * right_norm)

    def similarity(self, left: str, right: str) -> float:
        return self.cosine_similarity(self.embed_text(left), self.embed_text(right))


def default_embedding_service() -> EmbeddingService:
    return EmbeddingService()
