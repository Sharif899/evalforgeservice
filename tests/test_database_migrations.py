"""Existing database migrations, especially audit events without a run."""

from types import SimpleNamespace

from sqlalchemy import inspect, text

from evalforgeservice.config import Settings
from evalforgeservice.database import Database, _allow_audit_events_without_run
from evalforgeservice.dbmodels import AuditEvent
from evalforgeservice.services import accounts


def test_legacy_audit_run_id_migration_allows_registration_audit(tmp_path):
    """A pre-account audit table must not break registration.

    Fresh databases get nullable run_id from the model, which hid the
    production failure. Start from the legacy NOT NULL shape, without
    the later org/user columns, then run startup migration twice.
    """
    settings = Settings(database_url=f"sqlite:///{tmp_path}/legacy.db")
    database = Database(settings)
    with database.engine.begin() as connection:
        connection.execute(text(
            "CREATE TABLE audit ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "run_id VARCHAR(12) NOT NULL, "
            "event VARCHAR(100) NOT NULL, "
            "detail TEXT NOT NULL DEFAULT '', "
            "created_at FLOAT NOT NULL)"
        ))
        connection.execute(text(
            "CREATE INDEX ix_audit_run_id ON audit (run_id)"
        ))
        connection.execute(text(
            "INSERT INTO audit (run_id, event, detail, created_at) "
            "VALUES ('legacyrun1', 'run_started', 'kept', 1.0)"
        ))

    database.create_tables()
    database.create_tables()

    inspector = inspect(database.engine)
    columns = {column["name"]: column for column in inspector.get_columns("audit")}
    assert AuditEvent.__table__.c.run_id.nullable is True
    assert columns["run_id"]["nullable"] is True
    assert {"org_id", "user_id"} <= columns.keys()
    assert "ix_audit_run_id" in {
        index["name"] for index in inspector.get_indexes("audit")
    }

    with database.session() as session:
        user, org, _key, _plain = accounts.register(
            session,
            "proof@example.com",
            "correct horse battery",
            "Proof User",
            "Proof Org",
        )
        events = session.query(AuditEvent).order_by(AuditEvent.id).all()
        assert [(event.run_id, event.event) for event in events] == [
            ("legacyrun1", "run_started"),
            (None, "account.registered"),
        ]
        assert events[1].org_id == org.id
        assert events[1].user_id == user.id


def test_postgres_audit_migration_drops_run_id_not_null():
    """Production Postgres uses the direct idempotent ALTER TABLE."""
    statements = []

    class FakeConnection:
        dialect = SimpleNamespace(name="postgresql")

        def execute(self, statement):
            statements.append(str(statement))

    _allow_audit_events_without_run(FakeConnection())

    assert statements == [
        "ALTER TABLE audit ALTER COLUMN run_id DROP NOT NULL"
    ]
