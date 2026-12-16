# 07 · End-to-end walkthrough: one question through every layer

The earlier chapters took the stack one layer at a time. This one follows a single user action across all of them, which is the best way to see how the libraries cooperate. It then covers the piece that holds the two halves together: the typed contract.

## Scenario

The user opens farfalle, types "What is a patent claim?", and presses Enter. Later they open the same conversation from the history page.

## Part 1: asking a question

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant C as ChatPanel<br/>(React)
    participant H as useChat<br/>(TanStack mutation)
    participant Z as Zustand store
    participant A as FastAPI /chat
    participant P as stream_qa_objects
    participant S as Search provider
    participant L as LLM (LiteLLM)
    participant D as Postgres

    U->>C: types question, Enter
    C->>H: handleSend(query)
    H->>Z: addMessage(user message)
    H->>A: POST /chat {query, history, model, thread_id, pro_search}
    A->>A: validate body (Pydantic), rate limit, open DB session
    A->>P: iterate async generator
    P-->>H: event begin-stream
    P->>L: rephrase with history (only on follow-ups)
    P->>S: search(query)
    S-->>P: results + images
    P-->>H: event search-results
    H-->>C: sources appear
    P->>L: stream(prompt with numbered sources)
    loop each chunk
        L-->>P: delta
        P-->>H: event text-chunk
        H-->>C: answer grows, [n] become links
    end
    P->>L: structured call: 3 related questions
    P-->>H: event related-queries
    P->>D: save thread, user message, assistant message, sources
    P-->>H: event final-response
    P-->>H: event stream-end {thread_id}
    H->>Z: addMessage(assistant message), setThreadId
    H->>C: URL becomes /search/{thread_id}
```

### Step by step, with the file to open

| # | What happens | Layer | File |
|---|---|---|---|
| 1 | The input component calls `sendMessage(query)` | React | `components/ask-input.tsx`, wired in `chat-panel.tsx:127` |
| 2 | `handleSend` maps stored messages to `{role, content}` history and calls the mutation | TanStack Query | `hooks/chat.ts:54-63`, `230-232` |
| 3 | The user's message is appended to the store, so it shows at once | Zustand | `hooks/chat.ts:208` |
| 4 | The request body is completed with `thread_id`, `model`, and `pro_search` read from the store | Zustand | `hooks/chat.ts:211-216` |
| 5 | `fetchEventSource` sends the POST and keeps the response open | Browser | `hooks/chat.ts:34-52` |
| 6 | FastAPI parses the body into `ChatRequest`; a bad model name fails with 422 before any code runs | FastAPI + Pydantic | `main.py:102-104`, `schemas.py:34-39` |
| 7 | The rate limiter checks the caller's IP; `Depends(get_session)` opens a session | slowapi, SQLAlchemy | `main.py:101`, `db/engine.py:28-30` |
| 8 | The endpoint returns `EventSourceResponse(generator())`; work starts as the response is written | Starlette | `main.py:122` |
| 9 | `begin-stream` is emitted; the client creates an empty streaming message and shows skeleton placeholders | Both | `chat.py:61-64`, `hooks/chat.ts:79-89` |
| 10 | The search provider is chosen from `SEARCH_PROVIDER` and queried; Redis is checked first if configured | Pipeline | `search/search_service.py:62-99` |
| 11 | `search-results` is emitted; the client stores `sources` and `images` on the streaming message | Both | `chat.py:80-86`, `hooks/chat.ts:90-94` |
| 12 | The prompt is built from numbered sources and the question | Pipeline | `chat.py:48-51`, `88-91`, `prompts.py` |
| 13 | The LLM is called in streaming mode; each delta becomes a `text-chunk` | LiteLLM | `chat.py:93-100`, `llm/base.py:49-50` |
| 14 | The client appends each chunk and re-renders; the Markdown component turns `[n]` into links | React | `hooks/chat.ts:95-96`, `components/message.tsx:125-138` |
| 15 | Related questions come from a structured LLM call | instructor + Pydantic | `related_queries.py`, `schemas.py:42-43` |
| 16 | The turn is written: thread, user message, assistant message, one row per source | SQLAlchemy | `db/chat.py:115-153` |
| 17 | `stream-end` carries the new `thread_id` | Both | `chat.py:129-132` |
| 18 | The client moves the finished message into the store, records the thread id, and rewrites the URL | Zustand | `hooks/chat.ts:115-127` |

### What each library contributed

| Library | Its part in this one request |
|---|---|
| React | Re-rendered the answer on every chunk from a single piece of state |
| Zustand | Held the conversation and settings, readable from the hook and the components alike |
| TanStack Query | Wrapped the call as a mutation |
| fetch-event-source | Made a POST request readable as an event stream |
| FastAPI | Routed, bound parameters, and injected the session |
| Pydantic | Validated the request, defined every event, and validated the LLM's structured output |
| sse-starlette | Turned an async generator into an HTTP event stream |
| LiteLLM | Hid which provider was called |
| instructor | Turned a Pydantic class into a schema the LLM must fill |
| SQLAlchemy | Mapped objects to four inserts |
| Redis | Optionally cached the search and backed the rate limit |

## Part 2: reopening the conversation

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant HP as /history page
    participant Q as TanStack Query cache
    participant A as FastAPI
    participant D as Postgres
    participant CP as /search/[slug] page
    participant Z as Zustand store

    U->>HP: opens /history
    HP->>Q: useQuery(["chatHistory"])
    Q->>A: GET /history
    A->>D: threads joined with messages
    D-->>A: rows
    A-->>Q: ChatHistoryResponse
    Q-->>HP: data → list renders
    U->>HP: clicks a conversation
    HP->>CP: Link to /search/42
    CP->>Q: useQuery(["thread", 42])
    Q->>A: GET /thread/42
    A->>D: select messages where thread = 42
    A-->>Q: ThreadResponse
    Q-->>CP: data
    CP->>Z: setThreadId(42), setMessages(...)
    Z-->>CP: messages render with sources and citations
```

