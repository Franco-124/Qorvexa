import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api";

/** API_CONTRACTS §5. */
export type ApiKey = {
  id: string;
  name: string;
  prefix: string;
  created_at: string;
  last_used_at: string | null;
  revoked_at: string | null;
};

/** The only answer that carries the full key. */
export type CreatedApiKey = ApiKey & { secret: string };

const keysOf = (projectId: string) => ["projects", projectId, "keys"];

export function useApiKeys(projectId: string) {
  return useQuery({
    queryKey: keysOf(projectId),
    queryFn: ({ signal }) => api<{ data: ApiKey[] }>(`/projects/${projectId}/keys`, { signal }),
    select: ({ data }) => data,
  });
}

export function useCreateApiKey(projectId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (name: string) =>
      api<CreatedApiKey>(`/projects/${projectId}/keys`, { method: "POST", body: { name } }),
    onSuccess: () => client.invalidateQueries({ queryKey: keysOf(projectId) }),
    // The secret must not outlive the page that shows it.
    gcTime: 0,
  });
}

export function useRevokeApiKey(projectId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (keyId: string) =>
      api(`/projects/${projectId}/keys/${keyId}`, { method: "DELETE" }),
    onSuccess: () => client.invalidateQueries({ queryKey: keysOf(projectId) }),
  });
}
