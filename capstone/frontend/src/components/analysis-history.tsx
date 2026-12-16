"use client";

import Link from "next/link";
import { useAnalysisHistory } from "@/hooks/use-analyses";
import { LikelihoodBadge } from "./likelihood-badge";

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

export function AnalysisHistory() {
  const history = useAnalysisHistory();

  if (history.isPending) return <p role="status" className="text-sm text-zinc-500">Loading…</p>;
  if (history.error) {
    return (
      <div role="alert" className="space-y-2 text-sm text-red-700 dark:text-red-300">
        <p>Saved analyses could not be loaded: {history.error.message}</p>
        <button type="button" className="underline" onClick={() => history.refetch()}>
          Try again
        </button>
      </div>
    );
  }

  const analyses = history.data.pages.flatMap((page) => page.items);
  if (analyses.length === 0) {
    return (
      <p className="text-sm text-zinc-500">
        Nothing saved yet.{" "}
        <Link className="underline" href="/">
          Run an analysis
        </Link>
        .
      </p>
    );
  }

  return (
    <div className="space-y-4">
      <ul className="divide-y divide-zinc-200 rounded-lg border border-zinc-200 dark:divide-zinc-800 dark:border-zinc-800">
        {analyses.map((analysis) => (
          <li key={analysis.id}>
            <Link
              href={`/analyses/${analysis.id}`}
              className="flex items-center justify-between gap-4 p-4 hover:bg-zinc-50 dark:hover:bg-zinc-900"
            >
              <div className="min-w-0">
                <p className="truncate font-medium">
                  {analysis.company.name} · {analysis.patent.publication_number}
                </p>
                <p className="truncate text-sm text-zinc-500">{analysis.patent.title}</p>
                <p className="text-xs text-zinc-400">
                  #{analysis.id} · {dateFormat.format(new Date(analysis.created_at))} ·{" "}
                  {analysis.model_name}
                </p>
              </div>
              <div className="flex shrink-0 items-center gap-2">
                {analysis.status !== "completed" && (
                  <span className="text-xs text-zinc-500">{analysis.status}</span>
                )}
                <LikelihoodBadge likelihood={analysis.top_likelihood} />
              </div>
            </Link>
          </li>
        ))}
      </ul>
      {history.hasNextPage && (
        <button
          type="button"
          disabled={history.isFetchingNextPage}
          onClick={() => history.fetchNextPage()}
          className="rounded-md border border-zinc-300 px-4 py-2 text-sm hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:hover:bg-zinc-900"
        >
          {history.isFetchingNextPage ? "Loading…" : "Load more"}
        </button>
      )}
    </div>
  );
}
