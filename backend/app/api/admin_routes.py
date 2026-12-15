"""Super Admin, HOD, and authorized Faculty CRUD endpoints for all departmental modules."""
from __future__ import annotations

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
from app.database.db import db_session, log_audit, utc_now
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
    with db_session() as db:
        counts = {
            "total_students": db.count("students"),
            "total_faculty": db.count("faculty"),
            "total_exams": db.count("exams"),
            "total_attendance_sessions": db.count("attendance_sessions"),
            "total_events": db.count("events"),
            "total_projects": db.count("student_projects"),
            "total_enquiries": db.count("contact_enquiries"),
            "total_exam_attempts": db.count("exam_attempts", {"status": "EVALUATED"}),
            "total_coding_submissions": db.count("coding_submissions", {"is_run_only": 0}),
        }
        recent_audit = db.find("audit_logs", sort=[("id", -1)], limit=20)
    return {"overview": counts, "recent_audit_logs": recent_audit}


@router.get("/students")
def list_students(user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "FACULTY", "PLACEMENT_COORDINATOR"))):
    with db_session() as db:
        students = db.find("students", sort=[("roll_number", 1)])
        user_ids = [s["user_id"] for s in students if s.get("user_id") is not None]
        section_ids = [s["section_id"] for s in students if s.get("section_id") is not None]
        semester_ids = [s["semester_id"] for s in students if s.get("semester_id") is not None]
        users = {
            u["id"]: u
            for u in db.find(
                "users",
                {"id": {"$in": user_ids}},
                projection={
                    "id": 1,
                    "full_name": 1,
                    "email": 1,
                    "username": 1,
                    "is_active": 1,
                    "must_change_password": 1,
                },
            )
        }
        sections = {
            sec["id"]: sec.get("name")
            for sec in db.find(
                "sections", {"id": {"$in": section_ids}}, projection={"id": 1, "name": 1}
            )
        }
        semesters = {
            sem["id"]: sem.get("label")
            for sem in db.find(
                "semesters", {"id": {"$in": semester_ids}}, projection={"id": 1, "label": 1}
            )
        }
        rows = []
        for student in students:
            account = users.get(student.get("user_id"))
            if not account:
                # Mirrors the old INNER JOIN on users.
                continue
            rows.append(
                {
                    "id": student["id"],
                    "roll_number": student.get("roll_number"),
                    "department": student.get("department", "Artificial Intelligence and Machine Learning"),
                    "section": student.get("section", ""),
                    "batch_year": student.get("batch_year", ""),
                    "cgpa": student.get("cgpa", 0.0),
                    "user_id": account["id"],
                    "full_name": account.get("full_name"),
                    "email": account.get("email"),
                    "username": account.get("username"),
                    "is_active": account.get("is_active"),
                    "must_change_password": account.get("must_change_password"),
                    "section_name": sections.get(student.get("section_id")),
                    "semester_label": semesters.get(student.get("semester_id")),
                }
            )
    return {"students": rows}


@router.post("/students", status_code=201)
def create_student(payload: StudentCreate, user: dict = Depends(require_roles("SUPER_ADMIN"))):
    with db_session() as db:
        roll_number = payload.roll_number.strip().upper()
        email = payload.email.lower().strip()
        username = roll_number.lower()
        now = utc_now()
        uid = db.insert(
            "users",
            {
                "email": email,
                "username": username,
                "full_name": payload.full_name.strip(),
                "password_hash": hash_password(payload.password),
                "role": "STUDENT",
                "is_active": 1,
                "must_change_password": 0,
                "password_changed_at": None,
                "phone": "",
                "avatar_url": "",
                "last_login_at": None,
                "created_at": now,
                "updated_at": now,
                "token_version": 0,
            },
        )
        sid = db.insert(
            "students",
            {
                "user_id": uid,
                "roll_number": roll_number,
                "department": "Artificial Intelligence and Machine Learning",
                "section": "",
                "academic_year_id": payload.academic_year_id,
                "semester_id": payload.semester_id,
                "section_id": payload.section_id,
                "batch_year": payload.batch_year,
                "cgpa": 0.0,
                "mentor_faculty_id": None,
                "created_at": now,
                "updated_at": now,
            },
        )
        log_audit(db, user["id"], user["role"], "CREATE_STUDENT", "student", str(sid), {"roll_number": roll_number})
    return {"student_id": sid, "user_id": uid, "username": username}


