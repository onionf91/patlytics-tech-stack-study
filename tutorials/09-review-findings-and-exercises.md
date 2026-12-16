# 09 · Review findings and exercises

Reading code critically teaches more than reading it approvingly. This chapter lists what I would raise if farfalle were a pull request, each tied to a concept from the earlier chapters, and then turns the findings into exercises. The last exercise applies the stack to a patent use case.

Farfalle is a good teaching example because of these flaws. Its author describes part of it as an experiment, and none of this is a criticism of a project that was built as a demo.

## Review findings

Severity is my judgment of the impact if this code served real users.

### Backend

| # | Finding | Where | Severity | Concept |
|---|---|---|---|---|
| B1 | Blocking calls run on the event loop: synchronous LLM calls, the synchronous SQLAlchemy session, the synchronous Redis and Tavily clients, all inside `async def` | `chat.py:40`, `related_queries.py:11`, `db/chat.py`, `search_service.py:90`, `providers/tavily.py:13` | High | Ch. 03 |
| B2 | One turn is saved in four separate transactions, so a failure leaves partial data | `db/chat.py:115-153` | Medium | Ch. 02 |
| B3 | No authentication; every caller sees every thread | `main.py:125-146` | High | Ch. 08 |
| B4 | `/history` loads every thread with every message into memory, then filters in Python | `db/chat.py:156-164` | Medium | Ch. 02, 08 |
| B5 | `get_thread` reads `message.search_results` per message, which lazy-loads one query per message (N+1) | `db/chat.py:205-212` | Low | Ch. 02 |
| B6 | A JSONB column stores a JSON-encoded string, so the database holds a string scalar that cannot be queried by field | `db/models.py:59-61`, `db/chat.py:91-95`, `215-217` | Low | Ch. 02 |
| B7 | The same double encoding in the Redis cache | `search_service.py:91`, `97` | Low | |
| B8 | CORS allows every origin with credentials | `main.py:75-82` | Medium | Ch. 01 |
| B9 | The session dependency's scope and the streaming response's lifetime do not line up | `db/engine.py:28-30`, `main.py:103`, `122` | Medium | Ch. 01 |
| B10 | Environment variables are read ad hoc in eight files; `DB_ENABLED` is parsed in two places | `main.py:127`, `utils.py:22` | Low | Ch. 08 |
| B11 | A thread that does not exist raises `ValueError`, which reaches the client as a 500 instead of a 404 | `db/chat.py:202-203` | Low | Ch. 01 |
| B12 | Context is truncated by character count, which can cut a source in half and bears no fixed relation to the model's token limit | `agent_search.py:96`, `107` | Low | Ch. 03 |
| B13 | In expert mode the context is not numbered, although the prompt asks for numbered citations | `agent_search.py:94-108` versus `chat.py:48-51` | Medium | Ch. 03 |
| B14 | No tests | whole repo | Medium | |

Notes on the less obvious ones:

**B1** is the one to understand deeply. `asyncio.create_task(generate_related_queries(...))` looks concurrent, but the function has no `await` inside, so when the loop runs it, the whole LLM call executes on the loop thread and delays the first answer chunk, for this user and every other.

**B6** works by accident of symmetry. `model_dump_json()` returns a `str`; SQLAlchemy's JSONB type then JSON-encodes that string, storing `"{\"steps\": ...}"`. Reading reverses both steps with `json.loads`. Passing `model_dump()` (a `dict`) would store a real JSON object.

**B9** needs care. The `get_session` dependency closes the session when its `with` block exits. With a streaming response, the endpoint function returns immediately and the generator uses the session afterward. When dependency cleanup runs relative to the response has changed between FastAPI releases: as I understand the release notes, 0.106 moved cleanup to before the response is sent, and 0.118 moved it back to after, for exactly this streaming case. Farfalle is locked to 0.110.3, in the window where the session is closed before the stream uses it. It still works because a closed SQLAlchemy `Session` can be used again and simply opens a new connection, but then nothing closes it deterministically. Check the release notes for the version you are on. The robust pattern is to open the session inside the generator.

**B13** means the model sees `Title: ... URL: ...` blocks with no numbers and is told to cite by number, while the frontend maps numbers onto a separately de-duplicated source list. Citations in expert mode can point at the wrong source.

### Frontend

