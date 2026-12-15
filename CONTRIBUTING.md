# Contributing to Qorvexa

Thanks for your interest in Qorvexa. This guide explains how work is organized and what a good contribution looks like.

> The MVP design is approved and implementation is in **Phase 1 (SDK)** and **Phase 2 (backend)**. Pick an issue from those
> milestones; each one is a work unit from [`docs/IMPLEMENTATION_PLAN.md`](docs/IMPLEMENTATION_PLAN.md).

## Ground rules

- [`docs/MASTER_SPEC.md`](docs/MASTER_SPEC.md) is the authoritative specification. Changes that contradict it need an
  [ADR](docs/adr/) first.
- The MVP is **self-hosted first**: no SaaS dependency, no billing, no mandatory external service, no telemetry to the maintainers.
- Privacy by default: never capture prompts or completions unless the user explicitly enables it.
- An unknown cost is never zero; missing token usage is never zero.

## Workflow

1. **Open or pick an issue.** Larger changes start with a discussion or a design proposal.
2. **Branch from `main`** using a descriptive name: `feat/sdk-batching`, `fix/ingest-idempotency`, `docs/api-contracts`.
3. **Keep pull requests small.** Aim for **≤ 400 changed lines** and one deliverable unit per PR. Larger changes are split
   into stacked PRs that land on `main` in order. A maintainer may accept a `size:exception` for generated code or migrations.
4. **Write tests with the change.** Behavior changes without tests are not merged.
5. **Fill in the pull request template**, including how you verified the change.

## Commit messages

We use [Conventional Commits](https://www.conventionalcommits.org/):

```text
<type>(<optional scope>): <description>
```

Types: `feat`, `fix`, `docs`, `refactor`, `test`, `perf`, `chore`, `ci`. Scopes: `sdk`, `backend`, `frontend`, `docker`, `docs`.

Examples: `feat(sdk): add bounded event queue`, `fix(backend): reject usage on non-llm spans`.

## Architecture decisions

Significant decisions are recorded as Architecture Decision Records in [`docs/adr/`](docs/adr/).
Copy [`0000-template.md`](docs/adr/0000-template.md), use the next number, and open a PR. An ADR is `Proposed` until merged.

## Development setup

Each component will document its own setup once implementation starts:

| Component | Path | Tooling |
|---|---|---|
| Python SDK | `sdk/python/` | Python 3.10+, `uv`, Ruff, mypy, pytest |
| Backend | `backend/` | Python 3.12, `uv`, FastAPI, PostgreSQL, Ruff, mypy, pytest |
| Dashboard | `frontend/` | Node.js 22, pnpm, Next.js, Vitest |
| Platform | repository root | Docker Compose |

## Reporting security issues

Do **not** open public issues for vulnerabilities. Follow [SECURITY.md](SECURITY.md).

## Code of conduct

By participating you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## License

Contributions are licensed under the [Apache License 2.0](LICENSE), the same license as the project.
