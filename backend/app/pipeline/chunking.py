"""Split loaded documents into overlapping passages that keep their location."""

from __future__ import annotations

import re

from .models import Document, Passage

_PARA_SPLIT = re.compile(r"\n\s*\n")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")
_WS = re.compile(r"[ \t\r\f\v]+")


def _clean(text: str) -> str:
    text = _WS.sub(" ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _units(text: str, max_chars: int) -> list[str]:
    """Paragraphs, with over-long paragraphs broken at sentence boundaries."""
    units: list[str] = []
    for para in _PARA_SPLIT.split(text):
        para = para.strip()
        if not para:
            continue
        if len(para) <= max_chars:
            units.append(para)
            continue
        buf = ""
        for sent in _SENTENCE_SPLIT.split(para):
            while len(sent) > max_chars:  # pathological: no sentence breaks
                if buf:
                    units.append(buf)
                    buf = ""
                units.append(sent[:max_chars])
                sent = sent[max_chars:]
            if buf and len(buf) + 1 + len(sent) > max_chars:
                units.append(buf)
                buf = sent
            else:
                buf = f"{buf} {sent}".strip()
        if buf:
            units.append(buf)
    return units


def chunk_document(doc: Document, max_chars: int = 1200, overlap_chars: int = 200) -> list[Passage]:
    passages: list[Passage] = []
    for location, raw in doc.sections:
        units = _units(_clean(raw), max_chars)
        current: list[str] = []
        size = 0
        for unit in units:
            if current and size + len(unit) + 2 > max_chars:
                passages.append(_make(doc, len(passages), current, location))
                # Carry trailing units forward as overlap so a claim spanning a
                # boundary still lands whole in one passage.
                carry: list[str] = []
                carried = 0
                for u in reversed(current):
                    if carried + len(u) > overlap_chars:
                        break
                    carry.insert(0, u)
                    carried += len(u) + 2
                current, size = carry, carried
            current.append(unit)
            size += len(unit) + 2
        if current:
            passages.append(_make(doc, len(passages), current, location))
    return passages


def _make(doc: Document, n: int, units: list[str], location: str | None) -> Passage:
    return Passage(
        id=f"{doc.source.id}:p{n}",
        source_id=doc.source.id,
        text="\n\n".join(units),
        location=location,
    )
