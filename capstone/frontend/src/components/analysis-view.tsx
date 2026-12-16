"use client";

import { useMemo, useState } from "react";
import type { Company, PatentDetail, Product, ProductResult } from "@/lib/api/types";
import { cn } from "@/lib/utils";
import { CitedText } from "./cited-text";
import { LikelihoodBadge } from "./likelihood-badge";

/**
 * One analysis: products on the left, the patent's claims on the right.
 * Used for both a run in progress and a saved analysis, so the two look the same.
 */
export function AnalysisView({
  patent,
  company,
  products,
  results,
  pending,
}: {
  patent: PatentDetail;
  company: Company;
  products: Product[];
  results: Record<number, ProductResult>;
  pending: boolean;
}) {
  const [activeClaim, setActiveClaim] = useState<number | null>(null);
  const knownClaims = useMemo(() => new Set(patent.claims.map((c) => c.number)), [patent]);
  const citedClaims = useMemo(
    () => new Set(Object.values(results).flatMap((r) => r.relevant_claims)),
    [results],
  );

  const showClaim = (claim: number) => {
    setActiveClaim(claim);
    document.getElementById(`claim-${claim}`)?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  };

  return (
    <div className="grid gap-6 md:grid-cols-5">
      <section className="space-y-3 md:col-span-3" aria-label="Product results">
        <h2 className="text-sm font-medium text-zinc-500">
          {company.name} · {Object.keys(results).length} of {products.length} products analyzed
        </h2>
        {products.map((product) => (
          <ProductCard
            key={product.id}
            product={product}
            result={results[product.id]}
            pending={pending}
            knownClaims={knownClaims}
            onCite={showClaim}
          />
        ))}
      </section>

      <aside className="md:col-span-2" aria-label="Patent claims">
        <div className="space-y-2 md:sticky md:top-4">
          <h2 className="text-sm font-medium text-zinc-500">
            {patent.publication_number} · {patent.title}
          </h2>
          <ol className="space-y-2">
            {patent.claims.map((claim) => (
              <li
                key={claim.number}
                id={`claim-${claim.number}`}
                className={cn(
                  "rounded-md border border-zinc-200 p-3 text-sm transition-colors dark:border-zinc-800",
                  !citedClaims.has(claim.number) && "text-zinc-400",
                  activeClaim === claim.number &&
                    "border-indigo-400 bg-indigo-50 text-zinc-900 dark:border-indigo-500 dark:bg-indigo-950 dark:text-zinc-100",
                )}
              >
                <span className="mr-2 font-mono text-xs">{claim.number}</span>
                {claim.text}
              </li>
            ))}
          </ol>
        </div>
      </aside>
    </div>
  );
}

function ProductCard({
  product,
  result,
  pending,
  knownClaims,
  onCite,
}: {
  product: Product;
  result: ProductResult | undefined;
  pending: boolean;
  knownClaims: ReadonlySet<number>;
  onCite: (claim: number) => void;
}) {
  return (
    <article className="rounded-lg border border-zinc-200 p-4 dark:border-zinc-800">
      <header className="flex items-center justify-between gap-3">
        <h3 className="font-medium">{product.name}</h3>
        {result && <LikelihoodBadge likelihood={result.likelihood} />}
      </header>
      <p className="mt-1 text-sm text-zinc-500">{product.description}</p>
      <div className="mt-3 border-t border-zinc-100 pt-3 dark:border-zinc-800">
        {result ? (
          result.error ? (
            <p role="alert" className="text-sm text-red-700 dark:text-red-300">
              This product could not be analyzed: {result.error}
            </p>
          ) : (
            <CitedText text={result.explanation} knownClaims={knownClaims} onCite={onCite} />
          )
        ) : pending ? (
          <div className="space-y-2" aria-label="Analyzing" role="status">
            <div className="h-3 w-full animate-pulse rounded bg-zinc-200 dark:bg-zinc-800" />
            <div className="h-3 w-2/3 animate-pulse rounded bg-zinc-200 dark:bg-zinc-800" />
          </div>
        ) : (
          <p className="text-sm text-zinc-400">Not analyzed.</p>
        )}
      </div>
    </article>
  );
}
