# 06 · State and data fetching: Zustand, TanStack Query, Redux, SWR

The job description names two pairs of libraries: "state management libraries including Redux or Zustand" and "data fetching libraries including TanStack Query or SWR". They solve two different problems, and knowing which is which is the main lesson of this chapter.

## Two kinds of state

| | Client state | Server state |
|---|---|---|
| What it is | Data the browser owns | A copy of data the backend owns |
| Examples in farfalle | Selected model, expert-mode toggle, the conversation on screen | Chat history list, a saved thread |
| Source of truth | The browser | The database |
| Can it be stale? | No | Always, potentially |
| Hard problems | Sharing it between distant components | Caching, deduplication, refetching, loading and error states |
| Tool | **Zustand** or **Redux** | **TanStack Query** or **SWR** |

For a backend developer: client state is like fields on a session-scoped bean, and server state is like a cache in front of a remote service. You would not build a cache by hand out of a `HashMap`, and for the same reasons you should not manage fetched data with hand-written `useState` and `useEffect`.

## Zustand

A Zustand store is a small object holding state and the functions that change it. Components subscribe to the parts they need and re-render when those parts change.

### Defining a slice

```ts
// src/frontend/src/stores/slices/messageSlice.ts (whole file, abridged imports)
type State = {
  threadId: number | null;
  messages: ChatMessage[];
};

type Actions = {
  addMessage: (message: ChatMessage) => void;
  setThreadId: (threadId: number | null) => void;
  setMessages: (messages: ChatMessage[]) => void;
};

export type ChatStore = State & Actions;

export const createMessageSlice: StateCreator<ChatStore, [], [], ChatStore> = (
  set,
) => ({
  threadId: null,
  messages: [],
  addMessage: (message: ChatMessage) =>
    set((state) => ({ messages: [...state.messages, message] })),
  setThreadId: (threadId: number | null) => set((state) => ({ threadId })),
  setMessages: (messages: ChatMessage[]) => set((state) => ({ messages })),
});
```

- **`set` merges a partial update** into the store and notifies subscribers.
- **Updates are immutable.** `[...state.messages, message]` builds a new array instead of calling `push`. React detects change by comparing references, so mutating in place would go unnoticed.
- **State and actions live together.** There is no separate reducer or action type.

### Combining slices and persisting

```ts
// src/frontend/src/stores/index.ts:8-23
const useStore = create<StoreState>()(
  persist(
    (...a) => ({
      ...createMessageSlice(...a),
      ...createConfigSlice(...a),
    }),
    {
      name: "store",
      partialize: (state) => ({
        model: state.model,
        localMode: state.localMode,
        proMode: state.proMode,
      }),
    },
  ),
);
```

- **Slices** are a way to split one store across files. The two slices are merged into a single store.
- **`persist` is middleware** that saves the store to `localStorage` under the key `store` and restores it on load.
- **`partialize` chooses what to save.** Settings survive a reload; messages do not, because the database is their source of truth. This is a correct split of client state from server state.

### Using it

```tsx
// src/frontend/src/components/pro-toggle.tsx:19,31-35
const { proMode, toggleProMode } = useConfigStore();
...
<Switch
  disabled={!env.NEXT_PUBLIC_PRO_MODE_ENABLED}
  checked={proMode}
  onCheckedChange={toggleProMode}
/>
```

No provider, no wiring. Any component anywhere imports the hook. The store is a module-level singleton, which is why it resembles a singleton `@Component` holding observable state.

### Selectors, and a flaw in the example

A component should subscribe only to what it uses, by passing a **selector**:

```ts
const proMode = useStore((state) => state.proMode);
```

Zustand re-renders the component when the selector's result changes, compared by reference. Farfalle's exported hooks return a fresh object every time:

```ts
// src/frontend/src/stores/index.ts:34-42
export const useConfigStore = () =>
  useStore((state) => ({
    localMode: state.localMode,
    toggleLocalMode: state.toggleLocalMode,
    model: state.model,
    ...
  }));
```

A new object is never reference-equal to the previous one, so on Zustand 4 every component using these hooks re-renders on every store change, including each `addMessage`. On Zustand 5 the same code fails with an infinite render loop. The fix is `useShallow`, which compares the object's fields:

