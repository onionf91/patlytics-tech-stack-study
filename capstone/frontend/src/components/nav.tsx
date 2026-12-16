import { Suspense } from "react";
import { ActiveNavLinks, NavLinks } from "./nav-links";

export function Nav() {
  return (
    <header className="border-b border-zinc-200 dark:border-zinc-800">
      <nav className="mx-auto flex max-w-5xl items-center gap-6 px-4 py-3">
        <span className="font-semibold">Patent infringement checker</span>
        {/* The current path is request-time data on dynamic routes. The prerendered
            shell shows the links unhighlighted until it is known. */}
        <Suspense fallback={<NavLinks pathname={null} />}>
          <ActiveNavLinks />
        </Suspense>
      </nav>
    </header>
  );
}
