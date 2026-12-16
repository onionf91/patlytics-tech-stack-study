import { useMemo } from "react";
import { splitCitations } from "@/lib/citations";

/** Renders model output with each [n] as a button that points at claim n. */
export function CitedText({
  text,
  knownClaims,
  onCite,
}: {
  text: string;
  knownClaims: ReadonlySet<number>;
  onCite: (claim: number) => void;
}) {
  const parts = useMemo(() => splitCitations(text, knownClaims), [text, knownClaims]);
  return (
    <p className="text-sm leading-relaxed">
      {parts.map((part, index) => {
        if (part.kind === "text") return <span key={index}>{part.text}</span>;
        if (!part.known) {
          return (
            <span key={index} title="This claim does not exist in the patent" className="text-zinc-400">
              [{part.claim}?]
            </span>
          );
        }
        return (
          <button
            key={index}
            type="button"
            onClick={() => onCite(part.claim)}
            aria-label={`Show claim ${part.claim}`}
            className="mx-0.5 rounded bg-indigo-100 px-1 font-mono text-xs text-indigo-800 hover:bg-indigo-200 dark:bg-indigo-950 dark:text-indigo-200 dark:hover:bg-indigo-900"
          >
            {part.claim}
          </button>
        );
      })}
    </p>
  );
}
