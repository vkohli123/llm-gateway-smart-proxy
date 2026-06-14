from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from .embeddings import LocalHashEmbedding, cosine_similarity
from .storage import GatewayStore


@dataclass
class CacheHit:
    cache_id: int
    score: float
    response: dict[str, Any]
    provider: str
    model: str


class SemanticCache:
    def __init__(self, store: GatewayStore, embedder: LocalHashEmbedding, threshold: float, max_candidates: int):
        self.store = store
        self.embedder = embedder
        self.threshold = threshold
        self.max_candidates = max_candidates

    def lookup(self, prompt: str) -> CacheHit | None:
        query_vector = self.embedder.embed(prompt)
        best: CacheHit | None = None
        for row in self.store.recent_cache_entries(self.max_candidates):
            vector = json.loads(row["vector_json"])
            score = cosine_similarity(query_vector, vector)
            if score >= self.threshold and (best is None or score > best.score):
                best = CacheHit(
                    cache_id=int(row["id"]),
                    score=score,
                    response=json.loads(row["response_json"]),
                    provider=row["provider"],
                    model=row["model"],
                )
        if best:
            self.store.mark_cache_hit(best.cache_id)
        return best

    def store_response(self, prompt: str, response: dict[str, Any], provider: str, model: str) -> None:
        vector = self.embedder.embed(prompt)
        self.store.add_cache_entry(prompt, vector, response, provider, model)
