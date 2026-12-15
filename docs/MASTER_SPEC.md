# MASTER PRODUCT & TECHNICAL SPECIFICATION
## Open-Source AI Observability Infrastructure

**Version:** 1.1  
**Status:** Approved for architecture and implementation planning  
**Project name:** Qorvexa  
**Distribution strategy:** Open Source — Self-Hosted First  
**License:** Apache License 2.0

---

# 1. PRODUCT VISION

## 1.1. Product overview

Build a lightweight, developer-first, framework-agnostic observability platform for applications powered by Large Language Models (LLMs) and autonomous AI agents.

The platform must allow developers to understand:

- How much their AI applications cost.
- How many tokens their applications consume.
- Which providers and models are being used.
- How long individual operations take.
- Where errors and performance bottlenecks occur.
- How costs are distributed across agents, workflows, traces, and users.
- How individual LLM calls contribute to the cost and performance of a complete execution.

The product must support custom agent architectures, traditional LLM applications, multi-agent systems, and framework-based implementations.

## 1.2. Core value proposition

Provide developers with a unified layer of cost accounting, execution tracing, and performance telemetry for AI applications.

**Product positioning:**

Open-source observability infrastructure for modern AI systems.

## 1.3. Product principles

1. Framework agnostic.
2. Provider agnostic.
3. Lightweight SDK.
4. Self-hosted by default.
5. Privacy by default.
6. Accurate and transparent cost accounting.
7. Non-blocking instrumentation.
8. Simple developer experience.
9. Modular architecture.
10. No mandatory external services.

## 1.4. Target users

- AI Engineers.
- Backend developers building LLM applications.
- Developers building autonomous agents.
- Teams operating multi-agent architectures.
- Startups deploying AI-powered products.
- Engineering teams that need cost visibility across AI providers.

---

# 2. PRODUCT DISTRIBUTION STRATEGY

## 2.1. Self-Hosted First — Mandatory MVP Strategy

The initial product must be distributed as a complete, functional Open Source platform that developers can download, install, operate, and maintain within their own infrastructure.

This is a fundamental product decision, not an optional deployment configuration.

The platform must not depend on centralized infrastructure operated by the project maintainers.

Every developer must be able to run the complete system independently.

### Core requirements

1. Public GitHub repository.
2. Complete Open Source core under Apache 2.0.
3. Python SDK distributed through PyPI.
4. Backend distributed as deployable application source and Docker image.
5. Dashboard distributed as deployable application source and Docker image.
6. PostgreSQL managed within the user's infrastructure.
7. Docker Compose as the official initial deployment method.
8. Configurable SDK ingestion endpoint.
9. Local project and API key management.
10. No mandatory external account.
11. No mandatory connection to a centralized API.
12. No telemetry sent to project maintainers by default.
13. No mandatory proprietary dependency.
14. No usage-based billing in the MVP.

### Data ownership

All observability data must remain within the infrastructure controlled by the user.

The platform must not transmit prompts, completions, traces, metadata, usage statistics, or other customer data to external services unless explicitly configured by the operator.

The user must control:

- Data storage.
- Retention.
- Backups.
- Access.
- API keys.
- Deployment configuration.
- Upgrades.
- Network exposure.

### Installation experience

The official installation experience must prioritize simplicity.

A developer should be able to:

1. Clone the repository or download a release.
2. Configure environment variables.
3. Start the platform using Docker Compose.
4. Open the dashboard.
5. Create a project and API key.
6. Install the Python SDK.
7. Instrument an application.
8. See the first trace in the dashboard.

The target is a first successful local installation and first trace in less than five minutes on a reasonably configured machine.

This is a product objective that must be validated through actual usability testing.

## 2.2. Future Cloud Strategy

A managed Cloud offering may be developed after the Open Source product demonstrates meaningful adoption.

Cloud is explicitly outside the MVP.

The future Cloud service must reuse:

- The same SDK.
- The same event schema.
- The same API contracts.
- The same cost calculation engine.
- The same core business logic.
- The same dashboard foundation where practical.

The SDK must support switching between a local endpoint and a hosted endpoint without changing application instrumentation.

Example:

```python
client = Client(
    api_key="YOUR_API_KEY",
    endpoint="http://localhost:8000"
)
```

Future hosted deployment:

```python
client = Client(
    api_key="YOUR_API_KEY",
    endpoint="https://cloud.example.com"
)
```

### Explicit MVP exclusions

Do not implement:

- SaaS subscription billing.
- Centralized account registration.
- A mandatory hosted control plane.
- Cloud-managed ingestion infrastructure.
- Cloud-managed PostgreSQL.
- Multi-tenant SaaS operations.
- Subscription enforcement.
- Usage-based billing.
- Mandatory remote authentication.
- Proprietary dependencies required to operate the core platform.

