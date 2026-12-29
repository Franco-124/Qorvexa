"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { cn } from "@/lib/utils";

/** `root` is the path that marks the link as current, when it is not `href`. */
type NavLink = { label: string; href: string; root?: string };

function isInside(pathname: string, root: string): boolean {
  return pathname === root || (root !== "/" && pathname.startsWith(`${root}/`));
}

type NavLinksProps = { label: string; links: NavLink[]; className?: string };

export function NavLinks({ label, links, className }: NavLinksProps) {
  const pathname = usePathname();
  return (
    <nav aria-label={label} className={cn("flex gap-1 overflow-x-auto", className)}>
      {links.map(({ label: text, href, root = href }) => {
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
            {text}
          </Link>
        );
      })}
    </nav>
  );
}
