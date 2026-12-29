"""Ingestion over HTTP (API_CONTRACTS §6)."""

import uuid
from collections.abc import Iterator
from decimal import Decimal

import pytest

from tests.admin import run_sql
from tests.ingestion import BATCH_URL, Sender, llm_span, sender, span

USAGE: dict[str, int | None] = {"input_tokens": 1_000_000, "output_tokens": 100_000}


@pytest.fixture
def api(migrated_database_url: str) -> Iterator[Sender]:
    with sender(migrated_database_url) as value:
        yield value


@pytest.fixture
def model(migrated_database_url: str) -> str:
    """A model priced at 2 USD per million input tokens and 10 per million output tokens."""
    name = f"model-{uuid.uuid4().hex}"
    run_sql(
        migrated_database_url,
        "INSERT INTO pricing_records (id, provider, model, input_per_mtok, output_per_mtok, "
        "currency, effective_from, source) "
        "VALUES (:id, 'openai', :model, 2, 10, 'USD', now() - interval '90 days', 'admin')",
        id=uuid.uuid4(),
        model=name,
    )
    return name


def test_a_batch_reports_every_record(api: Sender) -> None:
    good, bad = span(), span(kind="chain")
    twin = span(span_id=good["span_id"])

    response = api.send(bad, good, good, twin)

    body = response.json()
    assert response.status_code == 202
    assert (body["accepted"], body["duplicates"]) == (1, 1)
    assert [(r["index"], r["event_id"], r["code"]) for r in body["rejected"]] == [
        (0, bad["event_id"], "validation_error"),
        (3, twin["event_id"], "conflict"),
    ]
    assert api.rows("event_id, sdk_name, sdk_version") == [
        (uuid.UUID(good["event_id"]), "test-sdk", "1.0")
    ]


def test_a_resent_batch_changes_nothing(api: Sender) -> None:
    records = [span(), span()]

    assert api.send(*records).json()["accepted"] == 2
    assert api.send(*records).json() == {"accepted": 0, "duplicates": 2, "rejected": []}


def test_each_call_is_priced_from_its_best_source(api: Sender, model: str) -> None:
    reported = {"amount": "0.5", "currency": "USD"}
    calls = [
        llm_span(model, USAGE),
        llm_span(model, {**USAGE, "cached_input_tokens": 10}),
        llm_span(model, USAGE, reported_cost=reported),
        llm_span(model, None),
        llm_span("unknown", USAGE),
    ]

    api.send(*calls)

    rows = api.rows("event_id::text, cost_source, cost_amount, cost_reason, pricing_record_id")
    costs = {row[0]: row[1:4] for row in rows}
    assert [costs[call["event_id"]] for call in calls] == [
        ("calculated", Decimal("3"), None),
        ("estimated", Decimal("3"), "missing_price_dimension"),
        ("provider_reported", Decimal("0.5"), None),
        ("unavailable", None, "missing_usage"),
        ("unavailable", None, "unknown_model"),
    ]
    assert [row[4] is not None for row in rows].count(True) == 2


def test_a_stored_cost_survives_a_price_change(api: Sender, model: str) -> None:
    call = llm_span(model, USAGE)
    api.send(call)
    run_sql(api.url, "UPDATE pricing_records SET input_per_mtok = 99 WHERE model = :m", m=model)

    api.send(call)

    assert api.rows("cost_amount") == [(Decimal("3"),)]
    assert api.rows("cost_amount", "traces") == [(Decimal("3"),)]


def test_the_project_comes_from_the_key(api: Sender) -> None:
    api.send(span(project_id=str(uuid.uuid4())))

    assert len(api.rows("span_id")) == 1


def test_the_single_endpoint_takes_exactly_one_record(api: Sender) -> None:
    path = "/api/v1/events"

    assert api.send(span(), path=path).json()["accepted"] == 1
    response = api.send(span(), span(), path=path)

    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "records"
    assert len(api.rows("span_id")) == 1


def test_requests_that_fail_as_a_whole(api: Sender) -> None:
    def status(body: bytes, **headers: str) -> int:
        sent = {"Content-Type": "application/json"} | {
            name.replace("_", "-"): value for name, value in headers.items()
        }
        return api.client.post(BATCH_URL, content=body, headers=sent).status_code

    assert status(b"{}", Authorization="Bearer nope") == 401
    assert status(b"{}", Content_Type="text/plain") == 415
    assert status(b"{") == 400
    assert status(b"{}") == 422
    assert status(b"{}", Content_Type="application/json; charset=utf-8") == 422


def test_the_size_limit_is_configurable(migrated_database_url: str) -> None:
    with sender(migrated_database_url, max_body_bytes=100) as api:
        assert api.send(span()).status_code == 413


def test_logs_do_not_contain_payloads(
    migrated_database_url: str, capfd: pytest.CaptureFixture[str]
) -> None:
    with sender(migrated_database_url, content=True) as api:
        api.send(span(name="private-name", content={"input": "private-text"}))
        api.send(span(name="private-name", kind="private-kind"))

    captured = capfd.readouterr()
    assert "private-" not in captured.out + captured.err
