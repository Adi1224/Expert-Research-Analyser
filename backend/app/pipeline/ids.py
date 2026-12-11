from __future__ import annotations

import hashlib


def short_hash(*parts: str | bytes, length: int = 10) -> str:
    h = hashlib.sha256()
    for p in parts:
        h.update(p if isinstance(p, bytes) else p.encode("utf-8"))
        h.update(b"\x00")
    return h.hexdigest()[:length]
