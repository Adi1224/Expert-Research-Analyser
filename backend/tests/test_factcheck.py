from __future__ import annotations

from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.factcheck.judges import ClaudeJudge, HeuristicJudge, PassageJudgement
from app.factcheck.models import Claim, Passage, ResearchCorpus, Source, Stance, Verdict
from app.factcheck.retrieval import BM25Retriever
from app.factcheck.router import router as factcheck_router
from app.factcheck.text import source_family
from app.factcheck.verifier import ClaimVerifier, VerifierConfig


def corpus(
    *, claims: list[Claim], passages: list[Passage], sources: list[Source]
) -> ResearchCorpus:
    return ResearchCorpus(sources=sources, passages=passages, claims=claims)


SOURCES = [
    Source(id="a", title="A", url="https://a.example/x"),
    Source(id="b", title="B", url="https://b.example/y"),
    Source(id="c", title="C", url="https://news.c.example/z"),
    Source(id="c2", title="C mirror", url="https://c.example/mirror"),
]


class ScriptedJudge:
    """Returns fixed stances per passage id, for testing the verdict rules."""

    name = "scripted"

    def __init__(self, stances: dict[str, tuple[Stance, float]]) -> None:
        self.stances = stances
        self.seen: list[str] = []

    def judge(self, claim, passages):
        self.seen = [p.id for p in passages]
        return [
            PassageJudgement(passage_id=p.id, stance=s, confidence=c)
            for p in passages
            if (sc := self.stances.get(p.id)) and (s := sc[0]) and (c := sc[1]) is not None
        ]


def _three_source_corpus() -> ResearchCorpus:
    return corpus(
        sources=SOURCES,
        passages=[
            Passage(id="pa", source_id="a", text="Solar capacity doubled in 2024."),
            Passage(
                id="pb",
                source_id="b",
                text="Solar capacity doubled in 2024 according to grid data.",
            ),
            Passage(id="pc", source_id="c", text="Solar capacity rose in 2024 but did not double."),
            Passage(
                id="pc2", source_id="c2", text="Solar capacity doubled in 2024, says the mirror."
            ),
        ],
        claims=[Claim(id="k", text="Solar capacity doubled in 2024.", passage_ids=["pa"])],
    )


def test_supported_needs_two_independent_families():
    judge = ScriptedJudge({"pa": (Stance.supports, 0.9), "pb": (Stance.supports, 0.8)})
    [r] = ClaimVerifier(_three_source_corpus(), judge=judge).verify_all()
    assert r.verdict is Verdict.supported
    assert r.independent_support_count == 2
    assert r.supporting_source_ids[0] == "a"
    assert "pa" in judge.seen  # origin passage is judged too


def test_any_credible_contradiction_disputes():
    judge = ScriptedJudge(
        {
            "pa": (Stance.supports, 0.9),
            "pb": (Stance.supports, 0.9),
            "pc": (Stance.contradicts, 0.8),
        }
    )
    [r] = ClaimVerifier(_three_source_corpus(), judge=judge).verify_all()
    assert r.verdict is Verdict.disputed
    assert r.contradicting_source_ids == ["c"]


def test_weak_contradiction_is_ignored():
    judge = ScriptedJudge({"pb": (Stance.supports, 0.9), "pc": (Stance.contradicts, 0.3)})
    [r] = ClaimVerifier(_three_source_corpus(), judge=judge).verify_all()
    assert r.verdict is Verdict.supported


def test_only_origin_source_is_unverified():
    judge = ScriptedJudge({"pa": (Stance.supports, 0.9)})
    [r] = ClaimVerifier(_three_source_corpus(), judge=judge).verify_all()
    assert r.verdict is Verdict.unverified
    assert r.independent_support_count == 1


def test_same_outlet_counts_once():
    # c and c2 share the c.example domain: support from both is one family.
    c = _three_source_corpus()
    c.claims[0].passage_ids = ["pc2"]
    judge = ScriptedJudge({"pc2": (Stance.supports, 0.9), "pc": (Stance.supports, 0.9)})
    [r] = ClaimVerifier(c, judge=judge).verify_all()
    assert r.verdict is Verdict.unverified
    assert "pc" not in judge.seen  # same family is never fetched as corroboration


