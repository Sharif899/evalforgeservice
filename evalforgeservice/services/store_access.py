"""One place that builds the engine Store for a database, so the
services and the worker never construct it differently."""

from __future__ import annotations

from ..database import Database
from ..engine.store import Store


def get_store(database: Database) -> Store:
    return Store(database.session_factory)
