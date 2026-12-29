import type { Metadata } from "next";

import { FilterBar } from "@/components/filter-bar";

import { TracesPanel } from "./traces-panel";

export const metadata: Metadata = { title: "Traces" };

export default function TracesPage() {
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">Traces</h1>
      <FilterBar />
      <TracesPanel />
    </div>
  );
}