```ts
import { useShallow } from "zustand/react/shallow";

export const useConfigStore = () =>
  useStore(useShallow((state) => ({ model: state.model, proMode: state.proMode })));
```

Onyx does this properly. Its chat store imports `useShallow` and exports many narrow selector hooks, each returning one value:

```ts
// onyx web/src/app/app/stores/useChatSessionStore.ts:741-748
export const useCurrentChatState = () =>
  useChatSessionStore((state) => {
    const { currentSessionId, sessions } = state;
    const currentSession = currentSessionId
      ? sessions.get(currentSessionId)
      : null;
    return currentSession?.chatState || "input";
  });
```

## How Redux compares

Neither case study uses Redux, and it is named in the job description, so here is farfalle's message slice rewritten with Redux Toolkit, the standard way to write Redux today:

```ts
import { createSlice, configureStore, PayloadAction } from "@reduxjs/toolkit";

const chatSlice = createSlice({
  name: "chat",
  initialState: { threadId: null as number | null, messages: [] as ChatMessage[] },
  reducers: {
    addMessage: (state, action: PayloadAction<ChatMessage>) => {
      state.messages.push(action.payload);   // looks like mutation; Immer makes it immutable
    },
    setThreadId: (state, action: PayloadAction<number | null>) => {
      state.threadId = action.payload;
    },
  },
});

export const store = configureStore({ reducer: { chat: chatSlice.reducer } });

// In a component
const messages = useSelector((s: RootState) => s.chat.messages);
const dispatch = useDispatch();
dispatch(chatSlice.actions.addMessage(msg));
```

The app must also be wrapped in `<Provider store={store}>`.

| | Zustand | Redux Toolkit |
|---|---|---|
| Mental model | An object with methods | Dispatch an **action** (a plain object describing what happened); a **reducer** (a pure function) computes the next state |
| Changing state | Call a function | `dispatch(action)` |
| Setup | `create(...)` | Store, slices, `<Provider>` |
| Async work | Any function can call `set` | Thunks, or RTK Query |
| Debugging | Optional devtools middleware | Every action logged, with time-travel |
| Server state | Bring TanStack Query or SWR | RTK Query is included |
| Suits | Small to medium apps, low ceremony | Large teams and complex state where an audit trail of changes pays for the ceremony |

If you know event sourcing or the command pattern, Redux will feel familiar: actions are events, reducers are event handlers, and the state is a projection. Zustand is closer to a mutable service object with change notification.

Both obey the same two rules: updates are immutable, and components select the smallest slice of state they need.

## TanStack Query

TanStack Query (formerly React Query) manages server state: it fetches, caches by key, deduplicates concurrent requests, tracks loading and error status, and refetches when data may be stale.

### Setup

```tsx
// src/frontend/src/providers.tsx (whole file, abridged imports)
"use client";

export default function Providers({ children }: { children: React.ReactNode }) {
  const [queryClient] = React.useState(() => new QueryClient());

  return (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  );
}
```

`QueryClient` is the cache. It is created once and made available to every component through React context, which is why `layout.tsx` wraps the app in `<Providers>`. The file needs `"use client"` because it uses `useState`; this "providers" file is the standard way to mount client-only context inside a server-rendered layout.

### Reading data: `useQuery`

```ts
// src/frontend/src/hooks/history.ts (abridged)
export const fetchChatHistory = async (): Promise<ChatSnapshot[]> => {
  const response = await fetch(`${BASE_URL}/history`);
  if (!response.ok) {
    const errorData = await response.json();
    throw new Error(errorData.detail || "Failed to fetch chat history");
  }
  const data = await response.json();
  return data.snapshots;
};

export const useChatHistory = () => {
  return useQuery<ChatSnapshot[], Error>({
    queryKey: ["chatHistory"],
    queryFn: fetchChatHistory,
    retry: false,
  });
};
```

```tsx
// src/frontend/src/app/history/page.tsx:11-13,23-24
const { data: chats, isLoading, error } = useChatHistory();

if (!error && !chats) return <div>Loading...</div>;
...
{error && <ErrorMessage content={error.message} />}
{chats && ( <ul> ... </ul> )}
```

