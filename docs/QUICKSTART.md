# Quickstart

From nothing to the cost of your first LLM call, on your own machine. You need Docker with Compose 2.20 or later, Python 3.10
or later, and an OpenAI API key.

## 1. Start Qorvexa

```bash
git clone https://github.com/Franco-124/Qorvexa.git
cd Qorvexa
cp .env.example .env      # then set the three required values
docker compose up -d --wait
```

The three values are the password of the database, and the email and password of the admin. The first start builds the images,
so it takes some minutes.

## 2. Create a project and a key

1. Open <http://localhost:3000> and log in as the admin.
2. Create a project under **Settings > Projects**.
3. Create a key under **Settings > API keys** and copy it. It is shown once.

## 3. Install the SDK

In the environment of your application:

```bash
pip install openai "qorvexa @ git+https://github.com/Franco-124/Qorvexa#subdirectory=sdk/python"
export QORVEXA_API_KEY="qvx_..."
export QORVEXA_ENDPOINT="http://localhost:8000"
export OPENAI_API_KEY="sk-..."
```

The package is not on PyPI yet. From `v0.1.0` on, `pip install qorvexa` is enough.

## 4. Send a trace

Save this as `first_trace.py` and run it with `python first_trace.py`:

```python
from openai import OpenAI
from qorvexa import Client, instrument_openai

qx = Client()  # reads QORVEXA_API_KEY and QORVEXA_ENDPOINT
openai = instrument_openai(OpenAI(), qx)

with qx.trace("answer-question", agent="support-agent"):
    with qx.span("find-order", kind="tool"):
        order = "Order 1042 shipped yesterday."
    openai.chat.completions.create(
        model="gpt-5.4-mini",
        messages=[{"role": "user", "content": f"{order} Where is my order?"}],
    )

qx.close()  # sends what is still in memory
```

## 5. Look at it

Open **Traces** in the dashboard. The trace `answer-question` has two steps: `find-order`, and the call to OpenAI with its
tokens, latency and cost. The prompt and the answer are not there: [they are only stored if you ask for it](PRIVACY.md).

If the trace does not appear, see [Troubleshooting](DEPLOYMENT.md#8-troubleshooting).

## Next

- [OpenAI](guides/OPENAI.md) and [Anthropic](guides/ANTHROPIC.md): streaming, async and what is recorded.
- [Instrument your own agents](guides/INSTRUMENTATION.md): agents, tools, other providers, threads and services.
- [Examples](../examples/README.md): four small applications that you can run.
- [Deployment](DEPLOYMENT.md): TLS, backups and upgrades.
- [SDK reference](SDK_API.md): every option.
