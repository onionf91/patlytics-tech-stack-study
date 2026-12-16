import { describe, expect, it } from "vitest";
import type { AnalysisEvent, ProductResult } from "@/lib/api/types";
import { applyEvent, initialRun } from "./analysis-store";

const product = { id: 7, name: "Widget", description: "A widget." };
const result: ProductResult = {
  product,
  likelihood: "high",
  relevant_claims: [1],
  explanation: "Reads on [1].",
  error: null,
};
const started: AnalysisEvent = {
  event: "analysis-started",
  analysis_id: 42,
  model_name: "fake",
  patent: {
    id: 1,
    publication_number: "XX-1",
    title: "T",
    assignee: "A",
    abstract: "",
    claims: [{ number: 1, text: "A claim." }],
  },
  company: { id: 3, name: "Acme" },
  products: [product],
};

describe("applyEvent", () => {
  it("walks a run from start to finish", () => {
    let run = applyEvent({ ...initialRun, phase: "starting" }, started);
    expect(run.phase).toBe("running");
    expect(run.analysisId).toBe(42);
    expect(run.products).toEqual([product]);

    run = applyEvent(run, { event: "product-result", analysis_id: 42, result });
    expect(run.results[7]).toEqual(result);
    expect(run.phase).toBe("running");

    run = applyEvent(run, { event: "stream-end", analysis_id: 42, status: "completed" });
    expect(run.phase).toBe("finished");
    expect(run.finalStatus).toBe("completed");
  });

  it("keeps results already received when the stream reports an error", () => {
    let run = applyEvent(initialRun, started);
    run = applyEvent(run, { event: "product-result", analysis_id: 42, result });
    run = applyEvent(run, { event: "error", analysis_id: 42, detail: "boom" });
    expect(run.phase).toBe("error");
    expect(run.error).toBe("boom");
    expect(Object.keys(run.results)).toEqual(["7"]);
  });

  it("does not mutate the previous state", () => {
    const before = applyEvent(initialRun, started);
    const after = applyEvent(before, { event: "product-result", analysis_id: 42, result });
    expect(before.results).toEqual({});
    expect(after).not.toBe(before);
  });
});
