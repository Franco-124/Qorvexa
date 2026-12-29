"""Two calls to Claude in one trace: a complete answer, then a streamed one."""

from qorvexa import Client, instrument_anthropic

from anthropic import Anthropic

MODEL = "claude-haiku-5-5"
REVIEW = "The delivery was late, but the support team solved it in five minutes."


def main() -> None:
    qx = Client()  # reads QORVEXA_API_KEY and QORVEXA_ENDPOINT
    anthropic = instrument_anthropic(Anthropic(), qx)  # only this client is instrumented

    with qx.trace("handle-review", workflow="reviews"):
        with qx.span("classify", metadata={"characters": len(REVIEW)}):
            message = anthropic.messages.create(
                model=MODEL,
                max_tokens=1000,
                system="Answer with one word: positive, mixed or negative.",
                messages=[{"role": "user", "content": REVIEW}],
            )
            print("".join(block.text for block in message.content if block.type == "text"))

        # The span of a stream ends with the `with` block, and has its tokens too.
        with (
            qx.span("reply"),
            anthropic.messages.stream(
                model=MODEL,
                max_tokens=1000,
                system="Thank the customer in one sentence.",
                messages=[{"role": "user", "content": REVIEW}],
            ) as stream,
        ):
            for text in stream.text_stream:
                print(text, end="", flush=True)
    print()

    qx.close()  # sends what is still queued


if __name__ == "__main__":
    main()
