import { create } from "zustand";
import type {
  AnalysisEvent,
  AnalysisStatus,
  Company,
  PatentDetail,
  Product,
  ProductResult,
} from "@/lib/api/types";

export type RunPhase = "idle" | "starting" | "running" | "finished" | "error";

/** The analysis currently on screen. Client state: the server holds the saved copy. */
export type RunState = {
  phase: RunPhase;
  analysisId: number | null;
  modelName: string | null;
  patent: PatentDetail | null;
  company: Company | null;
  products: Product[];
  results: Record<number, ProductResult>;
  finalStatus: AnalysisStatus | null;
  error: string | null;
};

export const initialRun: RunState = {
  phase: "idle",
  analysisId: null,
  modelName: null,
  patent: null,
  company: null,
  products: [],
  results: {},
  finalStatus: null,
  error: null,
};

/** Pure reducer over stream events; the mirror image of the backend's generator. */
export function applyEvent(run: RunState, event: AnalysisEvent): RunState {
  switch (event.event) {
    case "analysis-started":
      return {
        ...run,
        phase: "running",
        analysisId: event.analysis_id,
        modelName: event.model_name,
        patent: event.patent,
        company: event.company,
        products: event.products,
      };
    case "product-result":
      return {
        ...run,
        results: { ...run.results, [event.result.product.id]: event.result },
      };
    case "stream-end":
      return { ...run, phase: "finished", finalStatus: event.status };
    case "error":
      return { ...run, phase: "error", finalStatus: "failed", error: event.detail };
  }
}

type Selection = { patentId: number | null; companyId: number | null };

type Actions = {
  select: (selection: Partial<Selection>) => void;
  beginRun: () => void;
  receive: (event: AnalysisEvent) => void;
  failRun: (message: string) => void;
  resetRun: () => void;
};

export const useAnalysisStore = create<Selection & { run: RunState } & Actions>()((set) => ({
  patentId: null,
  companyId: null,
  run: initialRun,
  select: (selection) => set(selection),
  beginRun: () => set({ run: { ...initialRun, phase: "starting" } }),
  receive: (event) => set((state) => ({ run: applyEvent(state.run, event) })),
  failRun: (message) =>
    set((state) => ({ run: { ...state.run, phase: "error", error: message } })),
  resetRun: () => set({ run: initialRun }),
}));
