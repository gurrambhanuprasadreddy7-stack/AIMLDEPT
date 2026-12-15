"""Consistent, verifiable backups for the MongoDB database and uploaded files.

The backup format is a ZIP archive containing:

    manifest.json          metadata, collection counts, and SHA-256 of the database snapshot
    database.json          Extended-JSON snapshot of every MongoDB collection
    uploads/...            uploaded images and documents

Restore validates every path, the archive size, the snapshot checksum, and the
snapshot structure before replacing anything. It keeps ``uploads.pre-restore``
and writes a ``pre-restore-*.json`` database snapshot before wiping the target
collections. Restores must be run while the API and executor are stopped.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable

from bson import json_util
from pymongo.database import Database as PyMongoDatabase

from app.core.config import settings
from app.database.db import get_database, init_schema

BACKUP_PREFIX = "vemu-backup-"
MANIFEST_NAME = "manifest.json"
DATABASE_NAME = "database.json"
BACKUP_FORMAT = 2
UPLOAD_PREFIX = "uploads/"
_SKIP_DIRS = {".exec_runs", "__pycache__", ".pytest_cache", ".git"}
# A restore should never be able to fill the disk with a malicious archive.
MAX_RESTORE_BYTES = 20 * 1024 * 1024 * 1024


class BackupError(RuntimeError):
    """Raised when a backup cannot be created or safely restored."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _iter_upload_files(upload_dir: Path) -> Iterable[Path]:
    if not upload_dir.exists():
        return
    for root, dirs, files in os.walk(upload_dir):
        dirs[:] = sorted(
            name for name in dirs if name not in _SKIP_DIRS and not name.startswith(".")
        )
        for name in sorted(files):
            path = Path(root) / name
            if path.is_file() and not path.is_symlink():
                yield path


def _database_collections(database: PyMongoDatabase) -> list[str]:
    return sorted(
        name
        for name in database.list_collection_names()
        if not name.startswith("system.")
    )


def _database_has_data(database: PyMongoDatabase) -> bool:
    for name in _database_collections(database):
        if database[name].count_documents({}) > 0:
            return True
    return False


def _snapshot_database(database: PyMongoDatabase, destination: Path) -> dict:
    """Write a consistent Extended-JSON snapshot of all collections to *destination*."""
    collections: dict[str, list[dict]] = {}
    for name in _database_collections(database):
        collections[name] = list(database[name].find({}))
    payload = {"collections": collections}
    destination.write_text(json_util.dumps(payload), encoding="utf-8")
    counts = {name: len(docs) for name, docs in collections.items()}
    return {"collections": counts, "documents": sum(counts.values())}


def _load_snapshot(path: Path) -> dict[str, list[dict]]:
    try:
        payload = json_util.loads(path.read_text(encoding="utf-8"))
    except (ValueError, TypeError, KeyError, UnicodeDecodeError) as exc:
        raise BackupError("Backup database snapshot is not valid JSON.") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("collections"), dict):
        raise BackupError("Backup database snapshot is malformed.")
    collections: dict[str, list[dict]] = {}
    for name, docs in payload["collections"].items():
        if (
            not isinstance(name, str)
            or name.startswith("system.")
            or not isinstance(docs, list)
            or not all(isinstance(doc, dict) for doc in docs)
        ):
            raise BackupError("Backup database snapshot is malformed.")
        collections[name] = docs
    return collections


