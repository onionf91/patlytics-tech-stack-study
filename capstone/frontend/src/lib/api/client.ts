import { EventSourceParserStream } from "eventsource-parser/stream";
import { API_URL } from "@/lib/env";
import type { AnalysisCreate, AnalysisEvent } from "./types";

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

// fetch() resolves on 4xx and 5xx, so every call goes through this check.
async function ensureOk(response: Response): Promise<Response> {
  if (response.ok) return response;
  let detail = response.statusText;
  try {
    const body = await response.json();
    if (typeof body?.detail === "string") detail = body.detail;
  } catch {
    // Not JSON; keep the status text.
  }
  throw new ApiError(response.status, detail);
}

export async function apiGet<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await ensureOk(await fetch(`${API_URL}${path}`, { signal }));
  return response.json() as Promise<T>;
}

/**
 * Starts an analysis and calls `onEvent` for each server-sent event.
 * Resolves when the server closes the stream. Rejects if the request is refused
 * (for example a 404 for an unknown patent) or the connection drops.
 */
export async function streamAnalysis(
  body: AnalysisCreate,
  onEvent: (event: AnalysisEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const response = await ensureOk(
    await fetch(`${API_URL}/analyses`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
      body: JSON.stringify(body),
      signal,
    }),
  );
  if (!response.body) throw new ApiError(response.status, "The server sent no stream");

  const reader = response.body
    .pipeThrough(new TextDecoderStream())
    .pipeThrough(new EventSourceParserStream())
    .getReader();
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return;
    onEvent(JSON.parse(value.data) as AnalysisEvent);
  }
}
