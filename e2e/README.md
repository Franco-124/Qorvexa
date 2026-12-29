# End-to-end test

It uses Qorvexa as a new user does: log in, create a project and a key in the dashboard, run [an application](agent.py) with the
SDK, and find its trace, tokens and cost in the API and the dashboard. A local server stands in for OpenAI, so it needs no account.

From the root of the repository, with Docker, [uv](https://docs.astral.sh/uv/) and Google Chrome:

```bash
docker/test-compose.sh uv run --project e2e pytest e2e
```

The script starts a separate installation on ports `13000` and `18000`, runs the test and removes it. CI does the same on every
pull request that changes code.
