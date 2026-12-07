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
        """Create every table that does not exist yet."""
        from .dbmodels import Base

        Base.metadata.create_all(bind=self.engine)


def get_database(settings: Settings) -> Database:
    return Database(settings)
