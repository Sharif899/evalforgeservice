"""Engine package: the evalforge evaluation engine, adapted for the
service. scoring, gates, hardened, runner and leaderboard are the
evalforge code, unchanged in behaviour. tasks points at the service
data dir. models is replaced by providers, which builds model clients
from a caller supplied key instead of an environment variable, so a
submitter's key is never read from the server environment. store is
the same Store interface, backed by SQLAlchemy instead of raw
sqlite3, so the runner, gates and leaderboard read it unchanged.
"""

from . import gates, hardened, leaderboard, providers, runner, scoring, tasks

__all__ = [
    "gates",
    "hardened",
    "leaderboard",
    "providers",
    "runner",
    "scoring",
    "tasks",
]
