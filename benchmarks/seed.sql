-- 1,000,000 spans of the last 24 hours in the project :project, as 100,000 traces with 10 spans.
-- Each trace has a root, 4 LLM calls and 5 tools. 2% of the calls fail, and 5% have no price.
-- The spans need their traces to exist, and the totals of the traces come from the spans.
CREATE TEMP TABLE seeded (LIKE spans);

INSERT INTO seeded (
    project_id, span_id, trace_id, parent_span_id, event_id, kind, name, agent_name, workflow_name, environment,
    status, error_type, start_time, end_time, duration_ms, provider, model, input_tokens, output_tokens,
    cached_input_tokens, cost_amount, cost_currency, cost_source, cost_reason, metadata, sdk_name, sdk_version, ingested_at
)
SELECT
    :'project', lpad(to_hex(t * 10 + s), 16, '0'), lpad(to_hex(t), 32, '0'),
    CASE WHEN s > 0 THEN lpad(to_hex(t * 10), 16, '0') END, gen_random_uuid(),
    CASE WHEN s = 0 THEN 'trace' WHEN llm THEN 'llm' ELSE 'tool' END,
    CASE WHEN s = 0 THEN 'answer' WHEN llm THEN 'chat' ELSE 'search' END,
    'agent-' || t % 20, 'workflow-' || t % 8, 'production',
    CASE WHEN failed THEN 'error' ELSE 'success' END, CASE WHEN failed THEN 'RateLimitError' END,
    start, start + took * interval '1 millisecond', took,
    CASE WHEN llm THEN 'openai' END, CASE WHEN llm THEN 'model-' || (t + s) % 12 END,
    CASE WHEN llm THEN 500 + t % 3000 END, CASE WHEN llm THEN 50 + t % 800 END, CASE WHEN llm THEN t % 400 END,
    CASE WHEN priced THEN (100 + t % 5000) * 0.000001 END, CASE WHEN priced THEN 'USD' END,
    CASE WHEN priced THEN 'calculated' WHEN llm THEN 'unavailable' END,
    CASE WHEN llm AND NOT priced THEN 'unknown_model' END,
    jsonb_build_object('customer', t % 1000), 'qorvexa-python', '0.0.0', now()
FROM generate_series(1, 100000) AS t
CROSS JOIN generate_series(0, 9) AS s
CROSS JOIN LATERAL (SELECT s BETWEEN 1 AND 4 AS llm) AS a
CROSS JOIN LATERAL (
    SELECT
        llm AND (t + s) % 50 = 0 AS failed,
        llm AND (t + s) % 20 <> 0 AS priced,
        (20 + (t * 7919 + s * 104729) % 4000)::float8 AS took,
        now() - (t * 0.86 + 5) * interval '1 second' + s * interval '100 milliseconds' AS start
) AS b;

INSERT INTO traces (
    project_id, trace_id, root_span_id, name, agent_name, workflow_name, environment, status, start_time, end_time,
    duration_ms, span_count, llm_call_count, error_count, usage_unknown_count, input_tokens, output_tokens,
    cached_input_tokens, reasoning_tokens, cost_amount, cost_currency, cost_unavailable_count, cost_estimated_count,
    metadata, created_at, updated_at
)
SELECT
    project_id, trace_id, min(span_id), 'answer', min(agent_name), min(workflow_name), 'production',
    CASE WHEN bool_or(status = 'error') THEN 'error' ELSE 'success' END, min(start_time), max(end_time),
    extract(epoch FROM max(end_time) - min(start_time)) * 1000, count(*), count(*) FILTER (WHERE kind = 'llm'),
    count(*) FILTER (WHERE status = 'error'), 0, coalesce(sum(input_tokens), 0), coalesce(sum(output_tokens), 0),
    coalesce(sum(cached_input_tokens), 0), 0, coalesce(sum(cost_amount), 0), 'USD',
    count(*) FILTER (WHERE cost_source = 'unavailable'), 0, '{}', now(), now()
FROM seeded
GROUP BY project_id, trace_id;

INSERT INTO spans SELECT * FROM seeded;

ANALYZE spans, traces;
