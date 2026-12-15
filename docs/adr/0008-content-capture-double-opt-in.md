# 0008. Content capture requires double opt-in

- **Status:** Accepted (2026-12-15)
- **Date:** 2026-12-15
- **Spec:** §11.1, §11.2

## Context

Prompts and completions can contain personal or confidential data. The spec forbids capturing them by default.
The developer who instruments the code and the operator who runs Qorvexa may be different people.

## Decision

Content (LLM inputs, outputs, tool arguments) is stored only when **both** are true:

1. The SDK is configured with `capture_content=True` (default `False`), and
2. The project setting `content_capture_enabled` is `true` (default `false`).

If content arrives for a project that does not allow it, the backend **drops the content fields** and still stores the span.
Stored content is truncated to `QORVEXA_MAX_CONTENT_CHARS` (default 32 000 per field). Metadata is always explicit:
the SDK never adds metadata the developer did not supply, apart from SDK name/version and the `environment` tag.

## Consequences

- Neither a code change alone nor a server setting alone can start collecting content.
- Content capture is visible in project settings and in each span ("content captured / not captured").

## Alternatives considered

- **SDK flag only:** the operator cannot enforce a privacy policy.
- **Server flag only:** content would still leave the application process.
