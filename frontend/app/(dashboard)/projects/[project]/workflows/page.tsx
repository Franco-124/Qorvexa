import type { Metadata } from "next";

import { WorkflowBreakdown } from "@/components/breakdown";
import { FilterBar } from "@/components/filter-bar";

export const metadata: Metadata = { title: "Workflows" };

export default function WorkflowsPage() {
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">Workflows</h1>
      <FilterBar />
      <WorkflowBreakdown />
    </div>
  );
}
