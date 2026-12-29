"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { cn } from "@/lib/utils";

const SECTIONS = [
  { label: "Overview", href: "/", root: "/" },
  { label: "Settings", href: "/settings/account", root: "/settings" },
];

function isInside(pathname: string, root: string): boolean {
  return pathname === root || (root !== "/" && pathname.startsWith(`${root}/`));
}

export function MainNav() {
  const pathname = usePathname();
  return (
    <nav aria-label="Main" className="flex flex-1 gap-1 overflow-x-auto md:flex-col">
      {SECTIONS.map(({ label, href, root }) => {
        const current = isInside(pathname, root);
        return (
          <Link
            key={href}
            href={href}
            aria-current={current ? "page" : undefined}
            className={cn(
              "rounded-md px-2 py-1.5 text-sm text-muted-foreground outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring",
              current && "bg-accent text-foreground",
            )}
          >
            {label}
          </Link>
        );
      })}
    </nav>
  );
}
