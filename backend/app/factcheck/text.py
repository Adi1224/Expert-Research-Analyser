"""Small, dependency-free text helpers used by retrieval and the offline judge."""

from __future__ import annotations

import re
from urllib.parse import urlparse

_WORD = re.compile(r"[a-z0-9]+(?:[.,][0-9]+)?%?")
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?%?")

STOPWORDS = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "been",
        "being",
        "but",
        "by",
        "can",
        "could",
        "did",
        "do",
        "does",
        "for",
        "from",
        "had",
        "has",
        "have",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "may",
        "might",
        "more",
        "most",
        "of",
        "on",
        "or",
        "our",
        "over",
        "shall",
        "should",
        "so",
        "such",
        "than",
        "that",
        "the",
        "their",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "to",
        "under",
        "up",
        "was",
        "we",
        "were",
        "what",
        "when",
        "which",
        "while",
        "who",
        "will",
        "with",
        "would",
        "also",
        "about",
        "after",
        "before",
        "between",
        "during",
        "per",
        "via",
    ]
)

NEGATIONS = frozenset(
    [
        "not",
        "no",
        "never",
        "none",
        "neither",
        "nor",
        "cannot",
        "without",
        "fails",
        "failed",
        "lacks",
        "lack",
        "doesnt",
        "dont",
        "didnt",
        "isnt",
        "arent",
        "wasnt",
        "werent",
        "wont",
        "cant",
        "refuted",
        "false",
        "myth",
    ]
)


def tokenize(text: str) -> list[str]:
    text = text.lower().replace("n't", "nt").replace("\u2019", "")
    return [t for t in _WORD.findall(text) if t not in STOPWORDS]


def content_terms(text: str) -> set[str]:
    return {t for t in tokenize(text) if (t not in NEGATIONS and len(t) > 2) or t[:1].isdigit()}


def has_negation(text: str) -> bool:
    return any(t in NEGATIONS for t in tokenize(text))


def numbers(text: str) -> set[str]:
    return {n.replace(",", "") for n in _NUMBER.findall(text)}


def source_family(url: str | None, publisher: str | None, fallback: str) -> str:
    """Key used to decide whether two sources are independent of each other."""
    if url:
        host = urlparse(url if "://" in url else f"https://{url}").hostname or ""
        host = host.removeprefix("www.")
        parts = host.split(".")
        # Collapse subdomains (news.example.com and example.com are one outlet).
        if (
            len(parts) > 2
            and len(parts[-1]) == 2
            and parts[-2] in {"co", "ac", "gov", "org", "com"}
        ):
            host = ".".join(parts[-3:])
        elif len(parts) > 2:
            host = ".".join(parts[-2:])
        if host:
            return host
    if publisher:
        return re.sub(r"\s+", " ", publisher.strip().lower())
    return f"source:{fallback}"
