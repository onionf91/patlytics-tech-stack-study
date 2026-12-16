# 02 · SQLAlchemy and Alembic

The job description asks for "strong working experience with SQL and Python in production". In a FastAPI codebase that usually means SQLAlchemy for mapping and queries, and Alembic for schema migrations. Farfalle's whole persistence layer is three files in [`src/backend/db/`](https://github.com/rashadphz/farfalle/tree/a9dd4939d21f4da6bb3ef7de138caba0f2ffab13/src/backend/db) plus the [`alembic/`](https://github.com/rashadphz/farfalle/tree/a9dd4939d21f4da6bb3ef7de138caba0f2ffab13/src/backend/alembic) directory.

## Mapping from what you know

| JPA / Hibernate / Spring Data | SQLAlchemy | Notes |
|---|---|---|
| `DataSource` + HikariCP | `Engine` | Owns the connection pool |
| `EntityManager` / Hibernate `Session` | `Session` | Unit of work and identity map, same pattern |
| `@Entity` class | Class extending a declarative `Base` | |
| `@Column` | `mapped_column(...)` with a `Mapped[T]` type hint | |
| `@OneToMany(mappedBy = ...)` | `relationship(..., back_populates=...)` | Both sides name each other |
| JPQL / Criteria API | `select(...)` expressions | Composable Python, not strings |
| `JpaRepository` | Nothing built in | You write query functions |
| `@Transactional` | `session.commit()` / `session.begin()` | Explicit |
| Flyway / Liquibase | Alembic | Can generate migrations from your models |

SQLAlchemy has two layers. **Core** is a SQL expression builder, comparable to jOOQ. The **ORM** sits on top and is comparable to Hibernate. Farfalle uses the ORM.

## The engine and the session

```python
# src/backend/db/engine.py:25-30
engine = create_engine(create_connection_string())


def get_session():
    with Session(engine) as session:
        yield session
```

- `engine` is a module-level singleton holding the pool. The URL `postgresql+psycopg2://...` names the dialect and the driver, like a JDBC URL names the driver.
- `get_session` is the FastAPI dependency from chapter 01. Each request gets its own `Session`, the same lifetime as a request-bound `EntityManager`.

There is no pool configuration here, so SQLAlchemy's defaults apply. Chapter 08 shows Onyx setting `pool_size`, `max_overflow`, and `pool_pre_ping` explicitly.

## The model

```python
# src/backend/db/models.py:44-72 (abridged)
class ChatMessage(Base):
    __tablename__ = "chat_message"
    id: Mapped[int] = mapped_column(primary_key=True)
    role: Mapped[MessageRole] = mapped_column(Enum(MessageRole))
    content: Mapped[str] = mapped_column(String)
    parent_message_id: Mapped[int | None] = mapped_column(
        ForeignKey("chat_message.id"), nullable=True
    )

    chat_thread_id: Mapped[int] = mapped_column(ForeignKey("chat_thread.id"))
    chat_thread: Mapped[ChatThread] = relationship(
        ChatThread, back_populates="messages"
    )

    # AI Only
    agent_search_full_response: Mapped[str | None] = mapped_column(
        postgresql.JSONB, nullable=True
    )

    related_queries: Mapped[list[str] | None] = mapped_column(
        ARRAY(String), nullable=True
    )
    ...
    search_results: Mapped[list[SearchResult] | None] = relationship(
        SearchResult, back_populates="chat_message"
    )
```

The equivalent JPA entity:

```java
@Entity @Table(name = "chat_message")
public class ChatMessage {
    @Id @GeneratedValue Long id;
    @Enumerated(EnumType.STRING) MessageRole role;
    String content;
    @ManyToOne @JoinColumn(name = "chat_thread_id") ChatThread chatThread;
    @JdbcTypeCode(SqlTypes.JSON) String agentSearchFullResponse;
    @OneToMany(mappedBy = "chatMessage") List<SearchResult> searchResults;
}
```

Differences worth knowing:

- **The foreign key column and the relationship are declared separately.** `chat_thread_id` is the column; `chat_thread` is the navigable object. JPA's `@JoinColumn` folds these together.
- **`Mapped[int | None]` drives nullability.** The Python type hint is the source of truth, and `Mapped[int]` means `NOT NULL`.
- **Postgres-specific types are first class.** `ARRAY(String)` and `JSONB` map directly. This is common in Python backends, which tend to commit to Postgres rather than stay database-neutral.
- **Relationships are lazy by default,** as with Hibernate collections. Touching `message.search_results` runs a query, and the N+1 problem exists here too.
- **No no-arg constructor, getters, or setters.** The declarative base supplies a keyword constructor: `ChatMessage(role=..., content=...)`.

The data model is three tables: a thread has messages, an assistant message has search results. `parent_message_id` links each message to the one before it.

```mermaid
erDiagram
    chat_thread ||--o{ chat_message : has
    chat_message ||--o{ search_result : cites
    chat_message ||--o| chat_message : "parent_message_id"
    chat_thread { int id PK
                  string model_name
                  timestamptz time_created }
    chat_message { int id PK
                   enum role
                   string content
                   jsonb agent_search_full_response
                   string_array related_queries }
    search_result { int id PK
                    string title
                    string url
                    string content }
```

## Queries: there are no repositories