@router.post("/faculty", status_code=201)
def create_faculty(payload: FacultyCreate, user: dict = Depends(require_roles("SUPER_ADMIN"))):
    role = payload.role.strip().upper()
    if role not in {"FACULTY", "HOD"}:
        raise HTTPException(
            status_code=422,
            detail="Faculty account role must be FACULTY or HOD.",
        )
    email = payload.email.lower().strip()
    employee_code = payload.employee_code.strip()
    if payload.password:
        policy_error = password_policy_error(payload.password)
        if policy_error:
            raise HTTPException(status_code=422, detail=policy_error)
    with db_session() as db:
        if db.exists("faculty", {"employee_code": employee_code}):
            raise HTTPException(
                status_code=409,
                detail="A faculty member with this employee code already exists.",
            )
        if payload.password and db.exists("users", {"email": email}):
            raise HTTPException(
                status_code=409,
                detail="A user account with this email already exists.",
            )
        now = utc_now()
        uid = None
        if payload.password:
            uid = db.insert(
                "users",
                {
                    "email": email,
                    "username": None,
                    "full_name": payload.full_name.strip(),
                    "password_hash": hash_password(payload.password),
                    "role": role,
                    "is_active": 1,
                    "must_change_password": 0,
                    "password_changed_at": None,
                    "phone": "",
                    "avatar_url": "",
                    "last_login_at": None,
                    "created_at": now,
                    "updated_at": now,
                    "token_version": 0,
                },
            )
        fid = db.insert(
            "faculty",
            {
                "user_id": uid,
                "employee_code": employee_code,
                "name": payload.full_name.strip(),
                "designation": payload.designation.strip(),
                "qualifications": payload.qualifications,
                "specialization": payload.specialization,
                "experience_years": payload.experience_years,
                "email": email,
                "photo_url": "",
                "research_interests": payload.research_interests,
                "publications_json": list(payload.publications),
                "certifications_json": list(payload.certifications),
                "achievements_json": list(payload.achievements),
                "bio": payload.bio,
                "is_placeholder": 0,
                "is_portal_only": 0,
                "is_published": int(payload.is_published),
                "created_at": now,
                "updated_at": now,
            },
        )
        log_audit(
            db,
            user["id"],
            user["role"],
            "CREATE_FACULTY",
            "faculty",
            str(fid),
            {"role": role, "login_created": bool(uid)},
        )
    return {"faculty_id": fid, "user_id": uid, "role": role}


@router.delete("/faculty/{faculty_id}")
def delete_faculty(faculty_id: int, user: dict = Depends(require_roles("SUPER_ADMIN"))):
    with db_session() as db:
        deleted = db.delete_one("faculty", {"id": faculty_id})
        if deleted == 0:
            raise HTTPException(status_code=404, detail="Faculty member not found.")
        log_audit(db, user["id"], user["role"], "DELETE_FACULTY", "faculty", str(faculty_id))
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

    with db_session() as db:
        doc_id = db.insert(
            "academic_documents",
            {
                "title": title.strip(),
                "category": category,
                "year_of_study": None,
                "semester_number": semester_number,
                "subject_code": subject_code.strip(),
                "description": description.strip(),
                "file_name": safe_name,
                "file_path": str(dest),
                "uploaded_by": user["id"],
                "is_portal_only": 0,
                "is_published": 1,
                "created_at": utc_now(),
            },
        )
        log_audit(db, user["id"], user["role"], "UPLOAD_DOCUMENT", "academic_document", str(doc_id), {"file": safe_name})
    return {"id": doc_id, "file_name": safe_name, "download_url": f"/api/v1/public/documents/{doc_id}/download"}


@router.post("/events", status_code=201)
def create_event(payload: EventCreate, user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "FACULTY"))):
    with db_session() as db:
        eid = db.insert(
            "events",
            {
                "title": payload.title,
                "category": payload.category,
                "description": payload.description,
                "event_date": payload.event_date,
                "event_time": payload.event_time,
                "venue": payload.venue,
                "poster_url": "",
                "registration_url": payload.registration_url,
                "photos_json": [],
                "status": payload.status,
                "is_placeholder": 0,
                "created_at": utc_now(),
            },
        )
        log_audit(db, user["id"], user["role"], "CREATE_EVENT", "event", str(eid))
    return {"id": eid}


