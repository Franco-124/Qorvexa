"""The wire models accept what EVENT_SCHEMA documents."""

import pytest
from pydantic import TypeAdapter, ValidationError

from app.ingestion.records import Batch, EventRecord, Record, SpanRecord
from tests.wire import BATCH, EVENT, SPAN, with_value

RECORD: TypeAdapter[SpanRecord | EventRecord] = TypeAdapter(Record)


def test_documented_records_keep_every_field() -> None:
    for example in (SPAN, EVENT, *BATCH["records"]):
        record = RECORD.validate_python(example)
        assert set(example) <= set(record.model_dump())
        assert record.model_dump()["event_type"] == example["event_type"]


def test_unknown_usage_stays_unknown() -> None:
    record = RECORD.validate_python(SPAN)
    assert isinstance(record, SpanRecord)
    assert record.llm is not None
    assert record.llm.usage is not None
    assert record.llm.usage.cache_write_input_tokens is None
    assert record.llm.usage.reasoning_tokens == 0


def test_envelope_needs_version_sdk_and_records() -> None:
    assert Batch.model_validate(BATCH).sdk.name == "qorvexa-python"
    with pytest.raises(ValidationError) as caught:
        Batch.model_validate({})
    assert {error["loc"] for error in caught.value.errors()} == {
        ("schema_version",),
        ("sdk",),
        ("records",),
    }


def test_errors_do_not_contain_the_value() -> None:
    with pytest.raises(ValidationError) as caught:
        RECORD.validate_python(with_value(SPAN, "metadata", {"k": ["private"]}))
    (error,) = caught.value.errors(include_input=False)
    assert error["loc"] == ("span", "metadata")
    assert "private" not in error["msg"]
