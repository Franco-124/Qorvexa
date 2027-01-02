# Security Policy

## Supported versions

Qorvexa has only published a pre-release. Once `v0.1.0` ships, security fixes will target the latest minor release.

| Version | Supported |
|---|---|
| `main` and `0.1.0rc1` (pre-release) | Best effort |

## Reporting a vulnerability

**Please do not report security vulnerabilities through public issues, discussions or pull requests.**

Report them privately through GitHub:
[**Report a vulnerability**](https://github.com/Franco-124/Qorvexa/security/advisories/new).

Include, when possible:

- Affected component (SDK, backend, dashboard, Docker deployment) and version or commit.
- Steps to reproduce or a proof of concept.
- Impact: what an attacker can read, change or disrupt.

You will receive an acknowledgement within **5 business days**. We will keep you informed while we investigate and
credit you in the advisory unless you prefer otherwise.

## Scope notes for self-hosted deployments

Qorvexa is self-hosted. The operator is responsible for network exposure, TLS, host access, backups and secrets.
Misconfigurations of a specific deployment are not vulnerabilities in Qorvexa, but insecure **defaults** are — please report those.