def create_backup(
    *,
    backup_dir: Path | None = None,
    database_name: str | None = None,
    upload_dir: Path | None = None,
    retention_days: int | None = None,
) -> Path:
    """Create a timestamped backup archive and apply the retention policy."""
    target_db = database_name or settings.MONGODB_DB
    database = get_database(target_db)
    uploads = Path(upload_dir or settings.UPLOAD_DIR).expanduser().resolve()
    target_dir = Path(backup_dir or settings.BACKUP_DIR).expanduser().resolve()
    target_dir.mkdir(parents=True, exist_ok=True)

    keep_days = (
        settings.BACKUP_RETENTION_DAYS if retention_days is None else retention_days
    )
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    archive = target_dir / f"{BACKUP_PREFIX}{stamp}.zip"
    # Two backups in the same second must not overwrite each other.
    counter = 1
    while archive.exists():
        archive = target_dir / f"{BACKUP_PREFIX}{stamp}-{counter}.zip"
        counter += 1

    with tempfile.TemporaryDirectory(prefix="vemu_backup_") as tmp:
        snapshot = Path(tmp) / DATABASE_NAME
        info = _snapshot_database(database, snapshot)

        upload_files = list(_iter_upload_files(uploads))
        upload_bytes = sum(path.stat().st_size for path in upload_files)
        manifest = {
            "format": BACKUP_FORMAT,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "database": {
                "name": DATABASE_NAME,
                "database_name": target_db,
                "size": snapshot.stat().st_size,
                "sha256": _sha256(snapshot),
                "collections": info["collections"],
                "documents": info["documents"],
            },
            "uploads": {
                "included": uploads.exists(),
                "files": len(upload_files),
                "bytes": upload_bytes,
            },
        }

        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
            bundle.write(snapshot, DATABASE_NAME)
            bundle.writestr(
                MANIFEST_NAME,
                json.dumps(manifest, indent=2, sort_keys=True),
            )
            for path in upload_files:
                relative = path.relative_to(uploads).as_posix()
                bundle.write(path, f"{UPLOAD_PREFIX}{relative}")

    # Verify the archive immediately; a corrupt backup is worse than no backup.
    verify_backup(archive)
    try:
        # The archive contains the full institutional data set.
        archive.chmod(0o600)
    except OSError:
        pass
    _apply_retention(target_dir, keep_days)
    return archive


def _apply_retention(target_dir: Path, keep_days: int) -> None:
    if keep_days <= 0:
        return
    cutoff = datetime.now(timezone.utc) - timedelta(days=keep_days)
    cutoff_ts = cutoff.timestamp()
    for archive in target_dir.glob(f"{BACKUP_PREFIX}*.zip"):
        try:
            if archive.stat().st_mtime < cutoff_ts:
                archive.unlink()
        except OSError:
            # A failed cleanup must not invalidate a successful backup.
            continue


def _safe_member(name: str) -> bool:
    if "\\" in name or "\x00" in name:
        return False
    path = Path(name)
    if path.is_absolute() or ".." in path.parts or (path.drive and path.drive != ""):
        return False
    return name == MANIFEST_NAME or name == DATABASE_NAME or name.startswith(UPLOAD_PREFIX)


