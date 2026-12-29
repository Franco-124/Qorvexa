import type { Metadata } from "next";

import { ModelBreakdown } from "@/components/breakdown";
import { FilterBar } from "@/components/filter-bar";

export const metadata: Metadata = { title: "Models" };

export default function ModelsPage() {
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">Models</h1>
      <FilterBar />
      <ModelBreakdown />
    </div>
  );
}
