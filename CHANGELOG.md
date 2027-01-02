# Changelog

The changes that matter to users, with the newest version first. The format is
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the versions follow [Semantic Versioning](https://semver.org/).
The SDK, the backend and the dashboard have the same version.

## [Unreleased]

## [0.1.0rc1] - 2027-01-02

The first pre-release, to check the publication and the installation before `0.1.0`. The notes of that version are in
[docs/releases/v0.1.0.md](docs/releases/v0.1.0.md).

### Added

- **SDK for Python 3.10 or later:** traces, spans and events; automatic recording of OpenAI and Anthropic calls, with streaming and
  async; sending in the background with a limited queue and retries.
- **Backend:** projects and API keys, idempotent ingestion in batches, prices with history, the cost of each call, analytics, and
  deletion of old telemetry.
- **Dashboard:** overview, traces with their tree of spans, models, agents, workflows and settings.
- **Prices** of the current models of OpenAI and Anthropic, with the second tier of long prompts.
- **Installation** with Docker Compose, for `amd64` and `arm64`.
