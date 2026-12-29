/** Time range and filters of the pages of a project. They live in the address, to share them. */

const HOUR = 3_600_000;
export const RANGES = [
  { value: "1h", label: "Last hour", length: HOUR },
  { value: "24h", label: "Last 24 hours", length: 24 * HOUR },
  { value: "7d", label: "Last 7 days", length: 7 * 24 * HOUR },
  { value: "30d", label: "Last 30 days", length: 30 * 24 * HOUR },
  { value: "90d", label: "Last 90 days", length: 90 * 24 * HOUR },
];
const DEFAULT_RANGE = RANGES[1];

/** The filters of API_CONTRACTS §1.4, with the names of the API. */
export const DIMENSIONS = [
  { name: "provider", label: "Provider" },
  { name: "model", label: "Model" },
  { name: "agent", label: "Agent" },
  { name: "workflow", label: "Workflow" },
  { name: "environment", label: "Environment" },
  { name: "status", label: "Status" },
];
const METADATA = "metadata.";

export type Filter = { name: string; label: string; value: string };

export function rangeOf(search: URLSearchParams): (typeof RANGES)[number] {
  return RANGES.find(({ value }) => value === search.get("range")) ?? DEFAULT_RANGE;
}

export function filtersOf(search: URLSearchParams): Filter[] {
  return [...search].flatMap(([name, value]) => {
    if (name.startsWith(METADATA)) return [{ name, label: name.slice(METADATA.length), value }];
    const dimension = DIMENSIONS.find((candidate) => candidate.name === name);
    return dimension ? [{ ...dimension, value }] : [];
  });
}

/** The parameters of a request. A range ends when the request is made, so it moves with time. */
export function toApiQuery(search: URLSearchParams, projectId: string, now: number): string {
  const query = new URLSearchParams({
    project_id: projectId,
    from: new Date(now - rangeOf(search).length).toISOString(),
    to: new Date(now).toISOString(),
  });
  for (const { name, value } of filtersOf(search)) query.set(name, value);
  return query.toString();
}

/** What identifies the data in the cache: the range by name, not by its changing dates. */
export function toCacheKey(search: URLSearchParams): string {
  const filters = filtersOf(search).map(({ name, value }) => [name, value]);
  return JSON.stringify([rangeOf(search).value, ...filters.sort()]);
}

/** The same address with one parameter changed, or removed when it has no value. */
export function withParam(search: URLSearchParams, name: string, value: string | null): string {
  const next = new URLSearchParams(search);
  if (value === null) next.delete(name);
  else next.set(name, value);
  return `?${next}`;
}

/** `tier=gold` as the parameter `metadata.tier`, or `null` when it has no key or no value. */
export function parseMetadata(text: string): { name: string; value: string } | null {
  const [, key, value] = /^([^=]{1,64})=(.+)$/.exec(text.trim()) ?? [];
  return key ? { name: METADATA + key.trim(), value: value.trim() } : null;
}
