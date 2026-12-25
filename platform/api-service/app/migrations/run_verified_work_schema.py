"""Apply the additive schema required by the verified Work API.

Run explicitly against the intended DATABASE_URL:
    python -m app.migrations.run_verified_work_schema

This migration creates only the new UUID/string-keyed Work API tables. It does
not rename, alter, copy, or delete legacy jobs/job_work/job_assignments/
job_submissions tables or user/authentication records. It is deliberately not
called during application startup.
"""
import asyncio

from sqlalchemy import text

from app.core.db import Base, engine
from app.models.work import Work, WorkAssignment, WorkSubmission  # noqa: F401
from app.models.work_evidence import (  # noqa: F401
    GlobalTaskRate,
    WorkEvidence,
    WorkEvent,
    WorkSession,
    WorkTaskConfig,
)
from app.models.work_rating import WorkRating  # noqa: F401

MIGRATION_ID = "2026-12-22-create-verified-work-schema"
TABLES = (
    Work.__table__,
    WorkAssignment.__table__,
    WorkSubmission.__table__,
    WorkTaskConfig.__table__,
    WorkSession.__table__,
    WorkEvidence.__table__,
    WorkEvent.__table__,
    GlobalTaskRate.__table__,
    WorkRating.__table__,
)


async def upgrade() -> None:
    async with engine.begin() as connection:
        await connection.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS shopnoltd_schema_migrations (
                    migration_id VARCHAR(160) PRIMARY KEY,
                    applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        applied = await connection.execute(
            text(
                "SELECT 1 FROM shopnoltd_schema_migrations "
                "WHERE migration_id = :migration_id"
            ),
            {"migration_id": MIGRATION_ID},
        )
        if applied.scalar_one_or_none():
            print(f"Already applied: {MIGRATION_ID}")
            return

        await connection.run_sync(
            lambda sync_connection: Base.metadata.create_all(
                bind=sync_connection,
                tables=list(TABLES),
                checkfirst=True,
            )
        )
        await connection.execute(
            text(
                "INSERT INTO shopnoltd_schema_migrations (migration_id) "
                "VALUES (:migration_id) ON CONFLICT (migration_id) DO NOTHING"
            ),
            {"migration_id": MIGRATION_ID},
        )
    print(f"Applied: {MIGRATION_ID}")


async def main() -> None:
    try:
        await upgrade()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
