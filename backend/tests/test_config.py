import pytest
from pydantic import ValidationError

from app.core.config import Settings

DATABASE_URL = "postgresql+asyncpg://qorvexa:s3cret@db:5432/qorvexa"


def test_settings_read_prefixed_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QORVEXA_DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("QORVEXA_LOG_LEVEL", "debug")

    settings = Settings()

    assert settings.database_url.get_secret_value() == DATABASE_URL
    assert settings.log_level == "DEBUG"


def test_database_url_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("QORVEXA_DATABASE_URL", raising=False)

    with pytest.raises(ValidationError, match="database_url"):
        Settings()


def test_database_url_must_use_asyncpg(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QORVEXA_DATABASE_URL", "postgresql://qorvexa:s3cret@db/qorvexa")

    with pytest.raises(ValidationError, match=r"postgresql\+asyncpg://"):
        Settings()


def test_unknown_log_level_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QORVEXA_DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("QORVEXA_LOG_LEVEL", "verbose")

    with pytest.raises(ValidationError, match="log_level"):
        Settings()


def test_database_password_never_appears_in_repr(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QORVEXA_DATABASE_URL", DATABASE_URL)

    assert "s3cret" not in repr(Settings())


def test_admin_bootstrap_variables_are_optional(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QORVEXA_DATABASE_URL", DATABASE_URL)
    monkeypatch.delenv("QORVEXA_ADMIN_EMAIL", raising=False)
    monkeypatch.delenv("QORVEXA_ADMIN_PASSWORD", raising=False)

    settings = Settings()

    assert settings.admin_email is None
    assert settings.admin_password is None


def test_admin_password_never_appears_in_repr(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QORVEXA_DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("QORVEXA_ADMIN_EMAIL", "admin@example.com")
    monkeypatch.setenv("QORVEXA_ADMIN_PASSWORD", "correct-horse-battery")

    settings = Settings()

    assert settings.admin_email == "admin@example.com"
    assert "correct-horse-battery" not in repr(settings)


def test_retention_defaults_to_30_days(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QORVEXA_DATABASE_URL", DATABASE_URL)
    monkeypatch.delenv("QORVEXA_RETENTION_DAYS", raising=False)
    assert Settings().retention_days == 30

    monkeypatch.setenv("QORVEXA_RETENTION_DAYS", "0")
    assert Settings().retention_days == 0


@pytest.mark.parametrize("days", ["-1", "3651", "forever"])
def test_retention_out_of_range_is_rejected(monkeypatch: pytest.MonkeyPatch, days: str) -> None:
    monkeypatch.setenv("QORVEXA_DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("QORVEXA_RETENTION_DAYS", days)

    with pytest.raises(ValidationError, match="retention_days"):
        Settings()
