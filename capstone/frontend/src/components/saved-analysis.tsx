"use client";

import Link from "next/link";
import { use, useMemo } from "react";
import { useAnalysis } from "@/hooks/use-analyses";
import { ApiError } from "@/lib/api/client";
import type { ProductResult } from "@/lib/api/types";
import { AnalysisView } from "./analysis-view";

export function SavedAnalysis({ params }: { params: Promise<{ id: string }> }) {
  const id = Number(use(params).id);
  const analysis = useAnalysis(id);

  const results = useMemo(() => {
    const byProduct: Record<number, ProductResult> = {};
    for (const result of analysis.data?.results ?? []) byProduct[result.product.id] = result;
    return byProduct;
  }, [analysis.data]);

  if (!Number.isInteger(id) || id <= 0) return <NotFound />;
  if (analysis.isPending) return <p role="status" className="text-sm text-zinc-500">Loading…</p>;
  if (analysis.error) {
    if (analysis.error instanceof ApiError && analysis.error.status === 404) return <NotFound />;
    return (
      <p role="alert" className="text-sm text-red-700 dark:text-red-300">
        This analysis could not be loaded: {analysis.error.message}
      </p>
    );
  }

  const { data } = analysis;
  return (
    <div className="space-y-4">
      <p className="text-sm text-zinc-500">
        Analysis #{data.id} · {data.status} · model: {data.model_name}
        {data.status === "failed" && data.results.length === 0 && " · it stopped before any product finished"}
      </p>
      <AnalysisView
        patent={data.patent}
        company={data.company}
        products={data.results.map((result) => result.product)}
        results={results}
        pending={false}
      />
    </div>
  );
}

function NotFound() {
  return (
    <p className="text-sm text-zinc-500">
      This analysis does not exist.{" "}
      <Link className="underline" href="/analyses">
        Back to saved analyses
      </Link>
    </p>
  );
}
