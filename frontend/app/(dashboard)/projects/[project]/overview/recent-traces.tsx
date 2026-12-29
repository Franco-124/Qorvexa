import Link from "next/link";

import { TracesTable } from "@/components/traces-table";
import type { TraceSummary } from "@/lib/analytics";

export function RecentTraces({ traces, allHref }: { traces: TraceSummary[]; allHref: string }) {
  return (
    <section aria-label="Recent traces" className="rounded-lg border bg-card">
      <div className="flex items-baseline justify-between p-4 pb-2">
        <h2 className="text-sm font-medium">Recent traces</h2>
        <Link href={allHref} className="text-sm text-primary underline">
          See all
        </Link>
      </div>
      <TracesTable traces={traces} />
    </section>
  );
}
