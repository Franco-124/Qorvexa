/** What the analytics endpoints return (API_CONTRACTS §7 and §8). Amounts are decimal strings. */

/** The sum of the known costs: a lower bound unless `complete`, `null` when none is known. */
export type Cost = {
  amount: string | null;
  currency: string;
  unavailable_count: number;
  estimated_count: number;
  complete: boolean;
};

export type Tokens = {
  input: number | null;
  output: number | null;
  cached_input: number | null;
  reasoning: number | null;
  unknown_count: number;
};

export type Latency = {
  avg: number | null;
  p50: number | null;
  p95: number | null;
  p99: number | null;
};

export type TraceSummary = {
  trace_id: string;
  name: string | null;
  status: string;
  agent_name: string | null;
  workflow_name: string | null;
  environment: string | null;
  start_time: string;
  duration_ms: number;
  span_count: number;
  llm_call_count: number;
  error_count: number;
  providers: string[];
  tokens: Tokens;
  cost: Cost;
};

export type SeriesRange = { from: string; to: string; interval: string };

export type OverviewPoint = {
  t: string;
  cost: string | null;
  tokens: number | null;
  requests: number;
  errors: number;
};

type Share = { provider: string; requests: number; cost: string | null };

export type Overview = {
  range: SeriesRange;
  totals: {
    cost: Cost;
    tokens: Tokens;
    requests: number;
    traces: number;
    latency_ms: Latency;
    error_rate: number | null;
  };
  series: OverviewPoint[];
  by_provider: Share[];
  by_model: (Share & { model: string })[];
  recent_traces: TraceSummary[];
};

/** Input and output together. `null` when neither is known. */
export function totalTokens({ input, output }: Tokens): number | null {
  return input === null && output === null ? null : (input ?? 0) + (output ?? 0);
}

type Breakdown = {
  cost: Cost;
  cost_per_execution: string | null;
  tokens: Tokens;
  latency_ms: Latency;
  error_rate: number | null;
};
export type ModelRow = Breakdown & { provider: string; model: string; requests: number };
export type AgentRow = Breakdown & { agent_name: string; executions: number };
export type WorkflowRow = Breakdown & {
  workflow_name: string;
  executions: number;
  agents: string[];
};

/** `group` is `null` for the calls without a name. */
export type CostGroup = {
  group: string | null;
  total: Cost;
  series: { t: string; cost: string | null; unavailable_count: number }[];
};

export type CostSeries = { range: SeriesRange; groups: CostGroup[]; omitted_groups: number };
