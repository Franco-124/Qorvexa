import type { Metadata } from "next";

import { AgentBreakdown } from "@/components/breakdown";
import { FilterBar } from "@/components/filter-bar";

export const metadata: Metadata = { title: "Agents" };

export default function AgentsPage() {
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">Agents</h1>
      <FilterBar />
      <AgentBreakdown />
    </div>
  );
}
