import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.database import SessionFactory, create_session_factory, transaction

pytestmark = pytest.mark.anyio

_INSERT_WORKSPACE = text("INSERT INTO workspaces (id, name) VALUES (:id, 'Scratch')")
_COUNT_WORKSPACE = text("SELECT count(*) FROM workspaces WHERE id = :id")
_DELETE_WORKSPACE = text("DELETE FROM workspaces WHERE id = :id")


class _Boom(Exception):
    pass


async def _insert_then_raise(factory: SessionFactory, workspace_id: uuid.UUID) -> None:
    async with transaction(factory) as session:
        await session.execute(_INSERT_WORKSPACE, {"id": workspace_id})
        raise _Boom


async def test_transaction_commits_on_success(migrated_database_url: str) -> None:
    engine = create_async_engine(migrated_database_url)
    factory = create_session_factory(engine)
    workspace_id = uuid.uuid4()
    try:
        async with transaction(factory) as session:
            await session.execute(_INSERT_WORKSPACE, {"id": workspace_id})

        async with transaction(factory) as session:
            count = await session.scalar(_COUNT_WORKSPACE, {"id": workspace_id})
            await session.execute(_DELETE_WORKSPACE, {"id": workspace_id})
    finally:
        await engine.dispose()

    assert count == 1


async def test_transaction_rolls_back_when_the_block_raises(migrated_database_url: str) -> None:
    engine = create_async_engine(migrated_database_url)
    factory = create_session_factory(engine)
    workspace_id = uuid.uuid4()
    try:
        with pytest.raises(_Boom):
            await _insert_then_raise(factory, workspace_id)

        async with transaction(factory) as session:
            count = await session.scalar(_COUNT_WORKSPACE, {"id": workspace_id})
    finally:
        await engine.dispose()

    assert count == 0
