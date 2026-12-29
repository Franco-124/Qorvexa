"""A small application with an agent, instrumented as the quickstart of the SDK says.

Its configuration comes from the environment: `QORVEXA_*` for the SDK and `OPENAI_*` for OpenAI.
"""

from openai import OpenAI
from qorvexa import Client, instrument_openai


def main() -> None:
    qx = Client()
    openai = instrument_openai(OpenAI(max_retries=0), qx)
    with qx.trace("answer-question", agent="support-agent", workflow="support"):
        with qx.span("search-orders", kind="tool", metadata={"orders": 2}):
            question = "Where is my order?"
        openai.chat.completions.create(
            model="gpt-5.4-mini", messages=[{"role": "user", "content": question}]
        )
    qx.close()


if __name__ == "__main__":
    main()