Spring Data derives queries from method names. SQLAlchemy has no such layer, so data access is ordinary functions that take a session. [`db/chat.py`](https://github.com/rashadphz/farfalle/blob/a9dd4939d21f4da6bb3ef7de138caba0f2ffab13/src/backend/db/chat.py) is the repository, written by hand.

It shows both query styles you will meet in real code.

**2.0 style**, which is what new code should use:

```python
# src/backend/db/chat.py:196-201
stmt = (
    select(DBChatMessage)
    .where(DBChatMessage.chat_thread_id == thread_id)
    .order_by(DBChatMessage.id.asc())
)
db_messages = session.execute(stmt).scalars().all()
```

`DBChatMessage.chat_thread_id == thread_id` does not compare anything. The `==` operator is overloaded to build a SQL expression object. That is why queries are type-checked Python and not strings. The JPQL equivalent is `select m from ChatMessage m where m.chatThread.id = :id order by m.id`.

**Legacy style**, still common in older code:

```python
# src/backend/db/chat.py:55-60
last_message = (
    session.query(DBChatMessage)
    .filter(DBChatMessage.chat_thread_id == thread_id)
    .order_by(DBChatMessage.id.desc())
    .first()
)
```

Both work in SQLAlchemy 2.0. The first separates building the statement from executing it, and it is the only style supported by the async session.

**Eager loading** has a direct equivalent to `JOIN FETCH`:

```python
# src/backend/db/chat.py:157-163
session.query(DBChatThread)
    .join(DBChatThread.messages)
    .options(contains_eager(DBChatThread.messages))
    .order_by(DBChatThread.time_created.desc(), DBChatMessage.id.asc())
    .all()
```

`contains_eager` says "I already joined this; populate the collection from the join". The more common options are `selectinload(...)`, which issues a second `WHERE id IN (...)` query (similar to `@BatchSize`), and `joinedload(...)`, which is `JOIN FETCH`.

## Writing and transactions

```python
# src/backend/db/chat.py:86-112 (abridged)
message = DBChatMessage(chat_thread_id=thread_id, role=role, content=content, ...)

session.add(message)
session.flush()

db_search_results = None
if search_results is not None:
    db_search_results = create_search_results(
        session=session, search_results=search_results, chat_message_id=message.id
    )
message.search_results = db_search_results or []

session.add(message)
session.commit()
return message
```

| Call | JPA equivalent | Effect |
|---|---|---|
| `session.add(obj)` | `em.persist(obj)` | Marks it pending; no SQL yet |
| `session.flush()` | `em.flush()` | Sends the `INSERT` so `message.id` is populated, without committing |
| `session.commit()` | Leaving a `@Transactional` method | Commits and expires loaded objects |

**There is no `@Transactional`.** A session begins a transaction on first use and holds it until you call `commit()` or `rollback()`. The transaction boundary is wherever you wrote `commit()`.

That makes boundaries easy to get wrong, and farfalle does. Saving one turn goes through `save_turn_to_db`, which calls `create_chat_thread` (one commit), `append_message` (one commit), and `create_message` (two commits, one of them inside `create_search_results`). That is four separate transactions for one turn. A failure halfway leaves a thread with a question and no answer. In Spring you would put `@Transactional` on `saveTurn` and get one atomic unit. The SQLAlchemy equivalent is to have the helpers only `add` and `flush`, and commit once in the outermost function:

```python
with session.begin():          # commits on success, rolls back on exception
    thread = create_chat_thread(...)
    user_msg = append_message(...)
    create_message(...)
```

## Mapping entities to DTOs

The ORM classes and the API classes are separate, and the file imports them under different names to keep them apart:

```python
# src/backend/db/chat.py:7-9
from backend.db.models import ChatMessage as DBChatMessage
from backend.db.models import ChatThread as DBChatThread
from backend.db.models import SearchResult as DBSearchResult
```

`get_thread` (lines 195-224) builds Pydantic `ChatMessage` objects from the ORM rows by hand, which is what MapStruct or a hand-written mapper does in a Spring service. This is the same discipline as not returning JPA entities from a controller.

Two alternatives you will meet elsewhere:

- **Pydantic's `from_attributes`.** `ChatMessage.model_validate(db_row)` reads attributes off the ORM object, removing the manual copy.
- **SQLModel**, by FastAPI's author, where one class is both the table and the Pydantic model. It is convenient for simple CRUD and couples the API shape to the table.

## Alembic migrations

| | Flyway | Alembic |
|---|---|---|
| Migration format | SQL files | Python files with `upgrade()` and `downgrade()` |
| Ordering | Version number in the filename | Each file names its parent, forming a linked list |
| Authoring | Hand-written | Hand-written, or generated by diffing models against the database |
| Applied-state tracking | `flyway_schema_history` | `alembic_version` (one row holding the current revision) |
| Apply | `flyway migrate`, often at app startup | `alembic upgrade head` |

A migration:

```python
# src/backend/alembic/versions/64dfe5ff288e_jsonb.py:16-30
revision: str = "64dfe5ff288e"
down_revision: Union[str, None] = "91d5d7402c69"
...
def upgrade() -> None:
    # ### commands auto generated by Alembic - please adjust! ###
    op.alter_column(
        "chat_message",
        "agent_search_full_response",
        existing_type=postgresql.JSON(astext_type=sa.Text()),
        type_=postgresql.JSONB(astext_type=sa.Text()),
        existing_nullable=True,
    )
```

- **`down_revision` is the parent.** Farfalle has three migrations chained this way: initial models, add `agent_search_full_response`, change it to JSONB. Two developers adding migrations on separate branches produce two heads, which Alembic makes you merge. With Flyway the analogous problem is two files claiming the same version number.
- **Autogenerate is the feature Flyway lacks.** `alembic revision --autogenerate -m "jsonb"` compares the models to the live database and writes the `op.*` calls. It is close to Liquibase's `diffChangeLog`. The generated comment says "please adjust" for good reason: it misses renames (it sees a drop and an add) and some type and constraint changes.

The link between Alembic and your models is two lines in `env.py`:

```python
# src/backend/alembic/env.py:22,29
target_metadata = Base.metadata
config.set_main_option("sqlalchemy.url", create_connection_string())
```

`Base.metadata` is the registry of every mapped table, which is what autogenerate diffs against.

Migrations run at container startup, before the server:

```yaml
# docker-compose.dev.yaml (backend entrypoint)
alembic upgrade head &&
uvicorn main:app --host 0.0.0.0 --port 8000
```

That matches Spring Boot's default of running Flyway on startup. With several replicas you would run migrations as a separate deploy step so that instances do not race.

## Sync or async SQLAlchemy

SQLAlchemy offers both `Session` (blocking, used here with the `psycopg2` driver) and `AsyncSession` (awaitable, with a driver such as `asyncpg`). The choice must match your endpoints:

| Endpoints | Session | Result |
|---|---|---|
| `def` | `Session` | Correct. Blocking calls run on worker threads. |
| `async def` | `AsyncSession` | Correct. Queries are awaited. |
| `async def` | `Session` | **Blocks the event loop on every query.** This is what farfalle does. |

It is the same rule as not calling JDBC from a WebFlux handler.

## Summary

- A SQLAlchemy `Session` behaves like a Hibernate `Session`: identity map, lazy loading, flush before commit.
- You write your own repository functions and your own transaction boundaries. Nothing declarative does it for you.
- Alembic is Flyway with Python migration files, parent pointers in place of version numbers, and the ability to draft migrations from your models.

Next: [03 · The LLM pipeline and streaming](03-llm-pipeline-and-streaming.md)