@router.post("/announcements", status_code=201)
def create_announcement(payload: AnnouncementCreate, user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "FACULTY"))):
    with db_session() as db:
        aid = db.insert(
            "announcements",
            {
                "title": payload.title,
                "body": payload.body,
                "audience": payload.audience,
                "is_pinned": int(payload.is_pinned),
                "is_important": int(payload.is_important),
                "expires_at": payload.expires_at.strip(),
                "published_by": user["id"],
                "created_at": utc_now(),
            },
        )
        log_audit(db, user["id"], user["role"], "CREATE_ANNOUNCEMENT", "announcement", str(aid))
    return {"id": aid}


@router.put("/settings/{key}")
def update_department_setting(key: str, payload: SettingUpdate, user: dict = Depends(require_roles("SUPER_ADMIN"))):
    with db_session() as db:
        db.upsert(
            "department_settings",
            {"key": key},
            {"key": key, "value_json": payload.value, "updated_at": utc_now()},
        )
        log_audit(db, user["id"], user["role"], "UPDATE_SETTING", "department_settings", key)
    return {"key": key, "updated": True}


@router.get("/enquiries")
def list_contact_enquiries(user: dict = Depends(require_roles("SUPER_ADMIN", "HOD"))):
    with db_session() as db:
        rows = db.find("contact_enquiries", sort=[("created_at", -1)])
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
    with db_session() as db:
        rows = db.find("faculty", sort=[("id", 1)])
    return {"faculty": rows}


@router.get("/meta")
def admin_academic_meta(user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "FACULTY"))):
    with db_session() as db:
        years = db.find("academic_years", sort=[("id", -1)])
        semesters = db.find("semesters", sort=[("semester_number", 1)])
        sections = db.find("sections", sort=[("id", 1)])
    return {"academic_years": years, "semesters": semesters, "sections": sections}


@router.post("/projects", status_code=201)
def create_student_project(payload: ProjectCreate, user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "FACULTY"))):
    with db_session() as db:
        pid = db.insert(
            "student_projects",
            {
                "title": payload.title,
                "description": payload.description,
                "image_url": "",
                "technologies_json": list(payload.technologies),
                "team_members_json": list(payload.team_members),
                "github_url": payload.github_url,
                "live_demo_url": payload.live_demo_url,
                "academic_year": payload.academic_year,
                "is_placeholder": 0,
                "created_at": utc_now(),
            },
        )
        log_audit(db, user["id"], user["role"], "CREATE_PROJECT", "student_project", str(pid))
    return {"id": pid}


@router.post("/placements", status_code=201)
def create_placement_record(payload: PlacementRecordCreate, user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "PLACEMENT_COORDINATOR"))):
    with db_session() as db:
        pid = db.insert(
            "placement_records",
            {
                "academic_year": payload.academic_year,
                "company_name": payload.company_name,
                "role_title": payload.role_title,
                "students_placed": payload.students_placed,
                "package_lpa": payload.package_lpa,
                "record_type": payload.record_type,
                "notes": payload.notes,
                "is_placeholder": 0,
                "created_at": utc_now(),
            },
        )
        log_audit(db, user["id"], user["role"], "CREATE_PLACEMENT_RECORD", "placement_record", str(pid))
    return {"id": pid}


