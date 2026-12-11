"""Export a Report as Markdown, standalone HTML or JSON."""

from __future__ import annotations

import html
import re

from .models import Finding, Report

_LABEL = {"supported": "Supported", "disputed": "Disputed", "unverified": "Unverified"}
_CITE = re.compile(r"\[(\d+)\]")


def _cites(nums: list[int]) -> str:
    return "".join(f"[{n}]" for n in nums)


def _finding_md(f: Finding) -> str:
    line = f"- **{_LABEL[f.verdict.value]}** ({f.confidence:.0%}): {f.text}"
    if f.supporting_citations:
        line += f" Supported by {_cites(f.supporting_citations)}."
    if f.contradicting_citations:
        line += f" Contradicted by {_cites(f.contradicting_citations)}."
    return line + f"\n  _{f.rationale}_"


def to_markdown(r: Report) -> str:
    out = [
        f"# {r.title}",
        "",
        f"_Topic: {r.topic} · Generated {r.generated_at:%Y-%m-%d %H:%M} UTC_",
        "",
    ]
    out += ["## Executive summary", "", r.executive_summary, ""]
    if r.key_insights:
        out += ["## Key insights", ""] + [f"- {i}" for i in r.key_insights] + [""]
    for s in r.sections:
        out += [f"## {s.heading}", "", s.body, ""]
    out += [
        "## Fact-check",
        "",
        (
            f"{r.stats.supported} supported · {r.stats.disputed} disputed · "
            f"{r.stats.unverified} unverified of {r.stats.total} claims."
        ),
        "",
    ]
    out += [_finding_md(f) for f in r.findings] + [""]
    out += ["## Methodology", "", r.methodology, ""]
    out += ["## References", ""] + [f"{ref.number}. {ref.formatted}" for ref in r.references]
    return "\n".join(out).rstrip() + "\n"


def _inline(text: str) -> str:
    """Escape, then turn [n] into links to the reference list and **x** into bold."""
    t = html.escape(text)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    return _CITE.sub(r'<sup><a class="cite" href="#ref-\1">[\1]</a></sup>', t)


def _paras(text: str) -> str:
    return "".join(f"<p>{_inline(p)}</p>" for p in text.split("\n\n") if p.strip())


_CSS = """
body{font:16px/1.6 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;color:#1f2328;
  max-width:820px;margin:40px auto;padding:0 24px}
h1{font-size:28px;line-height:1.25;margin:0 0 4px}
h2{font-size:20px;margin:32px 0 8px;border-bottom:1px solid #e5e7eb;padding-bottom:4px}
.meta{color:#6b7280;font-size:14px}
.cite{text-decoration:none;color:#2563eb}
sup{line-height:0}
.badge{display:inline-block;font-size:12px;font-weight:600;padding:1px 8px;
  border-radius:999px;margin-right:6px}
.supported{background:#dcfce7;color:#166534}
.disputed{background:#fef3c7;color:#92400e}
.unverified{background:#f3f4f6;color:#374151}
.finding{margin:10px 0;padding:10px 12px;border:1px solid #e5e7eb;border-radius:8px}
.why{color:#6b7280;font-size:14px;margin-top:4px}
ol.refs li{margin:4px 0;word-break:break-word}
@media print{body{margin:0;max-width:none}
a{color:inherit}
}
"""


def to_html(r: Report) -> str:
    e = html.escape
    parts = [
        "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>",
        f"<title>{e(r.title)}</title><style>{_CSS}</style></head><body>",
        f"<h1>{e(r.title)}</h1><div class='meta'>Topic: {e(r.topic)} · "
        f"Generated {r.generated_at:%Y-%m-%d %H:%M} UTC</div>",
        "<h2>Executive summary</h2>",
        _paras(r.executive_summary),
    ]
    if r.key_insights:
        parts.append(
            "<h2>Key insights</h2><ul>"
            + "".join(f"<li>{_inline(i)}</li>" for i in r.key_insights)
            + "</ul>"
        )
    for s in r.sections:
        parts.append(f"<h2>{e(s.heading)}</h2>{_paras(s.body)}")
    st = r.stats
    parts.append(
        f"<h2>Fact-check</h2><p>{st.supported} supported · {st.disputed} disputed · "
        f"{st.unverified} unverified of {st.total} claims.</p>"
    )
    for f in r.findings:
        extra = ""
        if f.supporting_citations:
            extra += f" Supported by {_inline(_cites(f.supporting_citations))}."
        if f.contradicting_citations:
            extra += f" Contradicted by {_inline(_cites(f.contradicting_citations))}."
        parts.append(
            f"<div class='finding'><span class='badge {f.verdict.value}'>"
            f"{_LABEL[f.verdict.value]}</span>{e(f.text)}{extra}<div class='why'>"
            f"{e(f.rationale)} Confidence {f.confidence:.0%}.</div></div>"
        )
    parts.append(f"<h2>Methodology</h2>{_paras(r.methodology)}")
    parts.append("<h2>References</h2><ol class='refs'>")
    for ref in r.references:
        text = e(ref.formatted)
        if ref.url:
            u = e(ref.url)
            text = (
                text.replace(u, f"<a href='{u}'>{u}</a>")
                if ref.url.startswith(("http://", "https://"))
                else text
            )
        parts.append(f"<li id='ref-{ref.number}' value='{ref.number}'>{text}</li>")
    parts.append("</ol></body></html>")
    return "".join(parts)


def to_json(r: Report) -> str:
    return r.model_dump_json(indent=2)
