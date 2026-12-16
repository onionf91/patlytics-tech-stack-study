import { Suspense } from "react";
import { SavedAnalysis } from "@/components/saved-analysis";

// The id is only known at request time, so reading it needs a Suspense boundary.
export default function AnalysisPage({ params }: PageProps<"/analyses/[id]">) {
  return (
    <Suspense fallback={<p className="text-sm text-zinc-500">Loading…</p>}>
      <SavedAnalysis params={params} />
    </Suspense>
  );
}
