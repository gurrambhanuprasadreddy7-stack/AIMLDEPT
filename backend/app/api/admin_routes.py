"""Super Admin, HOD, and authorized Faculty CRUD endpoints for all departmental modules."""
from __future__ import annotations

import json
import re
import secrets
from pathlib import Path
from typing import Any, Optional

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app.core.auth import require_roles
from app.core.config import settings
from app.core.uploads import read_upload_validated
from app.core.security import (
    generate_temporary_password,
    get_client_ip,
    hash_password,
    password_policy_error,
)
from app.database.db import db_session, log_audit, row_to_dict, rows_to_dicts, utc_now
from app.services.backup import (
    BackupError,
    create_backup,
    list_backups,
    resolve_backup_file,
    verify_backup,
)
from app.services.credential_vault import build_credentials_csv, credential_vault
from app.services.student_import import ImportFileError, process_student_import

router = APIRouter(prefix="/admin", tags=["Administration & CMS"])


class StudentCreate(BaseModel):
    email: str
    full_name: str
    password: str = Field(..., min_length=8)
    roll_number: str
    academic_year_id: Optional[int] = None
    semester_id: Optional[int] = None
    section_id: Optional[int] = None
    batch_year: str = ""


class FacultyCreate(BaseModel):
    email: str
    full_name: str
    password: Optional[str] = None
    role: str = Field(default="FACULTY")
    employee_code: str
    designation: str
    qualifications: str = ""
    specialization: str = ""
    experience_years: float = 0.0
    research_interests: str = ""
    publications: list[str] = []
    certifications: list[str] = []
    achievements: list[str] = []
    bio: str = ""
    is_published: bool = True


class EventCreate(BaseModel):
    title: str
    category: str
    description: str
    event_date: str
    event_time: str = ""
    venue: str = ""
    registration_url: str = ""
    status: str = Field(default="UPCOMING")


class AnnouncementCreate(BaseModel):
    title: str
    body: str
    audience: str = "ALL"
    is_pinned: bool = False
    is_important: bool = False
    expires_at: str = ""


class SettingUpdate(BaseModel):
    value: Any


@router.get("/dashboard")
def get_admin_dashboard_overview(user: dict = Depends(require_roles("SUPER_ADMIN", "HOD"))):
    with db_session() as conn:
        counts = {
            "total_students": conn.execute("SELECT COUNT(*) FROM students").fetchone()[0],
            "total_faculty": conn.execute("SELECT COUNT(*) FROM faculty").fetchone()[0],
            "total_exams": conn.execute("SELECT COUNT(*) FROM exams").fetchone()[0],
            "total_attendance_sessions": conn.execute("SELECT COUNT(*) FROM attendance_sessions").fetchone()[0],
            "total_events": conn.execute("SELECT COUNT(*) FROM events").fetchone()[0],
            "total_projects": conn.execute("SELECT COUNT(*) FROM student_projects").fetchone()[0],
            "total_enquiries": conn.execute("SELECT COUNT(*) FROM contact_enquiries").fetchone()[0],
            "total_exam_attempts": conn.execute("SELECT COUNT(*) FROM exam_attempts WHERE status = 'EVALUATED'").fetchone()[0],
            "total_coding_submissions": conn.execute("SELECT COUNT(*) FROM coding_submissions WHERE is_run_only = 0").fetchone()[0],
        }
        recent_audit = rows_to_dicts(conn.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 20").fetchall())
    return {"overview": counts, "recent_audit_logs": recent_audit}


@router.get("/students")
def list_students(user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "FACULTY", "PLACEMENT_COORDINATOR"))):
    with db_session() as conn:
        rows = rows_to_dicts(
            conn.execute(
                """
                SELECT s.id, s.roll_number, s.department, s.section, s.batch_year, s.cgpa,
                       u.id AS user_id, u.full_name, u.email, u.username, u.is_active,
                       u.must_change_password,
                       sec.name AS section_name, sem.label AS semester_label
                FROM students s
                JOIN users u ON u.id = s.user_id
                LEFT JOIN sections sec ON sec.id = s.section_id
                LEFT JOIN semesters sem ON sem.id = s.semester_id
                ORDER BY s.roll_number ASC
                """
            ).fetchall()
        )
    return {"students": rows}


