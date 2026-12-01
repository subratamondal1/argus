from __future__ import annotations

from pathlib import Path

import pytest

from argus.migrate import run_migrations


@pytest.mark.integration
async def test_migrations_are_idempotent_and_create_the_schema() -> None:
    # Runs against a real Postgres+pgvector (CI service container / local compose);
    # skipped when none is reachable.
    import asyncpg

    from argus.config import get_settings

    settings = get_settings()
    try:
        probe = await asyncpg.connect(settings.database_url)
    except Exception:  # any connection failure means "no Postgres here"
        pytest.skip(f"no Postgres reachable at {settings.database_url}")
    await probe.close()

    await run_migrations()
    second = await run_migrations()
    assert second == []  # a second run applies nothing

    connection = await asyncpg.connect(settings.database_url)
    try:
        rows = await connection.fetch("SELECT version FROM schema_migrations")
        assert "0001_initial" in {row["version"] for row in rows}
        assert await connection.fetchval("SELECT to_regclass('public.chunks')") is not None
    finally:
        await connection.close()


def test_migrations_ship_inside_the_package() -> None:
    # The container image installs argus as a wheel and has no scripts/ tree, so
    # the SQL must live in the package or `argus migrate` there finds nothing.
    from argus.migrate import MIGRATIONS_DIR, _load_migrations

    migrations = _load_migrations(MIGRATIONS_DIR)
    first_version, first_sql = migrations[0]
    assert first_version == "0001_initial"
    assert "CREATE EXTENSION IF NOT EXISTS vector" in first_sql


async def test_run_migrations_refuses_an_empty_directory(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match=r"no \*\.sql migrations"):
        await run_migrations(tmp_path)