Architecture should remain compatible with a future Cloud deployment without introducing unnecessary SaaS complexity into the MVP.

---

# 3. PRODUCT SCOPE

## 3.1. Core capabilities

The platform must provide:

1. LLM request tracking.
2. Agent execution tracking.
3. Workflow tracking.
4. Distributed trace and span relationships.
5. Token consumption tracking.
6. Cost calculation.
7. Provider and model identification.
8. Latency measurement.
9. Error tracking.
10. Execution status tracking.
11. Agent-level analytics.
12. Workflow-level analytics.
13. Project-level analytics.
14. Model usage analytics.
15. Trace inspection.
16. Metadata filtering.

## 3.2. Initial provider support

Initial supported providers:

- OpenAI.
- Anthropic.

The architecture must allow additional providers to be integrated without redesigning the event model.

## 3.3. Initial framework support

The initial implementation must prioritize universal instrumentation rather than framework-specific integrations.

Support:

- Manual instrumentation.
- Automatic OpenAI instrumentation.
- Automatic Anthropic instrumentation.
- Custom application instrumentation.

Future integrations:

- LangGraph.
- LangChain.
- CrewAI.
- LlamaIndex.
- OpenTelemetry.
- MCP-based systems.
- Additional agent frameworks.
- TypeScript and JavaScript applications.

Do not make the core dependent on any particular agent framework.

---

# 4. SYSTEM ARCHITECTURE

## 4.1. Architectural approach

Use a modular monolith for the initial implementation.

Do not introduce microservices unless there is a demonstrated technical requirement.

The system must have clear separation between:

- SDK.
- Ingestion API.
- Event processing.
- Cost calculation.
- Persistence.
- Analytics.
- Dashboard.

## 4.2. High-level architecture

```text
┌─────────────────────────────────────┐
│          DEVELOPER APP              │
│                                     │
│ Python / FastAPI / LangGraph        │
│ OpenAI / Anthropic / Custom Agents  │
└──────────────────┬──────────────────┘
                   │
                   ▼
┌─────────────────────────────────────┐
│             PYTHON SDK              │
│                                     │
│ Manual instrumentation              │
│ Automatic instrumentation           │
│ Context propagation                 │
│ Async transport                     │
│ Batching / Retries                  │
└──────────────────┬──────────────────┘
                   │ HTTP
                   ▼
┌─────────────────────────────────────┐
│          FASTAPI BACKEND            │
│                                     │
│ Authentication                      │
│ Event ingestion                     │
│ Event validation                    │
│ Trace processing                    │
│ Cost engine                         │
│ Analytics API                       │
└──────────────────┬──────────────────┘
                   │
                   ▼
┌─────────────────────────────────────┐
│             POSTGRESQL              │
│                                     │
│ Projects                            │
│ API keys                            │
│ Traces                              │
│ Spans                               │
│ Events                              │
│ Pricing registry                    │
└──────────────────┬──────────────────┘
                   │
                   ▼
┌─────────────────────────────────────┐
│          NEXT.JS DASHBOARD          │
│                                     │
│ Overview                            │
│ Traces                              │
│ Models                              │
│ Agents                              │
│ Workflows                           │
│ Settings                            │
└─────────────────────────────────────┘
```

## 4.3. Technology stack

| Layer | Technology |
|---|---|
| Primary SDK | Python |
| Backend | FastAPI |
| Validation | Pydantic v2 |
| ORM | SQLAlchemy 2.x |
| Migrations | Alembic |
| Database | PostgreSQL |
| Frontend | Next.js |
| UI | React + TypeScript |
| Styling | Tailwind CSS |
| Components | shadcn/ui |
| Charts | Recharts |
| Data fetching | TanStack Query |
| Deployment | Docker Compose |
| Testing | pytest |
| Linting | Ruff |
| Type checking | mypy |
| CI/CD | GitHub Actions |

## 4.4. Architectural constraints

- No mandatory Redis dependency.
- No mandatory Kafka dependency.
- No mandatory ClickHouse dependency.
- No Kubernetes requirement.
- No microservices in the MVP.
- No dependency on proprietary hosted infrastructure.
- PostgreSQL must be sufficient for the initial product.
- Every major component must be replaceable or extensible.

---

# 5. REPOSITORY STRUCTURE

Use a monorepo.

Proposed structure:

```text
project/
│
├── sdk/
│   └── python/
│       ├── src/
│       │   └── package_name/
│       │       ├── client.py
│       │       ├── config.py
│       │       ├── tracer.py
│       │       ├── span.py
│       │       ├── context.py
│       │       ├── transport.py
│       │       ├── batching.py
│       │       ├── providers/
│       │       │   ├── openai.py
│       │       │   └── anthropic.py
│       │       ├── instrumentation/
│       │       ├── models/
│       │       └── exceptions.py
│       └── tests/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   └── v1/
│   │   ├── core/
│   │   ├── auth/
│   │   ├── ingestion/
│   │   ├── tracing/
│   │   ├── pricing/
│   │   ├── analytics/
│   │   ├── database/
│   │   ├── models/
│   │   ├── schemas/
│   │   └── services/
│   ├── migrations/
│   └── tests/
│
├── frontend/
│   ├── app/
│   ├── components/
│   ├── features/
│   ├── hooks/
│   ├── lib/
│   └── types/
│
├── docker/
│
├── examples/
│   ├── basic-openai/
│   ├── anthropic/
│   ├── custom-agent/
│   └── multi-agent/
│
├── docs/
│   ├── MASTER_SPEC.md
│   ├── ARCHITECTURE.md
│   ├── DATA_MODEL.md
│   ├── API_CONTRACTS.md
│   ├── SDK_GUIDE.md
│   ├── DEPLOYMENT.md
│   ├── PRIVACY.md
│   └── CONTRIBUTING.md
│
├── docker-compose.yml
├── .env.example
├── LICENSE
├── README.md
└── .github/
    └── workflows/
```

The final Python package name must be selected after the product name is finalized.

---

# 6. PYTHON SDK

## 6.1. SDK objectives

The SDK is the primary integration point.

It must be:

- Lightweight.
- Framework agnostic.
- Async compatible.
- Easy to initialize.
- Easy to disable.
- Safe for production applications.
- Independent of the dashboard.
- Independent of any particular LLM provider.

## 6.2. Public API

The public SDK interface must support:

```python
from package_name import Client

client = Client(
    api_key="YOUR_API_KEY",
    endpoint="http://localhost:8000"
)
```

The client must expose:

- `trace()`
- `span()`
- `capture()`
- `flush()`
- `close()`

The final public API must be validated for consistency before implementation.

## 6.3. Manual instrumentation

Example:

```python
with client.trace("customer-support-agent") as trace:

    with client.span("retrieve-context"):
        context = retrieve_context()

    with client.span("generate-response"):
        response = generate_response(context)
```

The SDK must automatically establish parent-child relationships.

Support synchronous and asynchronous execution.

## 6.4. Automatic instrumentation

Implement automatic instrumentation for:

- OpenAI Python SDK.
- Anthropic Python SDK.

Requirements:

1. Capture model information.
2. Capture provider information.
3. Capture input token usage.
4. Capture output token usage.
5. Capture cached token usage when available.
6. Capture reasoning tokens when available.
7. Capture request duration.
8. Capture success or error status.
9. Capture provider-reported cost when available.
10. Calculate cost when sufficient usage information is available.

Automatic instrumentation must be optional and must not unexpectedly alter application behavior.

## 6.5. Context propagation

Use Python `contextvars` to propagate:

- Trace ID.
- Span ID.
- Parent span ID.
- Project context.
- Agent context.
- Workflow context.

Requirements:

- Correct async propagation.
- Correct nested span handling.
- Safe context isolation.
- Explicit behavior across thread and process boundaries.
- No global mutable trace state.

## 6.6. Non-blocking telemetry

The SDK must never allow telemetry failures to break the instrumented application.

Implement:

- Asynchronous event transport.
- Bounded queue.
- Configurable batching.
- Retry with exponential backoff.
- Random jitter.
- Request timeouts.
- Graceful shutdown.
- Explicit flush.
- Configurable retry limits.
- Safe queue overflow behavior.

Default delivery semantics must be documented as best-effort.

Do not claim exactly-once delivery.

The ingestion backend must support idempotency using event IDs.

The SDK must document the possibility of dropped events when bounded queues overflow or the process terminates unexpectedly.

Telemetry failures must not propagate into business logic by default.

## 6.7. SDK configuration

Support:

```python
Client(
    api_key="...",
    endpoint="...",
    enabled=True,
    flush_interval=5,
    batch_size=50,
    max_queue_size=1000,
    timeout=5,
    max_retries=3,
)
```

Exact defaults must be selected during implementation and documented.

Configuration must also support environment variables.

---

# 7. NORMALIZED EVENT MODEL

## 7.1. Event schema

All providers and instrumentation methods must produce a normalized internal event representation.

Proposed fields:

```json
{
  "event_id": "uuid",
  "event_type": "llm_call",
  "timestamp": "2026-01-01T12:00:00Z",

  "project_id": "uuid",
  "trace_id": "uuid",
  "span_id": "uuid",
  "parent_span_id": "uuid",

  "agent_name": "support-agent",
  "workflow_name": "customer-support",

  "provider": "openai",
  "model": "gpt-4.1-mini",

  "usage": {
    "input_tokens": 1000,
    "output_tokens": 500,
    "cached_input_tokens": 200,
    "reasoning_tokens": 0
  },

  "latency_ms": 1250,

  "status": "success",
  "error_type": null,

  "cost": {
    "amount": 0.001,
    "currency": "USD",
    "source": "calculated"
  },

  "metadata": {}
}
```

This is a conceptual schema. The production schema must use explicit types and validation rules.

## 7.2. Required identifiers

- event_id
- project_id
- trace_id
- span_id
- timestamp

Parent span ID may be null for root spans.

## 7.3. Event types

Initial event types:

- trace_started
- trace_completed
- span_started
- span_completed
- llm_call
- tool_call
- custom_event

The schema must support future event types without breaking existing integrations.

## 7.4. Usage normalization

Normalize token categories:

- Input tokens.
- Output tokens.
- Cached input tokens.
- Reasoning tokens.
- Other provider-specific usage metadata.

Missing usage values must remain unknown rather than silently becoming zero.

## 7.5. Cost source

Every cost value must identify its origin.

Supported values:

- `provider_reported`
- `calculated`
- `estimated`
- `unavailable`

The platform must never represent an unknown cost as zero.

---

# 8. COST ENGINE

## 8.1. Purpose

Provide transparent and reproducible cost calculations for LLM operations.

## 8.2. Pricing registry

Implement a versioned pricing registry.

Each pricing entry must include:

- Provider.
- Model identifier.
- Input token price.
- Output token price.
- Cached input token price, when applicable.
- Additional pricing dimensions where supported.
- Currency.
- Effective start date.
- Effective end date.
- Source.
- Version.
- Creation timestamp.

Pricing should be represented using a consistent unit, preferably price per one million tokens.

## 8.3. Cost calculation

Basic calculation:

```text
input_cost =
    billable_input_tokens * input_price / 1_000_000

output_cost =
    output_tokens * output_price / 1_000_000

total_cost =
    input_cost + output_cost
```

Cached tokens must be handled separately.

The implementation must avoid double-counting cached input tokens.

Provider-specific usage semantics must be normalized before calculation.

## 8.4. Historical accuracy

Historical calculations must use the pricing version applicable to the event.

Updating the pricing registry must not silently rewrite historical costs.

Every calculated cost must be traceable to:

- The pricing record.
- The pricing version.
- The token usage.
- The calculation method.

## 8.5. Unknown models

When a model is not present in the pricing registry:

- Preserve the usage information.
- Mark the cost as unavailable.
- Identify the unsupported model.
- Do not invent prices.
- Do not report zero cost.

## 8.6. Future pricing dimensions

The architecture must allow future support for:

- Audio.
- Image generation.
- Video generation.
- Batch processing.
- Cached prompts.
- Tool execution.
- Self-hosted model infrastructure.
- Other provider-specific billing dimensions.

These are architectural extension points, not mandatory MVP features.

---

# 9. BACKEND

## 9.1. Backend responsibilities

The FastAPI backend must provide:

1. Project management.
2. API key management.
3. Event ingestion.
4. Event validation.
5. Idempotency.
6. Trace and span persistence.
7. Cost calculation.
8. Pricing registry access.
9. Analytics queries.
10. Dashboard API.

## 9.2. API versioning

Use:

`/api/v1`

All public API contracts must be documented.

## 9.3. Initial API endpoints

### Health

```text
GET /health
GET /api/v1/health
```

### Projects

```text
POST /api/v1/projects
GET /api/v1/projects
GET /api/v1/projects/{project_id}
PATCH /api/v1/projects/{project_id}
DELETE /api/v1/projects/{project_id}
```

### API keys

```text
POST /api/v1/projects/{project_id}/keys
GET /api/v1/projects/{project_id}/keys
DELETE /api/v1/projects/{project_id}/keys/{key_id}
```

### Event ingestion

```text
POST /api/v1/events
POST /api/v1/events/batch
```

### Traces

```text
GET /api/v1/traces
GET /api/v1/traces/{trace_id}
GET /api/v1/traces/{trace_id}/spans
```

### Analytics

```text
GET /api/v1/analytics/overview
GET /api/v1/analytics/models
GET /api/v1/analytics/agents
GET /api/v1/analytics/workflows
GET /api/v1/analytics/costs
GET /api/v1/analytics/latency
GET /api/v1/analytics/errors
```

