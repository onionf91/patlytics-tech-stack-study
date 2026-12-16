import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRef } from "react";
import { streamAnalysis } from "@/lib/api/client";
import type { AnalysisCreate } from "@/lib/api/types";
import { queryKeys } from "@/lib/query-keys";
import { useAnalysisStore } from "@/stores/analysis-store";

/**
 * Runs an analysis. Stream events go to the Zustand store; when the run settles,
 * the saved-analyses cache is invalidated so the history page refetches.
 * The run is not tied to the component: it keeps filling the store if the user
 * visits another page, and stops only on cancel.
 */
export function useRunAnalysis() {
  const queryClient = useQueryClient();
  const controller = useRef<AbortController | null>(null);

  const mutation = useMutation({
    mutationFn: async (body: AnalysisCreate) => {
      const { beginRun, receive, failRun } = useAnalysisStore.getState();
      controller.current?.abort();
      const current = new AbortController();
      controller.current = current;
      beginRun();
      try {
        // An event already read when the user cancels must not reach the store.
        const deliver: typeof receive = (event) => {
          if (!current.signal.aborted) receive(event);
        };
        await streamAnalysis(body, deliver, current.signal);
      } catch (error) {
        if (current.signal.aborted) return;
        failRun(error instanceof Error ? error.message : "The request failed");
        return;
      }
      if (current.signal.aborted) return;
      // The server always ends with stream-end or error. Anything else is a dropped connection.
      const { phase } = useAnalysisStore.getState().run;
      if (phase === "starting" || phase === "running") {
        failRun("The connection closed before the analysis finished.");
      }
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: queryKeys.analyses }),
  });

  const cancel = () => {
    controller.current?.abort();
    useAnalysisStore.getState().resetRun();
  };

  return { start: mutation.mutate, cancel };
}
