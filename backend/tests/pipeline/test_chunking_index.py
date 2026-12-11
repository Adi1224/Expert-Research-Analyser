from app.pipeline.chunking import chunk_document
from app.pipeline.index import BM25Index
from app.pipeline.models import Document, Passage, Source, SourceKind


def _doc(sections: list[tuple[str | None, str]]) -> Document:
    return Document(source=Source(id="src_a", title="A", kind=SourceKind.text), sections=sections)


def test_chunks_respect_size_and_keep_location():
    paras = "\n\n".join(f"Paragraph {i} " + "word " * 40 for i in range(20))
    passages = chunk_document(_doc([("p. 3", paras)]), max_chars=600, overlap_chars=250)
    assert len(passages) > 3
    assert all(len(p.text) <= 600 for p in passages)
    assert all(p.location == "p. 3" for p in passages)
    assert [p.id for p in passages] == [f"src_a:p{i}" for i in range(len(passages))]
    # overlap: last paragraph of one chunk reappears at the start of the next
    assert passages[1].text.split("\n\n")[0] in passages[0].text


def test_long_paragraph_split_at_sentences():
    para = " ".join(f"Sentence number {i} is here." for i in range(200))
    passages = chunk_document(_doc([(None, para)]), max_chars=300, overlap_chars=0)
    assert all(len(p.text) <= 300 for p in passages)
    assert all(p.text.endswith(".") for p in passages)


def test_text_without_breaks_is_still_bounded():
    passages = chunk_document(_doc([(None, "x" * 5000)]), max_chars=1000, overlap_chars=0)
    assert all(len(p.text) <= 1000 for p in passages)
    assert sum(len(p.text) for p in passages) == 5000


def test_bm25_ranks_relevant_passage_first():
    idx = BM25Index()
    idx.add(
        [
            Passage(
                id="a:p0", source_id="a", text="Solar panels convert sunlight into electricity."
            ),
            Passage(id="a:p1", source_id="a", text="Wind turbines generate power from moving air."),
            Passage(id="b:p0", source_id="b", text="The history of the printing press."),
        ]
    )
    idx.add([Passage(id="a:p0", source_id="a", text="duplicate ignored")])
    assert len(idx) == 3
    results = idx.search("how do solar panels make electricity", k=2)
    assert results[0][0].id == "a:p0"
    assert idx.search("quantum chromodynamics", k=5) == []