def verify_backup(archive: Path) -> dict:
    """Validate archive structure, path safety, size, and the database snapshot checksum."""
    archive = Path(archive)
    if not archive.is_file():
        raise BackupError(f"Backup archive not found: {archive}")
    try:
        with zipfile.ZipFile(archive) as bundle:
            infos = bundle.infolist()
            names = [info.filename for info in infos]
            if MANIFEST_NAME not in names or DATABASE_NAME not in names:
                raise BackupError("Backup is missing its manifest or database.")
            if any(not _safe_member(name) for name in names):
                raise BackupError("Backup contains an unsafe file path.")
            if len(names) != len(set(names)):
                # Duplicate names can make verification read one member while
                # extraction writes a different one.
                raise BackupError("Backup contains duplicate file entries.")
            if any(info.file_size < 0 for info in infos):
                raise BackupError("Backup contains an invalid file size.")
            total = sum(info.file_size for info in infos)
            if total > MAX_RESTORE_BYTES:
                raise BackupError("Backup is larger than the safe restore limit.")
            manifest = json.loads(bundle.read(MANIFEST_NAME).decode("utf-8"))
            if not isinstance(manifest, dict) or manifest.get("format") != BACKUP_FORMAT:
                raise BackupError("Unsupported backup format.")
            upload_infos = [
                info
                for info in infos
                if info.filename.startswith(UPLOAD_PREFIX) and not info.is_dir()
            ]
            upload_meta = manifest.get("uploads")
            if not isinstance(upload_meta, dict):
                raise BackupError("Backup manifest is missing upload metadata.")
            if upload_meta.get("files") != len(upload_infos) or upload_meta.get(
                "bytes"
            ) != sum(info.file_size for info in upload_infos):
                raise BackupError("Backup upload manifest does not match its contents.")
            try:
                corrupted = bundle.testzip()
            except (zipfile.BadZipFile, RuntimeError) as exc:
                raise BackupError("Backup archive is corrupt.") from exc
            if corrupted:
                raise BackupError(f"Backup member failed its CRC check: {corrupted}")
            digest = hashlib.sha256()
            size = 0
            with bundle.open(DATABASE_NAME) as handle:
                for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                    digest.update(chunk)
                    size += len(chunk)
            expected = manifest.get("database")
            if not isinstance(expected, dict):
                raise BackupError("Backup manifest is missing database metadata.")
            if size != expected.get("size") or digest.hexdigest() != expected.get("sha256"):
                raise BackupError("Backup database checksum does not match its manifest.")
            raw_snapshot = bundle.read(DATABASE_NAME).decode("utf-8")
            try:
                payload = json_util.loads(raw_snapshot)
            except (ValueError, TypeError, KeyError) as exc:
                raise BackupError("Backup database snapshot is not valid JSON.") from exc
            if not isinstance(payload, dict) or not isinstance(payload.get("collections"), dict):
                raise BackupError("Backup database snapshot is malformed.")
            collections = payload["collections"]
            counts: dict[str, int] = {}
            for name, docs in collections.items():
                if (
                    not isinstance(name, str)
                    or name.startswith("system.")
                    or not isinstance(docs, list)
                    or not all(isinstance(doc, dict) for doc in docs)
                ):
                    raise BackupError("Backup database snapshot is malformed.")
                counts[name] = len(docs)
            expected_counts = expected.get("collections")
            if isinstance(expected_counts, dict):
                if counts != expected_counts:
                    raise BackupError(
                        "Backup database metadata does not match its contents."
                    )
            if "documents" in expected and expected.get("documents") != sum(counts.values()):
                raise BackupError("Backup database metadata does not match its contents.")
            return manifest
    except zipfile.BadZipFile as exc:
        raise BackupError("Backup is not a valid ZIP archive.") from exc
    except json.JSONDecodeError as exc:
        raise BackupError("Backup manifest is not valid JSON.") from exc
    except UnicodeDecodeError as exc:
        raise BackupError("Backup manifest is not valid UTF-8 JSON.") from exc


