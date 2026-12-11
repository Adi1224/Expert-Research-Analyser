"""Okapi BM25 over the corpus passages, used to find candidate evidence for a claim.

Kept in-process and dependency-free so verification works on any corpus the pipeline
hands over. If the pipeline exposes a vector index later, implement `PassageRetriever`
on top of it and pass it to `ClaimVerifier`.
"""

from __future__ import annotations

import math
from collections import Counter
from typing import Protocol

from .models import Passage
from .text import tokenize


class PassageRetriever(Protocol):
    def search(
        self, query: str, k: int, exclude_source_ids: set[str] | None = None
    ) -> list[Passage]: ...


class BM25Retriever:
    def __init__(self, passages: list[Passage], k1: float = 1.5, b: float = 0.75) -> None:
        self._passages = passages
        self._docs = [Counter(tokenize(p.text)) for p in passages]
        self._lengths = [sum(d.values()) for d in self._docs]
        self._avg_len = (sum(self._lengths) / len(self._lengths)) if passages else 0.0
        df: Counter[str] = Counter()
        for doc in self._docs:
            df.update(doc.keys())
        n = len(passages)
        self._idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self._k1, self._b = k1, b

    def score(self, query: str) -> list[float]:
        terms = set(tokenize(query))
        scores = []
        for doc, length in zip(self._docs, self._lengths, strict=True):
            s = 0.0
            norm = self._k1 * (1 - self._b + self._b * length / (self._avg_len or 1))
            for t in terms:
                f = doc.get(t)
                if f:
                    s += self._idf[t] * f * (self._k1 + 1) / (f + norm)
            scores.append(s)
        return scores

    def search(
        self, query: str, k: int, exclude_source_ids: set[str] | None = None
    ) -> list[Passage]:
        exclude = exclude_source_ids or set()
        ranked = sorted(
            (
                (s, i)
                for i, s in enumerate(self.score(query))
                if s > 0 and self._passages[i].source_id not in exclude
            ),
            key=lambda x: (-x[0], x[1]),
        )
        return [self._passages[i] for _, i in ranked[:k]]
