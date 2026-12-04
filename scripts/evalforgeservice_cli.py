"""Command line for operators: keys, runs, quota, leaderboard.

Run it from the service root:

    python scripts/evalforgeservice_cli.py list-suites
    python scripts/evalforgeservice_cli.py create-key --name reviewer
    python scripts/evalforgeservice_cli.py quota
    python scripts/evalforgeservice_cli.py leaderboard
    python scripts/evalforgeservice_cli.py runs --status finished
    python scripts/evalforgeservice_cli.py export-run RUNID --out run.json

A created key is printed once, like the admin bootstrap key, and
never again.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evalforgeservice import __version__
from evalforgeservice.config import settings
from evalforgeservice.database import Database
from evalforgeservice.engine import leaderboard as engine_board
from evalforgeservice.judge import JudgeService
from evalforgeservice.schemas import ApiKeyCreateRequest
from evalforgeservice.services import admin as admin_service
from evalforgeservice.services.store_access import get_store
from evalforgeservice.taskstore import load_service_tasks


def _db() -> Database:
    database = Database(settings)
    database.create_tables()
    return database


def cmd_list_suites(args) -> int:
    from evalforgeservice.engine.tasks import list_suites

    tasks = load_service_tasks(settings)
    for suite in list_suites(tasks):
        print(
            f"{suite['suite']}: {suite['tasks']} tasks, "
            f"languages {','.join(suite['languages'])}, "
            f"{suite['adversarial']} adversarial, version {suite['version']}"
        )
    print(f"total tasks: {len(tasks)}")
    return 0


def cmd_create_key(args) -> int:
    database = _db()
    with database.session() as session:
        created = admin_service.create_key(
            session, settings,
            ApiKeyCreateRequest(
                name=args.name, daily_task_cap=args.daily_cap,
                is_admin=args.admin,
            ),
        )
    print(f"key id: {created.id}")
    print(f"name: {created.name}")
    print(f"admin: {created.is_admin}")
    print(f"daily task cap: {created.daily_task_cap}")
    print(f"KEY (save it now, it is never shown again): {created.key}")
    return 0


def cmd_list_keys(args) -> int:
    database = _db()
    with database.session() as session:
        for key in admin_service.list_keys(session):
            state = "active" if key.is_active else "revoked"
            print(
                f"{key.id} {key.name} {key.key_prefix} admin={key.is_admin} "
                f"cap={key.daily_task_cap} {state} "
                f"last used={key.last_used_at}"
            )
    return 0


def cmd_revoke_key(args) -> int:
    database = _db()
    with database.session() as session:
        revoked = admin_service.revoke_key(session, args.key_id)
    print(f"revoked key {revoked.id} ({revoked.name})")
    return 0


def cmd_quota(args) -> int:
    database = _db()
    judge_service = JudgeService(settings, database)
    with database.session() as session:
        quota = admin_service.quota_state(session, settings, judge_service)
    print(f"day: {quota.day}")
    print(f"judge calls: {quota.judge_calls} of {quota.judge_cap}")
    print(f"judge remaining: {quota.judge_remaining}")
    print(f"judge enabled: {quota.judge_enabled}")
    print(f"judge model: {quota.judge_model}")
    print(f"judge fallback: {quota.judge_fallback_model}")
    return 0


def cmd_leaderboard(args) -> int:
    database = _db()
    store = get_store(database)
    if args.markdown:
        print(engine_board.combined_leaderboard_markdown(store))
        return 0
    for row in engine_board.combined_leaderboard(store):
        print(
            f"{row['model']}: {row['tasks']} tasks, mean "
            f"{row['mean_combined']}, pass {row['pass_rate']:.1%}, "
            f"safety {row['safety_failures']}, hallucinations "
            f"{row['hallucinations']}, gate {row['gate']}"
        )
    return 0


def cmd_runs(args) -> int:
    database = _db()
    store = get_store(database)
    runs = store.list_runs()
    if args.status:
        runs = [r for r in runs if r["status"] == args.status]
    for run in runs[: args.limit]:
        created = time.strftime(
            "%Y-%m-%d %H:%M", time.localtime(run["created_at"])
        )
        print(
            f"{run['id']} {run['model']} {run['status']} "
            f"gate={run['gate']} {created}"
        )
    return 0


def cmd_export_run(args) -> int:
    database = _db()
    store = get_store(database)
    run = store.get_run(args.run_id)
    if run is None:
        print(f"run not found: {args.run_id}", file=sys.stderr)
        return 1
    payload = {
        "run": run,
        "results": store.get_results(args.run_id),
        "reviews": store.get_reviews(args.run_id),
        "audit": store.get_audit(args.run_id),
    }
    text = json.dumps(payload, indent=2, ensure_ascii=False)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"wrote {args.out}")
    else:
        print(text)
    return 0


def cmd_version(args) -> int:
    print(f"evalforgeservice {__version__}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="evalforgeservice")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list-suites", help="list the task suites")
    sub.add_parser("version", help="print the version")

    create = sub.add_parser("create-key", help="issue an API key")
    create.add_argument("--name", required=True)
    create.add_argument("--daily-cap", type=int, default=180)
    create.add_argument("--admin", action="store_true")

    sub.add_parser("list-keys", help="list API keys")

    revoke = sub.add_parser("revoke-key", help="revoke an API key")
    revoke.add_argument("key_id", type=int)

    sub.add_parser("quota", help="show the judge quota for today")

    board = sub.add_parser("leaderboard", help="show the leaderboard")
    board.add_argument("--markdown", action="store_true")

    runs = sub.add_parser("runs", help="list runs")
    runs.add_argument("--status", default=None)
    runs.add_argument("--limit", type=int, default=20)

    export = sub.add_parser("export-run", help="export one run as JSON")
    export.add_argument("run_id")
    export.add_argument("--out", default=None)

    args = parser.parse_args(argv)
    handlers = {
        "list-suites": cmd_list_suites,
        "version": cmd_version,
        "create-key": cmd_create_key,
        "list-keys": cmd_list_keys,
        "revoke-key": cmd_revoke_key,
        "quota": cmd_quota,
        "leaderboard": cmd_leaderboard,
        "runs": cmd_runs,
        "export-run": cmd_export_run,
    }
    return handlers[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())
