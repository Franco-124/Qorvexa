"""An application of a user: it works, prints its result and never handles telemetry errors."""

import sys

from qorvexa import Client

STEPS = 20


def main() -> None:
    client = Client()  # configured by the environment, and never closed

    @client.span("step", "tool")
    def step(number: int) -> int:
        return number * 2

    with client.trace("job"):
        print(sum(step(number) for number in range(STEPS)))
    if "fail" in sys.argv:
        raise SystemExit(3)


if __name__ == "__main__":
    main()