@router.get("/notifications/me")
def get_my_notifications(user: dict = Depends(require_roles("STUDENT", "FACULTY", "HOD", "PLACEMENT_COORDINATOR", "SUPER_ADMIN"))):
    with db_session() as db:
        announcements = db.find(
            "announcements",
            {"audience": {"$in": ["ALL", "STUDENTS" if user["role"] == "STUDENT" else "FACULTY"]}},
            projection={
                "id": 1,
                "title": 1,
                "body": 1,
                "audience": 1,
                "is_pinned": 1,
                "created_at": 1,
            },
            sort=[("is_pinned", -1), ("created_at", -1)],
            limit=20,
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
    with db_session() as db:
        gid = db.insert(
            "gallery_items",
            {
                "title": payload.title.strip(),
                "category": payload.category.strip(),
                "media_type": mtype,
                "media_url": payload.media_url.strip(),
                "caption": payload.caption.strip(),
                "is_placeholder": 0,
                "created_at": utc_now(),
            },
        )
        log_audit(db, user["id"], user["role"], "CREATE_GALLERY_ITEM", "gallery", str(gid), {"media_type": mtype})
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

    with db_session() as db:
        gid = db.insert(
            "gallery_items",
            {
                "title": title.strip(),
                "category": category.strip(),
                "media_type": mtype,
                "media_url": media_url,
                "caption": caption.strip(),
                "is_placeholder": 0,
                "created_at": utc_now(),
            },
        )
        log_audit(db, user["id"], user["role"], "UPLOAD_GALLERY_MEDIA", "gallery", str(gid))
    return {"id": gid, "media_url": media_url, "media_type": mtype}


@router.delete("/gallery/{item_id}")
def delete_gallery_item(item_id: int, user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "FACULTY"))):
    with db_session() as db:
        item = db.find_one("gallery_items", {"id": item_id}, projection={"media_url": 1})
        if not item:
            raise HTTPException(status_code=404, detail="Gallery item not found.")
        db.delete_one("gallery_items", {"id": item_id})
        log_audit(db, user["id"], user["role"], "DELETE_GALLERY_ITEM", "gallery", str(item_id))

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

    with db_session() as db:
        stu = db.find_one("students", {"id": student_id})
        if stu:
            stu_user = db.find_one(
                "users",
                {"id": stu.get("user_id")},
                projection={"id": 1, "username": 1},
            )
        else:
            stu_user = None
        if not stu or not stu_user:
            raise HTTPException(status_code=404, detail="Student not found.")
        db.increment(
            "users",
            {"id": stu["user_id"]},
            "token_version",
            1,
            set_fields={
                "password_hash": hash_password(new_password),
                "must_change_password": must_change_password,
                "password_changed_at": None,
                "updated_at": utc_now(),
            },
        )
        log_audit(
            db,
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
        "username": stu_user["username"] or stu["roll_number"].lower(),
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
    with db_session() as db:
        return process_student_import(db, user, filename, raw, client_ip)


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
        # The service writes the accounts and the audit batch together. Only
        # hashed passwords are stored. Password hashing is CPU-heavy, so keep
        # it off the async event loop.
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
    with db_session() as db:
        batches = db.find(
            "student_import_batches",
            projection={
                "id": 1,
                "original_filename": 1,
                "total_rows": 1,
                "created_count": 1,
                "skipped_count": 1,
                "error_count": 1,
                "credentials_downloaded_at": 1,
                "created_at": 1,
                "uploaded_by": 1,
            },
            sort=[("id", -1)],
            limit=50,
        )
        uploader_ids = [b["uploaded_by"] for b in batches if b.get("uploaded_by") is not None]
        uploaders = {
            u["id"]: u.get("full_name")
            for u in db.find(
                "users",
                {"id": {"$in": uploader_ids}},
                projection={"id": 1, "full_name": 1},
            )
        }
        rows = [
            {
                "id": batch["id"],
                "original_filename": batch.get("original_filename", ""),
                "total_rows": batch.get("total_rows", 0),
                "created_count": batch.get("created_count", 0),
                "skipped_count": batch.get("skipped_count", 0),
                "error_count": batch.get("error_count", 0),
                "credentials_downloaded_at": batch.get("credentials_downloaded_at"),
                "created_at": batch.get("created_at"),
                "uploaded_by_name": uploaders.get(batch.get("uploaded_by")),
            }
            for batch in batches
        ]
    return {"imports": rows}


@router.get("/students/imports/{batch_id}")
def get_student_import_batch(
    batch_id: int,
    user: dict = Depends(require_roles("SUPER_ADMIN")),
):
    """Return the retained row-by-row validation/result report for a batch."""
    with db_session() as db:
        batch = db.find_one("student_import_batches", {"id": batch_id})
    if not batch:
        raise HTTPException(status_code=404, detail="Student import batch not found.")
    report = batch.pop("report_json", None) or []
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
    with db_session() as db:
        batch = db.find_one(
            "student_import_batches",
            {"id": batch_id},
            projection={"id": 1, "uploaded_by": 1, "credentials_downloaded_at": 1},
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

    with db_session() as db:
        db.update_one(
            "student_import_batches",
            {"id": batch_id, "credentials_downloaded_at": None},
            {"$set": {"credentials_downloaded_at": utc_now()}},
        )
        log_audit(
            db,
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
    with db_session() as db:
        matched = db.update_one(
            "events",
            {"id": event_id},
            {
                "$set": {
                    "title": payload.title,
                    "category": payload.category,
                    "description": payload.description,
                    "event_date": payload.event_date,
                    "event_time": payload.event_time,
                    "venue": payload.venue,
                    "registration_url": payload.registration_url,
                    "status": payload.status,
                }
            },
        )
        if matched == 0:
            raise HTTPException(status_code=404, detail="Event not found.")
        log_audit(db, user["id"], user["role"], "UPDATE_EVENT", "event", str(event_id))
    return {"id": event_id, "updated": True}


@router.delete("/events/{event_id}")
def delete_event(
    event_id: int,
    user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "FACULTY")),
):
    with db_session() as db:
        deleted = db.delete_one("events", {"id": event_id})
        if deleted == 0:
            raise HTTPException(status_code=404, detail="Event not found.")
        log_audit(db, user["id"], user["role"], "DELETE_EVENT", "event", str(event_id))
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
    with db_session() as db:
        matched = db.update_one(
            "gallery_items",
            {"id": item_id},
            {
                "$set": {
                    "title": payload.title.strip(),
                    "category": payload.category.strip(),
                    "media_type": mtype,
                    "media_url": payload.media_url.strip(),
                    "caption": payload.caption.strip(),
                }
            },
        )
        if matched == 0:
            raise HTTPException(status_code=404, detail="Gallery item not found.")
        log_audit(db, user["id"], user["role"], "UPDATE_GALLERY_ITEM", "gallery", str(item_id))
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
    with db_session() as db:
        rows = db.find("research_publications", sort=[("year", -1), ("id", -1)])
    return {"publications": rows}


@router.post("/publications", status_code=201)
def create_publication(payload: PublicationCreate, user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "FACULTY"))):
    with db_session() as db:
        pid = db.insert(
            "research_publications",
            {
                "title": payload.title.strip(),
                "authors": payload.authors.strip(),
                "domain": payload.domain.strip(),
                "publication_type": payload.publication_type.strip(),
                "venue": payload.venue.strip(),
                "year": payload.year,
                "doi_or_url": payload.doi_or_url.strip(),
                "is_student_research": int(payload.is_student_research),
                "is_placeholder": 0,
                "created_at": utc_now(),
            },
        )
        log_audit(db, user["id"], user["role"], "CREATE_PUBLICATION", "research_publication", str(pid))
    return {"id": pid}


