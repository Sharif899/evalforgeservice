"""Database: SQLAlchemy engine and sessions.

SQLite is the default, so the service runs anywhere with no setup.
Postgres works through DATABASE_URL, which is how the free tier
deploys run it (Supabase or Neon free tier). The URL is the only
difference: the same tables and queries run on both.
"""

from __future__ import annotations

from sqlalchemy import (
    CheckConstraint,
    Column,
    ForeignKey,
    Index,
    MetaData,
    PrimaryKeyConstraint,
    Table,
    UniqueConstraint,
    create_engine,
    event,
    inspect,
    select,
    text,
)
from sqlalchemy.orm import Session, sessionmaker

from .config import Settings


def make_engine(database_url: str):
    """Build an engine for a SQLite or Postgres URL."""
    if database_url.startswith("sqlite"):
        engine = create_engine(
            database_url, connect_args={"check_same_thread": False}
        )

        @event.listens_for(engine, "connect")
        def _enforce_foreign_keys(dbapi_connection, _record):
            # SQLite leaves foreign keys off per connection unless
            # asked. Postgres always enforces them, so without this
            # a flush ordering bug passes every local test and then
            # fails live, which is how the private run jobs insert
            # reached production.
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        return engine
    # Render and other hosts hand out postgres:// URLs. SQLAlchemy
    # reads a bare postgres scheme as psycopg2, which is not
    # installed here. Point it at the psycopg v3 driver that
    # requirements.txt already has.
    if database_url.startswith("postgres://"):
        database_url = "postgresql+psycopg://" + database_url[len("postgres://"):]
    elif database_url.startswith("postgresql://"):
        database_url = "postgresql+psycopg://" + database_url[len("postgresql://"):]
    return create_engine(database_url, pool_pre_ping=True)


def _rebuild_sqlite_audit_with_nullable_run(connection) -> None:
    """Relax audit.run_id on an existing SQLite database.

    SQLite has no ALTER COLUMN DROP NOT NULL, so copy the reflected
    table into an equivalent table whose only schema change is that
    run_id accepts NULL. Existing rows, columns, constraints and
    indexes are preserved. Account, organisation, key and beta audit
    events are not tied to a run, so they must be able to store NULL.
    """
    old = Table("audit", MetaData(), autoload_with=connection)
    single_column_uniques = {
        next(iter(constraint.columns)).name
        for constraint in old.constraints
        if isinstance(constraint, UniqueConstraint)
        and len(constraint.columns) == 1
    }

    columns = []
    for column in old.columns:
        foreign_keys = [
            ForeignKey(
                foreign_key.column,
                ondelete=foreign_key.ondelete,
                onupdate=foreign_key.onupdate,
                deferrable=foreign_key.deferrable,
                initially=foreign_key.initially,
            )
            for foreign_key in column.foreign_keys
        ]
        columns.append(Column(
            column.name,
            column.type,
            *foreign_keys,
            primary_key=column.primary_key,
            nullable=True if column.name == "run_id" else column.nullable,
            default=column.default,
            server_default=column.server_default,
            autoincrement=column.autoincrement,
            unique=bool(column.unique)
            and column.name not in single_column_uniques,
            comment=column.comment,
        ))

    constraints = []
    for constraint in old.constraints:
        if isinstance(constraint, PrimaryKeyConstraint):
            if len(constraint.columns) > 1:
                constraints.append(PrimaryKeyConstraint(
                    *(column.name for column in constraint.columns),
                    name=constraint.name,
                ))
        elif isinstance(constraint, UniqueConstraint):
            constraints.append(UniqueConstraint(
                *(column.name for column in constraint.columns),
                name=constraint.name,
            ))
        elif isinstance(constraint, CheckConstraint):
            constraints.append(CheckConstraint(
                constraint.sqltext, name=constraint.name
            ))

    replacement = Table(
        "audit_nullable_run_migration", MetaData(), *columns, *constraints
    )
    if inspect(connection).has_table(replacement.name):
        raise RuntimeError(
            "audit migration table already exists; inspect it before retrying"
        )

    indexes = list(old.indexes)
    column_names = [column.name for column in old.columns]
    replacement.create(connection)
    connection.execute(replacement.insert().from_select(
        column_names,
        select(*(old.c[name] for name in column_names)),
    ))
    old.drop(connection)
    connection.execute(text(
        'ALTER TABLE "audit_nullable_run_migration" RENAME TO "audit"'
    ))
    for index in indexes:
        Index(
            index.name,
            *index.expressions,
            unique=index.unique,
        ).create(connection)


def _allow_audit_events_without_run(connection) -> None:
    """Apply the audit.run_id nullability migration for one dialect."""
    dialect = connection.dialect.name
    if dialect == "postgresql":
        # Idempotent in Postgres, including when the column is already
        # nullable. This is the production Neon migration path.
        connection.execute(text(
            "ALTER TABLE audit ALTER COLUMN run_id DROP NOT NULL"
        ))
    elif dialect == "sqlite":
        _rebuild_sqlite_audit_with_nullable_run(connection)
    else:
        raise RuntimeError(
            f"unsupported database dialect for audit migration: {dialect}"
        )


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
        """Create tables and apply additive migrations.

        create_all never alters an existing table. In particular, a
        production audit table created before account audit events
        existed can still have run_id NOT NULL even though the model
        declares it nullable; fresh SQLite test databases do not
        reproduce that state. Relax that constraint explicitly.
        """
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
        audit_columns = {
            column["name"]: column
            for column in inspector.get_columns("audit")
        }
        audit_run_id_nullable = audit_columns["run_id"]["nullable"]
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
            if not audit_run_id_nullable:
                _allow_audit_events_without_run(connection)
            connection.execute(text(
                "CREATE UNIQUE INDEX IF NOT EXISTS "
                "uq_runs_owner_idempotency ON runs "
                "(created_by_key_id, idempotency_key)"
            ))


def get_database(settings: Settings) -> Database:
    return Database(settings)