### Pricing

```text
GET /api/v1/pricing
GET /api/v1/pricing/{provider}/{model}
```

The final endpoint list may be refined during API contract design.

## 9.4. Ingestion requirements

- Validate payloads.
- Authenticate API keys.
- Enforce project isolation.
- Support batch ingestion.
- Support idempotent processing.
- Apply payload size limits.
- Apply configurable rate limits.
- Return useful error responses.
- Avoid blocking ingestion on unnecessary analytics computations.

## 9.5. API key security

- Generate cryptographically secure keys.
- Store only hashed API keys.
- Display secret keys only once.
- Never log secret keys.
- Support key revocation.
- Associate keys with projects.
- Prevent cross-project data access.

## 9.6. Data persistence

Use PostgreSQL with SQLAlchemy 2.x and Alembic.

The initial data model must include:

- Workspaces.
- Projects.
- API keys.
- Traces.
- Spans.
- Events, where separate event storage is required.
- Pricing records.
- Pricing versions.

The design must avoid unnecessary duplication of trace and span metrics.

Trace-level totals must be aggregated from the underlying events or spans using a consistent rule.

Do not sum both parent and child measurements if they represent the same underlying LLM call.

## 9.7. Data isolation

Even in self-hosted mode, maintain logical isolation between workspaces and projects.

Every query involving customer data must enforce the appropriate project/workspace scope.

Future Cloud compatibility must not compromise the simplicity of the initial deployment.

---

# 10. DASHBOARD

## 10.1. Dashboard objectives

The dashboard must provide a clear operational view of AI application usage.

It should prioritize information density, usability, and fast navigation.

## 10.2. Main navigation

Initial sections:

1. Overview.
2. Traces.
3. Models.
4. Agents.
5. Workflows.
6. Settings.

## 10.3. Overview

Display:

- Total cost.
- Total tokens.
- Total requests.
- Average latency.
- P50 latency.
- P95 latency.
- P99 latency.
- Error rate.
- Cost over time.
- Token usage over time.
- Requests over time.
- Provider distribution.
- Model distribution.
- Recent traces.

Allow filtering by:

- Date range.
- Project.
- Provider.
- Model.
- Agent.
- Workflow.

## 10.4. Traces

Provide:

- Trace list.
- Trace status.
- Duration.
- Total cost.
- Total tokens.
- Provider.
- Agent.
- Workflow.
- Timestamp.

## 10.5. Trace detail

The trace detail view must provide:

- Trace metadata.
- Execution duration.
- Total cost.
- Total token consumption.
- Nested spans.
- Parent-child relationships.
- Provider and model information.
- Individual operation latency.
- Error information.
- Relevant metadata.

The trace tree must be easy to inspect.

## 10.6. Models

Display:

- Model usage.
- Total cost.
- Total tokens.
- Request count.
- Average latency.
- Error rate.

## 10.7. Agents

Display:

- Agent executions.
- Total cost.
- Average cost per execution.
- Average latency.
- Error rate.
- Token consumption.

## 10.8. Workflows

Display:

- Workflow executions.
- Total cost.
- Cost per execution.
- Latency.
- Error rate.
- Associated agents.

## 10.9. Settings

Provide:

- Project configuration.
- API key management.
- SDK integration instructions.
- Pricing information.
- Retention configuration.
- Deployment information.

## 10.10. Visual identity

Use a professional dark-first interface.

Suggested initial palette:

- Background: `#0A0A0B`
- Primary accent: `#A78BFA`
- Text: white.
- Secondary surfaces: dark neutral tones.

Design principles:

- Minimalist.
- Technical.
- High information density.
- Clear typography.
- Consistent spacing.
- Restrained use of color.
- Professional developer-tool aesthetic.

Avoid decorative AI clichés such as robots, neural-network illustrations, excessive particles, and generic circuit backgrounds.

---

# 11. PRIVACY AND SECURITY

## 11.1. Privacy by default

The platform must collect metadata rather than application content by default.

Do not capture prompts or completions unless the developer explicitly enables content capture.

Default telemetry should include:

- Model.
- Provider.
- Token usage.
- Latency.
- Status.
- Cost.
- Trace identifiers.
- Span identifiers.
- Explicitly supplied metadata.

## 11.2. Data controls

Developers must be able to control:

- Content capture.
- Metadata capture.
- Retention.
- Data deletion.
- API key rotation.
- Project access.

## 11.3. Security requirements