@router.delete("/publications/{publication_id}")
def delete_publication(publication_id: int, user: dict = Depends(require_roles("SUPER_ADMIN", "HOD"))):
    with db_session() as db:
        deleted = db.delete_one("research_publications", {"id": publication_id})
        if deleted == 0:
            raise HTTPException(status_code=404, detail="Research publication not found.")
        log_audit(db, user["id"], user["role"], "DELETE_PUBLICATION", "research_publication", str(publication_id))
    return {"deleted": True}


# ---------------------------------------------------------------------------
# Announcements
# ---------------------------------------------------------------------------
@router.get("/announcements")
def admin_list_announcements(user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "FACULTY"))):
    with db_session() as db:
        rows = db.find("announcements", sort=[("is_pinned", -1), ("created_at", -1)])
    return {"announcements": rows}


@router.delete("/announcements/{announcement_id}")
def delete_announcement(announcement_id: int, user: dict = Depends(require_roles("SUPER_ADMIN", "HOD"))):
    with db_session() as db:
        deleted = db.delete_one("announcements", {"id": announcement_id})
        if deleted == 0:
            raise HTTPException(status_code=404, detail="Announcement not found.")
        log_audit(db, user["id"], user["role"], "DELETE_ANNOUNCEMENT", "announcement", str(announcement_id))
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
    with db_session() as db:
        matched = db.update_one(
            "contact_enquiries",
            {"id": enquiry_id},
            {"$set": {"status": payload.status}},
        )
        if matched == 0:
            raise HTTPException(status_code=404, detail="Contact enquiry not found.")
        log_audit(db, user["id"], user["role"], "UPDATE_ENQUIRY_STATUS", "contact_enquiry", str(enquiry_id), {"status": payload.status})
    return {"id": enquiry_id, "status": payload.status}