@router.post("/students", status_code=201)
def create_student(payload: StudentCreate, user: dict = Depends(require_roles("SUPER_ADMIN"))):
    with db_session() as conn:
        roll_number = payload.roll_number.strip().upper()
        email = payload.email.lower().strip()
        username = roll_number.lower()
        cur = conn.execute(
            """
            INSERT INTO users
              (email, username, full_name, password_hash, role, is_active)
            VALUES (?, ?, ?, ?, 'STUDENT', 1)
            """,
            (
                email,
                username,
                payload.full_name.strip(),
                hash_password(payload.password),
            ),
        )
        uid = cur.lastrowid
        scur = conn.execute(
            """
            INSERT INTO students (user_id, roll_number, academic_year_id, semester_id, section_id, batch_year)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (uid, roll_number, payload.academic_year_id, payload.semester_id, payload.section_id, payload.batch_year),
        )
        sid = scur.lastrowid
        log_audit(conn, user["id"], user["role"], "CREATE_STUDENT", "student", str(sid), {"roll_number": roll_number})
    return {"student_id": sid, "user_id": uid, "username": username}


@router.post("/faculty", status_code=201)
def create_faculty(payload: FacultyCreate, user: dict = Depends(require_roles("SUPER_ADMIN"))):
    with db_session() as conn:
        uid = None
        if payload.password:
            cur = conn.execute(
                "INSERT INTO users (email, full_name, password_hash, role, is_active) VALUES (?, ?, ?, ?, 1)",
                (payload.email.lower().strip(), payload.full_name.strip(), hash_password(payload.password), payload.role),
            )
            uid = cur.lastrowid
        fcur = conn.execute(
            """
            INSERT INTO faculty
              (user_id, employee_code, name, designation, qualifications, specialization, experience_years,
               email, research_interests, publications_json, certifications_json, achievements_json, bio, is_placeholder, is_published)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (
                uid,
                payload.employee_code.strip(),
                payload.full_name.strip(),
                payload.designation.strip(),
                payload.qualifications,
                payload.specialization,
                payload.experience_years,
                payload.email.lower().strip(),
                payload.research_interests,
                json.dumps(payload.publications),
                json.dumps(payload.certifications),
                json.dumps(payload.achievements),
                payload.bio,
                int(payload.is_published),
            ),
        )
        fid = fcur.lastrowid
        log_audit(conn, user["id"], user["role"], "CREATE_FACULTY", "faculty", str(fid))
    return {"faculty_id": fid, "user_id": uid}


@router.delete("/faculty/{faculty_id}")
def delete_faculty(faculty_id: int, user: dict = Depends(require_roles("SUPER_ADMIN"))):
    with db_session() as conn:
        cur = conn.execute("DELETE FROM faculty WHERE id = ?", (faculty_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Faculty member not found.")
        log_audit(conn, user["id"], user["role"], "DELETE_FACULTY", "faculty", str(faculty_id))
    return {"deleted": True}


@router.post("/documents/upload", status_code=201)
async def upload_academic_document(
    title: str = Form(...),
    category: str = Form(...),
    semester_number: Optional[int] = Form(default=None),
    subject_code: str = Form(default=""),
    description: str = Form(default=""),
    file: UploadFile = File(...),
    user: dict = Depends(require_roles("FACULTY", "HOD", "SUPER_ADMIN")),
):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are permitted for academic documents.")
    content = await read_upload_validated(
        file, allowed={"pdf"}, label="Academic document"
    )
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(file.filename).name)
    stored_name = f"{secrets.token_hex(6)}_{safe_name}"
    dest = settings.UPLOAD_DIR / "documents" / stored_name
    dest.write_bytes(content)

    with db_session() as conn:
        cur = conn.execute(
            """
            INSERT INTO academic_documents (title, category, semester_number, subject_code, description, file_name, file_path, uploaded_by, is_published)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)
            """,
            (title.strip(), category, semester_number, subject_code.strip(), description.strip(), safe_name, str(dest), user["id"]),
        )
        doc_id = cur.lastrowid
        log_audit(conn, user["id"], user["role"], "UPLOAD_DOCUMENT", "academic_document", str(doc_id), {"file": safe_name})
    return {"id": doc_id, "file_name": safe_name, "download_url": f"/api/v1/public/documents/{doc_id}/download"}


@router.post("/events", status_code=201)
def create_event(payload: EventCreate, user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "FACULTY"))):
    with db_session() as conn:
        cur = conn.execute(
            """
            INSERT INTO events (title, category, description, event_date, event_time, venue, registration_url, status, is_placeholder)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)
            """,
            (payload.title, payload.category, payload.description, payload.event_date, payload.event_time, payload.venue, payload.registration_url, payload.status),
        )
        eid = cur.lastrowid
        log_audit(conn, user["id"], user["role"], "CREATE_EVENT", "event", str(eid))
    return {"id": eid}


@router.post("/announcements", status_code=201)
def create_announcement(payload: AnnouncementCreate, user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "FACULTY"))):
    with db_session() as conn:
        cur = conn.execute(
            "INSERT INTO announcements (title, body, audience, is_pinned, is_important, expires_at, published_by) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (payload.title, payload.body, payload.audience, int(payload.is_pinned), int(payload.is_important), payload.expires_at.strip(), user["id"]),
        )
        aid = cur.lastrowid
        log_audit(conn, user["id"], user["role"], "CREATE_ANNOUNCEMENT", "announcement", str(aid))
    return {"id": aid}