def restore_backup(
    *,
    archive: Path,
    database_name: str | None = None,
    upload_dir: Path | None = None,
    backup_dir: Path | None = None,
    force: bool = False,
) -> dict:
    """Restore a verified backup, preserving the current uploads as a fallback."""
    target_db = database_name or settings.MONGODB_DB
    database = get_database(target_db)
    uploads = Path(upload_dir or settings.UPLOAD_DIR).expanduser().resolve()
    manifest = verify_backup(Path(archive))
    has_existing_db = _database_has_data(database)
    if (has_existing_db or uploads.exists()) and not force:
        raise BackupError(
            "Target database or uploads already exist. Re-run with force=True "
            "only after stopping the API and taking a fresh backup."
        )

    pre_restore_db_path: Path | None = None
    with tempfile.TemporaryDirectory(prefix="vemu_restore_") as tmp:
        extract_root = Path(tmp) / "extract"
        extract_root.mkdir()
        with zipfile.ZipFile(archive) as bundle:
            for member in bundle.infolist():
                if member.is_dir():
                    continue
                target = (extract_root / member.filename).resolve()
                if extract_root.resolve() not in target.parents and target != extract_root.resolve():
                    raise BackupError("Backup extraction escaped the target directory.")
                target.parent.mkdir(parents=True, exist_ok=True)
                with bundle.open(member) as source, target.open("wb") as destination:
                    shutil.copyfileobj(source, destination, 1024 * 1024)

        collections = _load_snapshot(extract_root / DATABASE_NAME)

        if has_existing_db:
            pre_restore_dir = Path(
                backup_dir or settings.BACKUP_DIR
            ).expanduser().resolve()
            pre_restore_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
            pre_restore_db_path = pre_restore_dir / f"pre-restore-{stamp}.json"
            counter = 1
            while pre_restore_db_path.exists():
                pre_restore_db_path = pre_restore_dir / f"pre-restore-{stamp}-{counter}.json"
                counter += 1
            _snapshot_database(database, pre_restore_db_path)

        # Replace every collection with the snapshot contents, then restore
        # indexes and synchronise the id counters.
        for name in list(database.list_collection_names()):
            database[name].drop()
        for name, docs in collections.items():
            if docs:
                database[name].insert_many(docs, ordered=True)
            else:
                database.create_collection(name)
        init_schema(target_db)

        restored_uploads = extract_root / "uploads"
        # A restore must reproduce the snapshot exactly. Preserve the previous
        # upload directory as a fallback, then replace it (the CLI requires
        # force and stopped services).
        uploads_pre_restore = uploads.with_name(uploads.name + ".pre-restore")
        if uploads.exists() and force:
            if uploads_pre_restore.exists():
                shutil.rmtree(uploads_pre_restore)
            shutil.move(str(uploads), str(uploads_pre_restore))
        uploads.mkdir(parents=True, exist_ok=True)
        if restored_uploads.is_dir():
            shutil.copytree(restored_uploads, uploads, dirs_exist_ok=True)
    result = {
        "restored": True,
        "created_at": manifest.get("created_at"),
        "archive": str(archive),
        "database": target_db,
        "uploads": str(uploads),
    }
    if pre_restore_db_path is not None:
        result["pre_restore_database"] = str(pre_restore_db_path)
    return result


def list_backups(*, backup_dir: Path | None = None) -> list[dict]:
    """List backup archives newest first without reading their contents."""
    target_dir = Path(backup_dir or settings.BACKUP_DIR).expanduser().resolve()
    if not target_dir.is_dir():
        return []
    items: list[dict] = []
    for archive in sorted(
        target_dir.glob(f"{BACKUP_PREFIX}*.zip"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    ):
        try:
            stat = archive.stat()
        except OSError:
            continue
        items.append(
            {
                "name": archive.name,
                "size_bytes": stat.st_size,
                "created_at": datetime.fromtimestamp(
                    stat.st_mtime, tz=timezone.utc
                ).isoformat(),
            }
        )
    return items


def prune_backups(*, backup_dir: Path | None = None, keep_days: int | None = None) -> int:
    """Delete archives older than the retention window; return the count removed."""
    target_dir = Path(backup_dir or settings.BACKUP_DIR).expanduser().resolve()
    days = settings.BACKUP_RETENTION_DAYS if keep_days is None else keep_days
    if days <= 0 or not target_dir.is_dir():
        return 0
    cutoff_ts = (datetime.now(timezone.utc) - timedelta(days=days)).timestamp()
    removed = 0
    for archive in target_dir.glob(f"{BACKUP_PREFIX}*.zip"):
        try:
            if archive.stat().st_mtime < cutoff_ts:
                archive.unlink()
                removed += 1
        except OSError:
            continue
    return removed


def resolve_backup_file(name: str, *, backup_dir: Path | None = None) -> Path:
    """Resolve a backup filename for download, rejecting traversal attempts."""
    if (
        not name
        or Path(name).name != name
        or not name.startswith(BACKUP_PREFIX)
        or not name.endswith(".zip")
    ):
        raise BackupError("Invalid backup file name.")
    target_dir = Path(backup_dir or settings.BACKUP_DIR).expanduser().resolve()
    candidate = (target_dir / name).resolve()
    if candidate.parent != target_dir or not candidate.is_file():
        raise BackupError("Backup file not found.")
    return candidate


__all__ = [
    "BACKUP_PREFIX",
    "BackupError",
    "create_backup",
    "list_backups",
    "prune_backups",
    "resolve_backup_file",
    "restore_backup",
    "verify_backup",
]
