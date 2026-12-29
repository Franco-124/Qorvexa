import { keepPreviousData, useInfiniteQuery } from "@tanstack/react-query";
import { useSearchParams } from "next/navigation";

import { useProject } from "@/components/project-provider";
import type { TraceSummary } from "@/lib/analytics";
import { api } from "@/lib/api";
import { toApiQuery, toCacheKey } from "@/lib/filters";

export const SORTS = [
  { value: "-start_time", label: "Newest first" },
  { value: "start_time", label: "Oldest first" },
  { value: "-cost", label: "Most expensive first" },
  { value: "-duration", label: "Slowest first" },
];

type TracePage = { data: TraceSummary[]; next_cursor: string | null; has_more: boolean };

/** `now` is that of the first page, so that every page is a part of the same range. */
type PageParam = { cursor: string; now: number } | null;

export function sortOf(search: URLSearchParams): string {
  return SORTS.find(({ value }) => value === search.get("sort"))?.value ?? SORTS[0].value;
}

/** The traces of the open project, page after page, with the filters and the sort of the address. */
export function useTraces() {
  const { project } = useProject();
  const search = useSearchParams();
  const projectId = project?.id ?? "";
  const sort = sortOf(search);
  return useInfiniteQuery({
    queryKey: ["traces", projectId, sort, toCacheKey(search)],
    initialPageParam: null as PageParam,
    queryFn: async ({ pageParam, signal }) => {
      const now = pageParam?.now ?? Date.now();
      const query = new URLSearchParams(toApiQuery(search, projectId, now));
      query.set("sort", sort);
      if (pageParam) query.set("cursor", pageParam.cursor);
      return { ...(await api<TracePage>(`/traces?${query}`, { signal })), now };
    },
    getNextPageParam: ({ next_cursor: cursor, now }): PageParam => cursor ? { cursor, now } : null,
    enabled: project !== null,
    placeholderData: (previous, query) =>
      query?.queryKey[1] === projectId ? keepPreviousData(previous) : undefined,
  });
}
