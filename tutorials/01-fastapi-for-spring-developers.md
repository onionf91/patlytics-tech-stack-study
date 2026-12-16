# 01 · FastAPI for Spring developers

The whole HTTP layer of farfalle is one file, [`src/backend/main.py`](https://github.com/rashadphz/farfalle/blob/a9dd4939d21f4da6bb3ef7de138caba0f2ffab13/src/backend/main.py) (146 lines), plus the request and response types in [`schemas.py`](https://github.com/rashadphz/farfalle/blob/a9dd4939d21f4da6bb3ef7de138caba0f2ffab13/src/backend/schemas.py). This chapter reads both.

## The moving parts

| Piece | Role | Spring equivalent |
|---|---|---|
| **Uvicorn** | The server process that speaks HTTP | Embedded Tomcat or Netty |
| **ASGI** | The interface between server and framework | The Servlet API |
| **Starlette** | Routing, middleware, requests, responses | Spring Web's dispatcher layer |
| **FastAPI** | Adds typed parameters, validation, dependency injection, OpenAPI | Spring MVC annotations + springdoc |
| **Pydantic** | Typed data classes that validate and serialize | Jackson + Bean Validation, on records |
| **Poetry** | Dependency management and lock file | Maven or Gradle |

The dependencies are declared in [`pyproject.toml`](https://github.com/rashadphz/farfalle/blob/a9dd4939d21f4da6bb3ef7de138caba0f2ffab13/pyproject.toml). `^0.110.2` means "0.110.2 or later, below the next breaking version", and `poetry.lock` pins what actually gets installed (FastAPI 0.110.3, Pydantic 2.7.1, SQLAlchemy 2.0.30 at this commit). Maven has no lock file by default; Gradle's dependency locking is the closest match.

## Application startup

```python
# src/backend/main.py:85-97
def create_app() -> FastAPI:
    app = FastAPI()
    configure_middleware(app)
    configure_logging(app, os.getenv("LOGFIRE_TOKEN"))
    configure_rate_limiting(
        app,
        strtobool(os.getenv("RATE_LIMIT_ENABLED", False)),
        os.getenv("REDIS_URL"),
    )
    return app


app = create_app()
```

The container starts it with `uvicorn main:app` ([`docker-compose.dev.yaml`](https://github.com/rashadphz/farfalle/blob/a9dd4939d21f4da6bb3ef7de138caba0f2ffab13/docker-compose.dev.yaml)), which means "import module `main` and serve the object named `app`".

**How this differs from Spring Boot:**

- **No component scan and no container.** `app` is an ordinary module-level object, and everything is wired by calling functions. What Spring does by classpath scanning and auto-configuration, you do by hand in `create_app()`.
- **No auto-configuration.** Adding a library to `pyproject.toml` does nothing until you call it. `logfire.instrument_fastapi(app)` at line 50 is the explicit version of adding a Spring Boot starter.
- **Configuration is plain environment variables.** `os.getenv(...)` is `System.getenv(...)`. Farfalle reads them ad hoc across many files, which is the weakest part of its design. The idiomatic equivalent of `@ConfigurationProperties` is the `pydantic-settings` library, where a `BaseSettings` class declares typed fields that are filled from the environment and validated at startup. Neither case study uses it. Onyx also reads `os.environ`, but keeps every read in one `configs` package (chapter 07).

Middleware is the same idea as a servlet `Filter`:

```python
# src/backend/main.py:75-82
def configure_middleware(app: FastAPI):
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
```

CORS is needed because the browser loads the page from `localhost:3000` and calls the API on `localhost:8000`. This configuration allows every origin, which is fine for a demo and not for a product.

## A simple endpoint

```python
# src/backend/main.py:141-146
@app.get("/thread/{thread_id}")
async def thread(
    thread_id: int, session: Session = Depends(get_session)
) -> ThreadResponse:
    thread = get_thread(session=session, thread_id=thread_id)
    return thread
```

The Spring version would be:

```java
@GetMapping("/thread/{threadId}")
public ThreadResponse thread(@PathVariable int threadId) {
    return chatService.getThread(threadId);
}
```

Line by line:

| FastAPI | What it does | Spring |
|---|---|---|
| `@app.get("/thread/{thread_id}")` | Registers the route | `@GetMapping` |
| `thread_id: int` | Name matches the path, so it is a path parameter. The type hint drives parsing; `/thread/abc` gets a 422 automatically. | `@PathVariable int` |
| `session: Session = Depends(get_session)` | Asks the framework to call `get_session` and pass in the result | An injected `EntityManager` |
| `-> ThreadResponse` | Response is validated against and serialized from this type, and it appears in the OpenAPI schema | Return type + Jackson + springdoc |

FastAPI decides where a parameter comes from by its type. A simple type whose name matches the path is a path parameter, any other simple type is a query parameter, and a Pydantic model is the JSON body. There are no `@RequestParam` or `@RequestBody` annotations in the common case.

## Pydantic models: DTO, validation, and schema in one

```python
# src/backend/schemas.py:34-39
class ChatRequest(BaseModel, plugin_settings=record_all):
    thread_id: int | None = None
    query: str
    history: List[Message] = Field(default_factory=list)
    model: ChatModel = ChatModel.GPT_4o_mini
    pro_search: bool = False
```

As a Java record with Bean Validation, this would be roughly:

```java
public record ChatRequest(
    Integer threadId,
    @NotNull String query,
    List<Message> history,
    ChatModel model,
    boolean proSearch) {}
```

What Pydantic gives you from the type hints alone:

- **Required versus optional.** `query: str` has no default, so it is required. `thread_id: int | None = None` is optional.
- **Parsing and coercion.** Incoming JSON is converted to the declared types, including the `ChatModel` enum and the nested `Message` list.
- **Validation.** `Field(..., min_length=3, max_length=3)` in `RelatedQueries` (line 43) is `@Size(min = 3, max = 3)`.
- **Serialization.** `model_dump_json()` is `objectMapper.writeValueAsString(...)`.
- **JSON Schema.** Every model is published in `/openapi.json`. Chapter 06 shows the frontend generating its TypeScript types from that.

One difference catches Java developers: **`ChatModel(str, Enum)`** ([`constants.py:9`](https://github.com/rashadphz/farfalle/blob/a9dd4939d21f4da6bb3ef7de138caba0f2ffab13/src/backend/constants.py#L9)) is an enum whose members are also strings. It serializes as the value (`"gpt-4o"`), not the member name. With Jackson you would need `@JsonValue` for that.

Pydantic matters beyond HTTP. In chapter 03 the same kind of class is handed to the LLM as the shape it must answer in.

## Dependency injection with `Depends`

```python
# src/backend/db/engine.py:28-30
def get_session():
    with Session(engine) as session:
        yield session
```

`Depends(get_session)` tells FastAPI to call this function for each request and pass what it yields into the endpoint. Code after the `yield` (here, leaving the `with` block, which closes the session) is cleanup.

| | Spring DI | FastAPI `Depends` |
|---|---|---|
| What is injected | Beans from a container | The return value of any callable |
| Where it is declared | Constructor or field | Endpoint function parameters |
| Default lifetime | Singleton | Once per request |
| Cleanup | `@PreDestroy`, scope end | Code after `yield` |
| Composition | Beans depend on beans | Dependencies can declare their own `Depends` |
| Swapping in tests | `@MockBean`, profiles | `app.dependency_overrides[get_session] = fake` |

The closest Spring concept is a request-scoped bean, or a `HandlerMethodArgumentResolver`. There are no singletons unless you create them yourself as module-level objects, which is what `engine` is.

Onyx uses the same mechanism for authorization. This is one line of an endpoint signature there:

```python
# onyx backend/onyx/server/query_and_chat/chat_backend.py:364
user: User = Depends(require_permission(Permission.READ_CHAT)),
```

That does the job of `@PreAuthorize("hasAuthority('READ_CHAT')")`: the dependency either returns the current user or raises, and the endpoint never runs. Farfalle has no authentication at all.

## The streaming endpoint

This is the endpoint the product is built around:

```python
# src/backend/main.py:100-122
@app.post("/chat")
@app.state.limiter.limit("4/min")
async def chat(
    chat_request: ChatRequest, request: Request, session: Session = Depends(get_session)
) -> Generator[ChatResponseEvent, None, None]:
    async def generator():
        try:
            validate_model(chat_request.model)
            stream_fn = (
                stream_pro_search_qa if chat_request.pro_search else stream_qa_objects
            )
            async for obj in stream_fn(request=chat_request, session=session):
                if await request.is_disconnected():
                    break
                yield json.dumps(jsonable_encoder(obj))
                await asyncio.sleep(0)
        except Exception as e:
            print(traceback.format_exc())
            yield create_error_event(str(e))
            await asyncio.sleep(0)
            return

    return EventSourceResponse(generator(), media_type="text/event-stream")  # type: ignore
```

Things to notice:

- **Three kinds of parameter in one signature.** `chat_request` is the JSON body because it is a Pydantic model. `request` is the raw request, the equivalent of injecting `HttpServletRequest`. `session` is a dependency.
- **Decorators stack.** `@app.state.limiter.limit("4/min")` wraps the function with a rate limit from the `slowapi` library. It works like an annotation backed by an aspect, except that a Python decorator is just a function that takes a function and returns a new one, so there is no proxy and no AOP machinery.
- **The return value is a stream.** `EventSourceResponse` takes an async generator and writes each yielded value as a server-sent event. The Spring MVC equivalent is `SseEmitter`; in WebFlux it is returning `Flux<ServerSentEvent<T>>`. Chapter 03 covers this in depth.
- **The return type annotation is there for the schema.** The function does not return a `Generator[ChatResponseEvent, ...]`; it returns a response object, and the code silences the type checker with `# type: ignore`. The annotation's effect is that `ChatResponseEvent` and all its variants appear in `/openapi.json`, and so in the frontend's generated types ([`types.gen.ts:86`](https://github.com/rashadphz/farfalle/blob/a9dd4939d21f4da6bb3ef7de138caba0f2ffab13/src/frontend/generated/types.gen.ts#L86)).
- **Errors travel inside the stream.** Once the first byte of a stream is sent, the status code is already 200, so there is no way to return a 500 later. The `except` block turns any failure into an `error` event that the frontend renders as a message. The same constraint applies to `SseEmitter`.
- **Client disconnects are checked by hand.** `request.is_disconnected()` stops work when the user closes the tab.

## `async def` versus `def`

This is the most important difference from Spring MVC, and it is easy to get wrong.

| Endpoint declared as | Where FastAPI runs it | Blocking I/O inside it |
|---|---|---|
| `def` | A worker thread from a pool | Fine, like a classic servlet thread |
| `async def` | The single event loop thread | **Stalls every other request** until it returns |

An `async def` endpoint is the WebFlux model: one thread, and you must never block it. All three farfalle endpoints are `async def`, and they call blocking code (a synchronous SQLAlchemy session, synchronous LLM calls). Chapter 03 explains the consequences and chapter 08 lists the fix.

The rule to remember: use `async def` only when everything you call inside is awaitable. Otherwise use `def`, and FastAPI will run it on a thread for you. Onyx's endpoints, which use the same synchronous SQLAlchemy `Session`, are declared with plain `def` for this reason.

## Error handling

```python
# src/backend/main.py:133
raise HTTPException(status_code=500, detail=str(e))
```

`HTTPException` is `ResponseStatusException`. For cross-cutting handling, `app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)` at line 72 is the equivalent of an `@ExceptionHandler` method in a `@ControllerAdvice`.

## Summary

| Concept | Spring | FastAPI | Main difference |
|---|---|---|---|
| Wiring | Container, scanning, auto-config | Explicit function calls | Nothing happens that you did not write |
| Routing | Annotations on controller classes | Decorators on functions | No classes needed |
| Binding | Annotations per parameter | Inferred from type hints | Less ceremony |
| Validation | Bean Validation annotations | Pydantic types and `Field` | One model does DTO, validation, and schema |
| DI | Singletons from a container | Per-request callables | Narrower, and scoped to endpoints |
| OpenAPI | Add springdoc | Built in | Always on |
| Concurrency | Thread per request, or WebFlux | `def` on threads, `async def` on one loop | You choose per endpoint, and choosing wrong blocks everyone |

Next: [02 · SQLAlchemy and Alembic](02-sqlalchemy-and-alembic.md)
