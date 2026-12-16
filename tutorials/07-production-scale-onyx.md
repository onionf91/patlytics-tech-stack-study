# 07 · The same stack at production scale: Onyx

Farfalle shows how the pieces connect. It does not show what they look like after years of production use by many customers. [Onyx](https://github.com/onyx-dot-app/onyx) does: it is an enterprise AI search and chat product on the same core stack, with about 12,000 tracked files and roughly 600 Alembic migrations at the pinned commit.

This chapter is a guided comparison, not a full tour. For each concern it shows what farfalle does, what Onyx does, and the Spring practice it corresponds to. All Onyx references are to commit [`0b5fcc7`](https://github.com/onyx-dot-app/onyx/tree/0b5fcc7f1e2829b26b52879d5c10b4ac64baaa7e) and to files outside the `ee/` directories, which are MIT-licensed.

## Stack comparison

| | Farfalle | Onyx |
|---|---|---|
| FastAPI | 0.110 | 0.133 |
| ORM and migrations | SQLAlchemy 2.0, Alembic, 3 migrations | SQLAlchemy 2.0, Alembic, ~600 migrations |
| LLM access | LiteLLM through LlamaIndex | LiteLLM |
| Background work | None | Celery workers with Redis |
| Auth | None | `fastapi-users`, permission checks per endpoint |
| Next.js / React / Tailwind | 14 / 18 / 3 | 16 / 19 / 4 |
| Client state | Zustand 4 | Zustand 5 |
| Server state | TanStack Query | SWR |

Versions are from `backend/requirements/default.txt` and `web/package.json`.

## Routers instead of one file

Farfalle registers three endpoints on the `app` object. Onyx groups endpoints into routers:

```python
# onyx backend/onyx/server/query_and_chat/chat_backend.py:320
router = APIRouter(prefix="/chat")
```

Each router lives in its own module and is attached in `main.py` with `application.include_router(...)` inside a `get_application()` factory. An `APIRouter` with a prefix is a `@RestController` with a class-level `@RequestMapping`.

`main.py` also defines a `lifespan` function, an async context manager that runs code before the server accepts requests and after it stops. That is where the connection pools are created. It plays the role of `ApplicationRunner` and `@PreDestroy`.

## Endpoints: authorization, validation, and `def`

```python
# onyx backend/onyx/server/query_and_chat/chat_backend.py:362-371
@router.get("/get-user-chat-sessions", tags=PUBLIC_API_TAGS)
def get_user_chat_sessions(
    user: User = Depends(require_permission(Permission.READ_CHAT)),
    db_session: Session = Depends(get_session),
    project_id: int | None = None,
    only_non_project_chats: bool = True,
    include_failed_chats: bool = False,
    page_size: int = Query(default=50, ge=1, le=100),
    before: str | None = Query(default=None),
) -> ChatSessionsResponse:
```

Compare with farfalle's `/history`, which takes no parameters and returns every thread in the database.

| Concern | Farfalle | Onyx | Spring equivalent |
|---|---|---|---|
| Who is calling | Not checked | `Depends(require_permission(...))` returns the user or rejects the request | `@PreAuthorize` |
| Data scoping | All users see all threads | Queries filter by `user.id` | Filtering by the authenticated principal |
| Pagination | None | `page_size` bounded with `ge=1, le=100`, plus a `before` cursor | `Pageable` with a max size; keyset pagination |
| Query parameters | None | `Query(default=..., ge=..., le=...)` | `@RequestParam @Min @Max` |
| Sync or async | `async def` with blocking calls | `def`, so FastAPI runs it on a worker thread | A servlet thread doing JDBC |

The last row is the fix for the event-loop problem described in chapter 03. Onyx uses a synchronous SQLAlchemy `Session`, so its endpoints are plain `def`.

`require_permission(Permission.READ_CHAT)` is a function that returns a dependency. Parameterized dependencies are how FastAPI expresses what Spring does with annotation attributes.

The cursor is worth a second look. The frontend asks for the next page with `before=<time_updated of the last item>` (chapter 05), and the backend returns rows older than that. This is **keyset pagination**: it stays fast on large tables and does not skip or repeat rows when new ones are inserted, unlike `OFFSET`.

## Database sessions: pooling and multi-tenancy

Farfalle's session dependency is three lines. Onyx's does more:

```python
# onyx backend/onyx/db/engine/sql_engine.py:562-575
def get_session() -> Generator[Session, None, None]:
    """For use w/ Depends for FastAPI endpoints.
    ..."""
    tenant_id = get_current_tenant_id()
    if tenant_id == POSTGRES_DEFAULT_SCHEMA and MULTI_TENANT:
        raise BasicAuthenticationError(detail="User must authenticate")

    if not is_valid_schema_name(tenant_id):
        raise OnyxError(OnyxErrorCode.BAD_REQUEST, "Invalid tenant ID")

    with get_session_with_current_tenant() as db_session:
        yield db_session
```

- **Schema-per-tenant.** Each customer's data lives in its own Postgres schema. The current tenant is held in a context variable (Python's `contextvars`, which is `ThreadLocal` that also works across `await`), and the session is bound to that schema. In Hibernate this is `CurrentTenantIdentifierResolver` with a schema-based `MultiTenantConnectionProvider`.
- **The tenant name is validated** before it is used as a schema name, since schema names cannot be passed as bind parameters.
- **The same dependency signature.** Endpoints still write `Depends(get_session)`. All the tenancy logic is hidden behind the one name, which is the benefit of injecting the session instead of constructing it.

The pool is configured explicitly at startup:

```python
# onyx backend/onyx/main.py:446-448
SqlEngine.init_engine(
    pool_size=POSTGRES_API_SERVER_POOL_SIZE,
    max_overflow=POSTGRES_API_SERVER_POOL_OVERFLOW,
```

| SQLAlchemy | HikariCP | Meaning |
|---|---|---|
| `pool_size` (Onyx default 40) | `minimumIdle` / base of `maximumPoolSize` | Connections kept open |
| `max_overflow` (default 10) | The rest of `maximumPoolSize` | Extra connections allowed under load |
| `pool_pre_ping` | `connectionTestQuery` / keepalive | Test a connection before handing it out |
| `pool_recycle` | `maxLifetime` | Replace connections older than this |

There is also a separate read-only engine with its own pool, which is the usual way to route reporting queries to a replica.

## Configuration

Onyx reads environment variables with `os.environ.get`, as farfalle does, but all of it is in one package, `backend/onyx/configs/`, as typed module-level constants:

```python
# onyx backend/onyx/configs/app_configs.py:680-681
POSTGRES_API_SERVER_POOL_SIZE = int(
    os.environ.get("POSTGRES_API_SERVER_POOL_SIZE") or 40
```

Code elsewhere imports the constant and never touches the environment. This is a manual `@ConfigurationProperties`: one place to see every setting and its default. Farfalle scatters `os.getenv` calls across eight files, and reads `DB_ENABLED` in two places with separate parsing.

## Background work with Celery

Farfalle does everything inside the request. That works because its only slow operation is the LLM call the user is waiting for. A document product has work no request should wait for: ingesting and indexing documents, syncing external sources, pruning deleted content.

Onyx uses **Celery**, Python's standard task queue. The API process puts a message on a Redis queue; separate worker processes take it and run the task.

```python
# onyx backend/onyx/background/celery/tasks/pruning/tasks.py:294-300 (abridged)
@shared_task(
    name=OnyxCeleryTask.CHECK_FOR_PRUNING,
    soft_time_limit=JOB_TIMEOUT,
    bind=True,
)
def check_for_pruning(self: Task, *, tenant_id: str) -> bool | None:
```

| Celery | Spring / Java |
|---|---|
| `@shared_task` function | A `@RabbitListener` / `@KafkaListener` method, or a Spring Batch job |
| Broker (Redis here) | RabbitMQ, Kafka |
| Worker process | A consumer service |
| Celery Beat (`tasks/beat_schedule.py`) | `@Scheduled`, Quartz |
| `soft_time_limit` | A job timeout |

Onyx runs several worker types (`apps/light.py`, `apps/heavy.py`, `apps/docprocessing.py`, and others), so slow indexing jobs cannot starve quick ones. This is the same reasoning as separate thread pools or separate consumer groups.

The job description mentions a "data pipeline service" beside the core backend and AI platform. A task queue with dedicated workers is the common shape for that in a Python stack.

## Citations, done carefully

Farfalle's citation handling is one regular expression on the frontend. Onyx has a dedicated backend module, [`backend/onyx/chat/citation_processor.py`](https://github.com/onyx-dot-app/onyx/blob/0b5fcc7f1e2829b26b52879d5c10b4ac64baaa7e/backend/onyx/chat/citation_processor.py), at 735 lines. Its module docstring lists what it does:

```text
- Accept citation number to SearchDoc mappings dynamically
- Process token streams from LLMs to extract citations
- Handle citations in three modes: REMOVE, KEEP_MARKERS, or HYPERLINK
- Emit CitationInfo objects for detected citations (in HYPERLINK mode)
- Track all seen citations regardless of mode
- Maintain a list of cited documents in order of first citation
```

The problems it solves are ones farfalle ignores:

| Problem | Why it happens | Farfalle | Onyx |
|---|---|---|---|
| A citation split across chunks | The model emits `[`, `1`, `]` as separate tokens | The frontend re-scans the whole text on each chunk, so it self-corrects | A stateful `process_token` method buffers until the marker is complete |
| `[1]` inside a code block | Code legitimately contains brackets and numbers | Rewritten into a link, breaking the code | A `CodeFenceTracker` class knows when the stream is inside a fence |
| A number with no matching source | The model invents `[9]` | A link with an empty `href` | Only numbers in the citation mapping are honored |
| Which sources were used | Needed for display and auditing | Not tracked | Cited documents recorded in first-citation order |

The design difference matters for a product whose value is "citation-backed": Onyx resolves citations on the server, where the mapping to documents is authoritative, and sends the client structured citation events. The client does not have to guess from text.

## Frontend state at scale

Chapter 05 already showed Onyx's narrow Zustand selectors and its SWR pagination hook. Two structural points:

- **One store, keyed by session.** `useChatSessionStore` holds a `Map` of session id to session data, plus `currentSessionId`, and caps the cache with `MAX_CACHED_SESSIONS = 10` ([`useChatSessionStore.ts:285-289`](https://github.com/onyx-dot-app/onyx/blob/0b5fcc7f1e2829b26b52879d5c10b4ac64baaa7e/web/src/app/app/stores/useChatSessionStore.ts#L285-L289)). Recently opened conversations stay in memory, so switching back to one does not start from an empty screen. Farfalle holds exactly one conversation.
- **Central fetcher and keys.** Every SWR hook uses a shared `errorHandlingFetcher` ([`web/src/lib/fetcher.ts`](https://github.com/onyx-dot-app/onyx/blob/0b5fcc7f1e2829b26b52879d5c10b4ac64baaa7e/web/src/lib/fetcher.ts)) that turns non-2xx responses into thrown errors, and keys from `swr-keys.ts`. Farfalle repeats the `fetch` and error check in each hook, and `fetchChatThread` omits the check.

Both projects keep the same division: Zustand for the live conversation, a query library for lists and saved data.

## Checklist: from demo to product

| Area | Farfalle | What production needs | Seen in Onyx |
|---|---|---|---|
| AuthN/AuthZ | None | Per-endpoint permission dependencies | Yes |
| Tenancy | None | Tenant-scoped sessions | Yes, schema per tenant |
| Blocking I/O | On the event loop | `def` endpoints or async clients | `def` endpoints |
| Pagination | None | Bounded page size, keyset cursors | Yes |
| Transactions | Several commits per operation | One unit of work per operation | Not examined here |
| Connection pool | Defaults | Sized and health-checked | Yes |
| Background work | In-request | Queue and workers | Celery |
| Citation integrity | Regex on the client | Server-side resolution and validation | Yes |
| Config | Scattered | Centralized and typed | Centralized |
| Migrations | 3, run at startup | Many, reviewed, run as a deploy step | ~600 |

"Not examined here" means I did not read enough of that area in Onyx to make a claim.

Next: [08 · Review findings and exercises](08-review-findings-and-exercises.md)
