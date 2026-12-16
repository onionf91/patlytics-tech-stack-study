// Friendly names for the generated OpenAPI types. Regenerate with `npm run generate`.
import type { components } from "./schema";

type Schemas = components["schemas"];

export type PatentSummary = Schemas["PatentSummary"];
export type PatentDetail = Schemas["PatentDetail"];
export type Claim = Schemas["ClaimOut"];
export type Company = Schemas["CompanyOut"];
export type Product = Schemas["ProductOut"];
export type Likelihood = Schemas["Likelihood"];
export type AnalysisStatus = Schemas["AnalysisStatus"];
export type AnalysisCreate = Schemas["AnalysisCreate"];
export type ProductResult = Schemas["ProductResultOut"];
export type AnalysisSummary = Schemas["AnalysisSummary"];
export type AnalysisDetail = Schemas["AnalysisDetail"];
export type AnalysisPage = Schemas["AnalysisPage"];

// Each member has a literal `event`, so `switch (e.event)` narrows without casts.
export type AnalysisEvent =
  | Schemas["AnalysisStartedEvent"]
  | Schemas["ProductResultEvent"]
  | Schemas["StreamEndEvent"]
  | Schemas["ErrorEvent"];