@router.put("/settings/{key}")
def update_department_setting(key: str, payload: SettingUpdate, user: dict = Depends(require_roles("SUPER_ADMIN"))):
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO department_settings (key, value_json, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at
            """,
            (key, json.dumps(payload.value), utc_now()),
        )
        log_audit(conn, user["id"], user["role"], "UPDATE_SETTING", "department_settings", key)
    return {"key": key, "updated": True}


@router.get("/enquiries")
def list_contact_enquiries(user: dict = Depends(require_roles("SUPER_ADMIN", "HOD"))):
    with db_session() as conn:
        rows = rows_to_dicts(conn.execute("SELECT * FROM contact_enquiries ORDER BY created_at DESC").fetchall())
    return {"enquiries": rows}


class ProjectCreate(BaseModel):
    title: str
    description: str
    technologies: list[str] = []
    team_members: list[str] = []
    github_url: str = ""
    live_demo_url: str = ""
    academic_year: str = ""


class PlacementRecordCreate(BaseModel):
    academic_year: str
    company_name: str
    role_title: str = ""
    students_placed: int = 0
    package_lpa: str = ""
    record_type: str = "PLACEMENT"
    notes: str = ""


@router.get("/faculty")
def admin_list_faculty(user: dict = Depends(require_roles("SUPER_ADMIN", "HOD"))):
    with db_session() as conn:
        rows = rows_to_dicts(conn.execute("SELECT * FROM faculty ORDER BY id ASC").fetchall())
    return {"faculty": rows}


@router.get("/meta")
def admin_academic_meta(user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "FACULTY"))):
    with db_session() as conn:
        years = rows_to_dicts(conn.execute("SELECT * FROM academic_years ORDER BY id DESC").fetchall())
        semesters = rows_to_dicts(conn.execute("SELECT * FROM semesters ORDER BY semester_number ASC").fetchall())
        sections = rows_to_dicts(conn.execute("SELECT * FROM sections ORDER BY id ASC").fetchall())
    return {"academic_years": years, "semesters": semesters, "sections": sections}


@router.post("/projects", status_code=201)
def create_student_project(payload: ProjectCreate, user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "FACULTY"))):
    with db_session() as conn:
        cur = conn.execute(
            """
            INSERT INTO student_projects (title, description, technologies_json, team_members_json, github_url, live_demo_url, academic_year, is_placeholder)
            VALUES (?, ?, ?, ?, ?, ?, ?, 0)
            """,
            (payload.title, payload.description, json.dumps(payload.technologies), json.dumps(payload.team_members), payload.github_url, payload.live_demo_url, payload.academic_year),
        )
        pid = cur.lastrowid
        log_audit(conn, user["id"], user["role"], "CREATE_PROJECT", "student_project", str(pid))
    return {"id": pid}


@router.post("/placements", status_code=201)
def create_placement_record(payload: PlacementRecordCreate, user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "PLACEMENT_COORDINATOR"))):
    with db_session() as conn:
        cur = conn.execute(
            """
            INSERT INTO placement_records (academic_year, company_name, role_title, students_placed, package_lpa, record_type, notes, is_placeholder)
            VALUES (?, ?, ?, ?, ?, ?, ?, 0)
            """,
            (payload.academic_year, payload.company_name, payload.role_title, payload.students_placed, payload.package_lpa, payload.record_type, payload.notes),
        )
        pid = cur.lastrowid
        log_audit(conn, user["id"], user["role"], "CREATE_PLACEMENT_RECORD", "placement_record", str(pid))
    return {"id": pid}


@router.get("/notifications/me")
def get_my_notifications(user: dict = Depends(require_roles("STUDENT", "FACULTY", "HOD", "PLACEMENT_COORDINATOR", "SUPER_ADMIN"))):
    with db_session() as conn:
        announcements = rows_to_dicts(
            conn.execute(
                """
                SELECT id, title, body, audience, is_pinned, created_at
                FROM announcements
                WHERE audience IN ('ALL', ?)
                ORDER BY is_pinned DESC, created_at DESC
                LIMIT 20
                """,
                ("STUDENTS" if user["role"] == "STUDENT" else "FACULTY",),
            ).fetchall()
        )
    return {"notifications": announcements}


class GalleryItemCreate(BaseModel):
    title: str
    category: str
    media_type: str = "IMAGE"
    media_url: str
    caption: str = ""


@router.post("/gallery", status_code=201)
def create_gallery_item(
    payload: GalleryItemCreate,
    user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "FACULTY")),
):
    mtype = payload.media_type.upper()
    if mtype not in ("IMAGE", "VIDEO"):
        raise HTTPException(status_code=422, detail="media_type must be IMAGE or VIDEO.")
    with db_session() as conn:
        cur = conn.execute(
            """
            INSERT INTO gallery_items (title, category, media_type, media_url, caption, is_placeholder)
            VALUES (?, ?, ?, ?, ?, 0)
            """,
            (payload.title.strip(), payload.category.strip(), mtype, payload.media_url.strip(), payload.caption.strip()),
        )
        gid = cur.lastrowid
        log_audit(conn, user["id"], user["role"], "CREATE_GALLERY_ITEM", "gallery", str(gid), {"media_type": mtype})
    return {"id": gid, "media_type": mtype}


@router.post("/gallery/upload", status_code=201)
async def upload_gallery_media(
    title: str = Form(...),
    category: str = Form(...),
    media_type: str = Form(default="IMAGE"),
    caption: str = Form(default=""),
    file: UploadFile = File(...),
    user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "FACULTY")),
):
    mtype = media_type.upper()
    if mtype not in ("IMAGE", "VIDEO"):
        raise HTTPException(status_code=422, detail="media_type must be IMAGE or VIDEO.")
    ext = Path(file.filename or "").suffix.lower()
    allowed_img = {".jpg", ".jpeg", ".png", ".webp"}
    allowed_vid = {".mp4", ".webm", ".mov"}
    if mtype == "IMAGE" and ext not in allowed_img:
        raise HTTPException(status_code=400, detail="Unsupported image format. Use JPG, PNG, or WEBP.")
    if mtype == "VIDEO" and ext not in allowed_vid:
        raise HTTPException(status_code=400, detail="Unsupported video format. Use MP4, WEBM, or MOV.")
    content = await read_upload_validated(
        file,
        allowed={"image"} if mtype == "IMAGE" else {"video"},
        label=f"{mtype.title()} upload",
    )
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(file.filename or "media").name)
    stored_name = f"{secrets.token_hex(6)}_{safe_name}"
    dest = settings.UPLOAD_DIR / "images" / stored_name
    dest.write_bytes(content)
    media_url = f"/uploads/images/{stored_name}"

    with db_session() as conn:
        cur = conn.execute(
            """
            INSERT INTO gallery_items (title, category, media_type, media_url, caption, is_placeholder)
            VALUES (?, ?, ?, ?, ?, 0)
            """,
            (title.strip(), category.strip(), mtype, media_url, caption.strip()),
        )
        gid = cur.lastrowid
        log_audit(conn, user["id"], user["role"], "UPLOAD_GALLERY_MEDIA", "gallery", str(gid))
    return {"id": gid, "media_url": media_url, "media_type": mtype}


@router.delete("/gallery/{item_id}")
def delete_gallery_item(item_id: int, user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "FACULTY"))):
    with db_session() as conn:
        item = row_to_dict(
            conn.execute(
                "SELECT media_url FROM gallery_items WHERE id = ?", (item_id,)
            ).fetchone()
        )
        if not item:
            raise HTTPException(status_code=404, detail="Gallery item not found.")
        conn.execute("DELETE FROM gallery_items WHERE id = ?", (item_id,))
        log_audit(conn, user["id"], user["role"], "DELETE_GALLERY_ITEM", "gallery", str(item_id))

    # Remove the backing file for locally uploaded media. External URLs are
    # left untouched, and a missing/read-only file must not undo the DB delete.
    media_url = str(item.get("media_url") or "")
    if media_url.startswith("/uploads/images/"):
        candidate = settings.UPLOAD_DIR / "images" / Path(media_url).name
        try:
            candidate.unlink(missing_ok=True)
        except OSError:
            pass
    return {"deleted": True}


class StudentPasswordReset(BaseModel):
    """Optional explicit password.

    Omit the body (or send ``{}``) to have the server generate a new random
    temporary password and force a change at next login. Supplying
    ``new_password`` preserves the legacy explicit-reset behaviour; that
    password is treated as permanent and does not force a change.
    """

    new_password: Optional[str] = Field(default=None, min_length=8, max_length=128)


@router.post("/students/{student_id}/reset-password")
def admin_reset_student_password(
    student_id: int,
    response: Response,
    payload: Optional[StudentPasswordReset] = None,
    user: dict = Depends(require_roles("SUPER_ADMIN")),
):
    """Super Admin resets a student password.

    With no request body a random 10-character temporary password is generated
    and returned exactly once. The account is flagged ``must_change_password``
    so the student must replace it before using the portal.
    """
    generated = payload is None or not payload.new_password
    if generated:
        new_password = generate_temporary_password(10)
        must_change_password = 1
    else:
        new_password = payload.new_password
        policy_error = password_policy_error(new_password)
        if policy_error:
            raise HTTPException(status_code=400, detail=policy_error)
        must_change_password = 0

    with db_session() as conn:
        stu = row_to_dict(
            conn.execute(
                """
                SELECT s.id, s.user_id, s.roll_number, u.username
                FROM students s
                JOIN users u ON u.id = s.user_id
                WHERE s.id = ?
                """,
                (student_id,),
            ).fetchone()
        )
        if not stu:
            raise HTTPException(status_code=404, detail="Student not found.")
        conn.execute(
            """
            UPDATE users
            SET password_hash = ?, must_change_password = ?,
                password_changed_at = NULL, updated_at = ?,
                token_version = token_version + 1
            WHERE id = ?
            """,
            (
                hash_password(new_password),
                must_change_password,
                utc_now(),
                stu["user_id"],
            ),
        )
        log_audit(
            conn,
            user["id"],
            user["role"],
            "RESET_STUDENT_PASSWORD",
            "student",
            str(student_id),
            {"roll_number": stu["roll_number"], "generated": generated},
        )

    # The response may contain a one-time generated password or an explicit
    # administrator-chosen password; never cache it.
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    return {
        "student_id": student_id,
        "roll_number": stu["roll_number"],
        "username": stu["username"] or stu["roll_number"].lower(),
        # The generated plain-text password is returned only in this response.
        "temporary_password": new_password if generated else None,
        "must_change_password": bool(must_change_password),
        "message": (
            "A new temporary password was generated. Deliver it to the student "
            "securely; it will not be shown again."
            if generated
            else "Student login password updated by Super Admin."
        ),
    }


def _run_bulk_login_import(
    user: dict[str, Any],
    filename: str,
    raw: bytes,
    client_ip: str,
):
    """Run parsing, PBKDF2 hashing, and inserts outside the event loop."""
    with db_session() as conn:
        return process_student_import(conn, user, filename, raw, client_ip)


async def _handle_bulk_login_import(
    request: Request,
    file: UploadFile,
    user: dict,
) -> dict[str, Any]:
    """Shared implementation for the new import route and its legacy alias."""
    filename = file.filename or "students.csv"
    raw = await read_upload_validated(
        file,
        allowed={"csv", "xlsx"},
        label="Import file",
    )
    client_ip = get_client_ip(request)

    try:
        # The service writes the accounts and the audit batch in one
        # transaction. Only hashed passwords enter SQLite. Password hashing is
        # CPU-heavy, so keep it off the async event loop.
        result = await run_in_threadpool(
            _run_bulk_login_import, user, filename, raw, client_ip
        )
    except ImportFileError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    credentials_file: Optional[dict[str, Any]] = None
    if result.credentials:
        csv_text = build_credentials_csv(result.credentials)
        token, ttl_seconds = credential_vault.put(
            result.batch_id, user["id"], csv_text
        )
        credentials_file = {
            "url": (
                f"{settings.API_V1_PREFIX}/admin/students/imports/"
                f"{result.batch_id}/credentials?token={token}"
            ),
            "expires_in_seconds": ttl_seconds,
            "one_time": True,
            "warning": (
                "Download this file immediately. The link stops working after "
                "the first successful download or when it expires."
            ),
        }

    return {
        "batch_id": result.batch_id,
        "filename": result.filename,
        "total_rows": result.total_rows,
        # Top-level summary fields preserve compatibility with the old
        # /students/bulk-import response.
        "created": result.created_count,
        "skipped": result.skipped_count,
        "errors": result.error_count,
        "report": result.reports,
        "credentials_file": credentials_file,
    }


@router.post("/students/imports")
async def bulk_generate_student_logins(
    request: Request,
    response: Response,
    file: UploadFile = File(...),
    user: dict = Depends(require_roles("SUPER_ADMIN")),
):
    """Upload a CSV/XLSX and generate student logins with temporary passwords."""
    result = await _handle_bulk_login_import(request, file, user)
    # The payload contains a one-time credentials token; do not cache it.
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    return result


@router.post("/students/bulk-import", deprecated=True, include_in_schema=False)
async def bulk_import_students_compat(
    request: Request,
    response: Response,
    file: UploadFile = File(...),
    user: dict = Depends(require_roles("SUPER_ADMIN")),
):
    """Backward-compatible alias for the old admin UI route."""
    result = await _handle_bulk_login_import(request, file, user)
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    return result


@router.get("/students/imports")
def list_student_import_batches(
    user: dict = Depends(require_roles("SUPER_ADMIN")),
):
    """List recent bulk import batches (no temporary passwords are stored)."""
    with db_session() as conn:
        rows = rows_to_dicts(
            conn.execute(
                """
                SELECT b.id, b.original_filename, b.total_rows, b.created_count,
                       b.skipped_count, b.error_count, b.credentials_downloaded_at,
                       b.created_at, u.full_name AS uploaded_by_name
                FROM student_import_batches b
                LEFT JOIN users u ON u.id = b.uploaded_by
                ORDER BY b.id DESC
                LIMIT 50
                """
            ).fetchall()
        )
    return {"imports": rows}


@router.get("/students/imports/{batch_id}")
def get_student_import_batch(
    batch_id: int,
    user: dict = Depends(require_roles("SUPER_ADMIN")),
):
    """Return the retained row-by-row validation/result report for a batch."""
    with db_session() as conn:
        batch = row_to_dict(
            conn.execute(
                "SELECT * FROM student_import_batches WHERE id = ?",
                (batch_id,),
            ).fetchone()
        )
    if not batch:
        raise HTTPException(status_code=404, detail="Student import batch not found.")
    try:
        report = json.loads(batch.pop("report_json") or "[]")
    except json.JSONDecodeError:
        report = []
    return {"import": batch, "report": report}


@router.get("/students/imports/{batch_id}/credentials")
def download_student_credentials(
    batch_id: int,
    request: Request,
    token: str = Query(..., min_length=20, max_length=500),
    user: dict = Depends(require_roles("SUPER_ADMIN")),
):
    """Download the generated credentials CSV exactly once.

    The plain-text CSV lives only in the in-memory vault. A successful request
    removes it before the response is returned; subsequent requests receive
    ``410 Gone``.
    """
    with db_session() as conn:
        batch = row_to_dict(
            conn.execute(
                """
                SELECT id, uploaded_by, credentials_downloaded_at
                FROM student_import_batches WHERE id = ?
                """,
                (batch_id,),
            ).fetchone()
        )
    if not batch:
        raise HTTPException(status_code=404, detail="Student import batch not found.")
    if batch["credentials_downloaded_at"]:
        raise HTTPException(
            status_code=410,
            detail=(
                "This one-time credentials file has already been downloaded. "
                "Use reset password for individual students if it was lost."
            ),
        )

    csv_text = credential_vault.consume(token, batch_id, user["id"])
    if not csv_text:
        raise HTTPException(
            status_code=410,
            detail=(
                "This one-time credentials link is invalid, expired, or has "
                "already been used. Upload the file again or reset passwords "
                "for individual students."
            ),
        )

    with db_session() as conn:
        conn.execute(
            """
            UPDATE student_import_batches
            SET credentials_downloaded_at = ?
            WHERE id = ? AND credentials_downloaded_at IS NULL
            """,
            (utc_now(), batch_id),
        )
        log_audit(
            conn,
            user["id"],
            user["role"],
            "DOWNLOAD_STUDENT_CREDENTIALS",
            "student_import_batch",
            str(batch_id),
            {"one_time": True},
            get_client_ip(request),
        )

    return Response(
        content=csv_text.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (
                f'attachment; filename="student_credentials_batch_{batch_id}.csv"'
            ),
            "Cache-Control": "no-store, max-age=0",
            "Pragma": "no-cache",
            "X-One-Time-Download": "true",
        },
    )


@router.put("/events/{event_id}")
def update_event(
    event_id: int,
    payload: EventCreate,
    user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "FACULTY")),
):
    with db_session() as conn:
        cur = conn.execute(
            """
            UPDATE events
            SET title = ?, category = ?, description = ?, event_date = ?, event_time = ?, venue = ?, registration_url = ?, status = ?
            WHERE id = ?
            """,
            (payload.title, payload.category, payload.description, payload.event_date, payload.event_time, payload.venue, payload.registration_url, payload.status, event_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Event not found.")
        log_audit(conn, user["id"], user["role"], "UPDATE_EVENT", "event", str(event_id))
    return {"id": event_id, "updated": True}


@router.delete("/events/{event_id}")
def delete_event(
    event_id: int,
    user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "FACULTY")),
):
    with db_session() as conn:
        cur = conn.execute("DELETE FROM events WHERE id = ?", (event_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Event not found.")
        log_audit(conn, user["id"], user["role"], "DELETE_EVENT", "event", str(event_id))
    return {"deleted": True}


@router.put("/gallery/{item_id}")
def update_gallery_item(
    item_id: int,
    payload: GalleryItemCreate,
    user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "FACULTY")),
):
    mtype = payload.media_type.upper()
    if mtype not in ("IMAGE", "VIDEO"):
        raise HTTPException(status_code=422, detail="media_type must be IMAGE or VIDEO.")
    with db_session() as conn:
        cur = conn.execute(
            """
            UPDATE gallery_items
            SET title = ?, category = ?, media_type = ?, media_url = ?, caption = ?
            WHERE id = ?
            """,
            (payload.title.strip(), payload.category.strip(), mtype, payload.media_url.strip(), payload.caption.strip(), item_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Gallery item not found.")
        log_audit(conn, user["id"], user["role"], "UPDATE_GALLERY_ITEM", "gallery", str(item_id))
    return {"id": item_id, "updated": True}


# ---------------------------------------------------------------------------
# Research publications
# ---------------------------------------------------------------------------
class PublicationCreate(BaseModel):
    title: str = Field(..., min_length=3)
    authors: str = Field(..., min_length=2)
    domain: str = "Artificial Intelligence"
    publication_type: str = "Journal"
    venue: str = ""
    year: int = Field(..., ge=1900, le=2100)
    doi_or_url: str = ""
    is_student_research: bool = False


@router.get("/publications")
def admin_list_publications(user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "FACULTY"))):
    with db_session() as conn:
        rows = rows_to_dicts(conn.execute("SELECT * FROM research_publications ORDER BY year DESC, id DESC").fetchall())
    return {"publications": rows}


@router.post("/publications", status_code=201)
def create_publication(payload: PublicationCreate, user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "FACULTY"))):
    with db_session() as conn:
        cur = conn.execute(
            """
            INSERT INTO research_publications
              (title, authors, domain, publication_type, venue, year, doi_or_url, is_student_research, is_placeholder)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)
            """,
            (
                payload.title.strip(),
                payload.authors.strip(),
                payload.domain.strip(),
                payload.publication_type.strip(),
                payload.venue.strip(),
                payload.year,
                payload.doi_or_url.strip(),
                int(payload.is_student_research),
            ),
        )
        pid = cur.lastrowid
        log_audit(conn, user["id"], user["role"], "CREATE_PUBLICATION", "research_publication", str(pid))
    return {"id": pid}


@router.delete("/publications/{publication_id}")
def delete_publication(publication_id: int, user: dict = Depends(require_roles("SUPER_ADMIN", "HOD"))):
    with db_session() as conn:
        cur = conn.execute("DELETE FROM research_publications WHERE id = ?", (publication_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Research publication not found.")
        log_audit(conn, user["id"], user["role"], "DELETE_PUBLICATION", "research_publication", str(publication_id))
    return {"deleted": True}


# ---------------------------------------------------------------------------
# Announcements
# ---------------------------------------------------------------------------
@router.get("/announcements")
def admin_list_announcements(user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "FACULTY"))):
    with db_session() as conn:
        rows = rows_to_dicts(conn.execute("SELECT * FROM announcements ORDER BY is_pinned DESC, created_at DESC").fetchall())
    return {"announcements": rows}


@router.delete("/announcements/{announcement_id}")
def delete_announcement(announcement_id: int, user: dict = Depends(require_roles("SUPER_ADMIN", "HOD"))):
    with db_session() as conn:
        cur = conn.execute("DELETE FROM announcements WHERE id = ?", (announcement_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Announcement not found.")
        log_audit(conn, user["id"], user["role"], "DELETE_ANNOUNCEMENT", "announcement", str(announcement_id))
    return {"deleted": True}


# ---------------------------------------------------------------------------
# Contact enquiries
# ---------------------------------------------------------------------------
class EnquiryStatusUpdate(BaseModel):
    status: str = Field(..., pattern="^(NEW|IN_REVIEW|RESOLVED)$")


@router.patch("/enquiries/{enquiry_id}")
def update_enquiry_status(
    enquiry_id: int,
    payload: EnquiryStatusUpdate,
    user: dict = Depends(require_roles("SUPER_ADMIN", "HOD")),
):
    with db_session() as conn:
        cur = conn.execute("UPDATE contact_enquiries SET status = ? WHERE id = ?", (payload.status, enquiry_id))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Contact enquiry not found.")
        log_audit(conn, user["id"], user["role"], "UPDATE_ENQUIRY_STATUS", "contact_enquiry", str(enquiry_id), {"status": payload.status})
    return {"id": enquiry_id, "status": payload.status}


# ---------------------------------------------------------------------------
# Projects and placement records
# ---------------------------------------------------------------------------
@router.delete("/projects/{project_id}")
def delete_student_project(project_id: int, user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "FACULTY"))):
    with db_session() as conn:
        cur = conn.execute("DELETE FROM student_projects WHERE id = ?", (project_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Student project not found.")
        log_audit(conn, user["id"], user["role"], "DELETE_PROJECT", "student_project", str(project_id))
    return {"deleted": True}


@router.delete("/placements/{record_id}")
def delete_placement_record(
    record_id: int,
    user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "PLACEMENT_COORDINATOR")),
):
    with db_session() as conn:
        cur = conn.execute("DELETE FROM placement_records WHERE id = ?", (record_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Placement record not found.")
        log_audit(conn, user["id"], user["role"], "DELETE_PLACEMENT_RECORD", "placement_record", str(record_id))
    return {"deleted": True}


# ---------------------------------------------------------------------------
# User roles and permissions
# ---------------------------------------------------------------------------
VALID_ROLES = {"SUPER_ADMIN", "HOD", "FACULTY", "STUDENT", "PLACEMENT_COORDINATOR"}


class UserRoleUpdate(BaseModel):
    role: Optional[str] = None
    is_active: Optional[bool] = None


@router.get("/users")
def admin_list_users(user: dict = Depends(require_roles("SUPER_ADMIN"))):
    with db_session() as conn:
        rows = rows_to_dicts(
            conn.execute(
                """
                SELECT id, email, full_name, role, is_active, phone, last_login_at, created_at
                FROM users
                ORDER BY role ASC, full_name ASC
                """
            ).fetchall()
        )
    return {"users": rows, "valid_roles": sorted(VALID_ROLES)}


@router.patch("/users/{user_id}")
def admin_update_user(
    user_id: int,
    payload: UserRoleUpdate,
    user: dict = Depends(require_roles("SUPER_ADMIN")),
):
    if payload.role is None and payload.is_active is None:
        raise HTTPException(status_code=400, detail="Provide a role or is_active value.")
    if payload.role is not None and payload.role not in VALID_ROLES:
        raise HTTPException(status_code=422, detail="Invalid role.")
    if user_id == user["id"] and payload.is_active is False:
        raise HTTPException(status_code=400, detail="You cannot deactivate your own account.")
    if user_id == user["id"] and payload.role is not None and payload.role != "SUPER_ADMIN":
        raise HTTPException(status_code=400, detail="You cannot remove your own Super Admin role.")

    with db_session() as conn:
        target = row_to_dict(conn.execute("SELECT id, role, is_active FROM users WHERE id = ?", (user_id,)).fetchone())
        if not target:
            raise HTTPException(status_code=404, detail="User not found.")

        new_role = payload.role if payload.role is not None else target["role"]
        new_active = int(payload.is_active) if payload.is_active is not None else int(target["is_active"])

        # Never allow the last active Super Admin to be removed or deactivated.
        if target["role"] == "SUPER_ADMIN" and (new_role != "SUPER_ADMIN" or new_active == 0):
            remaining = conn.execute(
                "SELECT COUNT(*) FROM users WHERE role = 'SUPER_ADMIN' AND is_active = 1 AND id != ?",
                (user_id,),
            ).fetchone()[0]
            if remaining == 0:
                raise HTTPException(status_code=400, detail="At least one active Super Admin must remain.")

        conn.execute(
            "UPDATE users SET role = ?, is_active = ?, updated_at = ? WHERE id = ?",
            (new_role, new_active, utc_now(), user_id),
        )
        log_audit(
            conn,
            user["id"],
            user["role"],
            "UPDATE_USER_ACCESS",
            "user",
            str(user_id),
            {"role": new_role, "is_active": bool(new_active)},
        )
    return {"id": user_id, "role": new_role, "is_active": bool(new_active)}


# ---------------------------------------------------------------------------
# System settings & audit log
# ---------------------------------------------------------------------------
@router.get("/settings")
def admin_list_settings(user: dict = Depends(require_roles("SUPER_ADMIN"))):
    with db_session() as conn:
        rows = conn.execute("SELECT key, value_json, updated_at FROM department_settings ORDER BY key ASC").fetchall()
    return {
        "settings": [
            {"key": r["key"], "value": json.loads(r["value_json"]), "updated_at": r["updated_at"]}
            for r in rows
        ]
    }


@router.get("/audit-logs")
def admin_list_audit_logs(limit: int = 100, user: dict = Depends(require_roles("SUPER_ADMIN"))):
    limit = max(1, min(limit, 500))
    with db_session() as conn:
        rows = rows_to_dicts(conn.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?", (limit,)).fetchall())
    return {"audit_logs": rows}


# ---------------------------------------------------------------------------
# Backups (create/list/verify/download only; restore is intentionally offline)
# ---------------------------------------------------------------------------
@router.post("/backups", status_code=201)
async def create_platform_backup(user: dict = Depends(require_roles("SUPER_ADMIN"))):
    """Create a verified snapshot of the database and uploads.

    Restore is deliberately not exposed over HTTP: replacing a live SQLite
    database underneath the API would corrupt open transactions. Use
    ``backend/backup_cli.py restore`` while the API and executor are stopped.
    """
    try:
        archive = await run_in_threadpool(create_backup)
    except BackupError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(
            status_code=500, detail=f"Could not write the backup: {exc}"
        ) from exc

    with db_session() as conn:
        log_audit(
            conn,
            user["id"],
            user["role"],
            "CREATE_BACKUP",
            "backup",
            archive.name,
            {"size_bytes": archive.stat().st_size},
        )
    return {
        "name": archive.name,
        "size_bytes": archive.stat().st_size,
        "created_at": utc_now(),
    }


@router.get("/backups")
def admin_list_backups(user: dict = Depends(require_roles("SUPER_ADMIN"))):
    return {
        "backups": list_backups(),
        "backup_dir": str(settings.BACKUP_DIR),
        "retention_days": settings.BACKUP_RETENTION_DAYS,
    }


@router.post("/backups/{name}/verify")
async def admin_verify_backup(
    name: str, user: dict = Depends(require_roles("SUPER_ADMIN"))
):
    try:
        archive = resolve_backup_file(name)
        manifest = await run_in_threadpool(verify_backup, archive)
    except BackupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"name": archive.name, "valid": True, "manifest": manifest}


@router.get("/backups/{name}/download")
def admin_download_backup(
    name: str, user: dict = Depends(require_roles("SUPER_ADMIN"))
):
    """Download one archive. The response contains the full institutional data set."""
    try:
        archive = resolve_backup_file(name)
    except BackupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    with db_session() as conn:
        log_audit(
            conn,
            user["id"],
            user["role"],
            "DOWNLOAD_BACKUP",
            "backup",
            archive.name,
        )
    return FileResponse(
        path=archive,
        media_type="application/zip",
        filename=archive.name,
        headers={
            "Cache-Control": "no-store, max-age=0",
            "Pragma": "no-cache",
        },
    )

