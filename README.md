# patlytics-tech-stack-study

Case-study tutorials for the full-stack technologies named in the Patlytics Full Stack Software Engineer job description, written for a developer coming from Spring and the Java ecosystem.

The tutorials teach by reading real public code, not toy snippets. Each chapter explains a part of the stack as it is used in an open-source project, compares it with the Spring equivalent, and points out where the example falls short.

## Stack covered

| Side | Technologies |
|---|---|
| Backend | Python, FastAPI, Pydantic, SQLAlchemy, Alembic, PostgreSQL, an LLM pipeline with streaming |
| Frontend | TypeScript, React, Next.js, TailwindCSS, Zustand, Redux (by comparison), TanStack Query, SWR |

## Case studies

| Project | Role | Why |
|---|---|---|
| [rashadphz/farfalle](https://github.com/rashadphz/farfalle) | Primary | A small AI answer engine with cited sources. It uses FastAPI, SQLAlchemy, Alembic, LiteLLM, Next.js, Tailwind, Zustand, and TanStack Query in about 9,000 lines. |
| [onyx-dot-app/onyx](https://github.com/onyx-dot-app/onyx) | Contrast | An enterprise AI search product on the same core stack, with SWR, auth, multi-tenancy, and background workers. |

[Chapter 00](tutorials/00-overview.md) explains how these were selected and which other candidates were ruled out.

## Chapters

| # | Chapter | Covers |
|---|---|---|
| 00 | [Overview](tutorials/00-overview.md) | Case study selection, architecture, Spring cheat sheet |
| 01 | [FastAPI for Spring developers](tutorials/01-fastapi-for-spring-developers.md) | Routing, Pydantic, `Depends`, `def` versus `async def` |
| 02 | [SQLAlchemy and Alembic](tutorials/02-sqlalchemy-and-alembic.md) | Models, queries, transactions, migrations versus JPA and Flyway |
| 03 | [The LLM pipeline and streaming](tutorials/03-llm-pipeline-and-streaming.md) | RAG with citations, structured output, async Python, SSE |
| 04 | [Next.js, React, and Tailwind](tutorials/04-nextjs-react-tailwind.md) | Components, routing, Server and Client Components, styling |
| 05 | [State and data fetching](tutorials/05-state-and-data-fetching.md) | Zustand, TanStack Query, and how Redux and SWR compare |
| 06 | [End-to-end walkthrough](tutorials/06-end-to-end-walkthrough.md) | One request through every layer; the OpenAPI-to-TypeScript contract |
| 07 | [Production scale: Onyx](tutorials/07-production-scale-onyx.md) | Auth, tenancy, pooling, Celery, server-side citations |
| 08 | [Review findings and exercises](tutorials/08-review-findings-and-exercises.md) | Code review of the example, exercises, a patent capstone |
| 09 | [TypeScript for JavaScript developers](tutorials/09-typescript-for-javascript-developers.md) | Types by shape, unions and narrowing, generics, escape hatches, runtime validation; compared with Solidity and Java. Read before 04 if TypeScript is new. |

## Capstone

[`capstone/`](capstone/) is a working implementation of the chapter 08 capstone: a patent infringement checker with a FastAPI backend and a Next.js frontend. Its [README](capstone/README.md) explains how to run it and what has and has not been verified.

## Notes

- Code excerpts are quoted from the case-study projects at pinned commits under their licenses (farfalle: Apache-2.0; Onyx: MIT for files outside its `ee/` directories). Each excerpt names its source file and lines.
- The tutorials are based on reading the source. The projects were not run as part of writing them.
- This is an independent study project and is not affiliated with Patlytics or with either case-study project.
