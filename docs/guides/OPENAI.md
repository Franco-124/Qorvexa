# OpenAI

`instrument_openai` records every call of one OpenAI client: model, tokens, latency, errors and cost. It works with
`openai>=3.0,<4`. The [Quickstart](../QUICKSTART.md) explains how to install the SDK and get a key.

## Instrument the client

```python
from openai import OpenAI
from qorvexa import Client, instrument_openai

qx = Client()
openai = instrument_openai(OpenAI(), qx)
question = [{"role": "user", "content": "Where is my order?"}]

with qx.trace("answer-question", agent="support-agent"):
    openai.chat.completions.create(model="gpt-5.4-mini", messages=question)
    openai.responses.create(model="gpt-5.4-mini", input="Where is my order?")
```

Both calls appear inside the trace. A call outside any trace becomes a trace of its own. Your code receives the same responses
and the same exceptions as before, and other OpenAI clients of the process are not touched.

## Streaming

OpenAI only reports the tokens of a Chat Completions stream if you ask for them. Without `include_usage`, the tokens are
unknown and the cost is `unavailable`. Qorvexa never changes your request, so it cannot add it for you.

```python
stream = openai.chat.completions.create(
    model="gpt-5.4-mini",
    messages=question,
    stream=True,
    stream_options={"include_usage": True},
)
for chunk in stream:
    if chunk.choices:  # the last chunk has the usage and no choices
        text = chunk.choices[0].delta.content
```

The Responses API always reports them:

```python
for event in openai.responses.create(model="gpt-5.4-mini", input="Hello", stream=True):
    kind = event.type
```

The call is recorded when the stream ends or is closed. Read it to the end, or use it in a `with` block.

## Async

```python
import asyncio

from openai import AsyncOpenAI

async_openai = instrument_openai(AsyncOpenAI(), qx)


async def answer() -> str | None:
    response = await async_openai.chat.completions.create(model="gpt-5.4-mini", messages=question)
    return response.choices[0].message.content


asyncio.run(answer())
```

## What is recorded

| Data | Source |
|---|---|
| Model | The one in the response, such as `gpt-5.4-mini-2026-03-17` |
| Input tokens, and how many came from the cache | `usage` of the response |
| Output tokens, and how many were reasoning | `usage` of the response |
| Latency | From the request to the response, or to the end of the stream |
| Error | Class and message of the exception |
| Messages and answer | Only with [content capture](../PRIVACY.md#store-prompts-and-answers) |

Only `chat.completions.create` and `responses.create` are recorded. For other calls, such as embeddings, use
[a span of your own](INSTRUMENTATION.md#record-a-call-to-any-provider).

A model without a price has cost `unavailable`, never zero. Add its price under **Settings > Pricing**.