- Hash API keys.
- Enforce authorization.
- Validate incoming payloads.
- Limit payload sizes.
- Rate-limit ingestion.
- Protect against cross-project access.
- Avoid exposing secrets in logs.
- Keep configuration secrets outside source control.
- Use secure defaults in deployment.
- Document reverse proxy and TLS configuration for production deployments.

## 11.4. Self-hosted security boundary

The platform operator is responsible for infrastructure security, network exposure, backups, and access to the host environment.

Documentation must clearly explain the security responsibilities of a self-hosted installation.

---

# 12. PERFORMANCE AND RELIABILITY

## 12.1. SDK performance

The SDK must minimize application overhead.

Requirements:

- Non-blocking telemetry.
- Bounded memory usage.
- Configurable batch sizes.
- Configurable flush intervals.
- Controlled retries.
- Request timeouts.
- Graceful shutdown.
- No unbounded in-memory queues.

## 12.2. Backend performance

The backend must support efficient ingestion and dashboard queries.

Requirements:

- Database indexes for common filters.
- Batch event ingestion.
- Efficient trace reconstruction.
- Pagination.
- Aggregation queries.
- Query timeouts where appropriate.
- Configurable retention.

Do not introduce distributed infrastructure until actual performance measurements justify it.

## 12.3. Reliability semantics

The system must explicitly document its delivery guarantees.

The default SDK behavior is best-effort telemetry delivery.

The backend must support idempotency using event IDs.

The product must not claim exactly-once delivery.

---

# 13. DOCKER AND SELF-HOSTED DEPLOYMENT

## 13.1. Official deployment method

Docker Compose is the official deployment method for the MVP.

The initial deployment must include:

- Backend container.
- Frontend container.
- PostgreSQL container.

The deployment must support persistent database volumes.

## 13.2. Developer experience

A basic installation should require:

```bash
git clone <repository-url>
cd <repository>
cp .env.example .env
docker compose up -d
```

The actual README must document any additional setup required.

## 13.3. Environment configuration

Provide `.env.example` with documented settings.

Include:

- Database connection.
- Backend configuration.
- Frontend configuration.
- API authentication settings.
- CORS configuration.
- Logging configuration.
- Retention configuration.

Never include real credentials in the repository.

## 13.4. Operational requirements

Document:

- Startup.
- Shutdown.
- Database migrations.
- Backups.
- Restore procedures.
- Logs.
- Health checks.
- Updates.
- Version compatibility.
- Troubleshooting.

## 13.5. Deployment independence

The platform must operate without connecting to project-maintainer infrastructure.

No mandatory telemetry, account registration, license verification, or remote configuration lookup is permitted.

---

# 14. TESTING STRATEGY

Testing is a core requirement, not a final cleanup activity.

## 14.1. SDK tests

Test:

- Client initialization.
- Manual tracing.
- Nested spans.
- Async execution.
- Context propagation.
- OpenAI instrumentation.
- Anthropic instrumentation.
- Usage normalization.
- Cost metadata.
- Queue overflow.
- Retries.
- Timeouts.
- Flush.
- Graceful shutdown.
- Telemetry failure isolation.

## 14.2. Backend tests

Test:

- Authentication.
- API key hashing.
- Project isolation.
- Event ingestion.
- Batch ingestion.
- Idempotency.
- Schema validation.
- Trace reconstruction.
- Span relationships.
- Cost calculations.
- Historical pricing.
- Unknown models.
- Analytics.
- Pagination.

## 14.3. Frontend tests

Test:

- Dashboard loading.
- Project selection.
- Trace filtering.
- Trace detail.
- Analytics filters.
- Empty states.
- Error states.
- Settings.
- API key creation.

## 14.4. Integration tests

Validate complete flows:

1. Start Docker Compose.
2. Create a project.
3. Generate an API key.
4. Install and initialize the SDK.
5. Execute an instrumented LLM call.
6. Ingest the event.
7. Persist the event.
8. Calculate cost.
9. Retrieve the trace.
10. Display it in the dashboard.

## 14.5. Reliability tests

Simulate:

- Backend unavailable.
- Database unavailable.
- Network timeouts.
- Duplicate events.
- Unknown models.
- Malformed payloads.
- Queue saturation.
- Application shutdown.

The instrumented application must remain operational when telemetry infrastructure fails.

---

# 15. DEVELOPER EXPERIENCE AND DOCUMENTATION

Documentation is a core part of the product.

Required documentation:

- README.
- Quickstart.
- Installation guide.
- SDK reference.
- OpenAI integration.
- Anthropic integration.
- Manual instrumentation.
- Custom agent instrumentation.
- Event schema.
- API reference.
- Architecture.
- Database model.
- Privacy.
- Deployment.
- Troubleshooting.
- Contributing guide.

