"""In-memory BM25 index over passages.

Keyword retrieval is deterministic, needs no embedding service, and works well
for picking candidate passages that Claude then reads in full. The `Retriever`
protocol leaves room for a vector index later.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Protocol

from .models import Passage

_TOKEN = re.compile(r"[a-z0-9]+")
_STOP = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "has",
        "have",
        "in",
        "is",
        "it",
        "its",
        "of",
        "on",
        "or",
        "that",
        "the",
        "to",
        "was",
        "were",
        "will",
        "with",
        "what",
        "which",
        "who",
        "how",
        "why",
        "when",
        "this",
        "these",
        "those",
        "does",
        "do",
        "did",
        "can",
    }
)


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if t not in _STOP and len(t) > 1]


class Retriever(Protocol):
    def add(self, passages: list[Passage]) -> None: ...
    def search(self, query: str, k: int) -> list[tuple[Passage, float]]: ...


class BM25Index:
    def __init__(self, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1, self.b = k1, b
        self._passages: list[Passage] = []
        self._tfs: list[Counter[str]] = []
        self._lens: list[int] = []
        self._df: Counter[str] = Counter()
        self._ids: set[str] = set()

    def __len__(self) -> int:
        return len(self._passages)

    def add(self, passages: list[Passage]) -> None:
        for p in passages:
            if p.id in self._ids:
                continue
            tokens = tokenize(p.text)
            tf = Counter(tokens)
            self._ids.add(p.id)
            self._passages.append(p)
            self._tfs.append(tf)
            self._lens.append(len(tokens))
            self._df.update(tf.keys())

    def search(self, query: str, k: int) -> list[tuple[Passage, float]]:
        n = len(self._passages)
        if n == 0:
            return []
        avg = sum(self._lens) / n or 1.0
        q = set(tokenize(query))
        scored: list[tuple[float, int]] = []
        for i, tf in enumerate(self._tfs):
            score = 0.0
            for term in q:
                f = tf.get(term)
                if not f:
                    continue
                idf = math.log(1 + (n - self._df[term] + 0.5) / (self._df[term] + 0.5))
                score += (
                    idf
                    * f
                    * (self.k1 + 1)
                    / (f + self.k1 * (1 - self.b + self.b * self._lens[i] / avg))
                )
            if score > 0:
                scored.append((score, i))
        scored.sort(key=lambda s: (-s[0], s[1]))
        return [(self._passages[i], s) for s, i in scored[:k]]