| # | Finding | Where | Severity | Concept |
|---|---|---|---|---|
| F1 | LLM output is rendered with raw HTML enabled and no sanitizing; citation links are built by string interpolation of a URL | `components/message.tsx:21-32`, `150` | High | Ch. 05 |
| F2 | Store hooks return a new object from the selector, so consumers re-render on every store change; on Zustand 5 this is an infinite loop | `stores/index.ts:25-42` | Medium | Ch. 06 |
| F3 | Fetched thread data is copied into Zustand in an effect, giving two copies | `components/chat-panel.tsx:85-89` | Low | Ch. 06 |
| F4 | No query invalidation after a chat completes | `hooks/chat.ts` | Low | Ch. 06 |
| F5 | `fetchChatThread` does not check `response.ok`, so an error body is treated as a thread | `hooks/threads.ts:7-10` | Medium | Ch. 06 |
| F6 | The stream's `onerror` handler is empty, so a dropped connection is silent | `hooks/chat.ts:50` | Medium | Ch. 06 |
| F7 | `steps_details` is a plain `let` in the hook body; it only works because the in-flight request keeps a closure over one render's variable | `hooks/chat.ts:75` | Low | Ch. 05 |
| F8 | Event payloads are narrowed with `as` casts instead of a discriminated union | `hooks/chat.ts:91`, `96`, `116` | Low | Ch. 07 |
| F9 | List items are keyed by array index, and one branch returns a fragment with no key | `components/messages-list.tsx:28-43` | Low | Ch. 05 |
| F10 | The generated types are committed and nothing checks they match the backend | `generated/` | Low | Ch. 07 |

**F1** is a real vulnerability class. Text from web pages flows into the prompt, the model may echo or be steered by it, and the output is rendered as HTML. Treat model output like any user input.

**F8** is a type-design point. `ChatResponseEvent` has an `event` field and a `data` union, but the generated type does not tie them together, so the code must cast. If each variant were its own type with a literal `event`, TypeScript would narrow `data` inside each `case` with no cast. Java's sealed interfaces with pattern-matching `switch` give the same guarantee.

## Exercises

Each exercise fixes a finding or extends the app. They are ordered roughly by difficulty. Work in a fork of farfalle at the pinned commit.

### Backend

| # | Exercise | Fixes | You will learn |
|---|---|---|---|
| 1 | Add a test suite with `pytest` and FastAPI's `TestClient`. Override `get_session` with a SQLite or test-container session via `app.dependency_overrides`, and replace `EveryLLM` with a fake that returns canned text. Test `/history`, `/thread/{id}`, and that `/chat` emits events in the expected order. | B14 | How DI makes FastAPI testable; the Python counterpart of `@WebMvcTest` and `@MockBean` |
| 2 | Return 404 for a missing thread. | B11 | `HTTPException`, exception handlers |
| 3 | Make `save_turn_to_db` a single transaction. Helpers should `add` and `flush` only. | B2 | Session lifecycle, `session.begin()` |
| 4 | Store `agent_search_full_response` as a real JSON object and write an Alembic migration that converts existing rows. | B6 | Hand-written data migrations with `op.execute` |
| 5 | Add keyset pagination to `/history`, and compute title and preview in SQL so that messages are not all loaded. | B4 | `select` with subqueries or window functions, `Query(...)` validation |
| 6 | Remove the N+1 in `get_thread` with `selectinload`. Turn on `echo=True` on the engine and count the statements before and after. | B5 | Loader strategies |
| 7 | Stop blocking the event loop. Either convert the endpoints and pipeline to use async clients throughout, or wrap each blocking call in `asyncio.to_thread`. Prove it with two concurrent `curl` streams: before the fix the second stalls while the first is waiting on the LLM. | B1 | The core rule of async Python |
| 8 | Move all configuration into one `pydantic-settings` class and inject it with `Depends`. | B10 | Typed configuration, the `@ConfigurationProperties` equivalent |
| 9 | Number the sources in expert mode the same way as in basic mode, and after the stream ends, drop or flag any `[n]` with no matching source. | B13 | Citation integrity |

### Frontend