Provide working examples rather than pseudocode wherever possible.

A developer must be able to understand the product's value before reading its internal architecture.

The README must include:

- Product description.
- Main capabilities.
- Architecture diagram.
- Installation.
- Quickstart.
- Supported providers.
- Screenshots.
- Roadmap.
- License.

---

# 16. OPEN SOURCE STRATEGY

## 16.1. License

Use Apache License 2.0.

## 16.2. Repository requirements

- Public GitHub repository.
- Clear README.
- CONTRIBUTING.md.
- LICENSE.
- Issue templates.
- Pull request template.
- GitHub Actions.
- Versioned releases.
- Changelog.

## 16.3. Open Source principles

The core product must remain independently useful.

Do not intentionally cripple self-hosted functionality to force Cloud adoption.

The future commercial offering should monetize operational convenience and additional enterprise capabilities rather than withholding basic observability.

## 16.4. Adoption objectives

Initial success should be measured by:

- Developers installing the platform.
- Real SDK integrations.
- Active repositories using the SDK.
- Repeat usage.
- Community contributions.
- Issues and feature requests.
- Developer feedback.

The initial objective is ten developers with genuine integrations, not simply ten GitHub stars.

---

# 17. MONETIZATION STRATEGY

## 17.1. Initial phase

No paid Cloud product in the MVP.

Prioritize:

- Product quality.
- Developer adoption.
- Documentation.
- Community.
- Reliability.
- Integration coverage.

## 17.2. Potential future revenue streams

Future monetization opportunities:

1. Managed Cloud hosting.
2. Managed backups.
3. Extended retention.
4. Team collaboration.
5. Advanced alerting.
6. Role-based access control.
7. SSO.
8. Enterprise support.
9. Advanced organizational analytics.

These capabilities must not compromise the core Open Source product.

## 17.3. Cloud readiness

The initial architecture must preserve:

- Stable SDK contracts.
- Versioned ingestion API.
- Explicit project and workspace boundaries.
- Configurable endpoints.
- Independent pricing logic.
- Clear authentication boundaries.

Do not implement full SaaS operations prematurely.

---

# 18. IMPLEMENTATION ROADMAP

## Phase 0 — Architecture and contracts

Deliverables:

- ARCHITECTURE.md.
- DATA_MODEL.md.
- API_CONTRACTS.md.
- IMPLEMENTATION_PLAN.md.
- SDK public API proposal.
- Event schema.
- Repository structure.

No production implementation should begin until major architectural inconsistencies are resolved.

## Phase 1 — Core SDK

Implement:

- Python client.
- Manual instrumentation.
- Traces.
- Spans.
- Context propagation.
- Async transport.
- Batching.
- Retry policies.
- OpenAI integration.
- Anthropic integration.
- SDK tests.

## Phase 2 — Backend

Implement:

- FastAPI application.
- Database models.
- Migrations.
- Project management.
- API key management.
- Event ingestion.
- Batch ingestion.
- Idempotency.
- Trace persistence.
- Cost engine.
- Pricing registry.
- Analytics API.

## Phase 3 — Dashboard

Implement:

- Authentication for local installation.
- Project selection.
- Overview.
- Traces.
- Trace details.
- Models.
- Agents.
- Workflows.
- Settings.

## Phase 4 — Self-hosted packaging

Implement:

- Dockerfiles.
- Docker Compose.
- Environment configuration.
- Database initialization.
- Migrations.
- Health checks.
- Persistent volumes.
- Installation documentation.
- Backup and restore documentation.

## Phase 5 — Integration and hardening

Validate:

- Complete end-to-end flows.
- SDK failure isolation.
- Event idempotency.
- Data isolation.
- Cost calculation accuracy.
- Historical pricing.
- Dashboard correctness.
- Installation experience.
- Security.
- Performance.

## Phase 6 — Public v0.1 release

Deliver:

- Public GitHub repository.
- Apache 2.0 license.
- Published Python package.
- Docker Compose deployment.
- Working examples.
- Documentation.
- Release notes.
- Initial product demo.

## Future versions

### v0.2

- TypeScript SDK.
- Additional providers.
- LangGraph integration.
- CrewAI integration.
- Improved analytics.

### v0.3

- OpenTelemetry integration.
- MCP instrumentation.
- Budgets.
- Alerts.
- Cost per successful task.
- Expanded performance analytics.

### v0.4

- Cloud architecture prototype.
- Hosted ingestion.
- Multi-tenant operational model.
- Managed deployment experiments.

### v1.0

- Stable event schema.
- Mature SDK.
- Production hardening.
- Security review.
- Comprehensive documentation.
- Stable deployment and upgrade process.

