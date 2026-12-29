"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";

const LABELS = { idle: "Copy", copied: "Copied", failed: "Select and copy it yourself" };

export function CodeBlock({ code, label }: { code: string; label: string }) {
  const [state, setState] = useState<keyof typeof LABELS>("idle");

  async function copy() {
    try {
      // Missing when the dashboard is served over plain HTTP from another host.
      await navigator.clipboard.writeText(code);
      setState("copied");
    } catch {
      setState("failed");
    }
  }

  return (
    <figure className="rounded-md border bg-background">
      <figcaption className="flex items-center justify-between gap-2 border-b py-1 pr-1 pl-3 text-xs text-muted-foreground">
        {label}
        <Button variant="ghost" size="sm" aria-label={`Copy ${label}`} onClick={copy}>
          <span aria-live="polite">{LABELS[state]}</span>
        </Button>
      </figcaption>
      <pre className="overflow-x-auto p-3 font-mono text-xs leading-relaxed">
        <code>{code}</code>
      </pre>
    </figure>
  );
}
