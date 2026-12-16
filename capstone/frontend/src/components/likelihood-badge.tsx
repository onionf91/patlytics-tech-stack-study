import type { Likelihood } from "@/lib/api/types";
import { cn } from "@/lib/utils";

// Complete class strings, so Tailwind's scanner can see every one of them.
const STYLES: Record<Likelihood, string> = {
  high: "bg-red-100 text-red-800 dark:bg-red-950 dark:text-red-200",
  medium: "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-200",
  low: "bg-sky-100 text-sky-800 dark:bg-sky-950 dark:text-sky-200",
  none: "bg-zinc-100 text-zinc-600 dark:bg-zinc-800 dark:text-zinc-300",
};

const LABELS: Record<Likelihood, string> = {
  high: "High",
  medium: "Medium",
  low: "Low",
  none: "None",
};

export function LikelihoodBadge({ likelihood }: { likelihood: Likelihood | null }) {
  if (likelihood === null) return null;
  return (
    <span className={cn("rounded-full px-2 py-0.5 text-xs font-medium", STYLES[likelihood])}>
      {LABELS[likelihood]}
    </span>
  );
}
