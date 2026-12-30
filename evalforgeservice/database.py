"""Database: SQLAlchemy engine and sessions.

SQLite is the default, so the service runs anywhere with no setup.
Postgres works through DATABASE_URL, which is how the free tier
deploys run it (Supabase or Neon free tier). The URL is the only
difference: the same tables and queries run on both.
"""

from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from .config import Settings


def make_engine(database_url: str):
    """Build an engine for a SQLite or Postgres URL."""
    if database_url.startswith("sqlite"):
        return create_engine(
            database_url, connect_args={"check_same_thread": False}
        )
    # Render and other hosts hand out postgres:// URLs. SQLAlchemy
    # reads a bare postgres scheme as psycopg2, which is not
    # installed here. Point it at the psycopg v3 driver that
    # requirements.txt already has.
    if database_url.startswith("postgres://"):
        database_url = "postgresql+psycopg://" + database_url[len("postgres://"):]
    elif database_url.startswith("postgresql://"):
        database_url = "postgresql+psycopg://" + database_url[len("postgresql://"):]
    return create_engine(database_url, pool_pre_ping=True)


class Database:
    """Holds the engine and session factory for one database URL."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.engine = make_engine(settings.database_url)
        self.session_factory = sessionmaker(
            bind=self.engine, autoflush=False, expire_on_commit=False
        )

    def session(self) -> Session:
        return self.session_factory()

    def create_tables(self) -> None:
        """Create tables and apply additive column migrations
        (create_all never alters an existing table)."""
        from sqlalchemy import inspect, text

        from .dbmodels import Base

        Base.metadata.create_all(bind=self.engine)
        # Additive migrations for databases created before a column
        # existed. Legacy runs were public by design, so visibility
        # defaults to public for existing rows only; new submissions
        # explicitly store private unless the owner opts in.
        additions = {
            "runs": [
                ("base_url", "VARCHAR(500)"),
                ("visibility",
                 "VARCHAR(20) NOT NULL DEFAULT 'public'"),
                ("idempotency_key", "VARCHAR(200)"),
                ("idempotency_fingerprint", "VARCHAR(64)"),
                ("judge_reserved", "INTEGER NOT NULL DEFAULT 0"),
                ("judge_reservation_day", "VARCHAR(10)"), ("created_by_user_id","INTEGER"), ("org_id","INTEGER"),
            ],
            "jobs": [("lease_expires_at", "FLOAT")],
            "results": [("judge_reason", "TEXT")],
            "api_keys": [("user_id","INTEGER"),("org_id","INTEGER")],
            "audit": [("org_id","INTEGER"),("user_id","INTEGER")],
            "users": [("email_verified_at","FLOAT")],
            "judge_quota": [
                ("reserved", "INTEGER NOT NULL DEFAULT 0")
            ],
        }
        inspector = inspect(self.engine)
        with self.engine.begin() as connection:
            for table, columns in additions.items():
                existing = {
                    column["name"]
                    for column in inspector.get_columns(table)
                }
                for name, ddl in columns:
                    if name not in existing:
                        connection.execute(text(
                            f"ALTER TABLE {table} ADD COLUMN "
                            f"{name} {ddl}"
                        ))
            connection.execute(text(
                "CREATE UNIQUE INDEX IF NOT EXISTS "
                "uq_runs_owner_idempotency ON runs "
                "(created_by_key_id, idempotency_key)"
            ))


def get_database(settings: Settings) -> Database:
    return Database(settings)
