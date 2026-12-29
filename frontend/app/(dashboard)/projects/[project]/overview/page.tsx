import type { Metadata } from "next";

export const metadata: Metadata = { title: "Overview" };

export default function OverviewPage() {
  return (
    <div className="space-y-2">
      <h1 className="text-xl font-semibold">Overview</h1>
      <p className="text-sm text-muted-foreground">The charts are under construction.</p>
    </div>
  );
}
