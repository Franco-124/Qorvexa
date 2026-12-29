# Anthropic

`instrument_anthropic` records every message of one Anthropic client: model, tokens, latency, errors and cost. It works with
`anthropic>=2.0,<3`. The [Quickstart](../QUICKSTART.md) explains how to install the SDK and get a key.

## Instrument the client

```python
from anthropic import Anthropic
from qorvexa import Client, instrument_anthropic

qx = Client()
anthropic = instrument_anthropic(Anthropic(), qx)
question = [{"role": "user", "content": "Where is my order?"}]

with qx.trace("answer-question", agent="support-agent"):
    anthropic.messages.create(model="claude-sonnet-5-6", max_tokens=500, messages=question)
```

The call appears inside the trace. A call outside any trace becomes a trace of its own. Your code receives the same responses
and the same exceptions as before, and other Anthropic clients of the process are not touched.

## Streaming

Both forms are recorded, with their tokens:

```python
with anthropic.messages.stream(
    model="claude-sonnet-5-6", max_tokens=500, messages=question
) as stream:
    for text in stream.text_stream:
        answer = text

events = anthropic.messages.create(
    model="claude-sonnet-5-6", max_tokens=500, messages=question, stream=True
)
for event in events:
    kind = event.type
```

The call is recorded when the `with` block or the stream ends. If you leave before the answer is complete, the output tokens
are unknown and the cost is `unavailable`, because Anthropic only reports them at the end.

## Async

```python
import asyncio

from anthropic import AsyncAnthropic

async_anthropic = instrument_anthropic(AsyncAnthropic(), qx)


async def answer_twice() -> None:
    call = async_anthropic.messages.create
    await asyncio.gather(
        call(model="claude-sonnet-5-6", max_tokens=500, messages=question),
        call(model="claude-sonnet-5-6", max_tokens=500, messages=question),
    )


asyncio.run(answer_twice())
```

## What is recorded

| Data | Source |
|---|---|
| Model | The one in the response |
| Input tokens | The sum of new, cache read and cache write tokens. Anthropic reports the three apart |
| Tokens read from and written to the cache | `usage` of the response. Each has its own price |
| Output tokens | `usage` of the response, with the thinking tokens inside |
| Latency | From the request to the response, or to the end of the stream |
| Error | Class and message of the exception |
| System prompt, messages and answer | Only with [content capture](../PRIVACY.md#store-prompts-and-answers) |

Only `messages.create` and `messages.stream` are recorded. For other calls, use
[a span of your own](INSTRUMENTATION.md#record-a-call-to-any-provider).

A model without a price has cost `unavailable`, never zero. Add its price under **Settings > Pricing**.
