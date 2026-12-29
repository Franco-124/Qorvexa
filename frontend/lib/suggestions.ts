import { useQuery } from "@tanstack/react-query";

import { useProject } from "@/components/project-provider";
import { api } from "@/lib/api";
import { toApiQuery } from "@/lib/filters";

/** Where the known values of a dimension are. The others have no list. */
const SOURCES: Record<string, { path: string; field: string } | undefined> = {
  provider: { path: "/analytics/models", field: "provider" },
  model: { path: "/analytics/models", field: "model" },
  agent: { path: "/analytics/agents", field: "agent_name" },
  workflow: { path: "/analytics/workflows", field: "workflow_name" },
};
const RECENT = new URLSearchParams({ range: "30d" });

/** Values seen in the last 30 days. Without them the admin can still type one. */
export function useSuggestions(dimension: string): string[] {
  const { project } = useProject();
  const source = SOURCES[dimension];
  const { data } = useQuery({
    queryKey: ["suggestions", project?.id, source?.path],
    queryFn: ({ signal }) =>
      api<{ data: Record<string, string>[] }>(
        `${source?.path}?${toApiQuery(RECENT, project?.id ?? "", Date.now())}`,
        { signal },
      ),
    enabled: Boolean(project && source),
  });
  if (!source || !data) return [];
  return [...new Set(data.data.map((row) => row[source.field]))].sort();
}
