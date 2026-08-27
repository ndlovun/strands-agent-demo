"""Bedrock Knowledge Base memory store with relevance filtering."""

from __future__ import annotations

from typing import Any

from strands.memory import MemoryEntry, SearchOptions
from strands.vended_memory_stores import BedrockKnowledgeBaseStore


class RelevanceFilteredBedrockKnowledgeBaseStore(BedrockKnowledgeBaseStore):
    """Exclude Bedrock retrieval results below a configured relevance score."""

    def __init__(self, *, min_score: float, **store_config: Any) -> None:
        if not 0.0 <= min_score <= 1.0:
            raise ValueError("min_score must be between 0.0 and 1.0")
        self._relevance_min_score = min_score
        super().__init__(**store_config)

    async def search(
        self,
        query: str,
        options: SearchOptions | None = None,
    ) -> list[MemoryEntry]:
        entries = await super().search(query, options)
        return [
            entry
            for entry in entries
            if self._relevance_score(entry) >= self._relevance_min_score
        ]

    @staticmethod
    def _relevance_score(entry: MemoryEntry) -> float:
        score = (entry.metadata or {}).get("_relevance_score", 0.0)
        if isinstance(score, bool) or not isinstance(score, (int, float)):
            return 0.0
        return float(score)
