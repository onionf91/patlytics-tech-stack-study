import { useQuery } from "@tanstack/react-query";
import { apiGet } from "@/lib/api/client";
import type { Company, PatentSummary } from "@/lib/api/types";
import { queryKeys } from "@/lib/query-keys";

// The catalog changes rarely, so it stays fresh for five minutes.
const CATALOG_STALE_MS = 5 * 60 * 1000;

export function usePatents() {
  return useQuery({
    queryKey: queryKeys.patents,
    queryFn: ({ signal }) => apiGet<PatentSummary[]>("/patents", signal),
    staleTime: CATALOG_STALE_MS,
  });
}

export function useCompanies() {
  return useQuery({
    queryKey: queryKeys.companies,
    queryFn: ({ signal }) => apiGet<Company[]>("/companies", signal),
    staleTime: CATALOG_STALE_MS,
  });
}
