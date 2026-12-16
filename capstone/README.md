# Capstone: patent infringement checker

The capstone exercise from [chapter 08](../tutorials/08-review-findings-and-exercises.md), built on the stack the tutorials cover. Given a patent and a company, it compares each of the company's products with the patent's claims and streams a verdict per product, with citations that link to the claims.

Every patent, company, and product in the sample data is invented. The output is a screening aid for study purposes, not legal analysis.

## What is here

| Part | Stack | Location |
|---|---|---|
| Backend | FastAPI, Pydantic, async SQLAlchemy, Alembic, instructor + LiteLLM | [`backend/`](backend/) |
| Frontend | Next.js (App Router), React, TypeScript, Tailwind, Zustand, TanStack Query | [`frontend/`](frontend/) |
| Contract | OpenAPI document exported from the backend, TypeScript types generated from it | [`openapi.json`](openapi.json) |
| Database | Postgres through Docker Compose, or SQLite with no setup | [`docker-compose.yaml`](docker-compose.yaml) |

```mermaid
flowchart LR
    UI["Next.js<br/>form, live results, history"] -- "POST /analyses (SSE)" --> API[FastAPI]
    UI -- "GET /patents, /companies, /analyses" --> API
    API --> PIPE["pipeline.py<br/>async generator"]
    PIPE -- "one call per product,<br/>capped by a semaphore" --> LLM["VerdictLLM<br/>fake or LiteLLM"]
    PIPE --> DB[(Postgres or SQLite)]
    API -. "openapi.json → schema.d.ts" .-> UI
```

## Run it

You need [uv](https://docs.astral.sh/uv/), which installs Python 3.12 for you, and a recent Node.js (this was built with Node 26). No API key is required: the default LLM provider is a keyword-overlap fake.

```bash
# 1. Backend, on http://localhost:8000 (API docs at /docs)
cd capstone/backend
cp .env.example .env
uv run alembic upgrade head
uv run python -m app.seed
uv run uvicorn app.main:app --reload

# 2. Frontend, on http://localhost:3000
cd capstone/frontend
npm install
npm run dev
```

Set `PC_FAKE_LLM_DELAY=1.5` in `backend/.env` to watch results arrive one by one.

**Postgres instead of SQLite:** run `docker compose up -d` in `capstone/`, set `PC_DATABASE_URL=postgresql+asyncpg://checker:checker@localhost:5433/checker` in `backend/.env`, then run the migration and seed steps again.

**A real model instead of the fake:** set `PC_LLM_PROVIDER=litellm`, choose `PC_LLM_MODEL` (any LiteLLM model string; the default is `anthropic/claude-sonnet-5-5`), and export that provider's API key, for example `ANTHROPIC_API_KEY`. This path is implemented but has not been run; see the status table.

## Checks

```bash
cd capstone/backend  && uv run pytest && uv run ruff check .
cd capstone/frontend && npm run typecheck && npm run lint && npm test && npm run build
```

After changing `backend/app/schemas.py` or any endpoint, regenerate the contract. A backend test fails if `openapi.json` is stale.

```bash
cd capstone/backend  && uv run python -m app.export_openapi ../openapi.json
cd capstone/frontend && npm run generate
```

## How it maps to the tutorials

| Capstone step (chapter 08) | Where |
|---|---|
| 1. Schema, one migration, sample data | `backend/app/db/models.py`, `backend/alembic/versions/`, `backend/app/seed.py` |
| 2. Structured output that rejects claims that do not exist | `ProductVerdict` in `backend/app/schemas.py`, `backend/app/llm/litellm_client.py` |
| 3. Async generator pipeline, concurrent with a cap | `backend/app/pipeline.py` |
| 4. Typed endpoints: streaming POST, paginated list, detail | `backend/app/api/` |
| 5. TypeScript types from OpenAPI | `openapi.json`, `frontend/src/lib/api/schema.d.ts` |
| 6. Form, live results, saved analyses, claim citations | `frontend/src/components/`, `frontend/src/stores/`, `frontend/src/hooks/` |
| 7. Hardening | See the next table |

The review findings from chapter 08, and what this code does about each:

| Finding in farfalle | Here |
|---|---|
| B1 Blocking calls on the event loop | Async end to end: `AsyncSession`, an async LLM client, `asyncio.as_completed`. A test runs two analyses at once and checks neither stalls the other. |
| B2 Several transactions per save | The run commits once per finished product by design, so an interrupted run keeps its progress. Helpers do not commit. |
| B4 Unbounded history query | Keyset pagination with a bounded `limit`. |
| B5 N+1 queries | `selectinload` on every relationship that is read. |
| B6 JSON stored as a string | `relevant_claims` is a JSON array column. |
| B8 Open CORS | Origins come from settings; the default is the local frontend only. |
| B9 Session scope versus stream lifetime | The generator opens and owns its session. Inputs are validated in a dependency first, so a bad id is a real 404. |
| B10 Scattered configuration | One `pydantic-settings` class in `backend/app/config.py`. |
| B11 Missing resource returns 500 | 404 with a message. |
| B13 Unverified citations | Claim numbers are validated on the server against the patent, and the model is asked again on failure. |
| B14 No tests | 24 backend tests and 7 frontend unit tests. |
| F1 Model output rendered as HTML | Citations are split into React nodes; text is never parsed as HTML. |
| F2 Object selectors without `useShallow` | `useShallow`, or selectors that return one value. |
| F3 Server state copied into the client store | Saved analyses stay in the query cache. The store holds only the run in progress. |
| F4 No invalidation | The history query is invalidated when a run settles. |
| F5 Unchecked `fetch` responses | One `ensureOk` helper used by every call. |
| F6 Silent stream failure | A stream that ends without `stream-end` or `error` shows a message. |
| F8 Casts on event payloads | Events are a discriminated union on a literal `event` field, in Python and in the generated TypeScript. |
| F10 Generated types can go stale | `openapi.json` is exported without a server and checked by a test. |

## Status

| | State |
|---|---|
| Backend tests, lint | Pass (SQLite) |
| Migration, seed, and a streamed analysis on Postgres 17 | Verified by hand |
| Frontend type-check, lint, unit tests, production build | Pass |
| Full flow in headless Chrome: run, citations, saved copy, history, 404, cancel | Verified by hand with a throwaway script that is not in the repo |
| Real LLM provider (`PC_LLM_PROVIDER=litellm`) | Written, **not run**: no API key was available |
| Authentication and per-user data | Not implemented |
| Automated browser tests, CI | Not implemented |

Known limits:

- **An analysis lives inside its HTTP request.** If the client disconnects or cancels, the run is marked failed. Analyses still marked running at startup are marked failed, which assumes one API instance. A queue with workers (chapter 07) would remove both limits.
- **The fake provider is keyword overlap.** It exists so the app and tests run offline, and its verdicts mean nothing.
- **The sample catalog is tiny.** There is no way to add patents or companies through the UI.

## Suggested next steps

1. Run a real model and compare its verdicts with the fake's. Record prompt, latency, and token use per call.
2. Add retrieval: split longer patent text into passages and select the relevant ones per product before prompting.
3. Add a Playwright suite for the flow in the status table.
4. Add authentication, and scope analyses to the user.
5. Move the run into a background worker, with the stream reading progress from the database or Redis.
