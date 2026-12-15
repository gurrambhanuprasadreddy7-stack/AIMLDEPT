#!/usr/bin/env python3
"""Create, verify, list, prune, and restore VEMU platform backups.

Examples (run from ``backend/``):

    python backup_cli.py create
    python backup_cli.py list
    python backup_cli.py verify backups/vemu-backup-20260101-020000.zip
    python backup_cli.py prune --days 30
    python backup_cli.py restore backups/vemu-backup-20260101-020000.zip --force

Restoring replaces the live MongoDB collections and uploads. Stop the API and
executor first (``py run.py --stop`` from the project root) and keep the
pre-restore database snapshot until the restored instance has been verified.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.services.backup import (  # noqa: E402
    BackupError,
    create_backup,
    list_backups,
    prune_backups,
    resolve_backup_file,
    restore_backup,
    verify_backup,
)


def _path(value: str | None) -> Path | None:
    return Path(value).expanduser() if value else None


def _print(payload: object) -> None:
    print(json.dumps(payload, indent=2, default=str))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--backup-dir",
        help="Directory for backup archives (default: BACKUP_DIR or backend/backups).",
    )
    parser.add_argument("--database", help="Override the MongoDB database name.")
    parser.add_argument("--uploads", help="Override the uploads directory.")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("create", help="Create and verify a new backup archive.")
    sub.add_parser("list", help="List existing backup archives.")

    verify = sub.add_parser("verify", help="Verify an archive and print its manifest.")
    verify.add_argument("archive")

    prune = sub.add_parser("prune", help="Delete archives older than the retention window.")
    prune.add_argument("--days", type=int, help="Override BACKUP_RETENTION_DAYS.")

    restore = sub.add_parser("restore", help="Restore a verified archive.")
    restore.add_argument("archive")
    restore.add_argument(
        "--force",
        action="store_true",
        help="Replace the existing MongoDB data and uploads (stop the services first).",
    )

    args = parser.parse_args(argv)
    backup_dir = _path(args.backup_dir) if args.backup_dir else None
    database_name = args.database or None
    uploads = _path(args.uploads) if args.uploads else None

    try:
        if args.command == "create":
            archive = create_backup(
                backup_dir=backup_dir,
                database_name=database_name,
                upload_dir=uploads,
            )
            _print({"created": str(archive), "size_bytes": archive.stat().st_size})
            return 0
        if args.command == "list":
            _print({"backups": list_backups(backup_dir=backup_dir)})
            return 0
        if args.command == "verify":
            _print(verify_backup(Path(args.archive)))
            return 0
        if args.command == "prune":
            removed = prune_backups(backup_dir=backup_dir, keep_days=args.days)
            _print({"removed": removed})
            return 0
        if args.command == "restore":
            if backup_dir:
                archive = resolve_backup_file(Path(args.archive).name, backup_dir=backup_dir)
            else:
                archive = Path(args.archive)
            _print(
                restore_backup(
                    archive=archive,
                    database_name=database_name,
                    upload_dir=uploads,
                    backup_dir=backup_dir,
                    force=args.force,
                )
            )
            return 0
    except BackupError as exc:
        print(f"backup: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"backup: {exc}", file=sys.stderr)
        return 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