| Part | Meaning | Spring analogy |
|---|---|---|
| `queryKey` | The cache key. Same key, same cache entry, shared by every component that asks. | The key of `@Cacheable` |
| `queryFn` | How to fetch. Throwing marks the query as failed. | The method body behind `@Cacheable` |
| `retry: false` | Turns off the default of three retries with backoff | `@Retryable` |
| `data`, `isLoading`, `error` | The current status, re-rendering the component when it changes | No analogy; this is what replaces hand-written loading flags |

`fetch` does not throw on HTTP 500, which is why `fetchChatHistory` checks `response.ok` itself. Notice that `errorData.detail` is the `detail` field of FastAPI's `HTTPException` from chapter 01, displayed to the user unchanged.

Keys can carry parameters:

```ts
// src/frontend/src/hooks/threads.ts:13-21
useQuery<ThreadResponse | null, Error>({
  queryKey: ["thread", threadId],
  queryFn: async () => {
    if (!threadId) {
      return null;
    }
    return fetchChatThread(threadId);
  },
});
```

Each `threadId` gets its own entry, so going back to a thread you already opened renders at once from cache while a refresh happens in the background. The more idiomatic way to skip the fetch when there is no id is `enabled: !!threadId`.

Default behaviors to know, because they surprise people:

- **Data is considered stale immediately** (`staleTime: 0`). It is still served from cache, and refetched in the background when a component mounts or the browser window regains focus. This is "stale-while-revalidate", similar in spirit to Caffeine's `refreshAfterWrite`.
- **Failed queries retry three times.**
- **Unused entries are garbage-collected after five minutes.**

### Writing data: `useMutation`

```ts
// src/frontend/src/hooks/chat.ts:197-228 (abridged)
const { mutateAsync: chat } = useMutation<void, Error, ChatRequest>({
  retry: false,
  mutationFn: async (request) => {
    const state: ChatMessage = { role: MessageRole.ASSISTANT, content: "", sources: [], ... };
    addMessage({ role: MessageRole.USER, content: request.query });

    const req = { ...request, thread_id: threadId, model, pro_search: proMode };
    await streamChat({
      request: req,
      onMessage: (event) => {
        if (!event.data) return;           // keep-alive
        const eventItem: ChatResponseEvent = JSON.parse(event.data);
        handleEvent(eventItem, state);
      },
    });
  },
});
```

`useMutation` is for calls that change something: POST, PUT, DELETE. Farfalle uses it for the streaming chat call. It does not use the mutation's own `isPending` or `error`; the streaming status lives in local `useState` flags instead, so the hook is mostly a wrapper here.

What a mutation usually does next is **invalidate** related queries so they refetch:

```ts
const queryClient = useQueryClient();
useMutation({
  mutationFn: sendMessage,
  onSuccess: () => queryClient.invalidateQueries({ queryKey: ["chatHistory"] }),
});
```

Farfalle omits this. After a new conversation, the history list updates only because stale data is refetched when the history page mounts. Invalidation is the equivalent of `@CacheEvict`, and it is the first thing to reach for when "the list didn't update after I saved".

### Consuming the stream

The stream itself is read with a small library:

```ts
// src/frontend/src/hooks/chat.ts:34-52 (abridged)
return await fetchEventSource(`${BASE_URL}/chat`, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  openWhenHidden: true,
  body: JSON.stringify({ ...request }),
  onmessage: onMessage,
});
```

The browser's built-in `EventSource` only supports GET with no body. `@microsoft/fetch-event-source` implements SSE on top of `fetch`, so the question can be sent as a POST body.

Each event goes through a reducer-like `switch`:

```ts
// src/frontend/src/hooks/chat.ts:77-127 (abridged)
const handleEvent = (eventItem: ChatResponseEvent, state: ChatMessage) => {
  switch (eventItem.event) {
    case StreamEvent.BEGIN_STREAM:
      setIsStreamingMessage(true);
      ...
    case StreamEvent.SEARCH_RESULTS:
      const data = eventItem.data as SearchResultStream;
      state.sources = data.results ?? [];
      state.images = data.images ?? [];
      break;
    case StreamEvent.TEXT_CHUNK:
      state.content += (eventItem.data as TextChunkStream).text;
      ...
    case StreamEvent.STREAM_END:
      const endData = eventItem.data as StreamEndStream;
      addMessage({ ...state });
      setStreamingMessage(null);
      ...
      if (endData.thread_id) {
        setThreadId(endData.thread_id);
        window.history.pushState({}, "", `/search/${endData.thread_id}`);
      }
      return;
```

