# Expert Research Analyser

An AI-powered research assistant that analyses a topic, gathers and summarises sources,
cross-checks claims and produces structured reports with citations.

This repository is a monorepo:

| Path        | What it is                                           | Stack                                        |
| ----------- | ---------------------------------------------------- | -------------------------------------------- |
| `backend/`  | REST API that runs research jobs and returns reports | Python 3.12+, FastAPI, Pydantic v2           |
| `frontend/` | Research dashboard                                   | Next.js 16 (App Router), React 19, Tailwind 4 |

> **Status:** scaffold. The backend currently uses a deterministic placeholder analyser
> (`backend/app/services/analyser.py`). A real retrieval, summarisation and fact-checking
> pipeline plugs in behind the `Analyser` protocol without changing the API.

## Quick start

### Backend

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload            # http://localhost:8000, docs at /docs
```

Settings are read from environment variables prefixed `ERA_` (see `backend/.env.example`).

By default the API returns placeholder reports. To run the real research pipeline, set
`ERA_ANALYSER=pipeline`, Anthropic credentials (`ant auth login` or `ANTHROPIC_API_KEY`) and,
for web search, `BRAVE_SEARCH_API_KEY`. See `backend/app/pipeline/README.md` for how it works.

### Dashboard

```bash
cd frontend
npm install
cp .env.example .env.local               # points the dashboard at the API
npm run dev                              # http://localhost:3000
```

## API

| Method | Path                  | Description                              |
| ------ | --------------------- | ---------------------------------------- |
| GET    | `/api/health`         | Liveness check                           |
| POST   | `/api/research`       | Start a research job (`topic`, `depth`)  |
| GET    | `/api/research`       | List jobs, newest first                  |
| GET    | `/api/research/{id}`  | Fetch one job and its report             |
| POST   | `/api/pipeline/research` | Run the pipeline on a topic plus uploaded PDF/DOCX/TXT and URLs (multipart); returns sources, passages and claims linked to passages |
| POST   | `/api/factcheck/verify` | Verify every claim in a corpus against the other sources |
| POST   | `/api/reports`        | Verify claims and build a report with numbered citations |
| GET    | `/api/reports/sample` | Report built offline from a small fictional corpus |
| POST   | `/api/reports/export?format=markdown\|html\|json` | Download a report |

Jobs are stored in memory and are lost when the server restarts.

### Fact-checking and reports

Each claim is checked against passages from *other* sources (BM25 retrieval, then a judge that
labels every passage as supporting, contradicting or neutral). Sources on the same domain or from
the same publisher count as one, so syndicated copies cannot corroborate each other. A claim is
**supported** when at least two independent sources back it and none credibly contradicts it,
**disputed** when any independent source contradicts it, and **unverified** otherwise.

Reports number citations in order of first appearance and drop any source id a writer invents.
The dashboard shows them at `/reports`, with verdict filters and Markdown, HTML, JSON and print
export.

| Variable | Default | Effect |
| -------- | ------- | ------ |
| `ANTHROPIC_API_KEY` | unset | When set, Claude judges evidence and writes report prose |
| `FACTCHECK_JUDGE` | `auto` | `claude` or `heuristic` (offline, lexical; used in tests) |
| `REPORT_WRITER` | `auto` | `claude` or `template` (offline, deterministic) |
| `FACTCHECK_MODEL`, `REPORT_MODEL` | `claude-opus-5-5` | Model used for each step |

## Development

| Task        | Backend (`backend/`)                  | Dashboard (`frontend/`) |
| ----------- | ------------------------------------- | ----------------------- |
| Lint        | `ruff check .`                        | `npm run lint`          |
| Format      | `ruff format .`                       | –                       |
| Type-check  | `mypy app tests`                      | `npm run typecheck`     |
| Test        | `pytest --cov=app`                    | `npm test`              |
| Build       | –                                     | `npm run build`         |

CI (`.github/workflows/ci.yml`) runs all of these on every pull request and on pushes to `main`.

## Project layout

```
backend/
  app/
    main.py            # FastAPI app factory, CORS, router registration
    core/config.py     # Settings (pydantic-settings, ERA_ env prefix)
    api/deps.py        # Dependency providers (override in tests)
    api/routes/        # health, research
    schemas/           # Pydantic request/response models
    services/          # Analyser protocol + stub, pipeline adapter, ResearchService
    pipeline/          # Research pipeline: plan, search/ingest, chunk/index, cited claims
  tests/
frontend/
  src/
    app/               # Next.js routes
    components/        # Dashboard, ResearchForm, ReportView
    lib/               # Typed API client and shared types
```
