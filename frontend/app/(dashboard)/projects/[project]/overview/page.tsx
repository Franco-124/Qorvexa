import type { Metadata } from "next";

import { FilterBar } from "@/components/filter-bar";

import { OverviewPanel } from "./overview-panel";

export const metadata: Metadata = { title: "Overview" };

export default function OverviewPage() {
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">Overview</h1>
      <FilterBar />
      <OverviewPanel />
    </div>
  );
}
