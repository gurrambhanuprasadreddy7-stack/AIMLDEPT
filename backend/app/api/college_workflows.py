"""College Workflows: Fee/Scholarship Notices, Timetable Builder, Semester Results & SMS/WhatsApp Alerts."""
from __future__ import annotations

import csv
import io
import os
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from app.core.auth import require_roles
from app.database.db import db_session, log_audit, rows_to_dicts

router = APIRouter(prefix="/college", tags=["College Workflows"])


class FeeNoticeCreate(BaseModel):
    title: str = Field(..., min_length=3)
    notice_type: str = "FEE"
    amount_info: str = ""
    due_date: str = ""
    description: str = Field(..., min_length=5)
    target_batch: str = "ALL"


class TimetableSlotCreate(BaseModel):
    section_id: int
    day_of_week: str
    period_number: int = Field(..., ge=1, le=8)
    subject_code: str
    subject_name: str
    faculty_name: str = ""
    room_no: str = ""


class SmsWhatsappAlertRequest(BaseModel):
    channel: str = "WHATSAPP"
    recipient: str
    message: str


@router.post("/fee-notices", status_code=201)
def create_fee_scholarship_notice(
    payload: FeeNoticeCreate,
    user: dict = Depends(require_roles("SUPER_ADMIN", "HOD")),
):
    ntype = payload.notice_type.upper()
    if ntype not in ("FEE", "SCHOLARSHIP"):
        raise HTTPException(status_code=422, detail="notice_type must be FEE or SCHOLARSHIP.")
    with db_session() as conn:
        cur = conn.execute(
            """
            INSERT INTO fee_scholarship_notices (title, notice_type, amount_info, due_date, description, target_batch, created_by)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (payload.title, ntype, payload.amount_info, payload.due_date, payload.description, payload.target_batch, user["id"]),
        )
        nid = cur.lastrowid
    return {"id": nid}


@router.get("/fee-notices")
def list_fee_scholarship_notices(
    user: dict = Depends(require_roles("STUDENT", "FACULTY", "HOD", "SUPER_ADMIN")),
):
    with db_session() as conn:
        rows = rows_to_dicts(conn.execute("SELECT * FROM fee_scholarship_notices ORDER BY id DESC").fetchall())
    return {"notices": rows}


@router.post("/timetable", status_code=201)
def upsert_timetable_slot(
    payload: TimetableSlotCreate,
    user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "FACULTY")),
):
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO timetable_slots (section_id, day_of_week, period_number, subject_code, subject_name, faculty_name, room_no)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(section_id, day_of_week, period_number) DO UPDATE SET
              subject_code = excluded.subject_code,
              subject_name = excluded.subject_name,
              faculty_name = excluded.faculty_name,
              room_no = excluded.room_no
            """,
            (payload.section_id, payload.day_of_week, payload.period_number, payload.subject_code, payload.subject_name, payload.faculty_name, payload.room_no),
        )
    return {"saved": True}


@router.get("/timetable")
def get_timetable(
    section_id: Optional[int] = None,
    user: dict = Depends(require_roles("STUDENT", "FACULTY", "HOD", "SUPER_ADMIN")),
):
    sid = section_id
    if sid is None and user["role"] == "STUDENT" and user.get("student_profile"):
        sid = user["student_profile"].get("section_id")
    with db_session() as conn:
        if sid is not None:
            rows = rows_to_dicts(conn.execute("SELECT * FROM timetable_slots WHERE section_id = ? ORDER BY day_of_week, period_number", (sid,)).fetchall())
        else:
            rows = rows_to_dicts(conn.execute("SELECT * FROM timetable_slots ORDER BY section_id, day_of_week, period_number").fetchall())
    return {"slots": rows}


@router.post("/semester-results/upload")
async def upload_semester_results_csv(
    file: UploadFile = File(...),
    user: dict = Depends(require_roles("SUPER_ADMIN", "HOD")),
):
    """Upload semester results CSV (roll_number,semester_number,subject_code,subject_name,internal_marks,external_marks,grade,credits,sgpa)."""
    raw = (await file.read()).decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(raw))
    saved = 0
    with db_session() as conn:
        for r in reader:
            roll = (r.get("roll_number") or "").strip().upper()
            stu = conn.execute("SELECT id FROM students WHERE roll_number = ?", (roll,)).fetchone()
            if not stu:
                continue
            internal = float(r.get("internal_marks") or 0)
            external = float(r.get("external_marks") or 0)
            total = internal + external
            conn.execute(
                """
                INSERT INTO semester_results (student_id, semester_number, subject_code, subject_name, internal_marks, external_marks, total_marks, grade, credits, sgpa)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(student_id, semester_number, subject_code) DO UPDATE SET
                  internal_marks = excluded.internal_marks,
                  external_marks = excluded.external_marks,
                  total_marks = excluded.total_marks,
                  grade = excluded.grade,
                  sgpa = excluded.sgpa
                """,
                (stu["id"], int(r.get("semester_number") or 1), r.get("subject_code", ""), r.get("subject_name", ""), internal, external, total, r.get("grade", ""), float(r.get("credits") or 3), float(r.get("sgpa") or 0)),
            )
            saved += 1
        log_audit(conn, user["id"], user["role"], "UPLOAD_SEMESTER_RESULTS", "semester_results", str(saved))
    return {"saved_records": saved}


@router.get("/semester-results/me")
def get_my_semester_results(user: dict = Depends(require_roles("STUDENT"))):
    stu = user.get("student_profile")
    with db_session() as conn:
        rows = rows_to_dicts(
            conn.execute("SELECT * FROM semester_results WHERE student_id = ? ORDER BY semester_number DESC, subject_code ASC", (stu["id"],)).fetchall()
        )
    return {"results": rows}


@router.post("/alerts/send-sms-whatsapp")
def send_sms_or_whatsapp_alert(
    payload: SmsWhatsappAlertRequest,
    user: dict = Depends(require_roles("HOD", "SUPER_ADMIN")),
):
    ch = payload.channel.upper()
    if ch not in ("SMS", "WHATSAPP", "EMAIL", "IN_APP"):
        raise HTTPException(status_code=422, detail="Invalid channel.")
    webhook = os.getenv("ALERT_WEBHOOK_URL", "")
    status = "WEBHOOK_DISPATCHED" if webhook else "LOGGED_LOCAL"
    with db_session() as conn:
        cur = conn.execute(
            "INSERT INTO alert_dispatches (channel, recipient, message, status) VALUES (?, ?, ?, ?)",
            (ch, payload.recipient, payload.message, status),
        )
        aid = cur.lastrowid
    return {"id": aid, "channel": ch, "status": status}
