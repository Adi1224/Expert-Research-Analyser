"""Fetch web pages and extract readable text, with basic SSRF protection."""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from datetime import datetime
from typing import Protocol
from urllib.parse import urljoin, urlparse

import httpx2 as httpx
from bs4 import BeautifulSoup

from ..ids import short_hash
from ..models import Document, Source, SourceKind
from .files import load_pdf

USER_AGENT = "ExpertResearchAnalyser/0.1 (+research pipeline)"
_DROP_TAGS = [
    "script",
    "style",
    "noscript",
    "nav",
    "header",
    "footer",
    "aside",
    "form",
    "svg",
    "iframe",
]
_BLOCK_TAGS = ["h1", "h2", "h3", "h4", "p", "li", "blockquote", "pre", "td", "th", "figcaption"]


class UnsafeURLError(ValueError):
    pass


async def assert_public_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise UnsafeURLError(f"Only http(s) URLs are allowed: {url}")
    loop = asyncio.get_running_loop()
    try:
        infos = await loop.getaddrinfo(parsed.hostname, parsed.port or 443, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise UnsafeURLError(f"Cannot resolve {parsed.hostname}") from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise UnsafeURLError(f"Refusing to fetch non-public address {ip} for {url}")


def html_to_document(
    html: str, url: str, kind: SourceKind, fallback_title: str | None = None
) -> Document:
    soup = BeautifulSoup(html, "html.parser")
    title = (soup.title.string or "").strip() if soup.title and soup.title.string else ""
    og_site = soup.find("meta", attrs={"property": "og:site_name"})
    publisher = og_site.get("content") if og_site else None
    published = None
    for key, value in (
        ("property", "article:published_time"),
        ("name", "date"),
        ("itemprop", "datePublished"),
    ):
        tag = soup.find("meta", attrs={key: value})
        if tag and tag.get("content"):
            try:
                published = datetime.fromisoformat(str(tag["content"]))
                break
            except ValueError:
                pass
    for tag in soup(_DROP_TAGS):
        tag.decompose()
    root = soup.find("article") or soup.find("main") or soup.body or soup
    sections: list[tuple[str | None, str]] = []
    heading: str | None = None
    buf: list[str] = []
    for el in root.find_all(_BLOCK_TAGS):
        if el.find(_BLOCK_TAGS):  # skip containers; their children are visited
            continue
        text = " ".join(el.get_text(" ", strip=True).split())
        if not text:
            continue
        if el.name in {"h1", "h2", "h3", "h4"}:
            if buf:
                sections.append((heading, "\n\n".join(buf)))
                buf = []
            heading = text[:120]
        elif len(text) > 25 or el.name in {"li", "td", "th"}:
            buf.append(text)
    if buf:
        sections.append((heading, "\n\n".join(buf)))
    source = Source(
        id=f"src_{short_hash(url)}",
        title=title or fallback_title or url,
        url=url,
        publisher=str(publisher) if publisher else urlparse(url).hostname,
        published_at=published,
        kind=kind,
    )
    return Document(source=source, sections=sections)


class Fetcher(Protocol):
    async def fetch(
        self, url: str, kind: SourceKind = SourceKind.url, title: str | None = None
    ) -> Document: ...


class PageFetcher:
    def __init__(
        self, client: httpx.AsyncClient, timeout_s: float = 15.0, max_bytes: int = 10 * 1024 * 1024
    ) -> None:
        self.client = client
        self.timeout_s = timeout_s
        self.max_bytes = max_bytes

    async def fetch(
        self, url: str, kind: SourceKind = SourceKind.url, title: str | None = None
    ) -> Document:
        # Follow redirects by hand so every hop is checked against private ranges.
        current = url
        for _ in range(5):
            await assert_public_url(current)
            async with self.client.stream(
                "GET",
                current,
                timeout=self.timeout_s,
                follow_redirects=False,
                headers={"User-Agent": USER_AGENT},
            ) as resp:
                if resp.is_redirect and "location" in resp.headers:
                    current = urljoin(current, resp.headers["location"])
                    continue
                resp.raise_for_status()
                body = bytearray()
                async for chunk in resp.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > self.max_bytes:
                        raise ValueError(f"{url} is larger than {self.max_bytes} bytes")
                ctype = resp.headers.get("content-type", "").lower()
                encoding = resp.encoding or "utf-8"
                break
        else:
            raise ValueError(f"Too many redirects for {url}")
        if "pdf" in ctype or current.lower().endswith(".pdf"):
            doc = load_pdf(bytes(body), title=title or current, url=current, kind=kind)
            doc.source.id = f"src_{short_hash(current)}"
            return doc
        if "html" not in ctype and "text" not in ctype and ctype:
            raise ValueError(f"Unsupported content type {ctype!r} at {url}")
        text = bytes(body).decode(encoding, errors="replace")
        if "html" in ctype or text.lstrip().lower().startswith(("<!doctype", "<html")):
            return html_to_document(text, current, kind, fallback_title=title)
        return Document(
            source=Source(
                id=f"src_{short_hash(current)}", title=title or current, url=current, kind=kind
            ),
            sections=[(None, text)],
        )
