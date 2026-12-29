<p align="center">
  <img src="assets/brand/qorvexa-mark.svg" width="96" alt="Qorvexa logo">
</p>

<h1 align="center">Qorvexa</h1>

<p align="center">
  Open-source, self-hosted observability for LLM applications and AI agents.<br>
  Cost, tokens, latency, errors and execution traces — on your own infrastructure.
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-A78BFA" alt="License: Apache-2.0"></a>
  <img src="https://img.shields.io/badge/status-building%20MVP-orange" alt="Status: building the MVP">
</p>

> **Status:** the MVP design is approved and implementation has started (**Phase 1: SDK**, **Phase 2: backend**). There is no installable release yet.
> Follow the [roadmap](docs/MASTER_SPEC.md#18-implementation-roadmap) or watch the repository for `v0.1.0`.

## What it does

Qorvexa answers the questions every team running LLMs in production eventually asks:

- **How much does it cost?** Per call, per trace, per agent, per workflow, per model.
- **Where does the time go?** Latency per operation, P50/P95/P99.
- **What failed?** Errors and status across the whole execution tree.
- **What happened?** Nested traces and spans for agents, tools and LLM calls.

It is framework agnostic, provider agnostic (OpenAI and Anthropic first), private by default
(prompts and completions are **not** captured unless you enable it) and never sends data to the maintainers.

## How it will work

```python
from qorvexa import Client

client = Client(api_key="qvx_...", endpoint="http://localhost:8000")

with client.trace("customer-support-agent"):
    with client.span("retrieve-context"):
        context = retrieve_context()
    with client.span("generate-response"):
        response = generate_response(context)
```

Python SDK → FastAPI backend → PostgreSQL → Next.js dashboard, deployed with one `docker compose up`.

## Documentation

| Document | Purpose |
|---|---|
| [QUICKSTART.md](docs/QUICKSTART.md) | From nothing to the cost of your first call |
| [OpenAI](docs/guides/OPENAI.md), [Anthropic](docs/guides/ANTHROPIC.md) | What is recorded, streaming and async |
| [Your own agents](docs/guides/INSTRUMENTATION.md) | Agents, tools, any provider, threads and services |
| [MASTER_SPEC.md](docs/MASTER_SPEC.md) | Authoritative product and technical specification |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | Components, flows, deployment, guarantees |
| [DEPLOYMENT.md](docs/DEPLOYMENT.md) | Install, TLS, backups, upgrades, troubleshooting |
| [RELEASING.md](docs/RELEASING.md) | How a version is published |
| [PRIVACY.md](docs/PRIVACY.md) | What is stored, for how long, and how to delete it |
| [SECURITY_REVIEW.md](docs/SECURITY_REVIEW.md) | What was checked before v0.1.0, and the accepted risks |
| [BENCHMARKS.md](docs/BENCHMARKS.md) | Measured speed, and how to repeat it |
| [DATA_MODEL.md](docs/DATA_MODEL.md) | PostgreSQL schema, constraints, indexes, data lifecycle |
| [API_CONTRACTS.md](docs/API_CONTRACTS.md) | REST API: auth, projects, keys, traces, analytics, pricing |
| [EVENT_SCHEMA.md](docs/EVENT_SCHEMA.md) | Ingestion wire format v1 and usage normalization |
| [SDK_API.md](docs/SDK_API.md) | Python SDK public API |
| [IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md) | Phases, work units and gates to v0.1.0 |
| [ADRs](docs/adr/README.md) | Architecture decisions and spec corrections |

<p align="center">
  <img src="docs/diagrams/system-overview.png" alt="Qorvexa system overview" width="860">
</p>

## License

[Apache License 2.0](LICENSE).
