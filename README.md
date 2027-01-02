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
  <img src="https://img.shields.io/badge/status-pre--release%200.1.0rc1-orange" alt="Status: pre-release 0.1.0rc1">
</p>

> **Status:** the first pre-release, `0.1.0rc1`, is on [PyPI](https://pypi.org/project/qorvexa/) and GHCR. Every feature of the
> MVP is built and tested. Try it, and [tell us](https://github.com/Franco-124/Qorvexa/issues) where you got stuck.

<p align="center">
  <img src="assets/screenshots/demo.gif" width="860" alt="The overview, the agents, the list of traces and one trace with a failed call">
</p>

## What it does

- **How much does it cost?** By model, agent, workflow and execution. A cost that is not known is shown as unknown, never as zero.
- **Where does the time go?** Average, P50, P95 and P99, and the time of each step.
- **What failed?** The step, with its error, inside the execution that contains it.
- **What happened?** The tree of agents, tools and LLM calls of each execution.

It works with any framework. It is private by default: prompts and answers are [not stored unless you ask](docs/PRIVACY.md), and
nothing is ever sent to the maintainers.

## Install

You need Docker with Compose 2.20 or later.

```bash
git clone https://github.com/Franco-124/Qorvexa.git
cd Qorvexa
cp .env.example .env      # then set the three required values
docker compose up -d --wait
```

Open <http://localhost:3000>, create a project and a key, and add the SDK to your application:

```bash
pip install qorvexa==0.1.0rc1
```

The [Quickstart](docs/QUICKSTART.md) takes you to your first trace:

```python
from openai import OpenAI
from qorvexa import Client, instrument_openai

qx = Client()  # reads QORVEXA_API_KEY and QORVEXA_ENDPOINT
openai = instrument_openai(OpenAI(), qx)

with qx.trace("answer-question", agent="support-agent"):
    with qx.span("find-order", kind="tool"):
        order = find_order()
    openai.chat.completions.create(model="gpt-5.4-mini", messages=build_messages(order))
```

If Qorvexa is down, your application does not notice: the SDK sends in the background and never raises.

## Supported providers

| Provider | Support |
|---|---|
| [OpenAI](docs/guides/OPENAI.md) | Automatic: Chat Completions and Responses, streaming, async |
| [Anthropic](docs/guides/ANTHROPIC.md) | Automatic: Messages, streaming, async |
| Any other | [By hand](docs/guides/INSTRUMENTATION.md#record-a-call-to-any-provider), with your own prices |

The prices of the current models of OpenAI and Anthropic are included. You can add and change prices in the dashboard.

<p align="center">
  <img src="assets/screenshots/trace.png" width="860" alt="One execution with its steps on a time line, and the error of the call that failed">
</p>

## How it works

Python SDK → FastAPI backend → PostgreSQL → Next.js dashboard. PostgreSQL is the only thing that keeps data.

<p align="center">
  <img src="docs/diagrams/system-overview.png" alt="Qorvexa system overview" width="860">
</p>

## Documentation

| Document | Purpose |
|---|---|
| [QUICKSTART.md](docs/QUICKSTART.md) | From nothing to the cost of your first call |
| [OpenAI](docs/guides/OPENAI.md), [Anthropic](docs/guides/ANTHROPIC.md) | What is recorded, streaming and async |
| [Your own agents](docs/guides/INSTRUMENTATION.md) | Agents, tools, any provider, threads and services |
| [MASTER_SPEC.md](docs/MASTER_SPEC.md) | Authoritative product and technical specification |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | Components, flows, deployment, guarantees |
| [DEPLOYMENT.md](docs/DEPLOYMENT.md) | Install, TLS, backups, upgrades, troubleshooting |
| [CHANGELOG.md](CHANGELOG.md) | What changed in each version |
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

## Roadmap

- **v0.2:** a TypeScript SDK, more providers, and integrations with LangGraph and CrewAI.
- **v0.3:** OpenTelemetry, MCP, budgets and alerts.

The [specification](docs/MASTER_SPEC.md#18-implementation-roadmap) has the details.

## Contribute

[CONTRIBUTING.md](CONTRIBUTING.md) explains how. Report a vulnerability in private, as [SECURITY.md](SECURITY.md) says.

## License

[Apache License 2.0](LICENSE).