def test_min_independent_sources_is_configurable():
    judge = ScriptedJudge({"pa": (Stance.supports, 0.9), "pb": (Stance.supports, 0.9)})
    cfg = VerifierConfig(min_independent_sources=3, max_workers=1)
    [r] = ClaimVerifier(_three_source_corpus(), judge=judge, config=cfg).verify_all()
    assert r.verdict is Verdict.unverified


def test_heuristic_judge_end_to_end():
    results = ClaimVerifier(_three_source_corpus(), judge=HeuristicJudge()).verify_all()
    assert results[0].verdict is Verdict.disputed  # "did not double" contradicts


def test_source_family():
    assert source_family("https://news.bbc.co.uk/a", None, "x") == "bbc.co.uk"
    assert source_family("https://www.example.com/a", None, "x") == "example.com"
    assert source_family("https://blog.example.com", None, "x") == "example.com"
    assert source_family(None, " Acme  Press ", "x") == "acme press"
    assert source_family(None, None, "x") == "source:x"


def test_bm25_ranks_and_excludes():
    ps = [
        Passage(id="1", source_id="a", text="cats and dogs"),
        Passage(id="2", source_id="b", text="solar panels on roofs"),
        Passage(id="3", source_id="c", text="solar solar energy"),
    ]
    r = BM25Retriever(ps)
    assert [p.id for p in r.search("solar energy", 5)] == ["3", "2"]
    assert [p.id for p in r.search("solar energy", 5, exclude_source_ids={"c"})] == ["2"]


def test_corpus_rejects_dangling_references():
    with pytest.raises(ValueError, match="unknown source"):
        ResearchCorpus(sources=[], passages=[Passage(id="p", source_id="nope", text="x")])
    with pytest.raises(ValueError, match="unknown passages"):
        ResearchCorpus(
            sources=SOURCES[:1], passages=[], claims=[Claim(id="c", text="x", passage_ids=["p"])]
        )


class _Block:
    def __init__(self, text: str) -> None:
        self.type, self.text = "text", text


class _Resp:
    def __init__(self, text: str, stop: str = "end_turn") -> None:
        self.content, self.stop_reason = [_Block(text)], stop


class _FakeClient:
    def __init__(self, resp: _Resp) -> None:
        self.calls: list[dict[str, Any]] = []
        outer = self

        class _Messages:
            def create(self, **kw):
                outer.calls.append(kw)
                return resp

        class _Beta:
            messages = _Messages()

        self.beta = _Beta()


def test_claude_judge_parses_and_drops_unknown_ids():
    payload = (
        '{"judgements":[{"passage_id":"pb","stance":"supports","confidence":1.4,"quote":"q","rationale":"r"},'
        '{"passage_id":"ghost","stance":"supports","confidence":0.9,"quote":"q","rationale":"r"}]}'
    )
    client = _FakeClient(_Resp(payload))
    judge = ClaudeJudge(client=client)
    c = _three_source_corpus()
    out = judge.judge(c.claims[0], c.passages)
    assert [(j.passage_id, j.confidence) for j in out] == [("pb", 1.0)]
    call = client.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert call["output_config"]["format"]["type"] == "json_schema"


@pytest.mark.parametrize("resp", [_Resp("not json"), _Resp("{}", stop="refusal")])
def test_claude_judge_fails_soft(resp):
    c = _three_source_corpus()
    assert ClaudeJudge(client=_FakeClient(resp)).judge(c.claims[0], c.passages) == []


def test_verify_endpoint(monkeypatch):
    monkeypatch.setenv("FACTCHECK_JUDGE", "heuristic")
    app = FastAPI()
    app.include_router(factcheck_router, prefix="/api")
    res = TestClient(app).post(
        "/api/factcheck/verify", json={"corpus": _three_source_corpus().model_dump(mode="json")}
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["summary"]["method"] == "heuristic"
    assert body["summary"]["total"] == 1
    assert body["results"][0]["verdict"] in {"supported", "disputed", "unverified"}


def test_verify_endpoint_rejects_bad_corpus():
    app = FastAPI()
    app.include_router(factcheck_router, prefix="/api")
    res = TestClient(app).post(
        "/api/factcheck/verify",
        json={"corpus": {"sources": [], "passages": [{"id": "p", "source_id": "x", "text": "t"}]}},
    )
    assert res.status_code == 422
