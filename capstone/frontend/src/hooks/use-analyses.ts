import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { ApiError, apiGet } from "@/lib/api/client";
import type { AnalysisDetail, AnalysisPage } from "@/lib/api/types";
import { queryKeys } from "@/lib/query-keys";

const PAGE_SIZE = 10;

export function useAnalysisHistory() {
  return useInfiniteQuery({
    queryKey: queryKeys.analyses,
    initialPageParam: null as number | null,
    queryFn: ({ pageParam, signal }) => {
      const params = new URLSearchParams({ limit: String(PAGE_SIZE) });
      if (pageParam !== null) params.set("before", String(pageParam));
      return apiGet<AnalysisPage>(`/analyses?${params}`, signal);
    },
    // The server's keyset cursor; null means there is no next page.
    getNextPageParam: (lastPage) => lastPage.next_before,
  });
}

export function useAnalysis(id: number) {
  return useQuery({
    queryKey: queryKeys.analysis(id),
    queryFn: ({ signal }) => apiGet<AnalysisDetail>(`/analyses/${id}`, signal),
    enabled: Number.isInteger(id) && id > 0,
    // A missing analysis will not appear by asking again.
    retry: (failures, error) =>
      !(error instanceof ApiError && error.status === 404) && failures < 2,
  });
}
