# 03 · The LLM pipeline and streaming

This chapter covers the part of the job description that reads "LLM inference pipeline": how a question becomes a cited answer, how the answer is streamed, and what async Python is doing underneath. The code is in [`chat.py`](https://github.com/rashadphz/farfalle/blob/a9dd4939d21f4da6bb3ef7de138caba0f2ffab13/src/backend/chat.py), [`agent_search.py`](https://github.com/rashadphz/farfalle/blob/a9dd4939d21f4da6bb3ef7de138caba0f2ffab13/src/backend/agent_search.py), [`llm/base.py`](https://github.com/rashadphz/farfalle/blob/a9dd4939d21f4da6bb3ef7de138caba0f2ffab13/src/backend/llm/base.py), and [`prompts.py`](https://github.com/rashadphz/farfalle/blob/a9dd4939d21f4da6bb3ef7de138caba0f2ffab13/src/backend/prompts.py).

## The use case: retrieval-augmented generation with citations

An LLM asked a factual question from memory may invent an answer. The standard remedy is **retrieval-augmented generation (RAG)**: fetch relevant documents first, paste them into the prompt, and instruct the model to answer only from them and to say which document supports each sentence.

```mermaid
flowchart LR
    Q[Question] --> R[Rephrase using<br/>chat history]
    R --> S[Retrieve<br/>documents]
    S --> P[Build prompt:<br/>numbered sources + question]
    P --> L[LLM streams answer<br/>with 1, 2 markers]
    L --> F[Generate follow-up<br/>questions]
    F --> D[(Persist turn)]
```

Farfalle retrieves web pages. A patent product would retrieve claims, specifications, and prior art, most likely from a search index or vector store. Everything after the retrieval step has the same shape.

## The LLM abstraction

```python
# src/backend/llm/base.py:18-29
class BaseLLM(ABC):
    @abstractmethod
    async def astream(self, prompt: str) -> CompletionResponseAsyncGen:
        pass

    @abstractmethod
    def complete(self, prompt: str) -> CompletionResponse:
        pass

    @abstractmethod
    def structured_complete(self, response_model: type[T], prompt: str) -> T:
        pass
```

`ABC` with `@abstractmethod` is a Java interface. The three methods are the three ways an application talks to a model:

| Method | Returns | Used for |
|---|---|---|
| `complete` | The whole text at once | Short internal steps, such as rephrasing a question |
| `astream` | Text chunks as they are generated | The answer the user watches being written |
| `structured_complete` | A validated Pydantic object | When code, not a person, consumes the output |

The single implementation, `EveryLLM`, combines three libraries:

```python
# src/backend/llm/base.py:43-47
self.llm = LiteLLM(model=model)
if 'groq' in model or 'ollama_chat' in model:
    self.client = instructor.from_litellm(completion, mode=instructor.Mode.MD_JSON)
else:
    self.client = instructor.from_litellm(completion)
```

| Library | Job | Spring AI counterpart |
|---|---|---|
| **LiteLLM** | One call signature for many providers. The model string selects the provider: `openai/gpt-4o`, `groq/llama-3.1-70b-versatile`, `ollama_chat/llama3.1`. | The `ChatModel` interface with per-provider starters |
| **LlamaIndex** | Here used only as a thin wrapper around LiteLLM for `complete` and streaming | `ChatClient` |
| **instructor** | Makes the model return JSON matching a Pydantic class, validates it, and retries on failure | `.entity(MyRecord.class)` and `BeanOutputConverter` |

The mapping from the UI's model names to provider strings is a dictionary in [`constants.py:25-33`](https://github.com/rashadphz/farfalle/blob/a9dd4939d21f4da6bb3ef7de138caba0f2ffab13/src/backend/constants.py#L25-L33). Supporting another provider means adding an entry there, not writing a new client.

## Structured output

This is the technique to understand, because it is how an LLM becomes a component you can program against.

```python
# src/backend/schemas.py:42-43
class RelatedQueries(BaseModel):
    related_questions: List[str] = Field(..., min_length=3, max_length=3)
```

```python
# src/backend/related_queries.py:11-15
related = llm.structured_complete(
    RelatedQueries, RELATED_QUESTION_PROMPT.format(query=query, context=context)
)

return [query.lower().replace("?", "") for query in related.related_questions]
```

What happens inside `structured_complete`:

1. `instructor` converts `RelatedQueries` to a JSON Schema and sends it with the prompt, using the provider's function-calling or JSON mode.
2. The model returns JSON.
3. `instructor` validates it with Pydantic. A list of two questions fails `min_length=3`.
4. On failure it can send the validation error back to the model and try again.
5. You get a typed object, not a string to parse.

The same Pydantic you used for HTTP request validation in chapter 01 is now validating model output. The lines 44-47 above show a practical wrinkle: providers that lack reliable function calling are switched to `MD_JSON` mode, where the model is asked to write JSON in a Markdown code block that `instructor` then extracts.

## The grounded prompt

```text
# src/backend/prompts.py:1-25 (abridged)
Generate a comprehensive and informative answer for a given question solely based on
the provided web Search Results (URL, Page Title, Summary). You must only use
information from the provided search results. ...

You must cite the answer using [number] notation. ... Cite every part of the answer.
Place citations at the end of the sentence. ...

ONLY cite inline.
DO NOT include a reference section, DO NOT include URLs.

<context>
{my_context}
</context>
```

The sources are numbered when the context is built:

```python
# src/backend/chat.py:48-51
def format_context(search_results: List[SearchResult]) -> str:
    return "\n\n".join(
        [f"Citation {i+1}. {str(result)}" for i, result in enumerate(search_results)]
    )
```

That numbering is the whole citation mechanism. The backend sends the model `Citation 1. ...`, `Citation 2. ...`; the model writes `[1]`, `[2]`; and the frontend already holds the same list in the same order, so it can turn `[2]` into a link to `sources[1]` (chapter 05). No citation data is exchanged beyond the ordering of a list.

The prompt asks for citations and nothing checks them. A model can cite `[7]` when there are six sources, or cite a source that does not support the sentence. Production systems verify, as chapter 08 shows.

## The basic pipeline as code

`stream_qa_objects` is an **async generator**: an `async def` function containing `yield`. Each `yield` hands one event to the caller and pauses until the caller asks for the next.

```python
# src/backend/chat.py:54-132 (abridged)
async def stream_qa_objects(request, session) -> AsyncIterator[ChatResponseEvent]:
    llm = EveryLLM(model=get_model_string(request.model))

    yield ChatResponseEvent(event=StreamEvent.BEGIN_STREAM, data=BeginStream(query=request.query))

    query = rephrase_query_with_history(request.query, request.history, llm)
    search_response = await perform_search(query)

    related_queries_task = asyncio.create_task(
        generate_related_queries(query, search_results, llm)
    )

    yield ChatResponseEvent(event=StreamEvent.SEARCH_RESULTS, data=SearchResultStream(...))

    fmt_qa_prompt = CHAT_PROMPT.format(my_context=format_context(search_results), my_query=query)

    full_response = ""
    response_gen = await llm.astream(fmt_qa_prompt)
    async for completion in response_gen:
        full_response += completion.delta or ""
        yield ChatResponseEvent(event=StreamEvent.TEXT_CHUNK, data=TextChunkStream(text=completion.delta or ""))

    related_queries = await related_queries_task
    yield ChatResponseEvent(event=StreamEvent.RELATED_QUERIES, data=RelatedQueriesStream(...))

    thread_id = save_turn_to_db(session=session, ...)

    yield ChatResponseEvent(event=StreamEvent.FINAL_RESPONSE, data=FinalResponseStream(message=full_response))
    yield ChatResponseEvent(event=StreamEvent.STREAM_END, data=StreamEndStream(thread_id=thread_id))
```

Points to take from it:

- **The event sequence is a small protocol.** `begin-stream`, `search-results`, many `text-chunk`, `related-queries`, `final-response`, `stream-end`. The frontend's event handler in chapter 06 is a `switch` over exactly these.
- **Sources are sent before the answer.** The user sees the source cards while the model is still working, which makes the wait feel shorter.
- **Rephrasing makes follow-ups work.** "And how much does it cost?" is useless as a search query. `rephrase_query_with_history` asks the LLM to rewrite it as a standalone question using the conversation so far.
- **Persistence comes last.** The turn is saved only after the full answer exists, and the new `thread_id` rides on the final event.

## Async Python, compared with what you know

| Python `asyncio` | Project Reactor / Java | Meaning |
|---|---|---|
| Event loop | Netty event loop | One thread running many tasks cooperatively |
| `async def f()` | A method returning `Mono<T>` | Calling it creates a coroutine; nothing runs until awaited |
| `await x` | A reactive chain step, or `future.get()` that frees the thread | Pause here and let the loop run others |
| Async generator (`yield` inside `async def`) | `Flux<T>` | A stream of values over time |
| `async for item in stream` | `flux.subscribe(...)` | Consume a stream |
| `asyncio.gather(a, b)` | `Mono.zip(a, b)`, `CompletableFuture.allOf` | Run concurrently, wait for all |
| `asyncio.create_task(c)` | `CompletableFuture.supplyAsync(...)` | Start now, collect later |
| `asyncio.to_thread(fn)` | `Schedulers.boundedElastic()` | Move blocking work off the loop |

The big ergonomic difference from WebFlux is that async Python reads like ordinary sequential code. There are no operators like `flatMap`; you write a loop with `await` in it. The big similarity is the rule that **you must not block the loop thread**.

Java 21 virtual threads let blocking code scale without this discipline. Python has no equivalent, so the choice between async libraries and worker threads is yours to make on every call.

Two concurrency patterns appear in the code:

```python
# src/backend/agent_search.py:78-80
search_responses: list[SearchResponse] = await asyncio.gather(
    *(perform_search(query) for query in queries)
)
```

Several searches run at once and the function resumes when all are done. This works properly with the SearXNG provider, which uses the async `httpx` client ([`searxng.py:14-18`](https://github.com/rashadphz/farfalle/blob/a9dd4939d21f4da6bb3ef7de138caba0f2ffab13/src/backend/search/providers/searxng.py#L14-L18)).

```python
# src/backend/chat.py:76-78
related_queries_task = asyncio.create_task(
    generate_related_queries(query, search_results, llm)
)
```

The intent is to generate follow-up questions in the background while the answer streams, and collect them afterward with `await related_queries_task`.

### Where the example gets it wrong

`generate_related_queries` is declared `async def` and contains no `await`. Inside, it calls `llm.structured_complete`, which is a blocking HTTP call. Declaring a function `async` does not make its contents non-blocking. When the event loop picks that task up, it runs the whole blocking call on the loop thread, and nothing else in the process moves until the LLM responds. That includes every other user's stream.

The same applies to `llm.complete` in the rephrase step, to the synchronous Tavily client inside an `async def search`, to the synchronous Redis client, and to `save_turn_to_db`. The WebFlux analogy is exact: this is calling `RestTemplate` or JDBC on a Netty event-loop thread.

The fixes are the same as in Java:

```python
# Use the async client where the library has one
related = await async_client.chat.completions.create(...)

# Or push the blocking call to a thread
related = await asyncio.to_thread(llm.structured_complete, RelatedQueries, prompt)
```

This is the single most common production bug in FastAPI services, and a likely topic in a backend interview. Learn to spot it: an `async def` whose body calls I/O without `await`.

## Server-sent events

**Server-sent events (SSE)** is a plain HTTP response with content type `text/event-stream` that the server keeps open, writing one text block per event:

```text
data: {"event": "text-chunk", "data": {"event_type": "text-chunk", "text": "Patents "}}

data: {"event": "text-chunk", "data": {"event_type": "text-chunk", "text": "protect "}}
```

It is one-directional, works through ordinary proxies, and needs no protocol upgrade. That is why LLM APIs and most chat products use it in preference to WebSockets.

In `main.py` the bridge from generator to HTTP is one line:

```python
# src/backend/main.py:122
return EventSourceResponse(generator(), media_type="text/event-stream")
```

The Spring equivalents:

```java
// MVC
SseEmitter emitter = new SseEmitter();
executor.submit(() -> { emitter.send(event); ... emitter.complete(); });
return emitter;

// WebFlux
@PostMapping(value = "/chat", produces = MediaType.TEXT_EVENT_STREAM_VALUE)
Flux<ServerSentEvent<ChatResponseEvent>> chat(@RequestBody ChatRequest req) { ... }
```

The WebFlux version is the closer match: an async generator plays the role of the `Flux`, and backpressure comes for free because the generator only advances when the response writer asks for the next item.

Details from the wrapper generator in `main.py`:

- **Each event is one JSON document** with an `event` discriminator and a `data` payload. Farfalle puts the event name inside the JSON instead of using SSE's own `event:` field, so the client parses every message the same way.
- **`await asyncio.sleep(0)`** after each yield hands control back to the loop so the chunk is flushed and other requests get a turn.
- **Errors are events.** As chapter 01 noted, the status code is already sent.

## The agent variant

With "expert mode" on, [`agent_search.py`](https://github.com/rashadphz/farfalle/blob/a9dd4939d21f4da6bb3ef7de138caba0f2ffab13/src/backend/agent_search.py) runs a plan-and-execute loop. Its first line is a comment from the author: "This code is messy, this was originally an experiment". The idea is still worth reading.

```mermaid
flowchart TD
    Q[Question] --> PLAN["LLM writes a plan<br/>(structured: up to 4 steps with dependencies)"]
    PLAN --> LOOP{For each step}
    LOOP -- "not last" --> SQ["LLM writes 1 to 3 search queries<br/>(structured)"]
    SQ --> RUN[Run searches concurrently]
    RUN --> CTX[Keep results as context for later steps]
    CTX --> LOOP
    LOOP -- "last step" --> ANS[LLM streams the final answer<br/>from all gathered context]
```

The plan is another structured output:

```python
# src/backend/agent_search.py:39-52
class QueryPlanStep(BaseModel):
    id: int = Field(..., description="Unique id of the step")
    step: str
    dependencies: list[int] = Field(
        ...,
        description="List of step ids that this step depends on information from",
        default_factory=list,
    )


class QueryPlan(BaseModel):
    steps: list[QueryPlanStep] = Field(
        ..., description="The steps to complete the query", max_length=4
    )
```

Two things to notice:

- **`description=` is part of the prompt.** `instructor` includes field descriptions in the schema it sends, so they tell the model what to put in each field. `max_length=4` bounds how much work, and cost, one question can trigger.
- **Progress is streamed too.** Each stage yields its own event (`agent-query-plan`, `agent-search-queries`, `agent-read-results`), so the UI can show the plan and tick off steps while the user waits. For slow multi-step pipelines, showing progress matters as much as raw speed.

## Operational concerns the example touches

| Concern | What farfalle does | Where |
|---|---|---|
| Context budget | Truncates context by character count (`context[:7000]`) | `agent_search.py:96` |
| Caching | Caches search results in Redis for two hours, keyed by query | `search/search_service.py:89-97` |
| Rate limiting | Four `/chat` calls per minute per IP | `main.py:101` |
| Provider failure | Catches everything and returns a generic message | `chat.py:42-45` |
| Observability | Optional Logfire instrumentation of FastAPI and Pydantic models | `main.py:47-50`, `schemas.py:18` |

Each is done minimally. A production pipeline would count tokens instead of characters, retry and fall back between providers, and record prompt, model, latency, and token usage per call.

## Summary

- A RAG pipeline is retrieve, build a numbered prompt, stream the answer, persist.
- Structured output with Pydantic turns an LLM into a typed function. It is used for planning, query generation, and follow-ups.
- An async generator is Python's `Flux`, and `EventSourceResponse` turns it into SSE.
- `async def` does not make blocking code non-blocking. Check every call inside one.

Next: [04 · TypeScript for JavaScript developers](04-typescript-for-javascript-developers.md)