# ---------------------------------------------------------------------------
# Projects and placement records
# ---------------------------------------------------------------------------
@router.delete("/projects/{project_id}")
def delete_student_project(project_id: int, user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "FACULTY"))):
    with db_session() as db:
        deleted = db.delete_one("student_projects", {"id": project_id})
        if deleted == 0:
            raise HTTPException(status_code=404, detail="Student project not found.")
        log_audit(db, user["id"], user["role"], "DELETE_PROJECT", "student_project", str(project_id))
    return {"deleted": True}


@router.delete("/placements/{record_id}")
def delete_placement_record(
    record_id: int,
    user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "PLACEMENT_COORDINATOR")),
):
    with db_session() as db:
        deleted = db.delete_one("placement_records", {"id": record_id})
        if deleted == 0:
            raise HTTPException(status_code=404, detail="Placement record not found.")
        log_audit(db, user["id"], user["role"], "DELETE_PLACEMENT_RECORD", "placement_record", str(record_id))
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
    with db_session() as db:
        rows = db.find(
            "users",
            projection={
                "id": 1,
                "email": 1,
                "full_name": 1,
                "role": 1,
                "is_active": 1,
                "phone": 1,
                "last_login_at": 1,
                "created_at": 1,
            },
            sort=[("role", 1), ("full_name", 1)],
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

    with db_session() as db:
        target = db.find_one(
            "users",
            {"id": user_id},
            projection={"id": 1, "role": 1, "is_active": 1},
        )
        if not target:
            raise HTTPException(status_code=404, detail="User not found.")

        new_role = payload.role if payload.role is not None else target["role"]
        new_active = int(payload.is_active) if payload.is_active is not None else int(target.get("is_active", 0))

        # Never allow the last active Super Admin to be removed or deactivated.
        if target["role"] == "SUPER_ADMIN" and (new_role != "SUPER_ADMIN" or new_active == 0):
            remaining = db.count(
                "users",
                {"role": "SUPER_ADMIN", "is_active": 1, "id": {"$ne": user_id}},
            )
            if remaining == 0:
                raise HTTPException(status_code=400, detail="At least one active Super Admin must remain.")

        db.update_one(
            "users",
            {"id": user_id},
            {"$set": {"role": new_role, "is_active": new_active, "updated_at": utc_now()}},
        )
        log_audit(
            db,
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
    with db_session() as db:
        rows = db.find(
            "department_settings",
            projection={"key": 1, "value_json": 1, "updated_at": 1},
            sort=[("key", 1)],
        )
    return {
        "settings": [
            {"key": r["key"], "value": r.get("value_json"), "updated_at": r["updated_at"]}
            for r in rows
        ]
    }


@router.get("/audit-logs")
def admin_list_audit_logs(limit: int = 100, user: dict = Depends(require_roles("SUPER_ADMIN"))):
    limit = max(1, min(limit, 500))
    with db_session() as db:
        rows = db.find("audit_logs", sort=[("id", -1)], limit=limit)
    return {"audit_logs": rows}


# ---------------------------------------------------------------------------
# Backups (create/list/verify/download only; restore is intentionally offline)
# ---------------------------------------------------------------------------
@router.post("/backups", status_code=201)
async def create_platform_backup(user: dict = Depends(require_roles("SUPER_ADMIN"))):
    """Create a verified snapshot of the database and uploads.

    Restore is deliberately not exposed over HTTP: replacing a live database
    underneath the API while requests are in flight is unsafe. Use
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

    with db_session() as db:
        log_audit(
            db,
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
    with db_session() as db:
        log_audit(
            db,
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
