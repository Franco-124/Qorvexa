"""Public exception types."""


class ConfigurationError(ValueError):
    """Invalid SDK configuration.

    Raised only while a :class:`qorvexa.Client` is being constructed, so misconfiguration is
    visible at startup. It is the only exception the SDK raises into user code. Messages name
    the offending argument or environment variable and never include its value.
    """
