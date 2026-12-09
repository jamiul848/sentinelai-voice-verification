"""Unit tests for Alembic database migrations and schema evolution."""

from pathlib import Path
import sqlite3

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from sentinelai.database.models import Base


def test_alembic_script_directory_and_head_revision():
    """Verify Alembic configuration discovers all migration revisions cleanly."""
    alembic_cfg = Config("alembic.ini")
    script = ScriptDirectory.from_config(alembic_cfg)

    # Get current head (0004 combined verification audit)
    head_rev = script.get_current_head()
    assert head_rev == "0004_combined_verification_audit"

    head_obj = script.get_revision(head_rev)
    assert head_obj is not None
    assert head_obj.down_revision == "0003_threshold_configs"

    rev3_obj = script.get_revision("0003_threshold_configs")
    assert rev3_obj is not None
    assert rev3_obj.down_revision == "0002_allow_consent_revocation"

    rev2_obj = script.get_revision("0002_allow_consent_revocation")
    assert rev2_obj is not None
    assert rev2_obj.down_revision == "0001_initial_schema"

    base_obj = script.get_revision("0001_initial_schema")
    assert base_obj is not None
    assert base_obj.down_revision is None
    assert "Initial relational database schema" in base_obj.doc


def test_migration_0004_alembic_upgrade_and_downgrade(tmp_path: Path):
    """Execute actual Alembic 0004 upgrade and downgrade on a temporary SQLite DB."""
    db_file = tmp_path / "alembic_0004_test.db"

    # Bootstrap pre-0004 verification_events + alembic_version at 0003_threshold_configs
    conn = sqlite3.connect(str(db_file))
    conn.execute("CREATE TABLE users (id CHAR(32) PRIMARY KEY)")
    conn.execute("CREATE TABLE voice_profiles (id CHAR(32) PRIMARY KEY)")
    conn.execute("CREATE TABLE threshold_configurations (id CHAR(32) PRIMARY KEY)")
    conn.execute(
        """
        CREATE TABLE verification_events (
            id CHAR(32) PRIMARY KEY,
            user_id CHAR(32) NOT NULL,
            profile_id CHAR(32),
            threshold_id CHAR(32),
            decision VARCHAR(20) NOT NULL,
            similarity_score NUMERIC(7, 6) NOT NULL,
            applied_threshold NUMERIC(7, 6) NOT NULL,
            is_match BOOLEAN NOT NULL,
            processing_time_ms NUMERIC(8, 2) NOT NULL,
            client_ip VARCHAR(45),
            created_at DATETIME NOT NULL
        )
        """
    )
    conn.execute("CREATE TABLE alembic_version (version_num VARCHAR(64) NOT NULL)")
    conn.execute("INSERT INTO alembic_version (version_num) VALUES ('0003_threshold_configs')")
    conn.execute(
        """
        INSERT INTO verification_events (
            id, user_id, decision, similarity_score, applied_threshold,
            is_match, processing_time_ms, created_at
        ) VALUES (
            '11111111111111111111111111111111',
            '22222222222222222222222222222222',
            'MATCH', 0.850000, 0.405898, 1, 120.0, '2026-11-13 12:00:00'
        )
        """
    )
    conn.commit()
    conn.close()

    # Point migrations/env.py URL to temporary sqlite+aiosqlite database
    from sentinelai.config import get_settings

    settings = get_settings()
    orig_url = settings.database_url
    settings.database_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    try:
        cfg = Config("alembic.ini")
        command.upgrade(cfg, "0004_combined_verification_audit")

        conn = sqlite3.connect(str(db_file))
        cols = {row[1] for row in conn.execute("PRAGMA table_info(verification_events)").fetchall()}
        assert {
            "verification_mode",
            "speaker_decision",
            "antispoof_decision",
            "bonafide_score",
            "spoof_score",
            "final_decision",
            "rejection_reason",
            "model_identifiers",
        }.issubset(cols)
        # Pre-existing legacy record preserved with default mode
        legacy_row = conn.execute(
            "SELECT verification_mode, decision FROM verification_events"
        ).fetchone()
        assert legacy_row == ("speaker_only", "MATCH")
        conn.close()

        # Downgrade back to 0003
        command.downgrade(cfg, "0003_threshold_configs")

        conn = sqlite3.connect(str(db_file))
        cols_after = {row[1] for row in conn.execute("PRAGMA table_info(verification_events)").fetchall()}
        assert "verification_mode" not in cols_after
        assert "final_decision" not in cols_after
        assert "antispoof_decision" not in cols_after
        conn.close()
    finally:
        settings.database_url = orig_url


@pytest.mark.asyncio
async def test_migration_schema_upgrade_downgrade():
    """Verify programmatic table creation and drop cycles matching Alembic operations."""
    mem_engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)

    # Upgrade: create all tables
    async with mem_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with mem_engine.connect() as conn:
        res = await conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))
        created_tables = {row[0] for row in res.fetchall()}

    expected_tables = {
        "users",
        "roles",
        "user_roles",
        "refresh_tokens",
        "api_credentials",
        "consent_records",
        "voice_profiles",
        "enrollment_records",
        "verification_events",
        "audit_logs",
        "threshold_configurations",
    }
    assert expected_tables.issubset(created_tables)

    # Downgrade: drop all tables
    async with mem_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

    async with mem_engine.connect() as conn:
        res = await conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))
        remaining_tables = {row[0] for row in res.fetchall()}

    for tbl in expected_tables:
        assert tbl not in remaining_tables

    await mem_engine.dispose()
