"""One question to OpenAI, with a trace around it."""

from openai import OpenAI
from qorvexa import Client, instrument_openai

ORDERS = {"1001": "shipped yesterday", "1002": "waiting for payment"}


def main() -> None:
    qx = Client()  # reads QORVEXA_API_KEY and QORVEXA_ENDPOINT
    openai = instrument_openai(OpenAI(), qx)  # only this client is instrumented

    with qx.trace("answer-question", agent="support-agent"):
        with qx.span("find-order", kind="retrieval", metadata={"order": "1001"}):
            status = ORDERS["1001"]

        # This call becomes an `llm` span with its tokens, latency and cost.
        completion = openai.chat.completions.create(
            model="gpt-5.4-mini",
            messages=[
                {"role": "system", "content": f"Order 1001: {status}. Answer in one sentence."},
                {"role": "user", "content": "Where is my order?"},
            ],
        )

    print(completion.choices[0].message.content)
    qx.close()  # sends what is still queued


if __name__ == "__main__":
    main()
