"""College Workflows: Fee/Scholarship Notices, Timetable Builder, Semester Results & SMS/WhatsApp Alerts."""
from __future__ import annotations

import csv
import io
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from app.core.auth import require_roles
from app.core.config import settings
from app.core.uploads import read_upload_validated
from app.database.db import db_session, log_audit, utc_now
from app.services.alerts import AlertConfigurationError, deliver_alert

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
    with db_session() as db:
        nid = db.insert(
            "fee_scholarship_notices",
            {
                "title": payload.title,
                "notice_type": ntype,
                "amount_info": payload.amount_info,
                "due_date": payload.due_date,
                "description": payload.description,
                "target_batch": payload.target_batch,
                "created_by": user["id"],
                "created_at": utc_now(),
            },
        )
    return {"id": nid}


@router.get("/fee-notices")
def list_fee_scholarship_notices(
    user: dict = Depends(require_roles("STUDENT", "FACULTY", "HOD", "SUPER_ADMIN")),
):
    with db_session() as db:
        rows = db.find("fee_scholarship_notices", sort=[("id", -1)])
    return {"notices": rows}


@router.post("/timetable", status_code=201)
def upsert_timetable_slot(
    payload: TimetableSlotCreate,
    user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "FACULTY")),
):
    with db_session() as db:
        db.upsert(
            "timetable_slots",
            {
                "section_id": payload.section_id,
                "day_of_week": payload.day_of_week,
                "period_number": payload.period_number,
            },
            {
                "section_id": payload.section_id,
                "day_of_week": payload.day_of_week,
                "period_number": payload.period_number,
                "subject_code": payload.subject_code,
                "subject_name": payload.subject_name,
                "faculty_name": payload.faculty_name,
                "room_no": payload.room_no,
            },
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
    with db_session() as db:
        if sid is not None:
            rows = db.find(
                "timetable_slots",
                {"section_id": sid},
                sort=[("day_of_week", 1), ("period_number", 1)],
            )
        else:
            rows = db.find(
                "timetable_slots",
                sort=[("section_id", 1), ("day_of_week", 1), ("period_number", 1)],
            )
    return {"slots": rows}


@router.post("/semester-results/upload")
async def upload_semester_results_csv(
    file: UploadFile = File(...),
    user: dict = Depends(require_roles("SUPER_ADMIN", "HOD")),
):
    """Upload semester results CSV (roll_number,semester_number,subject_code,subject_name,internal_marks,external_marks,grade,credits,sgpa)."""
    raw = (
        await read_upload_validated(
            file, allowed={"csv"}, label="Semester results file"
        )
    ).decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(raw))
    required = {"roll_number", "semester_number", "subject_code"}
    headers = {(name or "").strip() for name in (reader.fieldnames or [])}
    if not required.issubset(headers):
        raise HTTPException(
            status_code=400,
            detail=(
                "Semester results CSV must include the columns roll_number, "
                "semester_number, and subject_code."
            ),
        )
    saved = 0
    with db_session() as db:
        for r in reader:
            roll = (r.get("roll_number") or "").strip().upper()
            stu = db.find_one("students", {"roll_number": roll}, projection={"id": 1})
            if not stu:
                continue
            try:
                internal = float(r.get("internal_marks") or 0)
                external = float(r.get("external_marks") or 0)
                semester_number = int(r.get("semester_number") or 1)
                credits = float(r.get("credits") or 3)
                sgpa = float(r.get("sgpa") or 0)
            except (TypeError, ValueError) as exc:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"Invalid number in semester results CSV near line "
                        f"{reader.line_num}."
                    ),
                ) from exc
            total = internal + external
            subject_code = r.get("subject_code", "")
            existing = db.find_one(
                "semester_results",
                {
                    "student_id": stu["id"],
                    "semester_number": semester_number,
                    "subject_code": subject_code,
                },
                projection={"id": 1},
            )
            if existing:
                db.update_one(
                    "semester_results",
                    {"id": existing["id"]},
                    {
                        "$set": {
                            "internal_marks": internal,
                            "external_marks": external,
                            "total_marks": total,
                            "grade": r.get("grade", ""),
                            "sgpa": sgpa,
                        }
                    },
                )
            else:
                db.insert(
                    "semester_results",
                    {
                        "student_id": stu["id"],
                        "semester_number": semester_number,
                        "subject_code": subject_code,
                        "subject_name": r.get("subject_name", ""),
                        "internal_marks": internal,
                        "external_marks": external,
                        "total_marks": total,
                        "grade": r.get("grade", ""),
                        "credits": credits,
                        "sgpa": sgpa,
                        "published_at": utc_now(),
                    },
                )
            saved += 1
        log_audit(db, user["id"], user["role"], "UPLOAD_SEMESTER_RESULTS", "semester_results", str(saved))
    return {"saved_records": saved}


@router.get("/semester-results/me")
def get_my_semester_results(user: dict = Depends(require_roles("STUDENT"))):
    stu = user.get("student_profile")
    with db_session() as db:
        rows = db.find(
            "semester_results",
            {"student_id": stu["id"]},
            sort=[("semester_number", -1), ("subject_code", 1)],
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
    try:
        delivery = deliver_alert(ch, payload.recipient, payload.message)
    except AlertConfigurationError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    with db_session() as db:
        aid = db.insert(
            "alert_dispatches",
            {
                "channel": ch,
                "recipient": payload.recipient,
                "message": payload.message,
                "status": delivery.status,
                "provider_detail": delivery.detail,
                "created_at": utc_now(),
            },
        )
        log_audit(
            db,
            user["id"],
            user["role"],
            "SEND_ALERT",
            "alert_dispatch",
            str(aid),
            {"channel": ch, "status": delivery.status},
        )

    # Refuse to report a delivery that did not happen. Development keeps the
    # documented local logging behaviour; production must be honest to callers.
    if delivery.status in {"LOGGED_LOCAL", "FAILED"} and (
        settings.ENVIRONMENT == "production"
    ):
        raise HTTPException(
            status_code=503 if delivery.status == "LOGGED_LOCAL" else 502,
            detail=(
                delivery.detail
                if delivery.status == "FAILED"
                else "Notification delivery is not configured on this deployment."
            ),
        )
    return {
        "id": aid,
        "channel": ch,
        "status": delivery.status,
        "detail": delivery.detail,
    }
