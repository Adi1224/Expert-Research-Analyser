# Research pipeline

`topic -> plan sub-questions -> Brave web search + uploaded PDF/DOCX/TXT + user URLs -> chunk + BM25 index -> Claude answers with native citations -> claims linked to passages -> cited executive summary`

## How claims stay linked to sources

Each source is sent to Claude as a custom-content `document` whose content blocks are our passages, with `citations` enabled. Claude's citations come back as `(document_index, start_block_index, end_block_index)`, which map one-to-one onto passage ids. Every cited text block becomes a `Claim` with the exact `passage_ids` (and quoted `cited_text`) it rests on. Uncited text is kept in the prose but is never turned into a claim.

## Modules

| Module | Role |
| --- | --- |
| `models.py` | `Source`, `Passage`, `Claim`, `SubQuestion`, `ResearchResult` (contract shared with fact-checking/reports) |
| `ingest/files.py` | PDF (per page), DOCX (per heading, plus tables), TXT/MD loaders |
| `ingest/web.py` | Page fetcher: readable-text extraction, PDF links, size cap, redirect-by-hand SSRF guard |
| `search.py` | `SearchProvider` protocol and `BraveSearch` |
| `chunking.py` | Paragraph/sentence-aware chunks with overlap that keep page/section location |
| `index.py` | In-memory BM25 `Retriever` (swappable for a vector index) |
| `llm.py` | `ClaudeLLM`: structured-output planner and cited answer/summary calls (`claude-opus-5-5`, server-side refusal fallback on) |
| `pipeline.py` | `ResearchPipeline.run()` orchestration, concurrency, partial-failure warnings |
| `api.py` | `POST /pipeline/research` (multipart: `topic`, `urls[]`, `files[]`, `web_search`) |

If a search result page cannot be fetched, its Brave snippets are kept as a `search snippet` passage so the result is still citable. A failed sub-question, URL or search adds a warning instead of failing the run.

## Configuration

| Variable | Default |
| --- | --- |
| `ANTHROPIC_API_KEY` (or `ant auth login`) | required |
| `BRAVE_SEARCH_API_KEY` | unset = uploads and URLs only, with a warning |
| `RESEARCH_MODEL` | `claude-opus-5-5` |
| `RESEARCH_MAX_SUB_QUESTIONS` | 5 |
| `RESEARCH_RESULTS_PER_QUERY` / `RESEARCH_MAX_WEB_PAGES` | 5 / 20 |
| `RESEARCH_PASSAGES_PER_QUESTION` | 12 |
| `RESEARCH_CHUNK_CHARS` / `RESEARCH_CHUNK_OVERLAP_CHARS` | 1200 / 200 |
| `RESEARCH_CONCURRENCY` | 4 |

## Tests

`pip install -e ".[dev]" && pytest` runs offline: Claude, Brave and page fetching are faked.
