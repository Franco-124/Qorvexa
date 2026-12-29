"""An agent without a framework, instrumented by hand. It needs no account of any provider.

The model is a local function. The same calls record any model that Qorvexa does not instrument.
"""

from dataclasses import dataclass

from qorvexa import Client

qx = Client()  # reads QORVEXA_API_KEY and QORVEXA_ENDPOINT


@dataclass(frozen=True)
class Reply:
    tool: str | None  # the tool that the model asks for, or None with the final answer
    text: str
    input_tokens: int
    output_tokens: int


def local_model(messages: list[str]) -> Reply:
    """Stands in for your model."""
    words = sum(len(message.split()) for message in messages)
    if len(messages) == 1:
        return Reply("weather", "Bogotá", words, 4)
    return Reply(None, f"Take an umbrella: {messages[-1]}.", words, 9)


def ask_model(messages: list[str]) -> Reply:
    with qx.span("ask-model", kind="llm") as span:
        reply = local_model(messages)
        span.set_llm(provider="local", model="weather-model-1")
        span.set_usage(input_tokens=reply.input_tokens, output_tokens=reply.output_tokens)
        # Without a price for this model, the cost would be unavailable. You can report it.
        span.set_reported_cost("0.0001")
        return reply


@qx.span("weather", kind="tool")
def weather(city: str, *, attempt: int) -> str:
    if attempt == 1:
        raise TimeoutError("The weather service did not answer")
    return f"rain in {city}"


def call_tool(city: str) -> str:
    try:
        return weather(city, attempt=1)  # this span has the status "error"
    except TimeoutError:
        qx.capture("tool.retry", {"tool": "weather"})
        return weather(city, attempt=2)


@qx.span("weather-agent", kind="agent")
def run_agent(question: str) -> str:
    messages = [question]
    while (reply := ask_model(messages)).tool is not None:
        messages.append(call_tool(reply.text))
    return reply.text


def main() -> None:
    with qx.trace("plan-the-day", agent="weather-agent") as trace:
        answer = run_agent("Do I need an umbrella in Bogotá?")
        trace.set_metadata(answered=True)
    print(answer)
    qx.close()  # sends what is still queued


if __name__ == "__main__":
    main()
