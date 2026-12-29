# Examples

Small applications that send their traces to Qorvexa.

| Example | Shows | Needs |
|---|---|---|
| [`basic-openai`](basic-openai/main.py) | A trace around an OpenAI call | `OPENAI_API_KEY` |
| [`anthropic`](anthropic/main.py) | A complete answer and a streamed one from Claude | `ANTHROPIC_API_KEY` |
| [`custom-agent`](custom-agent/main.py) | An agent instrumented by hand, with tools, an error and a cost that you report | No account |
| [`multi-agent`](multi-agent/main.py) | Agents that work at the same time, with the cost of each one | `OPENAI_API_KEY` |

## Run one

1. [Install Qorvexa](../docs/DEPLOYMENT.md), and create a project and an API key in the dashboard.
2. With [uv](https://docs.astral.sh/uv/), from the root of the repository:

   ```bash
   export QORVEXA_API_KEY=qvx_...                 # the key that the dashboard shows once
   export QORVEXA_ENDPOINT=http://localhost:8000  # the default
   uv run --project examples examples/custom-agent/main.py
   ```

3. Open the project in the dashboard: the trace is in **Traces**.

The examples that call OpenAI or Anthropic use a small model and cost a fraction of a cent.

## Tests

```bash
cd examples && uv run pytest
```

They run every example with the real SDKs against a local server, so they need no account, and check the trace that it sends.
