"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { TracesTable } from "@/components/traces-table";
import { Button } from "@/components/ui/button";
import { EmptyNotice, ErrorNotice, LoadingNotice } from "@/components/ui/notice";
import { Select } from "@/components/ui/select";
import { withParam } from "@/lib/filters";
import { SORTS, sortOf, useTraces } from "@/lib/traces";
import { cn } from "@/lib/utils";

export function TracesPanel() {
  const traces = useTraces();
  // An error of a later page is shown below the pages that are already here.
  if (traces.error && !traces.data) {
    return <ErrorNotice error={traces.error} onRetry={() => void traces.refetch()} />;
  }
  if (!traces.data) return <LoadingNotice />;
  const rows = traces.data.pages.flatMap((page) => page.data);
  if (rows.length === 0) {
    return (
      <EmptyNotice title="No traces in this range">
        Choose a longer range or remove a filter.
      </EmptyNotice>
    );
  }
  return (
    <div className="space-y-4">
      <SortSelect />
      <div
        aria-busy={traces.isPlaceholderData}
        className={cn(
          "rounded-lg border bg-card transition-opacity",
          traces.isPlaceholderData && "opacity-60",
        )}
      >
        <TracesTable traces={rows} />
      </div>
      {traces.error ? (
        <ErrorNotice error={traces.error} onRetry={() => void traces.fetchNextPage()} />
      ) : (
        traces.hasNextPage && (
          <Button
            variant="outline"
            disabled={traces.isFetching}
            onClick={() => void traces.fetchNextPage()}
          >
            {traces.isFetchingNextPage ? "Loading…" : "Load more"}
          </Button>
        )
      )}
    </div>
  );
}

function SortSelect() {
  const search = useSearchParams();
  const pathname = usePathname();
  const router = useRouter();
  return (
    <Select
      aria-label="Sort"
      className="w-auto"
      value={sortOf(search)}
      onChange={(event) =>
        router.replace(pathname + withParam(search, "sort", event.target.value), { scroll: false })
      }
    >
      {SORTS.map(({ value, label }) => (
        <option key={value} value={value}>
          {label}
        </option>
      ))}
    </Select>
  );
}
