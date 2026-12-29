"""Text types shared by the request bodies."""

from typing import Annotated

from pydantic import StringConstraints

# A human label. Control characters are refused: PostgreSQL cannot store NUL, and the rest only
# break displays.
DisplayName = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=120, pattern=r"^[^\x00-\x1f\x7f]*$"
    ),
]
