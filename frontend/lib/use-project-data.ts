import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useSearchParams } from "next/navigation";

import { useProject } from "@/components/project-provider";
import { api } from "@/lib/api";
import { toApiQuery, toCacheKey } from "@/lib/filters";

/** Reads `path` for the open project, with the filters of the address and an `extra` query. */
export function useProjectData<T>(path: string, extra = "") {
  const { project } = useProject();
  const search = useSearchParams();
  const projectId = project?.id ?? "";
  return useQuery({
    queryKey: ["project-data", projectId, path, extra, toCacheKey(search)],
    queryFn: ({ signal }) =>
      api<T>(`${path}?${toApiQuery(search, projectId, Date.now())}&${extra}`, { signal }),
    enabled: project !== null,
    // The last data stays on screen while a new filter loads, but never that of another project.
    placeholderData: (previous, query) =>
      query?.queryKey[1] === projectId ? keepPreviousData(previous) : undefined,
  });
}
