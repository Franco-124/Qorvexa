# 0007. Implicit default workspace

- **Status:** Accepted (2026-12-15)
- **Date:** 2026-12-15
- **Spec:** §9.6, §9.7, §17.3

## Context

The data model must include workspaces (§9.6) and keep workspace/project boundaries for a future Cloud (§17.3), but
no MVP feature needs more than one workspace, and the API lists no workspace endpoints.

## Decision

- A `workspaces` table exists. The first migration creates **one default workspace**.
- Every project belongs to a workspace (`projects.workspace_id NOT NULL`).
- There are **no workspace endpoints or UI** in the MVP. The admin implicitly manages the default workspace.
- All data queries are scoped by `project_id`; project lookups are scoped by `workspace_id` in the repository layer.

## Consequences

- Multi-tenancy can be introduced later by adding endpoints and a membership table, without migrating existing data.
- No additional concepts for self-hosted users.

## Alternatives considered

- **Omit workspaces:** a later Cloud would require migrating every project.
- **Full workspace management now:** UI and API surface without a user need.
