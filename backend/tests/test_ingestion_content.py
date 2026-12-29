"""Captured content needs the opt-in of the project too (ADR 0008)."""

from tests.ingestion import sender, span


def test_content_is_dropped_unless_the_project_allows_it(migrated_database_url: str) -> None:
    record = span(content={"input": "private", "output": [1]})

    with sender(migrated_database_url) as closed:
        assert closed.send(record).json()["accepted"] == 1
        assert closed.rows("content") == [(None,)]
    with sender(migrated_database_url, content=True) as opened:
        opened.send(record, span())
        contents = [row[0] for row in opened.rows("content")]
        assert {"input": "private", "output": [1]} in contents
        assert None in contents


def test_long_content_is_cut_and_marked(migrated_database_url: str) -> None:
    content = {"input": ["ñ" * 50], "output": "short"}

    with sender(migrated_database_url, content=True, max_content_chars=10) as api:
        api.send(span(content=content))

        assert api.rows("content") == [
            ({"input": '["' + "ñ" * 8, "output": "short", "truncated": True},)
        ]
