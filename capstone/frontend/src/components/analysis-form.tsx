"use client";

import { useShallow } from "zustand/react/shallow";
import { useCompanies, usePatents } from "@/hooks/use-catalog";
import { useAnalysisStore } from "@/stores/analysis-store";

const selectClass =
  "w-full rounded-md border border-zinc-300 bg-transparent px-3 py-2 text-sm disabled:opacity-50 dark:border-zinc-700";

export function AnalysisForm({
  busy,
  onStart,
  onCancel,
}: {
  busy: boolean;
  onStart: (patentId: number, companyId: number) => void;
  onCancel: () => void;
}) {
  const patents = usePatents();
  const companies = useCompanies();
  // useShallow compares the fields, so this object selector does not re-render on every store change.
  const { patentId, companyId, select } = useAnalysisStore(
    useShallow((s) => ({ patentId: s.patentId, companyId: s.companyId, select: s.select })),
  );

  const loadError = patents.error ?? companies.error;
  const ready = patentId !== null && companyId !== null;

  return (
    <form
      className="grid gap-4 md:grid-cols-[1fr_1fr_auto] md:items-end"
      onSubmit={(event) => {
        event.preventDefault();
        if (ready && !busy) onStart(patentId, companyId);
      }}
    >
      <label className="space-y-1 text-sm">
        <span className="font-medium">Patent</span>
        <select
          className={selectClass}
          value={patentId ?? ""}
          disabled={busy || patents.isPending}
          onChange={(e) => select({ patentId: e.target.value ? Number(e.target.value) : null })}
        >
          <option value="">{patents.isPending ? "Loading…" : "Select a patent"}</option>
          {patents.data?.map((patent) => (
            <option key={patent.id} value={patent.id}>
              {patent.publication_number} · {patent.title}
            </option>
          ))}
        </select>
      </label>

      <label className="space-y-1 text-sm">
        <span className="font-medium">Company</span>
        <select
          className={selectClass}
          value={companyId ?? ""}
          disabled={busy || companies.isPending}
          onChange={(e) => select({ companyId: e.target.value ? Number(e.target.value) : null })}
        >
          <option value="">{companies.isPending ? "Loading…" : "Select a company"}</option>
          {companies.data?.map((company) => (
            <option key={company.id} value={company.id}>
              {company.name}
            </option>
          ))}
        </select>
      </label>

      {/* Distinct keys make React swap the element. Reusing one node would turn the
          clicked Cancel button into a submit button mid-click and start a new run. */}
      {busy ? (
        <button
          key="cancel"
          type="button"
          onClick={onCancel}
          className="rounded-md border border-zinc-300 px-4 py-2 text-sm font-medium hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-900"
        >
          Cancel
        </button>
      ) : (
        <button
          key="analyze"
          type="submit"
          disabled={!ready}
          className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-40"
        >
          Analyze
        </button>
      )}

      {loadError && (
        <p role="alert" className="text-sm text-red-700 md:col-span-3 dark:text-red-300">
          The catalog could not be loaded: {loadError.message}. Is the backend running?
        </p>
      )}
    </form>
  );
}
