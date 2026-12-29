# Qorvexa Python SDK

Python SDK for [Qorvexa](https://github.com/Franco-124/Qorvexa), self-hosted observability for LLM applications and
AI agents: cost, tokens, latency, errors and nested execution traces.

```python
from openai import OpenAI
from qorvexa import Client, instrument_openai

qx = Client(api_key="qvx_...", endpoint="http://localhost:8000")
openai = instrument_openai(OpenAI(), qx)

with qx.trace("answer-question", agent="support-agent"):
    openai.chat.completions.create(
        model="gpt-5.4-mini", messages=[{"role": "user", "content": "Where is my order?"}]
    )
```

It records OpenAI and Anthropic calls automatically, and any other step with a `with` block or a decorator. It sends in the
background and never raises into your application. Prompts and answers are not sent unless you ask.

You need a Qorvexa installation, which runs on your own machine:
[Quickstart](https://github.com/Franco-124/Qorvexa/blob/main/docs/QUICKSTART.md) ·
[Instrument your own agents](https://github.com/Franco-124/Qorvexa/blob/main/docs/guides/INSTRUMENTATION.md) ·
[Reference](https://github.com/Franco-124/Qorvexa/blob/main/docs/SDK_API.md) ·
[Privacy](https://github.com/Franco-124/Qorvexa/blob/main/docs/PRIVACY.md)

## Development

Requires [uv](https://docs.astral.sh/uv/) and Python 3.10+.

```bash
cd sdk/python
uv sync                    # create .venv with the dev dependencies
uv run pytest              # tests
uv run ruff check .        # lint
uv run ruff format --check .
uv run mypy                # strict type check (src and tests)
```

CI runs the same commands on Python 3.10–3.13 ([`sdk.yml`](https://github.com/Franco-124/Qorvexa/blob/main/.github/workflows/sdk.yml)).