This is the mirror image of the generator in chapter 03. Each `yield` on the backend is a `case` here.

The state design is worth studying:

| State | Where | Why |
|---|---|---|
| The message being streamed | `useState` in the hook | Changes many times a second and only one component tree cares |
| Completed messages | Zustand | Shared across the app; changes once per turn |
| Saved threads and history | TanStack Query | Owned by the server |

On `stream-end` the finished message moves from local state into the store, and the URL becomes `/search/<id>` via `window.history.pushState`, which changes the address bar without triggering a Next.js navigation that would remount the page mid-conversation.

### Where the two meet

```tsx
// src/frontend/src/components/chat-panel.tsx:66,85-89
const { data: thread, isLoading, error } = useChatThread(threadId);
...
useEffect(() => {
  if (!thread) return;
  setThreadId(thread.thread_id);
  setMessages(thread.messages || []);
}, [threadId, thread, setMessages, setThreadId]);
```

When a saved thread loads, an effect copies it from the query cache into Zustand. The reason is practical: after loading, the user continues the conversation, and new messages are appended on the client.

Copying server state into client state is generally discouraged, because there are now two copies that can disagree. Here it is a deliberate handoff: the server's copy seeds an editable local copy. The alternative is to keep the thread only in the query cache and append to it with `queryClient.setQueryData(["thread", id], ...)`.

## How SWR compares

SWR, from the makers of Next.js, solves the same problem as TanStack Query with a smaller API. The name stands for stale-while-revalidate. The history hook rewritten:

```ts
import useSWR from "swr";

const fetcher = (url: string) => fetch(url).then((r) => r.json());

export const useChatHistory = () =>
  useSWR<ChatHistoryResponse>(`${BASE_URL}/history`, fetcher);
```

Onyx uses SWR. Its chat-session list is a paginated example:

```ts
// onyx web/src/hooks/useChatSessions.ts:153-163
const { data, error, setSize, mutate } = useSWRInfinite<ChatSessionsResponse>(
  getKey,
  errorHandlingFetcher,
  {
    revalidateOnFocus: false,
    revalidateIfStale: false,
    revalidateFirstPage: true,
    revalidateAll: false,
    dedupingInterval: 30000,
  }
);
```

`getKey` (lines 131-151) returns the URL for each page, using the last item's timestamp as a cursor, or `null` when there are no more pages. The URL is the cache key. The options show the defaults being tuned down: no refetch on window focus, and identical requests within 30 seconds are deduplicated. Onyx keeps its keys in one file ([`web/src/lib/swr-keys.ts`](https://github.com/onyx-dot-app/onyx/blob/0b5fcc7f1e2829b26b52879d5c10b4ac64baaa7e/web/src/lib/swr-keys.ts)) so that every caller and every `mutate` uses the same string.

| | TanStack Query | SWR |
|---|---|---|
| Cache key | An array, such as `["thread", 42]` | Usually the URL string |
| Fetch function | Per query | One shared fetcher is typical |
| Writes | `useMutation` with lifecycle callbacks | `mutate(key)` to refetch or update; `useSWRMutation` for remote writes |
| Invalidation | By key prefix: `invalidateQueries({ queryKey: ["thread"] })` | By key, or a filter function |
| Pagination | `useInfiniteQuery` | `useSWRInfinite` |
| Devtools | Yes | Community tools |
| Size and surface | Larger, more features | Smaller, simpler |

They are interchangeable for most work. TanStack Query's structured keys and mutation support help when writes are frequent and many queries must be invalidated together. SWR is enough when the app mostly reads.

## Summary

- Decide first whether a piece of state belongs to the client or the server. That picks the tool.
- Zustand: a store is an object with state and actions; select narrowly and use `useShallow` for object selectors.
- Redux: the same job with explicit actions and reducers, more ceremony, and a full audit trail.
- TanStack Query and SWR: a keyed cache for remote data with loading and error status and background refresh. Invalidate after writes.

Next: [07 · End-to-end walkthrough](07-end-to-end-walkthrough.md)
