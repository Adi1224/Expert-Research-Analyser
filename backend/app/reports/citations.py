"""Numbered citations, assigned in order of first appearance.

Writers cite with `[[S:source_id]]` markers (several ids may share one marker,
comma-separated). `CitationRegistry.resolve` swaps markers for `[n]`, numbering
sources the first time they are cited, and silently drops ids that are not in the
corpus so a writer cannot invent a reference.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from app.factcheck.models import Source

from .models import Reference

MARKER = re.compile(r"\s?\[\[S:([^\]]+)\]\]")


class CitationRegistry:
    def __init__(self, sources: Iterable[Source]) -> None:
        self._sources = {s.id: s for s in sources}
        self._numbers: dict[str, int] = {}

    def number(self, source_id: str) -> int | None:
        if source_id not in self._sources:
            return None
        if source_id not in self._numbers:
            self._numbers[source_id] = len(self._numbers) + 1
        return self._numbers[source_id]

    def numbers(self, source_ids: Iterable[str]) -> list[int]:
        out: list[int] = []
        for sid in source_ids:
            n = self.number(sid)
            if n is not None and n not in out:
                out.append(n)
        return out

    def resolve(self, text: str) -> str:
        def repl(m: re.Match[str]) -> str:
            nums = self.numbers(s.strip() for s in m.group(1).split(","))
            return "".join(f"[{n}]" for n in sorted(nums))

        return MARKER.sub(repl, text)

    def references(self) -> list[Reference]:
        refs = []
        for sid, n in sorted(self._numbers.items(), key=lambda kv: kv[1]):
            s = self._sources[sid]
            refs.append(
                Reference(
                    number=n,
                    source_id=sid,
                    title=s.title,
                    url=s.url,
                    publisher=s.publisher,
                    author=s.author,
                    published_at=s.published_at,
                    accessed_at=s.accessed_at,
                    kind=s.kind,
                    formatted=format_reference(s),
                )
            )
        return refs


def format_reference(s: Source) -> str:
    """A compact APA-like reference line."""
    who = s.author or s.publisher
    year = f"({s.published_at.year})" if s.published_at else "(n.d.)"
    parts = [f"{who} {year}." if who else f"{year}.", f"{s.title}."]
    if s.publisher and s.author:
        parts.append(f"{s.publisher}.")
    if s.url:
        parts.append(s.url)
    if s.accessed_at:
        parts.append(f"(accessed {s.accessed_at.isoformat()})")
    return " ".join(parts)
