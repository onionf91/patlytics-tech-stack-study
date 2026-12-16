# 00 · Overview: the case study and how to read it

This series teaches the stack named in the Patlytics Full Stack Software Engineer job description by reading real, public code. It is written for someone who knows Spring and the Java ecosystem well and is new to Python/FastAPI and React/Next.js.

## The stack we need to cover

| Side | Named in the job description |
|---|---|
| Backend | Python, FastAPI, SQL, an LLM inference pipeline |
| Frontend | TypeScript, React with Next.js, TailwindCSS, Redux or Zustand, TanStack Query or SWR |

## How the examples were chosen

I searched public GitHub repositories for projects that combine FastAPI, Next.js, and an LLM, then checked each candidate's dependency files (`pyproject.toml`, `requirements*.txt`, `package.json`) rather than trusting the README.

| Candidate | FastAPI | SQL (ORM + migrations) | LLM | Next.js + Tailwind | Client state | Server state | Size | Verdict |
|---|---|---|---|---|---|---|---|---|
| [rashadphz/farfalle](https://github.com/rashadphz/farfalle) | yes | SQLAlchemy 2 + Alembic, Postgres | LiteLLM, LlamaIndex, instructor | yes | Zustand | TanStack Query | ~9k lines | **Primary case study** |
| [onyx-dot-app/onyx](https://github.com/onyx-dot-app/onyx) | yes | SQLAlchemy 2 + Alembic, Postgres | LiteLLM | yes | Zustand | SWR | ~12k files | **Production-scale contrast** |
| run-llama/sec-insights | yes | SQLAlchemy + Alembic + pgvector | LlamaIndex | yes | none | none | small | Missing both state libraries |
| vintasoftware/nextjs-fastapi-template | yes | SQLAlchemy + Alembic | none | yes | none | none | small | No LLM, no state libraries |
| fastapi/full-stack-fastapi-template | yes | SQLModel | none | React + Vite, not Next.js | none | TanStack Query | medium | Not Next.js, no LLM |
| Public "Patlytics take-home" repos (2024) | one of them | mostly none | OpenAI | some | none | none | tiny | Useful only for the use case |

Two things decided it:

- **Farfalle fits in your head.** It is an open-source "answer engine": you ask a question, it searches the web, and an LLM writes an answer with numbered citations back to the sources. That is the same product shape the job description describes ("citation-backed insights"), with web pages standing in for patents. Every layer of the stack is present, and the whole thing is small enough to read end to end.
- **Onyx shows what the same stack looks like at scale.** It is an actively developed enterprise AI search product. It covers SWR (the alternative to TanStack Query), permissions, multi-tenancy, and connection pooling, which farfalle skips.

Neither project uses **Redux**. Chapter 05 explains Redux by comparing it to the Zustand code you will have just read.

### About the Patlytics-related repositories

Searching GitHub for "patlytics" turns up about a dozen small personal repositories that look like interview take-home assignments from late 2024. They implement a **patent infringement checker**: given a patent and a company, use an LLM to judge which of the company's products may infringe which claims. None of them covers the stack well (most use Flask or Express, and none uses a state or data-fetching library), so they are not used as code examples. The use case is used in chapter 08 as the capstone exercise.

## Pinned versions

All file references point at these commits, so line numbers stay valid.

| Repo | Commit | Date | License |
|---|---|---|---|
| farfalle | [`a9dd493`](https://github.com/rashadphz/farfalle/tree/a9dd4939d21f4da6bb3ef7de138caba0f2ffab13) | 2024-09-27 | Apache-2.0 |
| onyx | [`0b5fcc7`](https://github.com/onyx-dot-app/onyx/tree/0b5fcc7f1e2829b26b52879d5c10b4ac64baaa7e) | 2026-12-16 | MIT outside the `ee/` directories |

Farfalle has not been updated since September 2024. Its library versions are a little old (Next.js 14, Zustand 4, FastAPI 0.110), and the chapters call out where current versions behave differently. Only Onyx files outside `ee/` are quoted.

These tutorials are based on reading the source. I did not run either project.

## What farfalle does

```mermaid
flowchart LR
    subgraph Browser
        UI[Next.js app<br/>React + Tailwind]
        Z[(Zustand store<br/>messages, model, mode)]
        Q[(TanStack Query cache<br/>history, threads)]
    end
    subgraph Backend
        API[FastAPI<br/>/chat, /history, /thread/id]
        PIPE[LLM pipeline<br/>search → prompt → stream]
    end
    PG[(Postgres<br/>SQLAlchemy + Alembic)]
    SEARCH[Search provider<br/>SearXNG, Tavily, Serper, Bing]
    LLM[LLM provider<br/>via LiteLLM]
    REDIS[(Redis<br/>cache + rate limit)]

    UI <--> Z
    UI <--> Q
    UI -- "POST /chat (SSE stream)" --> API
    Q -- "GET /history, /thread/id" --> API
    API --> PIPE
    PIPE --> SEARCH
    PIPE --> LLM
    PIPE --> PG
    PIPE -.-> REDIS
```

One user turn works like this:

1. The browser posts the question to `/chat` and keeps the connection open.
2. The backend searches the web and sends the results down the open connection.
3. It builds a prompt from the results, asks the LLM, and forwards each chunk of the answer as it arrives.
4. It asks the LLM for three follow-up questions, saves the turn to Postgres, and closes the stream.
5. The browser renders the answer as it grows and turns each `[1]`, `[2]` into a link to the matching source.

## Where each technology lives in farfalle

| Technology | Files to open first |
|---|---|
| FastAPI | `src/backend/main.py`, `src/backend/schemas.py` |
| SQLAlchemy | `src/backend/db/models.py`, `src/backend/db/chat.py`, `src/backend/db/engine.py` |
| Alembic | `src/backend/alembic/env.py`, `src/backend/alembic/versions/` |
| LLM pipeline | `src/backend/chat.py`, `src/backend/agent_search.py`, `src/backend/llm/base.py`, `src/backend/prompts.py` |
| Next.js | `src/frontend/src/app/` |
| Tailwind | `src/frontend/tailwind.config.ts`, `src/frontend/src/app/globals.css`, `src/frontend/src/components/ui/button.tsx` |
| Zustand | `src/frontend/src/stores/` |
| TanStack Query | `src/frontend/src/hooks/`, `src/frontend/src/providers.tsx` |
| The typed contract between both sides | `src/frontend/generated/types.gen.ts` |

## Spring-to-this-stack cheat sheet

Each row is explained properly in the chapter listed.

| You know | Here it is | Chapter |
|---|---|---|
| Spring Boot + embedded Tomcat/Netty | FastAPI app + Uvicorn | 01 |
| `@RestController`, `@PostMapping` | `@app.post(...)` on a plain function | 01 |
| `@RequestBody @Valid` DTO, Jackson, Bean Validation | Pydantic `BaseModel` | 01 |
| Constructor injection, request-scoped beans | `Depends(...)` | 01 |
| springdoc-openapi | Built in, served at `/openapi.json` | 01 |
| Maven/Gradle | Poetry (`pyproject.toml`, `poetry.lock`) | 01 |
| JPA entities, Hibernate `Session` | SQLAlchemy mapped classes and `Session` | 02 |
| Spring Data repositories | Hand-written query functions | 02 |
| `@Transactional` | Explicit `session.commit()` | 02 |
| Flyway or Liquibase | Alembic | 02 |
| WebFlux `Flux<T>`, `SseEmitter` | Async generators, `EventSourceResponse` | 03 |
| Spring AI `ChatClient` | LiteLLM plus `instructor` | 03 |
| Thymeleaf layouts, server-side rendering | Next.js layouts and Server Components | 04 |
| Component CSS, Bootstrap | Tailwind utility classes | 04 |
| A singleton bean holding observable state | Zustand store | 05 |
| `@Cacheable` plus retry on a remote call | TanStack Query or SWR | 05 |

## Reading order

| Chapter | Topic |
|---|---|
| [01](01-fastapi-for-spring-developers.md) | FastAPI through a Spring lens |
| [02](02-sqlalchemy-and-alembic.md) | SQLAlchemy and Alembic versus JPA and Flyway |
| [03](03-llm-pipeline-and-streaming.md) | The LLM pipeline, async Python, and server-sent events |
| [04](04-nextjs-react-tailwind.md) | Next.js, React, and Tailwind |
| [05](05-state-and-data-fetching.md) | Zustand, TanStack Query, and how Redux and SWR compare |
| [06](06-end-to-end-walkthrough.md) | One question traced through every layer |
| [07](07-production-scale-onyx.md) | The same stack at production scale in Onyx |
| [08](08-review-findings-and-exercises.md) | What I would flag in review, and exercises |
| [09](09-typescript-for-javascript-developers.md) | TypeScript for someone who knows JavaScript, with Solidity and Java comparisons. Read it before chapter 04 if TypeScript is new to you. |

To follow along, clone farfalle at the pinned commit and keep it open next to these chapters:

```bash
git clone https://github.com/rashadphz/farfalle.git
cd farfalle && git checkout a9dd4939d21f4da6bb3ef7de138caba0f2ffab13
```
