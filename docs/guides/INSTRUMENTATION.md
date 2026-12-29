# Instrument your own agents

Qorvexa does not depend on a framework. You mark the steps of your code with two calls, `trace` and `span`, and the calls of an
[OpenAI](OPENAI.md) or [Anthropic](ANTHROPIC.md) client find their place inside them.

- A **trace** is one execution from start to end, such as one question of a user.
- A **span** is one step of it. Spans can be inside other spans, and the dashboard shows them as a tree.

Create one client for the whole process and use it everywhere:

```python
from qorvexa import Client

qx = Client()
```

## An agent with tools

```python
@qx.span("search-orders", kind="tool")
def search_orders(customer: str) -> list[str]:
    return [f"{customer}-1042"]


def answer(customer: str) -> str:
    with qx.trace("answer-question", agent="support-agent", metadata={"channel": "chat"}):
        with qx.span("find-policy", kind="retrieval") as step:
            policies = ["Returns within 30 days"]
            step.set_metadata(found=len(policies))
        orders = search_orders(customer)
        return f"{orders[0]}: {policies[0]}"


answer("ana")
```

`span` works as a `with` block and as a decorator, for normal and `async` functions. Its `kind` is `agent`, `workflow`, `tool`,
`retrieval`, `llm` or `custom`, and decides how the dashboard shows it. `metadata` takes text, numbers and booleans, and you can
filter by it.

## Several agents

Every step inherits the `agent` and the `workflow` of the one that contains it. Give another name to a step to pass the work to
another agent:

```python
def write_report(topic: str) -> str:
    with qx.trace("write-report", workflow="reports", agent="planner"):
        with qx.span("research", kind="agent", agent="researcher"):
            notes = search_orders(topic)
        with qx.span("write", kind="agent", agent="writer"):
            return f"Report about {notes[0]}"


write_report("returns")
```

The **Agents** page now has `planner`, `researcher` and `writer`, each with its executions, errors, latency and cost. An
execution starts where the name changes.

## Record a call to any provider

For a provider without automatic instrumentation, use a span of kind `llm`. Only these spans have tokens and cost:

```python
with qx.trace("translate"), qx.span("acme.generate", kind="llm") as call:
    response = {"text": "Hola", "tokens_in": 12, "tokens_out": 3}  # the call to your provider
    call.set_llm("acme", "acme-large")
    call.set_usage(input_tokens=response["tokens_in"], output_tokens=response["tokens_out"])
```

Leave out the numbers that you do not know. They stay unknown, not zero. The cost comes from the price of the model, which you
add under **Settings > Pricing**. If the provider reports the cost itself, use `call.set_reported_cost("0.0012")`.

## Errors

An exception that leaves a step marks it as failed, and continues unchanged. For a failure that your code handles, mark it
yourself:

```python
with qx.trace("check-stock"), qx.span("ask-warehouse", kind="tool") as step:
    try:
        raise TimeoutError("no answer after 2 s")
    except TimeoutError as error:
        step.set_error(error)
        stock = None
```

The message of the exception is stored. If yours can contain personal data, read
[what is sent](../PRIVACY.md#what-the-sdk-sends).

## Events

An event is something that happened at a moment, without duration. It belongs to the current step:

```python
with qx.trace("answer-from-cache"):
    qx.capture("cache.hit", {"key": "faq"})
```

## Async, threads and other services

`await`, `asyncio.gather` and `asyncio.create_task` keep the current step without help:

```python
import asyncio


@qx.span("lookup", kind="agent")
async def lookup(name: str) -> str:
    return name


async def lookup_two() -> None:
    async with qx.trace("two-lookups"):
        await asyncio.gather(lookup("ana"), lookup("leo"))


asyncio.run(lookup_two())
```

A thread starts without it, so wrap the function:

```python
from concurrent.futures import ThreadPoolExecutor

from qorvexa import wrap_context

with qx.trace("in-a-thread"), ThreadPoolExecutor() as pool:
    orders = pool.submit(wrap_context(search_orders), "ana").result()
```

To continue a trace in another process or service, send it the text of `traceparent()`, for example in an HTTP header:

```python
with qx.trace("web-request") as request:
    header = request.traceparent()

with qx.trace("background-job", traceparent=header):  # in the other service
    search_orders("ana")
```

## End of the process

The SDK sends in the background, every five seconds. A process that ends normally sends what is left. Call `qx.flush()` before
the end of a function in AWS Lambda or similar, where the process stops between calls:

```python
qx.flush()
```

## Test it

`RecordingClient` has the same methods and keeps everything in memory, without a server or a key:

```python
from qorvexa.testing import RecordingClient

recorder = RecordingClient()
with recorder.trace("answer-question"):
    pass

assert recorder.records[0]["name"] == "answer-question"
```

## Complete examples

Complete applications to run and copy: [an agent with tools](../../examples/custom-agent/main.py), which needs no account, and
[several agents](../../examples/multi-agent/main.py).

## If something is missing

The SDK never raises an exception into your application, except for a wrong setting when you create the client. It writes its
warnings on the `qorvexa` logger, or to the error output if you have not configured logging.

| Message or symptom | Cause |
|---|---|
| `telemetry is disabled: no API key` | `QORVEXA_API_KEY` is not set where the application runs |
| `backend answered 401` | The key is wrong or revoked |
| `could not reach the backend` | `QORVEXA_ENDPOINT` is not right from there. Inside a container, `localhost` is that container |
| `queue is full` | Steps are created faster than they are sent. Raise `max_queue_size` |
| `closed with ... record(s) not yet sent` | The process ended while the backend did not answer |
| Nothing arrives, and no message | The process was killed before it sent. Call `qx.flush()` |
| Steps appear as separate traces | They ran in a thread without `wrap_context`, or outside the `trace` block |

`qx.stats()` counts what was sent and what was lost.

The rest is in [Troubleshooting](../DEPLOYMENT.md#8-troubleshooting).
