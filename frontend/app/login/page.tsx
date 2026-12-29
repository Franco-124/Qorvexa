import type { Metadata } from "next";
import Image from "next/image";

import { safeNextPath } from "@/lib/login-path";

import { LoginForm } from "./login-form";

export const metadata: Metadata = { title: "Log in" };

export default async function LoginPage({ searchParams }: PageProps<"/login">) {
  const { next } = await searchParams;
  return (
    <main className="mx-auto flex min-h-dvh max-w-sm flex-col justify-center gap-6 p-6">
      <div className="flex items-center gap-3">
        <Image src="/qorvexa-mark.svg" alt="" width={32} height={32} unoptimized priority />
        <h1 className="text-xl font-semibold">Log in to Qorvexa</h1>
      </div>
      <LoginForm next={safeNextPath(typeof next === "string" ? next : undefined)} />
    </main>
  );
}
