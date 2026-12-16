"use client";

import Link from "next/link";
import { useRunAnalysis } from "@/hooks/use-run-analysis";
import { useAnalysisStore } from "@/stores/analysis-store";
import { AnalysisForm } from "./analysis-form";
import { AnalysisView } from "./analysis-view";

export function NewAnalysis() {
  const run = useAnalysisStore((s) => s.run);
  const { start, cancel } = useRunAnalysis();
  const busy = run.phase === "starting" || run.phase === "running";

  return (
    <div className="space-y-6">
      <AnalysisForm
        busy={busy}
        onStart={(patent_id, company_id) => start({ patent_id, company_id })}
        onCancel={cancel}
      />

      {run.phase === "idle" && (
        <p className="text-sm text-zinc-500">
          Choose a patent and a company. Each of the company’s products is compared with the
          patent’s claims, and results appear as they finish.
        </p>
      )}

      {run.phase === "starting" && (
        <p role="status" className="text-sm text-zinc-500">
          Starting…
        </p>
      )}

      {run.error && (
        <p
          role="alert"
          className="rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-800 dark:border-red-900 dark:bg-red-950 dark:text-red-200"
        >
          The analysis stopped: {run.error}
          {Object.keys(run.results).length > 0 && " Results received before that are shown below."}
        </p>
      )}

      {run.phase === "finished" && run.analysisId !== null && (
        <p className="text-sm text-zinc-500">
          {run.finalStatus === "failed" ? "No product could be analyzed. " : "Done. "}
          Saved as{" "}
          <Link className="underline" href={`/analyses/${run.analysisId}`}>
            analysis #{run.analysisId}
          </Link>{" "}
          (model: {run.modelName}).
        </p>
      )}

      {run.patent && run.company && (
        <AnalysisView
          patent={run.patent}
          company={run.company}
          products={run.products}
          results={run.results}
          pending={busy}
        />
      )}
    </div>
  );
}
