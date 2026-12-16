"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/utils";

const LINKS = [
  { href: "/", label: "New analysis" },
  { href: "/analyses", label: "Saved analyses" },
];

export function NavLinks({ pathname }: { pathname: string | null }) {
  return LINKS.map(({ href, label }) => {
    const active =
      pathname !== null && (href === "/" ? pathname === "/" : pathname.startsWith(href));
    return (
      <Link
        key={href}
        href={href}
        aria-current={active ? "page" : undefined}
        className={cn(
          "text-sm text-zinc-500 hover:text-zinc-900 dark:hover:text-zinc-100",
          active && "font-medium text-zinc-900 dark:text-zinc-100",
        )}
      >
        {label}
      </Link>
    );
  });
}

export function ActiveNavLinks() {
  return <NavLinks pathname={usePathname()} />;
}
