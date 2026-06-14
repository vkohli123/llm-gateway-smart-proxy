from __future__ import annotations

import hashlib
import math
import re
from collections import Counter


_TOKEN_RE = re.compile(r"[a-zA-Z0-9_]+")


class LocalHashEmbedding:
    """
    Free local embedding fallback.

    It hashes word unigrams + bigrams into a fixed vector. This is not as strong as
    a transformer embedding model, but it is deterministic, dependency-free, and
    works well enough to prove the semantic-cache infrastructure in a portfolio demo.
    """

    def __init__(self, dimensions: int = 384):
        self.dimensions = dimensions

    def embed(self, text: str) -> list[float]:
        tokens = [t.lower() for t in _TOKEN_RE.findall(text)]
        features: list[str] = tokens[:]
        features += [f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)]

        counts = Counter(features)
        vector = [0.0] * self.dimensions
        for feature, count in counts.items():
            digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
            bucket = int.from_bytes(digest[:4], "big") % self.dimensions
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[bucket] += sign * (1.0 + math.log(count))

        norm = math.sqrt(sum(x * x for x in vector)) or 1.0
        return [x / norm for x in vector]


class SentenceTransformerEmbedding:
    def __init__(self, model_name: str = "sentence-transformers/all-MiniLM-L6-v2"):
        from sentence_transformers import SentenceTransformer

        self.model = SentenceTransformer(model_name)

    def embed(self, text: str) -> list[float]:
        vector = self.model.encode(
            text,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return vector.tolist()


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    return sum(x * y for x, y in zip(a, b))
