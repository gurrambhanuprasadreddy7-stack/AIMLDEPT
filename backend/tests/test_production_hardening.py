"""Focused tests for production hardening: backups, alerts, uploads, sandbox."""
from __future__ import annotations

import json
import os
import uuid
import zipfile
from pathlib import Path

import pytest

# Backup tests run against an in-process mongomock database, like the main suite.
os.environ.setdefault("USE_MONGOMOCK", "1")


def _unique_db(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


def test_backup_create_verify_and_restore(tmp_path: Path):
    from app.database.db import get_database
    from app.services.backup import BackupError, create_backup, restore_backup, verify_backup

    source_name = _unique_db("vemu_backup_source")
    source_db = get_database(source_name)
    source_db["items"].insert_one({"id": 1, "name": "saved"})
    source_db["items"].insert_one({"id": 2, "name": "second"})

    uploads = tmp_path / "uploads"
    (uploads / "images").mkdir(parents=True)
    (uploads / "images" / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\nfake")
    (uploads / "documents").mkdir()
    (uploads / "documents" / "syllabus.pdf").write_bytes(b"%PDF-1.4\n")

    backup_dir = tmp_path / "backups"
    archive = create_backup(
        backup_dir=backup_dir,
        database_name=source_name,
        upload_dir=uploads,
        retention_days=0,
    )
    manifest = verify_backup(archive)
    assert manifest["database"]["size"] > 0
    assert manifest["database"]["documents"] == 2
    assert manifest["database"]["collections"]["items"] == 2
    assert manifest["uploads"]["files"] == 2

    restored_name = _unique_db("vemu_backup_restored")
    restored_uploads = tmp_path / "restored" / "uploads"
    result = restore_backup(
        archive=archive,
        database_name=restored_name,
        upload_dir=restored_uploads,
        backup_dir=tmp_path / "restore-snapshots",
    )
    assert result["restored"] is True
    assert result["database"] == restored_name
    restored_db = get_database(restored_name)
    restored_items = list(restored_db["items"].find({}, {"_id": 0}).sort("id", 1))
    assert restored_items == [
        {"id": 1, "name": "saved"},
        {"id": 2, "name": "second"},
    ]
    assert (restored_uploads / "images" / "logo.png").is_file()
    assert (restored_uploads / "documents" / "syllabus.pdf").is_file()

    # Replacing an existing database without force is refused and keeps the
    # current data untouched.
    with pytest.raises(BackupError, match="already exist"):
        restore_backup(
            archive=archive,
            database_name=restored_name,
            upload_dir=restored_uploads,
            backup_dir=tmp_path / "restore-snapshots",
        )


def test_backup_rejects_tampered_database_and_traversal(tmp_path: Path):
    from app.database.db import get_database
    from app.services.backup import BackupError, create_backup, verify_backup

    source_name = _unique_db("vemu_backup_tamper")
    source_db = get_database(source_name)
    source_db["items"].insert_one({"id": 1})
    archive = create_backup(
        backup_dir=tmp_path / "backups",
        database_name=source_name,
        upload_dir=tmp_path / "missing-uploads",
        retention_days=0,
    )

    with zipfile.ZipFile(archive) as bundle:
        manifest = bundle.read("manifest.json")
        database = bundle.read("database.json")

    tampered = tmp_path / "tampered.zip"
    with zipfile.ZipFile(tampered, "w") as bundle:
        bundle.writestr("manifest.json", manifest)
        bundle.writestr("database.json", database + b"changed")
    with pytest.raises(BackupError, match="checksum"):
        verify_backup(tampered)

    traversal = tmp_path / "traversal.zip"
    with zipfile.ZipFile(traversal, "w") as bundle:
        bundle.writestr("manifest.json", manifest)
        bundle.writestr("database.json", database)
        bundle.writestr("uploads/../../escape.txt", b"x")
    with pytest.raises(BackupError, match="unsafe"):
        verify_backup(traversal)


def test_alert_webhook_is_signed_and_reports_failures(monkeypatch):
    from app.services import alerts

    calls: list[dict] = []

    class FakeResponse:
        def __init__(self, status_code: int) -> None:
            self.status_code = status_code
            self.text = "ok" if status_code < 300 else "provider down"

    def fake_post(url, **kwargs):
        calls.append({"url": url, **kwargs})
        return FakeResponse(202 if len(calls) == 1 else 503)

    monkeypatch.setattr(alerts.httpx, "post", fake_post)

    accepted = alerts.deliver_alert(
        "SMS",
        "+919999999999",
        "Attendance reminder",
        webhook_url="https://relay.example.test/vemu",
        webhook_secret="s" * 32,
        timeout=5,
    )
    assert accepted.status == "SENT"
    assert calls[0]["url"] == "https://relay.example.test/vemu"
    assert calls[0]["headers"]["X-VEMU-Signature"].startswith("sha256=")
    payload = json.loads(calls[0]["content"])
    assert payload["channel"] == "SMS"
    assert payload["recipient"] == "+919999999999"

    rejected = alerts.deliver_alert(
        "SMS",
        "+919999999999",
        "Attendance reminder",
        webhook_url="https://relay.example.test/vemu",
        webhook_secret="s" * 32,
        timeout=5,
    )
    assert rejected.status == "FAILED"
    assert "503" in rejected.detail


def test_alert_without_webhook_is_logged_locally():
    from app.services.alerts import deliver_alert

    result = deliver_alert(
        "WHATSAPP",
        "+919999999999",
        "Reminder",
        webhook_url="",
        webhook_secret="",
    )
    assert result.status == "LOGGED_LOCAL"


def test_upload_signature_validation():
    from app.core.uploads import UploadValidationError, validate_upload_content

    png = b"\x89PNG\r\n\x1a\n" + b"0" * 32
    assert validate_upload_content(png, "photo.png", allowed={"image"}) == "image"

    pdf = b"%PDF-1.4\n1 0 obj\n%%EOF"
    assert validate_upload_content(pdf, "paper.pdf", allowed={"pdf"}) == "pdf"

    with pytest.raises(UploadValidationError, match="does not match"):
        validate_upload_content(png, "renamed.pdf", allowed={"pdf"})

    with pytest.raises(UploadValidationError, match="Unsupported file extension"):
        validate_upload_content(png, "payload.exe", allowed={"image"})

    with pytest.raises(UploadValidationError, match="does not match"):
        validate_upload_content(b"MZ\x90\x00", "malware.pdf", allowed={"pdf"})

    csv_content = b"name,roll_number\nStudent,24AIML001\n"
    assert validate_upload_content(csv_content, "roster.csv", allowed={"csv"}) == "csv"


def test_docx_detection_and_validation():
    import io

    from app.core.uploads import UploadValidationError, validate_upload_content

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "<w:document/>")
    assert (
        validate_upload_content(buffer.getvalue(), "paper.docx", allowed={"docx"})
        == "docx"
    )

    # A ZIP that merely contains a `word/` entry is not a Word document.
    lookalike = io.BytesIO()
    with zipfile.ZipFile(lookalike, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/payload.exe", b"MZ")
    with pytest.raises(UploadValidationError, match="does not match"):
        validate_upload_content(lookalike.getvalue(), "paper.docx", allowed={"docx"})


def test_backup_rejects_duplicate_entries(tmp_path: Path):
    import warnings

    from app.services.backup import BackupError, verify_backup

    manifest = json.dumps(
        {
            "format": 2,
            "created_at": "2026-01-01T00:00:00+00:00",
            "database": {
                "name": "database.json",
                "size": 3,
                "sha256": "",
                "collections": {},
                "documents": 0,
            },
            "uploads": {"included": False, "files": 0, "bytes": 0},
        }
    )
    duplicate = tmp_path / "duplicate.zip"
    with warnings.catch_warnings():
        # zipfile warns while writing the intentionally duplicated member.
        warnings.simplefilter("ignore", UserWarning)
        with zipfile.ZipFile(duplicate, "w") as bundle:
            bundle.writestr("manifest.json", manifest)
            bundle.writestr("database.json", b"one")
            bundle.writestr("database.json", b"two")
    with pytest.raises(BackupError, match="duplicate"):
        verify_backup(duplicate)


def test_backup_rejects_malformed_manifest_metadata(tmp_path: Path):
    from app.services.backup import BackupError, verify_backup

    for index, uploads in enumerate(("not-a-dict", None)):
        manifest = json.dumps(
            {
                "format": 2,
                "created_at": "2026-01-01T00:00:00+00:00",
                "database": {
                    "name": "database.json",
                    "size": 3,
                    "sha256": "",
                    "collections": {},
                    "documents": 0,
                },
                "uploads": uploads,
            }
        )
        archive = tmp_path / f"malformed-{index}.zip"
        with zipfile.ZipFile(archive, "w") as bundle:
            bundle.writestr("manifest.json", manifest)
            bundle.writestr("database.json", b"one")
        with pytest.raises(BackupError, match="upload metadata"):
            verify_backup(archive)


def test_restore_replaces_uploads_with_the_snapshot(tmp_path: Path):
    from app.database.db import get_database
    from app.services.backup import create_backup, restore_backup

    source_name = _unique_db("vemu_backup_uploads")
    get_database(source_name)["items"].insert_one({"id": 1})

    archive = create_backup(
        backup_dir=tmp_path / "backups",
        database_name=source_name,
        upload_dir=tmp_path / "no-uploads",
        retention_days=0,
    )

    target_uploads = tmp_path / "restored-uploads"
    target_uploads.mkdir()
    stale = target_uploads / "stale.png"
    stale.write_bytes(b"old data")

    restore_backup(
        archive=archive,
        database_name=_unique_db("vemu_backup_uploads_target"),
        upload_dir=target_uploads,
        backup_dir=tmp_path / "restore-snapshots",
        force=True,
    )
    assert target_uploads.is_dir()
    assert not stale.exists()
    assert list(target_uploads.iterdir()) == []
    preserved = tmp_path / "restored-uploads.pre-restore" / "stale.png"
    assert preserved.read_bytes() == b"old data"


def test_executor_docker_execution_uses_container_paths(monkeypatch):
    import executor.executor_service as service

    calls: list[list[str]] = []

    def fake_docker(cmd, cwd, input_text, timeout_s, memory_limit_mb):
        calls.append(list(cmd))
        result = service._RunResult()
        result.returncode = 0
        result.stdout = "hello\n"
        result.elapsed_ms = 1.0
        return result

    monkeypatch.setattr(service, "_execution_backend", lambda: "docker")
    monkeypatch.setattr(service, "_docker_available", lambda: True)
    monkeypatch.setattr(service, "_run_docker", fake_docker)

    request = service.ExecutionRequest(
        language="python",
        source_code="print('hello')",
        test_cases=[
            service.TestCasePayload(
                id=1, expected_output="hello", is_sample=True, marks=2.0
            )
        ],
    )
    result = service.execute_submission_isolated(request)

    assert result["status"] == "ACCEPTED"
    assert calls == [
        ["python3", "-m", "py_compile", "main.py"],
        ["python3", "-I", "main.py"],
    ]


def test_executor_disabled_refuses_submissions(monkeypatch):
    import executor.executor_service as service

    monkeypatch.setattr(service, "_execution_backend", lambda: "disabled")
    request = service.ExecutionRequest(
        language="python",
        source_code="print('hello')",
        test_cases=[service.TestCasePayload(id=1, expected_output="hello")],
    )
    result = service.execute_submission_isolated(request)
    assert result["status"] == "CODE_EXECUTION_DISABLED"
    assert result["passed_cases"] == 0


def test_executor_docker_command_is_locked_down():
    from executor.executor_service import _docker_base_args

    args = _docker_base_args("vemu-exec-test", r"C:\tmp\workspace", 256)
    joined = " ".join(args)
    assert "--network none" in joined
    assert "--read-only" in joined
    assert "--cap-drop ALL" in joined
    assert "no-new-privileges" in joined
    assert "--init" in args
    assert "--pids-limit 64" in joined
    assert "--memory=256m" in joined
    assert "--cpus=1" in joined
    assert "/workspace" in joined
    assert args[-1] == "vemu-executor:latest"


def test_docker_probe_recovers_after_a_transient_failure(monkeypatch):
    import executor.executor_service as service

    monkeypatch.setattr(service, "_DOCKER_AVAILABLE", None)
    monkeypatch.setattr(service, "_DOCKER_CHECKED_AT", 0.0)
    monkeypatch.setattr(service.shutil, "which", lambda _name: "docker")

    returncodes = iter([1, 0])

    def fake_run(*_args, **_kwargs):
        return service.subprocess.CompletedProcess(
            args=["docker"], returncode=next(returncodes), stdout="", stderr=""
        )

    monkeypatch.setattr(service.subprocess, "run", fake_run)

    assert service._docker_available() is False
    # Simulate the cache expiring. A daemon that starts later must be
    # rediscovered without restarting the executor service.
    monkeypatch.setattr(service, "_DOCKER_CHECKED_AT", 0.0)
    assert service._docker_available() is True
