"""Two agents work at the same time, and a third one joins their results."""

import asyncio

from openai import AsyncOpenAI
from qorvexa import Client, instrument_openai

TOPIC = "a four-day work week"

qx = Client()  # reads QORVEXA_API_KEY and QORVEXA_ENDPOINT


async def run_agent(openai: AsyncOpenAI, name: str, task: str) -> str:
    # `agent` goes to every span inside, so the dashboard shows the cost of each agent.
    async with qx.span(name, kind="agent", agent=name):
        completion = await openai.chat.completions.create(
            model="gpt-5.4-mini", messages=[{"role": "user", "content": task}]
        )
        return completion.choices[0].message.content or ""


async def main() -> None:
    async with AsyncOpenAI() as client:
        openai = instrument_openai(client, qx)
        async with qx.trace("debate", workflow="debate"):
            # Both are children of the trace: the context follows asyncio tasks.
            pros, cons = await asyncio.gather(
                run_agent(openai, "optimist", f"Give one argument for {TOPIC}."),
                run_agent(openai, "skeptic", f"Give one argument against {TOPIC}."),
            )
            task = f"Decide in one sentence.\nFor: {pros}\nAgainst: {cons}"
            print(await run_agent(openai, "judge", task))
    qx.close()  # sends what is still queued


if __name__ == "__main__":
    asyncio.run(main())
