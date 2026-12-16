// One place for cache keys, so readers and invalidation always agree.
export const queryKeys = {
  patents: ["patents"] as const,
  companies: ["companies"] as const,
  analyses: ["analyses"] as const,
  analysis: (id: number) => ["analyses", id] as const,
};
