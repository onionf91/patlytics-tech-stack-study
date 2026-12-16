import { AnalysisHistory } from "@/components/analysis-history";

export default function AnalysesPage() {
  return (
    <div className="space-y-4">
      <h1 className="text-lg font-semibold">Saved analyses</h1>
      <AnalysisHistory />
    </div>
  );
}