| # | Exercise | Fixes | You will learn |
|---|---|---|---|
| 10 | Fix the store hooks with `useShallow`, then upgrade to Zustand 5. Use the React DevTools profiler to compare render counts while a message streams. | F2 | Selectors and re-rendering |
| 11 | Render citations as a React component through `react-markdown`'s `components` option, and remove `rehypeRaw`. | F1 | Safe rendering of untrusted text |
| 12 | Invalidate `["chatHistory"]` when a stream ends. Add `enabled: !!threadId` to the thread query. Add the `response.ok` check. | F4, F5 | Query lifecycle |
| 13 | Rewrite the two query hooks with SWR, then put them back. Note what changed and what did not. | | TanStack Query versus SWR |
| 14 | Rewrite `messageSlice` with Redux Toolkit behind the same `useChatStore` hook, so that no component changes. | | Redux, and the value of hiding the store behind hooks |
| 15 | Convert `/history` to fetch on the server: make the page an async Server Component that calls the API and passes data to a small client list. | | The Server/Client Component boundary |
| 16 | Handle a dropped stream: show an error and a retry button. | F6 | Stream failure modes |

### Capstone: a patent infringement checker on this stack

The public take-home repositories mentioned in chapter 00 describe this task: given a patent and a company, report which of the company's products may infringe which claims, with an explanation. Build it by adapting farfalle. The mapping from what you have read is direct:

| Farfalle | Infringement checker |
|---|---|
| Question | A patent number and a company name |
| Web search | Look up the patent's claims and the company's products. Start with JSON files or two Postgres tables. |
| `SearchResult` (title, URL, content) | A claim (number, text) or a product (name, description) |
| Prompt with numbered sources | Prompt with numbered claims and one product at a time |
| Streamed Markdown answer | A structured result per product, streamed as each completes |
| `[n]` linking to a source | `[n]` linking to claim *n* of the patent |
| `chat_thread` and `chat_message` | A saved `analysis` with its per-product results |
| History page | Saved analyses |

Suggested steps:

1. **Schema.** Define SQLAlchemy models for `patent`, `claim`, `company`, `product`, `analysis`, and `analysis_result`. Create them with one Alembic migration and load sample data with a script.
2. **Structured output.** Define a Pydantic model for one product's verdict: likelihood (an enum), the list of relevant claim numbers, and an explanation that cites claims as `[n]`. Have the LLM fill it with `instructor`. Reject claim numbers that do not exist in the patent.
3. **Pipeline.** Write an async generator that yields a `plan` event listing the products, then one `product-result` event per product, then `stream-end` with the analysis id. Run product analyses concurrently with `asyncio.gather` and a semaphore to cap parallel LLM calls.
4. **Endpoints.** `POST /analyses` streaming SSE, `GET /analyses` paginated, `GET /analyses/{id}`. Type every response.
5. **Contract.** Generate TypeScript types from `/openapi.json`.
6. **Frontend.** A form page, a results page that fills in product cards as events arrive, and a saved-analyses page. Keep form inputs and the in-progress analysis in Zustand, and saved analyses in TanStack Query or SWR. Style with Tailwind and render claim citations as components.
7. **Hardening.** Apply the findings above from the start: `def` endpoints or async clients, one transaction per save, server-validated citations, sanitized rendering, tests.

An implementation of these steps is in [`capstone/`](../capstone/README.md). Try the steps yourself before reading it.

A reasonable definition of done: two analyses can run at once without one stalling the other, a saved analysis reopens identically to how it streamed, and every claim reference in the output resolves to a real claim.

## What to be able to explain

If you can answer these without notes, you have covered the stack in the job description.

**Backend**

1. What decides whether a FastAPI parameter comes from the path, the query string, or the body?
2. How does `Depends` differ from Spring's dependency injection in scope and lifetime?
3. When should an endpoint be `def` and when `async def`? What goes wrong if you choose `async def` and call a blocking library?
4. Where is the transaction boundary in SQLAlchemy code, given there is no `@Transactional`?
5. How does Alembic know the order of migrations, and what does autogenerate miss?
6. What is structured output, and what does Pydantic contribute to it?
7. Why is SSE a good fit for LLM responses, and why must errors be sent as events?

**Frontend**

8. What is the difference between a Server Component and a Client Component, and what does `"use client"` mark?
9. Why must Tailwind class names appear as complete strings?
10. What is the difference between client state and server state? Give one example of each from farfalle.
11. Why does a Zustand selector that returns a new object cause extra renders?
12. What do `queryKey`, `staleTime`, and invalidation do in TanStack Query? What are the SWR counterparts?
13. How would the Zustand slice look in Redux Toolkit, and when would you prefer Redux?

**Across the stack**

14. How does a field renamed in a Pydantic model become a compile error in the frontend?
15. How does a `[2]` in the model's output become a link to the right source, and what can go wrong?
