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
  <img src="https://img.shields.io/badge/status-design%20phase-orange" alt="Status: design phase">
</p>

> **Status:** Qorvexa is in **Phase 0 (architecture and contracts)**. There is no installable release yet.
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
| [MASTER_SPEC.md](docs/MASTER_SPEC.md) | Authoritative product and technical specification |

Design documents (architecture, data model, API contracts, SDK API, implementation plan) are being written in Phase 0.

## License

[Apache License 2.0](LICENSE).