Cloud availability is not a prerequisite for v1.0 of the self-hosted core.

---

# 19. MVP ACCEPTANCE CRITERIA

The MVP is considered ready for public release when all the following are true.

## SDK

- A developer can install the Python package.
- A developer can initialize the SDK with an endpoint and API key.
- Manual traces and spans work.
- OpenAI calls can be instrumented.
- Anthropic calls can be instrumented.
- Token usage is normalized.
- Cost information is calculated or explicitly unavailable.
- Async context propagation works.
- Telemetry failures do not break application execution.

## Backend

- Projects can be created.
- API keys can be generated and revoked.
- API keys are stored securely.
- Events can be ingested.
- Batch ingestion works.
- Duplicate events are handled idempotently.
- Traces and spans are persisted correctly.
- Project isolation is enforced.
- Historical pricing is preserved.

## Dashboard

- A developer can inspect total cost.
- A developer can inspect token consumption.
- A developer can inspect latency.
- A developer can inspect errors.
- A developer can browse traces.
- A developer can inspect nested spans.
- A developer can filter by relevant dimensions.

## Deployment

- The entire platform can be deployed using Docker Compose.
- PostgreSQL data persists across container restarts.
- Installation works using documented steps.
- The platform operates without external services.
- No mandatory centralized account exists.
- No mandatory connection to maintainer infrastructure exists.

## Documentation

- Installation guide exists.
- Quickstart works.
- SDK examples work.
- API contracts are documented.
- Privacy behavior is documented.
- Deployment and backup procedures are documented.

---

# 20. ENGINEERING QUALITY STANDARDS

All implementation work must follow these standards.

## Code quality

- Python Clean Code.
- SOLID principles where appropriate.
- Explicit typing.
- Clear interfaces.
- Modular responsibilities.
- Small, testable components.
- No unnecessary abstractions.
- No premature optimization.

## Architecture

- Modular monolith.
- Clear domain boundaries.
- Versioned API contracts.
- Explicit data ownership.
- Framework-independent event model.
- Configurable infrastructure.
- No unnecessary infrastructure dependencies.

## Reliability

- Test failure conditions.
- Never silently discard unknown costs.
- Never silently convert missing usage into zero.
- Never block application business logic on telemetry.
- Document delivery semantics.
- Maintain idempotency.

## Security

- Secure API keys.
- Strict project isolation.
- No secrets in logs.
- Validate external input.
- Document deployment security.
- Apply privacy-by-default principles.

---

# 21. INSTRUCTIONS FOR AI CODING AGENTS

Claude Code or any other coding agent working on this repository must treat this document as the authoritative product and technical specification.

## Mandatory development rules

1. Read the entire MASTER_SPEC.md before making architectural decisions.
2. Do not change the product distribution strategy.
3. Do not introduce centralized SaaS dependencies into the MVP.
4. Do not implement billing.
5. Do not implement a mandatory Cloud service.
6. Do not introduce unnecessary infrastructure.
7. Preserve the Open Source self-hosted product as a complete solution.
8. Preserve framework and provider independence.
9. Follow documented API and event contracts.
10. Write tests for critical functionality.
11. Do not claim implementation is complete without running relevant tests.
12. Document architectural changes.
13. Avoid speculative features outside the roadmap.
14. Prefer simple, reliable solutions over unnecessary abstractions.

## Before implementation

Review:

- SDK public API.
- Sync and async instrumentation.
- Context propagation.
- Event schema.
- Database schema.
- API contracts.
- Cost accounting.
- Historical pricing.
- Idempotency.
- Data isolation.
- Telemetry failure isolation.
- Docker deployment.
- Privacy defaults.

Identify inconsistencies and propose corrections before writing implementation code.

## Required architecture documents

Create:

- `docs/ARCHITECTURE.md`
- `docs/DATA_MODEL.md`
- `docs/API_CONTRACTS.md`
- `docs/IMPLEMENTATION_PLAN.md`

Do not begin full implementation until these documents have been reviewed and approved.

---

# 22. FINAL PRODUCT DEFINITION

The product is an Open Source, self-hosted observability platform for AI applications and autonomous agents.

It provides developers with a unified way to measure cost, inspect execution traces, analyze token usage, and understand application performance across different LLM providers and agent architectures.

Its core must be fully functional, independently deployable, privacy-conscious, and free to self-host.

The initial strategy is to earn developer adoption through technical quality, ease of installation, transparent cost accounting, and an excellent integration experience.

A managed Cloud offering is a future distribution and monetization opportunity, not a dependency of the initial product.

**The first objective is not to build a SaaS business. It is to build infrastructure developers genuinely want to integrate into their AI systems.**