# 0006. Two authentication realms: admin session and project API keys

- **Status:** Accepted (2026-12-15)
- **Date:** 2026-12-15
- **Spec:** §9.5, §11.3, §18 Phase 3 ("Authentication for local installation")

## Context

The spec defines API keys for ingestion but not who may create projects, manage keys or read traces. Self-hosted
instances are often reachable on a network, so an unauthenticated dashboard would expose all data.
Decision taken with the project owner on 2026-12-15: **a single administrator** for the MVP.

## Decision

| Realm | Credential | Allowed endpoints |
|---|---|---|
| **Ingestion** | Project API key: `Authorization: Bearer qvx_<prefix>_<secret>` | `POST /api/v1/events`, `POST /api/v1/events/batch` |
| **Management / read** | Admin session cookie | Everything else under `/api/v1` except `/health` and `/auth/login` |

A credential from one realm is **never** accepted by the other.

**Admin bootstrap:** on startup, if no admin exists, one is created from `QORVEXA_ADMIN_EMAIL` and
`QORVEXA_ADMIN_PASSWORD`. Afterwards those variables are ignored (documented); the password changes through the API.
The backend refuses to start if no admin exists and the variables are missing or the password is shorter than 12 characters.

**Sessions:** opaque 256-bit token in an `HttpOnly`, `SameSite=Lax` cookie (`Secure` when served over HTTPS), stored
hashed server-side; 12 h idle timeout, 7 d absolute; revoked on logout. State-changing requests must carry the
`X-Qorvexa-CSRF: 1` header and a matching `Origin`. Login is rate-limited per IP. Passwords are hashed with Argon2id.

**API keys:** `qvx_` + 8-char public prefix + 32-byte random secret (base62). Stored as prefix + SHA-256 hash
(high-entropy secret, so a slow hash is not required); compared in constant time; shown once; revocable; `last_used_at` tracked.

## Consequences

- Secure by default without a user-management system; the data model keeps a `users` table so multi-user and RBAC can be added later.
- The dashboard proxies `/api/*` to the backend so the cookie is first-party.
- Lost admin password: documented reset command (`qorvexa-admin reset-password`) run inside the backend container.

## Alternatives considered

- **No authentication, rely on network isolation:** one misconfigured port exposes everything.
- **Multi-user with invitations and roles:** out of scope; the spec places RBAC/SSO in future paid capabilities.
- **JWT sessions:** harder to revoke; no benefit for a single backend.
