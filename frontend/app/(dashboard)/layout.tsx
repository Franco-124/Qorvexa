import Image from "next/image";
import Link from "next/link";
import type { ReactNode } from "react";

import { LogoutButton } from "@/components/logout-button";
import { MainNav } from "@/components/main-nav";

export default function DashboardLayout({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col md:flex-row">
      <header className="flex items-center gap-4 border-b bg-card p-3 md:w-52 md:shrink-0 md:flex-col md:items-stretch md:border-r md:border-b-0">
        <Link href="/" className="flex items-center gap-2 px-2 py-1 font-semibold">
          <Image src="/qorvexa-mark.svg" alt="" width={22} height={22} unoptimized priority />
          <span className="max-md:sr-only">Qorvexa</span>
        </Link>
        <MainNav />
        <LogoutButton />
      </header>
      <main className="min-w-0 flex-1 p-4 md:p-6">{children}</main>
    </div>
  );
}
