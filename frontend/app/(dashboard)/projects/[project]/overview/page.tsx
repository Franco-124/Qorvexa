import type { Metadata } from "next";

import { FilterBar } from "@/components/filter-bar";

export const metadata: Metadata = { title: "Overview" };

export default function OverviewPage() {
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">Overview</h1>
      <FilterBar />
      <p className="text-sm text-muted-foreground">The charts are under construction.</p>
    </div>
  );
}
