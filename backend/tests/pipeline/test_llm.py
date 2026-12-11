from anthropic.types.beta import BetaCitationContentBlockLocation, BetaTextBlock, BetaThinkingBlock

from app.pipeline.llm import SourceBundle, build_documents, segments_from_content
from app.pipeline.models import Passage, Source, SourceKind


def test_documents_carry_one_block_per_passage_with_citations_on():
    src = Source(id="s", title="T", url="https://ex.org", kind=SourceKind.web)
    ps = [
        Passage(id="s:p0", source_id="s", text="alpha", location="p. 1"),
        Passage(id="s:p2", source_id="s", text="beta"),
    ]
    (doc,) = build_documents([SourceBundle(src, ps)])
    assert doc["citations"] == {"enabled": True}
    assert doc["source"]["type"] == "content"
    assert [b["text"] for b in doc["source"]["content"]] == ["[p. 1] alpha", "beta"]
    assert "URL: https://ex.org" in doc["context"]


def test_segments_parse_block_citations_and_skip_thinking():
    content = [
        BetaThinkingBlock(type="thinking", thinking="", signature="x"),
        BetaTextBlock(type="text", text="Intro. ", citations=None),
        BetaTextBlock(
            type="text",
            text="Reefs are declining.",
            citations=[
                BetaCitationContentBlockLocation(
                    type="content_block_location",
                    cited_text="Coral cover declined",
                    document_index=1,
                    document_title="T",
                    start_block_index=2,
                    end_block_index=4,
                )
            ],
        ),
    ]
    segs = segments_from_content(content)
    assert [s.text for s in segs] == ["Intro. ", "Reefs are declining."]
    assert segs[0].citations == []
    c = segs[1].citations[0]
    assert (c.document_index, c.start_block_index, c.end_block_index) == (1, 2, 4)
