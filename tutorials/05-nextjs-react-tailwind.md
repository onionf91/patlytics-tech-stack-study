# 05 · Next.js, React, and Tailwind

The frontend is in [`src/frontend/`](https://github.com/rashadphz/farfalle/tree/a9dd4939d21f4da6bb3ef7de138caba0f2ffab13/src/frontend). This chapter covers how pages are structured and styled. Chapter 06 covers state and data fetching.

The code is TypeScript; [chapter 04](04-typescript-for-javascript-developers.md) covers what you need to read it.

## Orientation for a backend developer

| Layer | What it is | Rough backend analogy |
|---|---|---|
| **TypeScript** | JavaScript with static types, erased at build time | Java's type system, but structural: a value fits a type if it has the right shape |
| **React** | A library for building UI from functions that return markup | A template engine where templates are functions and re-run when their inputs change |
| **Next.js** | A framework around React: routing, server rendering, bundling, a Node server | Spring Boot for the frontend |
| **Tailwind CSS** | Styling through small utility classes written in the markup | No close analogy; see below |
| **shadcn/ui + Radix** | Accessible component source code copied into your repo | A starter you own and edit, not a dependency |

Farfalle uses Next.js 14.2 with React 18 and Tailwind 3.4 ([`package.json`](https://github.com/rashadphz/farfalle/blob/a9dd4939d21f4da6bb3ef7de138caba0f2ffab13/src/frontend/package.json)). Current projects are on Next.js 15 or 16, React 19, and Tailwind 4; the concepts below carry over.

## React in five minutes

A **component** is a function that takes inputs, called **props**, and returns markup written in **JSX**:

```tsx
// src/frontend/src/components/assistant-message.tsx:37-45,58-66 (abridged)
export const AssistantMessageContent = ({
  message,
  isStreaming = false,
  onRelatedQuestionSelect,
}: {
  message: ChatMessage;
  isStreaming?: boolean;
  onRelatedQuestionSelect: (question: string) => void;
}) => {
  const { sources, content, related_queries, images } = message;

  return (
    <div className="flex flex-col">
      <Section title="Answer" animate={isStreaming} streaming={isStreaming}>
        {content ? (
          <MessageComponent message={message} isStreaming={isStreaming} />
        ) : (
          <MessageComponentSkeleton />
        )}
      </Section>
      ...
```

Read it like this:

- **Props are the parameter list.** The inline type after the colon is the contract. `isStreaming?: boolean` is optional.
- **JSX is an expression.** `<Section ...>` compiles to a function call. `{...}` embeds a TypeScript expression, so conditionals are ternaries and lists are `.map(...)`.
- **Data flows down, events flow up.** The parent passes `message` down and passes a callback (`onRelatedQuestionSelect`) that the child calls when something happens. There is no two-way binding.
- **Rendering is re-running the function.** When props or state change, React calls the function again and updates the page to match the new result. You describe what the UI should look like for a given state; you do not write code that mutates the page.

The `content ? ... : <Skeleton />` pattern above is how loading states are done: the answer section shows a grey placeholder until the first text chunk arrives.

**Hooks** are functions starting with `use` that give a component memory and side effects:

| Hook | Purpose |
|---|---|
| `useState` | A value that survives re-renders; setting it triggers a re-render |
| `useEffect` | Run code after render when listed dependencies change |
| `useRef` | A mutable box that survives re-renders without triggering one |
| `useMemo` / `memo` | Skip recomputation or re-rendering when inputs are unchanged |

Custom hooks (`useChat`, `useChatHistory`) are ordinary functions that compose these. They are the frontend's unit of reusable logic, in the way a service class is on the backend.

## Next.js routing: the file system is the router

```text
src/frontend/src/app/
├── layout.tsx              wraps every page
├── page.tsx                /
├── history/page.tsx        /history
└── search/[slug]/page.tsx  /search/123
```

There is no routing table. A folder is a URL segment, `page.tsx` makes it routable, and `[slug]` is a path variable. In Spring terms, the directory tree replaces your `@RequestMapping` paths.

The dynamic route reads its parameter with a hook:

```tsx
// src/frontend/src/app/search/[slug]/page.tsx:9-22 (abridged)
export default function ChatPage() {
  const { slug } = useParams();
  const threadId = parseInt(slug as string, 10);

  return (
    <Suspense>
      <ChatPanel threadId={threadId} />
    </Suspense>
  );
}
```

`layout.tsx` is the shell shared by all pages, like a Thymeleaf layout template or a Tiles definition:

```tsx
// src/frontend/src/app/layout.tsx:46-63 (abridged)
<html lang="en" suppressHydrationWarning>
  <body className={cn("antialiased", GeistSans.className, mono.className)}>
    <Providers>
      <ThemeProvider attribute="class" defaultTheme="dark" enableSystem>
        <Navbar />
        {children}
        <Toaster />
        <Footer />
      </ThemeProvider>
    </Providers>
  </body>
</html>
```

`{children}` is where the current page is inserted. `<Providers>` is explained below.

Navigation uses `<Link href="/search/42">` ([`recent-chat.tsx:19`](https://github.com/rashadphz/farfalle/blob/a9dd4939d21f4da6bb3ef7de138caba0f2ffab13/src/frontend/src/components/recent-chat.tsx#L19)), which swaps the page content without a full reload.

## Server Components and Client Components

This is the concept in Next.js with no SPA precedent, and the one most worth understanding.

| | Server Component (the default) | Client Component (`"use client"` at the top of the file) |
|---|---|---|
| Runs | On the Next.js server only | On the server for the first HTML, then again in the browser |
| Can use hooks, state, event handlers | No | Yes |
| Can read secrets, query a database | Yes | No |
| JavaScript sent to the browser | None | The component's code |
| Spring analogy | A Thymeleaf template | A JavaScript single-page app |

The home page is a Server Component that renders a Client Component:

```tsx
// src/frontend/src/app/page.tsx (whole file)
import { ChatPanel } from "@/components/chat-panel";
import { Suspense } from "react";

export default function Home() {
  return (
    <div className="h-screen">
      <div className="flex grow h-full mx-auto max-w-screen-md px-4 md:px-8">
        <Suspense>
          <ChatPanel />
        </Suspense>
      </div>
    </div>
  );
}
```

`chat-panel.tsx` begins with `"use client"` because it holds state and handles input. That directive marks a boundary: everything imported from that file down is shipped to the browser.

`<Suspense>` is there because `ChatPanel` calls `useSearchParams()` to read `?q=...`. Next.js cannot know the query string when it prerenders the page, so it needs a boundary where it can show a fallback until the browser takes over.

**How farfalle uses this, and how a production app differs.** Farfalle is nearly all Client Components that fetch from FastAPI in the browser. In effect it is a classic SPA using Next.js for routing and tooling. That is a reasonable fit for a chat UI, which is interactive throughout. A content-heavy page, such as a patent detail view, would more likely fetch its data in a Server Component so that the HTML arrives complete and the API is called server to server.

## The path alias and environment variables

`@/components/...` is an alias for `src/` configured in `tsconfig.json`, so imports do not need `../../..` chains.

Environment variables are validated at startup:

```js
// src/frontend/src/env.mjs:6-20 (abridged)
export const env = createEnv({
  server: {},
  client: {
    NEXT_PUBLIC_API_URL: z.string(),
    NEXT_PUBLIC_LOCAL_MODE_ENABLED: z.boolean().default(true),
    NEXT_PUBLIC_PRO_MODE_ENABLED: z.boolean().default(true),
  },
  runtimeEnv: { NEXT_PUBLIC_API_URL: process.env.NEXT_PUBLIC_API_URL, ... },
});
```

- **`NEXT_PUBLIC_` is a security boundary.** Only variables with that prefix are bundled into browser code. Anything else stays on the server. Never put a secret behind that prefix.
- **`zod` is the TypeScript counterpart of Pydantic:** a schema that validates at runtime and yields a static type. This file is the frontend's `@ConfigurationProperties` with `@Validated`. The app fails to build with a clear message if `NEXT_PUBLIC_API_URL` is missing.
- **These values are fixed at build time.** The compose file passes them as Docker build arguments, not runtime environment.

## Tailwind CSS

Tailwind replaces hand-written CSS files with small single-purpose classes applied in the markup:

```tsx
<div className="flex grow h-full mx-auto max-w-screen-md px-4 md:px-8">
```

| Class | CSS it produces |
|---|---|
| `flex` | `display: flex` |
| `grow` | `flex-grow: 1` |
| `h-full` | `height: 100%` |
| `mx-auto` | Left and right margin `auto` (centers the block) |
| `max-w-screen-md` | `max-width: 768px` |
| `px-4` | Left and right padding of `1rem` |
| `md:px-8` | From the `md` breakpoint up, padding of `2rem` |

Why teams choose it:

- **No naming and no separate file.** Style lives next to the markup it affects, so deleting a component deletes its styles.
- **Constraints.** Spacing, color, and size come from a fixed scale, so the UI stays consistent without a style guide document.
- **Small output.** The build scans the files listed in `content` in [`tailwind.config.ts`](https://github.com/rashadphz/farfalle/blob/a9dd4939d21f4da6bb3ef7de138caba0f2ffab13/src/frontend/tailwind.config.ts) and emits only classes that appear.

Prefixes compose: `md:` for breakpoints, `hover:` for states, `dark:` for dark mode, `group-hover:` to style a child when a parent is hovered ([`recent-chat.tsx:25`](https://github.com/rashadphz/farfalle/blob/a9dd4939d21f4da6bb3ef7de138caba0f2ffab13/src/frontend/src/components/recent-chat.tsx#L25)).

That last point about scanning has a consequence: class names must appear as complete strings in the source. `"text-" + color` will not work, because the scanner never sees `text-red-500`.

### Theming with CSS variables

Colors such as `bg-primary` and `text-muted-foreground` are not in Tailwind's default palette. The project defines them as CSS variables and tells Tailwind about them:

```css
/* src/frontend/src/app/globals.css (abridged) */
:root {
  --background: 60 30% 98%;
  --primary: 0 0% 9%;
  --muted-foreground: 0 0% 45.1%;
}
```

```ts
// src/frontend/tailwind.config.ts:30-38
colors: {
  border: "hsl(var(--border))",
  background: "hsl(var(--background))",
  primary: {
    DEFAULT: "hsl(var(--primary))",
    foreground: "hsl(var(--primary-foreground))",
  },
```

A `.dark` block redefines the same variables, and `darkMode: ["class"]` plus the `ThemeProvider` in the layout toggles that class on `<html>`. Components say `bg-background` and get the right color in either theme. This is the shadcn/ui convention and you will see it in most Next.js codebases.

### Variants and conditional classes

Two small helpers appear everywhere.

`cn()` merges class lists and resolves conflicts:

```ts
// src/frontend/src/lib/utils.ts:5-7
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}
```

```tsx
// src/frontend/src/components/pro-toggle.tsx:37-40
className={cn(
  "font-medium text-sm transition-all",
  proMode ? "text-tint " : "text-gray-500 group-hover:text-primary",
)}
```

`clsx` drops falsy entries so you can write conditions inline. `twMerge` makes the last conflicting class win, so `cn("px-4", className)` lets a caller override padding.

`cva` (class-variance-authority) defines a component's variants as data:

```tsx
// src/frontend/src/components/ui/button.tsx:7-35 (abridged)
const buttonVariants = cva(
  "inline-flex items-center justify-center rounded-md text-sm font-medium ...",
  {
    variants: {
      variant: {
        default: "bg-primary text-primary-foreground shadow hover:bg-primary/90",
        destructive: "bg-destructive text-destructive-foreground ...",
        ghost: "hover:bg-accent hover:text-accent-foreground",
      },
      size: { default: "h-9 px-4 py-2", sm: "h-8 px-3 text-xs", icon: "h-9 w-9" },
    },
    defaultVariants: { variant: "default", size: "default" },
  },
);
```

`<Button variant="ghost" size="sm">` then picks the right classes, and TypeScript rejects a variant that does not exist. Everything under `components/ui/` follows this pattern. Those files were generated by the shadcn/ui CLI and committed, so the project owns and can edit them.

## Rendering the cited answer

This is where the citation mechanism from chapter 03 reaches the screen.

```tsx
// src/frontend/src/components/message.tsx:125-138
useEffect(() => {
  const citationRegex = /(\[\d+\])/g;
  const newMessage = content.replace(citationRegex, (match) => {
    const number = match.slice(1, -1);
    const source = sources?.find(
      (source, idx) => idx + 1 === parseInt(number),
    );
    return CitationText({
      number: parseInt(number),
      href: source?.url ?? "",
    });
  });
  setParsedMessage(newMessage);
}, [content, sources]);
```

Each `[n]` in the answer text is replaced by an HTML snippet for a small numbered badge linking to `sources[n-1].url`. The result is rendered as Markdown with raw HTML allowed:

```tsx
// src/frontend/src/components/message.tsx:141-153 (abridged)
<MemoizedReactMarkdown
  components={{ p: isStreaming ? StreamingParagraph : Paragraph, ... }}
  className="prose dark:prose-invert inline leading-relaxed break-words "
  rehypePlugins={[rehypeRaw]}
>
  {parsedMessage}
</MemoizedReactMarkdown>
```

- **`prose`** comes from the `@tailwindcss/typography` plugin and styles generated HTML (headings, lists, paragraphs) that you cannot put classes on yourself.
- **The effect re-runs on every chunk** because `content` is in its dependency list, so citations become links as soon as they are typed.
- **While streaming,** paragraphs are swapped for a variant that fades words in (`animate-in fade-in-25`).

The approach is simple and has a security cost. `rehypeRaw` renders any HTML found in the text, and the text comes from an LLM that was fed web pages. Model output should be treated as untrusted input. The safer design keeps `[n]` as text and substitutes a real React component during Markdown rendering, or adds `rehype-sanitize`. Chapter 09 lists this with the other review findings.

## Summary

- React components are functions from props and state to markup, re-run when inputs change.
- Next.js maps folders to routes, wraps pages in layouts, and splits code into Server and Client Components.
- Tailwind puts styling in the markup with utility classes; `cn` and `cva` manage conditions and variants.
- Citations are an index into the sources list, turned into links at render time.

Next: [06 · State and data fetching](06-state-and-data-fetching.md)