| # | What happens | Layer | File |
|---|---|---|---|
| 1 | `useChatHistory` runs the query; the page shows "Loading..." until data or an error exists | TanStack Query | `hooks/history.ts`, `app/history/page.tsx:11-13` |
| 2 | The endpoint returns `ChatHistoryResponse`; the return annotation makes FastAPI validate and document it | FastAPI | `main.py:125-131` |
| 3 | Threads are loaded with their messages in one joined query, then reduced to title and preview | SQLAlchemy | `db/chat.py:156-184` |
| 4 | The preview has citation markers removed with a regular expression | Python | `db/chat.py:172-173` |
| 5 | Each item is a `<Link>`; clicking swaps the page without a reload | Next.js | `components/recent-chat.tsx:19` |
| 6 | The dynamic route reads `slug` and passes `threadId` to the same `ChatPanel` used on the home page | Next.js | `app/search/[slug]/page.tsx` |
| 7 | `useChatThread(42)` fetches, or serves from cache if this thread was opened before | TanStack Query | `hooks/threads.ts` |
| 8 | Rows are mapped to API models, including sources per message | SQLAlchemy → Pydantic | `db/chat.py:195-224` |
| 9 | An effect copies the thread into the store, and the user can continue the conversation | Zustand | `components/chat-panel.tsx:85-89` |

One component, `ChatPanel`, serves both the new-conversation page and the saved-conversation page. The only difference is whether a `threadId` prop is passed. Because saved messages have the same shape as streamed ones (`ChatMessage` with `sources`), citations render the same way in both cases.

## The contract: one schema, two languages

Every event and response in the diagrams above is typed on both sides. The types are written once, in Python, and generated for TypeScript.

```mermaid
flowchart LR
    PY["Pydantic models<br/>schemas.py"] --> FA[FastAPI]
    FA --> OA["/openapi.json"]
    OA --> GEN["@hey-api/openapi-ts<br/>(npm run generate)"]
    GEN --> TS["generated/types.gen.ts"]
    TS --> HOOKS[hooks, stores, components]
```

The generator is configured in two places:

```json
// src/frontend/package.json:10
"generate": "npx @hey-api/openapi-ts --input http://localhost:8000/openapi.json --output ./generated"
```

```ts
// src/frontend/openapi-ts.config.ts (abridged)
export default defineConfig({
  input: "http://localhost:8000/openapi.json",
  output: "generated",
  types: { enums: "typescript" },
  services: false,
});
```

The Python class:

```python
# src/backend/schemas.py:147-150
class AgentReadResultsStream(ChatObject, plugin_settings=record_all):
    event_type: StreamEvent = StreamEvent.AGENT_READ_RESULTS
    step_number: int
    results: List[SearchResult] = Field(default_factory=list)
```

The TypeScript it becomes:

```ts
// src/frontend/generated/types.gen.ts
export type AgentReadResultsStream = {
  event_type?: StreamEvent;
  step_number: number;
  results?: Array<SearchResult>;
};
```

What to take from this:

- **Fields with defaults become optional** (`results?`). That is why frontend code is full of `?? []`. A required field in Pydantic is a required field in TypeScript.
- **Enums cross over too.** `ChatModel`, `StreamEvent`, and `MessageRole` are generated, so the model dropdown and the event `switch` cannot drift from the backend without a compile error.
- **`services: false`** means only types are generated, not a client. The hooks call `fetch` themselves. Turning it on would generate typed functions per endpoint, which fits well as a TanStack Query `queryFn`.
- **The stream is typed by a trick.** OpenAPI has no good way to describe SSE events, so the `/chat` endpoint declares a return type of `Generator[ChatResponseEvent, None, None]` purely to get the event union into the schema (chapter 01).

The Spring equivalent is springdoc-openapi producing the document and openapi-generator producing a TypeScript client. The workflow and the benefit are the same: when the backend renames a field, the frontend build fails where it is used, and no one finds out in production.

A caveat about this setup: the generated files are committed, and generation needs a running backend. Nothing fails if someone changes `schemas.py` and forgets to regenerate. A CI step that regenerates and checks for a diff closes that gap.

## Running it yourself

The upstream README's quick start is:

```bash
git clone https://github.com/rashadphz/farfalle.git
cd farfalle && cp .env-template .env
# edit .env: add an LLM key, or use a local Ollama model
docker-compose -f docker-compose.dev.yaml up -d
```

That starts four containers: the FastAPI backend on port 8000, the Next.js frontend on 3000, Postgres, and a SearXNG search engine, so no search API key is required. The backend container runs `alembic upgrade head` before starting the server.

Things worth doing once it is up:

| Try this | To see |
|---|---|
| Open `http://localhost:8000/docs` | The OpenAPI UI that FastAPI generates |
| Open the browser's network tab and ask a question | The `/chat` response as an event stream, one JSON document per line |
| `curl -N -X POST localhost:8000/chat -H 'Content-Type: application/json' -d '{"query":"hello"}'` | The same stream with no frontend involved |
| Query Postgres after one question | Rows in `chat_thread`, `chat_message`, and `search_result`, and the revision in `alembic_version` |
| Look at `localStorage` in the browser's developer tools | The persisted part of the Zustand store under the key `store` |

I have not run these commands myself; they follow from the compose file and the README at the pinned commit. The project is two years old, so expect to adjust model names or pin image versions.

Next: [08 · The same stack at production scale](08-production-scale-onyx.md)
