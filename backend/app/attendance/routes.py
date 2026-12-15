"""Attendance Management System: Faculty marking, Student self-dashboard, HOD/Admin reports & Excel/PDF exports."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from app.core.auth import get_current_user, require_roles
from app.core.config import settings
from app.database.db import db_session, log_audit, utc_now
from app.services.reports import generate_excel_report, generate_pdf_report

router = APIRouter(prefix="/attendance", tags=["Attendance Management"])


class AttendanceEntry(BaseModel):
    student_id: int
    status: str = Field(...)
    remarks: str = ""


class AttendanceSessionCreate(BaseModel):
    academic_year_id: int
    semester_id: int
    section_id: int
    subject_id: int
    session_date: str = Field(..., min_length=10, max_length=10)
    period_number: int = Field(..., ge=1, le=8)
    topic_covered: str = ""
    records: list[AttendanceEntry]


class AttendanceCorrectionCreate(BaseModel):
    attendance_record_id: int
    requested_status: str = Field(...)
    reason: str = Field(..., min_length=5, max_length=500)


class AttendanceCorrectionDecision(BaseModel):
    decision: str = Field(...)


def _get_thresholds(db) -> tuple[float, float, int]:
    row = db.find_one(
        "department_settings",
        {"key": "attendance_thresholds"},
        projection={"value_json": 1},
    )
    cfg = (row or {}).get("value_json")
    if isinstance(cfg, dict):
        return (
            float(cfg.get("warning_threshold", settings.ATTENDANCE_WARNING_THRESHOLD)),
            float(cfg.get("critical_threshold", settings.ATTENDANCE_CRITICAL_THRESHOLD)),
            int(cfg.get("edit_window_hours", settings.ATTENDANCE_EDIT_WINDOW_HOURS)),
        )
    return (
        settings.ATTENDANCE_WARNING_THRESHOLD,
        settings.ATTENDANCE_CRITICAL_THRESHOLD,
        settings.ATTENDANCE_EDIT_WINDOW_HOURS,
    )


def _classify_alert(pct: float, warn: float, crit: float) -> str:
    if pct < crit:
        return "CRITICAL"
    if pct < warn:
        return "WARNING"
    return "NORMAL"


@router.get("/meta")
def get_attendance_metadata(user: dict = Depends(require_roles("FACULTY", "HOD", "SUPER_ADMIN"))):
    with db_session() as db:
        years = db.find("academic_years", sort=[("id", -1)])
        semesters = db.find("semesters", sort=[("semester_number", 1)])
        sections = db.find("sections", sort=[("id", 1)])
        if user["role"] == "FACULTY" and user.get("faculty_profile"):
            subjects = db.find(
                "subjects",
                {"faculty_id": user["faculty_profile"]["id"]},
                sort=[("code", 1)],
            )
        else:
            subjects = db.find("subjects", sort=[("code", 1)])
    return {"academic_years": years, "semesters": semesters, "sections": sections, "subjects": subjects}


@router.get("/section-students")
def get_students_for_section(
    section_id: int,
    user: dict = Depends(require_roles("FACULTY", "HOD", "SUPER_ADMIN")),
):
    with db_session() as db:
        student_rows = db.find(
            "students",
            {"section_id": section_id},
            projection={"id": 1, "roll_number": 1, "user_id": 1},
            sort=[("roll_number", 1)],
        )
        user_ids = [s["user_id"] for s in student_rows if s.get("user_id") is not None]
        users = {
            u["id"]: u
            for u in db.find(
                "users",
                {"id": {"$in": user_ids}},
                projection={"id": 1, "full_name": 1, "email": 1, "is_active": 1},
            )
        } if user_ids else {}
    students = []
    for s in student_rows:
        u = users.get(s.get("user_id"))
        if not u or not u.get("is_active"):
            continue
        students.append(
            {
                "id": s["id"],
                "roll_number": s["roll_number"],
                "full_name": u.get("full_name"),
                "email": u.get("email"),
            }
        )
    return {"students": students}


@router.post("/sessions", status_code=201)
def create_attendance_session(
    payload: AttendanceSessionCreate,
    user: dict = Depends(require_roles("FACULTY", "HOD", "SUPER_ADMIN")),
):
    with db_session() as db:
        subject = db.find_one("subjects", {"id": payload.subject_id})
        if not subject:
            raise HTTPException(status_code=404, detail="Subject not found.")

        faculty_id = None
        if user["role"] == "FACULTY":
            fac = user.get("faculty_profile")
            if not fac or (subject.get("faculty_id") and subject["faculty_id"] != fac["id"]):
                raise HTTPException(status_code=403, detail="You are not assigned to this subject.")
            faculty_id = fac["id"]
        else:
            faculty_id = subject.get("faculty_id")
            if not faculty_id:
                fac_doc = db.find_one("faculty", sort=[("id", 1)], projection={"id": 1})
                if not fac_doc:
                    raise HTTPException(status_code=400, detail="No faculty profile linked to this subject.")
                faculty_id = fac_doc["id"]

        dup = db.find_one(
            "attendance_sessions",
            {
                "section_id": payload.section_id,
                "subject_id": payload.subject_id,
                "session_date": payload.session_date,
                "period_number": payload.period_number,
            },
            projection={"id": 1},
        )
        if dup:
            raise HTTPException(
                status_code=409,
                detail="Attendance session already exists for this section, subject, date, and period.",
            )

        now = utc_now()
        session_id = db.insert(
            "attendance_sessions",
            {
                "academic_year_id": payload.academic_year_id,
                "semester_id": payload.semester_id,
                "section_id": payload.section_id,
                "subject_id": payload.subject_id,
                "faculty_id": faculty_id,
                "session_date": payload.session_date,
                "period_number": payload.period_number,
                "topic_covered": payload.topic_covered,
                "locked": 0,
                "is_released": 0,
                "created_at": now,
                "updated_at": now,
            },
        )

        for rec in payload.records:
            db.insert(
                "attendance_records",
                {
                    "session_id": session_id,
                    "student_id": rec.student_id,
                    "status": rec.status,
                    "remarks": rec.remarks,
                    "updated_by": user["id"],
                    "updated_at": now,
                },
            )

        log_audit(
            db,
            user["id"],
            user["role"],
            "MARK_ATTENDANCE",
            "attendance_session",
            str(session_id),
            {"subject_id": payload.subject_id, "date": payload.session_date, "period": payload.period_number, "count": len(payload.records)},
        )
    return {"session_id": session_id, "records_saved": len(payload.records), "message": "Attendance recorded successfully."}


@router.put("/sessions/{session_id}")
def update_attendance_session(
    session_id: int,
    records: list[AttendanceEntry],
    user: dict = Depends(require_roles("FACULTY", "HOD", "SUPER_ADMIN")),
):
    with db_session() as db:
        sess = db.find_one("attendance_sessions", {"id": session_id})
        if not sess:
            raise HTTPException(status_code=404, detail="Attendance session not found.")

        _, _, edit_window_hours = _get_thresholds(db)
        if user["role"] == "FACULTY":
            fac = user.get("faculty_profile")
            if not fac or sess["faculty_id"] != fac["id"]:
                raise HTTPException(status_code=403, detail="You can only edit your own attendance sessions.")
            created_dt = datetime.fromisoformat(sess["created_at"].replace("Z", "+00:00"))
            if created_dt.tzinfo is None:
                created_dt = created_dt.replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) - created_dt > timedelta(hours=edit_window_hours):
                raise HTTPException(status_code=403, detail="Authorized correction window has expired. Submit a correction request to HOD.")

        now = utc_now()
        for rec in records:
            db.update_one(
                "attendance_records",
                {"session_id": session_id, "student_id": rec.student_id},
                {
                    "$set": {
                        "status": rec.status,
                        "remarks": rec.remarks,
                        "updated_by": user["id"],
                        "updated_at": now,
                    }
                },
            )
        db.update_one("attendance_sessions", {"id": session_id}, {"$set": {"updated_at": now}})
        log_audit(db, user["id"], user["role"], "UPDATE_ATTENDANCE", "attendance_session", str(session_id), {"updated_count": len(records)})
    return {"message": "Attendance session updated."}


@router.post("/corrections", status_code=201)
def request_attendance_correction(
    payload: AttendanceCorrectionCreate,
    user: dict = Depends(require_roles("FACULTY", "HOD", "SUPER_ADMIN")),
):
    with db_session() as db:
        rec = db.find_one("attendance_records", {"id": payload.attendance_record_id})
        if not rec:
            raise HTTPException(status_code=404, detail="Attendance record not found.")
        cid = db.insert(
            "attendance_corrections",
            {
                "attendance_record_id": rec["id"],
                "requested_by": user["id"],
                "previous_status": rec["status"],
                "requested_status": payload.requested_status,
                "reason": payload.reason,
                "approval_status": "PENDING",
                "reviewed_by": None,
                "reviewed_at": None,
                "created_at": utc_now(),
            },
        )
        log_audit(db, user["id"], user["role"], "REQUEST_ATTENDANCE_CORRECTION", "attendance_correction", str(cid))
    return {"correction_id": cid, "status": "PENDING"}


@router.post("/corrections/{correction_id}/review")
def review_attendance_correction(
    correction_id: int,
    payload: AttendanceCorrectionDecision,
    user: dict = Depends(require_roles("HOD", "SUPER_ADMIN")),
):
    with db_session() as db:
        corr = db.find_one("attendance_corrections", {"id": correction_id})
        if not corr:
            raise HTTPException(status_code=404, detail="Correction request not found.")
        now = utc_now()
        db.update_one(
            "attendance_corrections",
            {"id": correction_id},
            {"$set": {"approval_status": payload.decision, "reviewed_by": user["id"], "reviewed_at": now}},
        )
        if payload.decision == "APPROVED":
            db.update_one(
                "attendance_records",
                {"id": corr["attendance_record_id"]},
                {"$set": {"status": corr["requested_status"], "updated_by": user["id"], "updated_at": now}},
            )
        log_audit(db, user["id"], user["role"], f"CORRECTION_{payload.decision}", "attendance_correction", str(correction_id))
    return {"correction_id": correction_id, "status": payload.decision}


@router.get("/student/me")
def get_my_attendance(user: dict = Depends(require_roles("STUDENT"))):
    stu = user.get("student_profile")
    if not stu:
        raise HTTPException(status_code=404, detail="Student profile not found.")
    student_id = stu["id"]
    with db_session() as db:
        warn_t, crit_t, _ = _get_thresholds(db)
        record_rows = db.find(
            "attendance_records",
            {"student_id": student_id},
            projection={"id": 1, "session_id": 1, "status": 1, "remarks": 1},
        )
        record_session_ids = sorted({r["session_id"] for r in record_rows if r.get("session_id") is not None})
        sessions = {
            s["id"]: s
            for s in db.find(
                "attendance_sessions",
                {"id": {"$in": record_session_ids}, "is_released": 1},
                projection={
                    "id": 1,
                    "subject_id": 1,
                    "session_date": 1,
                    "period_number": 1,
                    "topic_covered": 1,
                },
            )
        } if record_session_ids else {}
        subject_ids = sorted({s["subject_id"] for s in sessions.values() if s.get("subject_id") is not None})
        subjects = {
            sub["id"]: sub
            for sub in db.find(
                "subjects",
                {"id": {"$in": subject_ids}},
                projection={"id": 1, "code": 1, "name": 1},
            )
        } if subject_ids else {}

    rows: list[dict] = []
    for r in record_rows:
        s = sessions.get(r.get("session_id"))
        if not s:
            continue
        sub = subjects.get(s.get("subject_id"))
        if not sub:
            continue
        rows.append(
            {
                "id": r["id"],
                "status": r["status"],
                "remarks": r.get("remarks", ""),
                "session_date": s["session_date"],
                "period_number": s["period_number"],
                "topic_covered": s.get("topic_covered", ""),
                "subject_id": sub["id"],
                "subject_code": sub["code"],
                "subject_name": sub["name"],
            }
        )
    rows.sort(key=lambda row: (row["session_date"], row["period_number"]), reverse=True)

    total_conducted = len(rows)
    attended = sum(1 for r in rows if r["status"] in ("PRESENT", "ON_DUTY"))
    on_duty = sum(1 for r in rows if r["status"] == "ON_DUTY")
    absent = total_conducted - attended
    working_days = len({r["session_date"] for r in rows})
    percentage = round((attended / total_conducted) * 100.0, 2) if total_conducted > 0 else 0.0

    # Subject-wise aggregation
    subj_map: dict[int, dict] = {}
    monthly_map: dict[str, dict] = {}
    for r in rows:
        sid = r["subject_id"]
        if sid not in subj_map:
            subj_map[sid] = {"subject_code": r["subject_code"], "subject_name": r["subject_name"], "conducted": 0, "attended": 0, "absent": 0}
        subj_map[sid]["conducted"] += 1
        if r["status"] in ("PRESENT", "ON_DUTY"):
            subj_map[sid]["attended"] += 1
        else:
            subj_map[sid]["absent"] += 1

        ym = r["session_date"][:7]
        if ym not in monthly_map:
            monthly_map[ym] = {"month": ym, "conducted": 0, "attended": 0}
        monthly_map[ym]["conducted"] += 1
        if r["status"] in ("PRESENT", "ON_DUTY"):
            monthly_map[ym]["attended"] += 1

    subject_wise = []
    for item in subj_map.values():
        p = round((item["attended"] / item["conducted"]) * 100.0, 2) if item["conducted"] else 0.0
        subject_wise.append({**item, "percentage": p, "alert": _classify_alert(p, warn_t, crit_t)})

    monthly = []
    for item in sorted(monthly_map.values(), key=lambda x: x["month"]):
        p = round((item["attended"] / item["conducted"]) * 100.0, 2) if item["conducted"] else 0.0
        monthly.append({**item, "percentage": p})

    return {
        "summary": {
            "total_working_days": working_days,
            "classes_conducted": total_conducted,
            "classes_attended": attended,
            "classes_on_duty": on_duty,
            "classes_absent": absent,
            "attendance_percentage": percentage,
            "alert_status": _classify_alert(percentage, warn_t, crit_t) if total_conducted > 0 else "NORMAL",
            "thresholds": {"warning": warn_t, "critical": crit_t},
        },
        "subject_wise": subject_wise,
        "monthly": monthly,
        "history": rows[:100],
    }


def _build_report_rows(db, section_id: Optional[int], subject_id: Optional[int], shortage_only: bool):
    warn_t, crit_t, _ = _get_thresholds(db)

    student_filter: dict = {}
    if section_id is not None:
        student_filter["section_id"] = section_id
    students = db.find(
        "students",
        student_filter,
        projection={"id": 1, "roll_number": 1, "section_id": 1, "user_id": 1},
    )
    student_ids = [s["id"] for s in students]
    user_ids = sorted({s["user_id"] for s in students if s.get("user_id") is not None})
    section_ids = sorted({s["section_id"] for s in students if s.get("section_id") is not None})

    users = {
        u["id"]: u
        for u in db.find(
            "users",
            {"id": {"$in": user_ids}},
            projection={"id": 1, "full_name": 1},
        )
    } if user_ids else {}
    sections = {
        sec["id"]: sec
        for sec in db.find(
            "sections",
            {"id": {"$in": section_ids}},
            projection={"id": 1, "name": 1},
        )
    } if section_ids else {}

    records = db.find(
        "attendance_records",
        {"student_id": {"$in": student_ids}},
        projection={"id": 1, "student_id": 1, "session_id": 1, "status": 1},
    ) if student_ids else []
    record_session_ids = sorted({r["session_id"] for r in records if r.get("session_id") is not None})

    # Replaces the JOIN + WHERE s.subject_id = ? filter: only records whose
    # session belongs to the requested subject are counted.
    matching_session_ids: set = set()
    if subject_id is not None and record_session_ids:
        matching_session_ids = {
            s["id"]
            for s in db.find(
                "attendance_sessions",
                {"id": {"$in": record_session_ids}, "subject_id": subject_id},
                projection={"id": 1},
            )
        }

    counts: dict[int, dict[str, int]] = {sid: {"conducted": 0, "attended": 0} for sid in student_ids}
    for r in records:
        sid = r.get("student_id")
        if sid not in counts:
            continue
        if subject_id is not None and r.get("session_id") not in matching_session_ids:
            continue
        counts[sid]["conducted"] += 1
        if r.get("status") in ("PRESENT", "ON_DUTY"):
            counts[sid]["attended"] += 1

    students.sort(key=lambda s: s.get("roll_number") or "")
    result = []
    for st in students:
        u = users.get(st.get("user_id"))
        if not u:
            continue
        student_counts = counts[st["id"]]
        conducted = int(student_counts["conducted"])
        attended = int(student_counts["attended"])
        # The old WHERE clause on the LEFT JOINed sessions table excluded
        # students with no attendance rows for the requested subject.
        if subject_id is not None and conducted == 0:
            continue
        pct = round((attended / conducted) * 100.0, 2) if conducted > 0 else 0.0
        alert = _classify_alert(pct, warn_t, crit_t) if conducted > 0 else "NORMAL"
        if shortage_only and not (conducted > 0 and pct < warn_t):
            continue
        sec = sections.get(st.get("section_id"))
        result.append({
            "roll_number": st.get("roll_number"),
            "student_name": u.get("full_name"),
            "section": (sec.get("name") if sec else None) or "-",
            "conducted": conducted,
            "attended": attended,
            "absent": conducted - attended,
            "percentage": pct,
            "status": alert,
        })
    return result, warn_t, crit_t


@router.get("/reports")
def get_attendance_reports(
    section_id: Optional[int] = None,
    subject_id: Optional[int] = None,
    shortage_only: bool = False,
    user: dict = Depends(require_roles("FACULTY", "HOD", "SUPER_ADMIN")),
):
    with db_session() as db:
        rows, warn_t, crit_t = _build_report_rows(db, section_id, subject_id, shortage_only)
        total_sessions = db.count("attendance_sessions")
    shortage_count = sum(1 for r in rows if r["status"] in ("WARNING", "CRITICAL"))
    return {
        "total_sessions": total_sessions,
        "thresholds": {"warning": warn_t, "critical": crit_t},
        "summary": {
            "total_students": len(rows),
            "shortage_students": shortage_count,
            "normal_students": len(rows) - shortage_count,
        },
        "students": rows,
    }


@router.get("/reports/export")
def export_attendance_report(
    format: str = "xlsx",
    section_id: Optional[int] = None,
    subject_id: Optional[int] = None,
    shortage_only: bool = False,
    user: dict = Depends(require_roles("HOD", "SUPER_ADMIN")),
):
    with db_session() as db:
        rows, warn_t, crit_t = _build_report_rows(db, section_id, subject_id, shortage_only)

    headers = ["Roll Number", "Student Name", "Section", "Conducted", "Attended", "Absent", "Percentage (%)", "Status"]
    matrix = [
        [r["roll_number"], r["student_name"], r["section"], r["conducted"], r["attended"], r["absent"], r["percentage"], r["status"]]
        for r in rows
    ]
    title = "Attendance Shortage Report" if shortage_only else "Department Attendance Report"
    if format.lower() == "pdf":
        pdf_bytes = generate_pdf_report(
            title,
            f"Thresholds: Warning < {warn_t}% | Critical < {crit_t}%",
            headers,
            matrix or [["-", "No records found", "-", 0, 0, 0, 0, "-"]],
        )
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": 'attachment; filename="vemu_aiml_attendance_report.pdf"'},
        )
    xlsx_bytes = generate_excel_report(
        title,
        headers,
        matrix,
        summary_rows=[["Total Students", len(rows), "Shortage Count", sum(1 for r in rows if r["status"] != "NORMAL")]],
    )
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="vemu_aiml_attendance_report.xlsx"'},
    )


class LeaveOdRequestCreate(BaseModel):
    request_type: str = "ON_DUTY"
    from_date: str = Field(..., min_length=10, max_length=10)
    to_date: str = Field(..., min_length=10, max_length=10)
    reason: str = Field(..., min_length=5, max_length=500)
    proof_url: str = ""


class LeaveOdReview(BaseModel):
    decision: str


@router.post("/leave-od", status_code=201)
def submit_leave_od_request(payload: LeaveOdRequestCreate, user: dict = Depends(require_roles("STUDENT"))):
    if payload.request_type not in ("ON_DUTY", "MEDICAL_LEAVE", "OTHER"):
        raise HTTPException(status_code=422, detail="Invalid request_type.")
    stu = user.get("student_profile")
    with db_session() as db:
        rid = db.insert(
            "leave_od_requests",
            {
                "student_id": stu["id"],
                "request_type": payload.request_type,
                "from_date": payload.from_date,
                "to_date": payload.to_date,
                "reason": payload.reason,
                "proof_url": payload.proof_url,
                "status": "PENDING",
                "reviewed_by": None,
                "reviewed_at": None,
                "created_at": utc_now(),
            },
        )
    return {"id": rid, "status": "PENDING"}


@router.get("/leave-od")
def list_leave_od_requests(user: dict = Depends(require_roles("STUDENT", "FACULTY", "HOD", "SUPER_ADMIN"))):
    with db_session() as db:
        if user["role"] == "STUDENT":
            stu = user.get("student_profile")
            rows = db.find("leave_od_requests", {"student_id": stu["id"]}, sort=[("id", -1)])
        else:
            requests = db.find("leave_od_requests", sort=[("id", -1)])
            student_ids = sorted({lr["student_id"] for lr in requests if lr.get("student_id") is not None})
            students = {
                s["id"]: s
                for s in db.find(
                    "students",
                    {"id": {"$in": student_ids}},
                    projection={"id": 1, "roll_number": 1, "user_id": 1},
                )
            } if student_ids else {}
            user_ids = sorted({s["user_id"] for s in students.values() if s.get("user_id") is not None})
            users = {
                u["id"]: u
                for u in db.find(
                    "users",
                    {"id": {"$in": user_ids}},
                    projection={"id": 1, "full_name": 1},
                )
            } if user_ids else {}
            rows = []
            for lr in requests:
                s = students.get(lr.get("student_id"))
                if not s:
                    continue
                u = users.get(s.get("user_id"))
                if not u:
                    continue
                row = dict(lr)
                row["roll_number"] = s.get("roll_number")
                row["full_name"] = u.get("full_name")
                rows.append(row)
    return {"requests": rows}


@router.post("/leave-od/{req_id}/review")
def review_leave_od_request(
    req_id: int,
    payload: LeaveOdReview,
    user: dict = Depends(require_roles("FACULTY", "HOD", "SUPER_ADMIN")),
):
    if payload.decision not in ("APPROVED", "REJECTED"):
        raise HTTPException(status_code=422, detail="decision must be APPROVED or REJECTED.")
    with db_session() as db:
        req = db.find_one("leave_od_requests", {"id": req_id})
        if not req:
            raise HTTPException(status_code=404, detail="Leave/OD request not found.")
        now = utc_now()
        db.update_one(
            "leave_od_requests",
            {"id": req_id},
            {"$set": {"status": payload.decision, "reviewed_by": user["id"], "reviewed_at": now}},
        )
        updated_records = 0
        if payload.decision == "APPROVED" and req.get("request_type") == "ON_DUTY":
            session_ids = [
                s["id"]
                for s in db.find(
                    "attendance_sessions",
                    {"session_date": {"$gte": req["from_date"], "$lte": req["to_date"]}},
                    projection={"id": 1},
                )
            ]
            if session_ids:
                updated_records = db.update_many(
                    "attendance_records",
                    {"student_id": req["student_id"], "status": "ABSENT", "session_id": {"$in": session_ids}},
                    {
                        "$set": {
                            "status": "ON_DUTY",
                            "remarks": "Approved OD Request",
                            "updated_by": user["id"],
                            "updated_at": now,
                        }
                    },
                )
        log_audit(db, user["id"], user["role"], f"LEAVE_OD_{payload.decision}", "leave_od_request", str(req_id))
    return {"id": req_id, "status": payload.decision, "attendance_records_updated_to_od": updated_records}


@router.post("/alerts/dispatch")
def dispatch_low_attendance_alerts(user: dict = Depends(require_roles("FACULTY", "HOD", "SUPER_ADMIN"))):
    """Create notifications for all students below warning/critical attendance thresholds."""
    with db_session() as db:
        rows, warn_t, crit_t = _build_report_rows(db, None, None, shortage_only=True)
        student_user_ids = {
            s.get("roll_number"): s.get("user_id")
            for s in db.find("students", projection={"id": 1, "roll_number": 1, "user_id": 1})
        }
        dispatched = 0
        for r in rows:
            if r["roll_number"] in student_user_ids:
                db.insert(
                    "notifications",
                    {
                        "user_id": student_user_ids[r["roll_number"]],
                        "target_role": "STUDENT",
                        "title": f"Attendance {r['status']} Alert ({r['percentage']}%)",
                        "message": f"Your attendance is currently {r['percentage']}% ({r['attended']}/{r['conducted']}). Required minimum is {warn_t}%.",
                        "is_read": 0,
                        "created_at": utc_now(),
                    },
                )
                dispatched += 1
        log_audit(db, user["id"], user["role"], "DISPATCH_ATTENDANCE_ALERTS", "notifications", str(dispatched))
    return {"alerts_dispatched": dispatched, "thresholds": {"warning": warn_t, "critical": crit_t}}


class BulkReleaseRequest(BaseModel):
    section_id: Optional[int] = None
    subject_id: Optional[int] = None
    is_released: bool = True


@router.post("/sessions/{session_id}/release")
def release_attendance_session(
    session_id: int,
    is_released: bool = True,
    user: dict = Depends(require_roles("FACULTY", "HOD", "SUPER_ADMIN")),
):
    """Release (or unrelease) an attendance session so students can view it in their logins."""
    with db_session() as db:
        sess = db.find_one("attendance_sessions", {"id": session_id})
        if not sess:
            raise HTTPException(status_code=404, detail="Attendance session not found.")
        if user["role"] == "FACULTY":
            fac = user.get("faculty_profile")
            if not fac or sess["faculty_id"] != fac["id"]:
                raise HTTPException(status_code=403, detail="You can only release your own attendance sessions.")
        db.update_one(
            "attendance_sessions",
            {"id": session_id},
            {"$set": {"is_released": int(is_released), "updated_at": utc_now()}},
        )
        log_audit(db, user["id"], user["role"], "RELEASE_ATTENDANCE_SESSION", "attendance_session", str(session_id), {"is_released": is_released})
    return {"session_id": session_id, "is_released": is_released}


@router.post("/release")
def bulk_release_attendance(
    payload: BulkReleaseRequest,
    user: dict = Depends(require_roles("FACULTY", "HOD", "SUPER_ADMIN")),
):
    """Release attendance sessions for a section/subject so students can view them."""
    with db_session() as db:
        session_filter: dict = {}
        if payload.section_id is not None:
            session_filter["section_id"] = payload.section_id
        if payload.subject_id is not None:
            session_filter["subject_id"] = payload.subject_id
        if user["role"] == "FACULTY" and user.get("faculty_profile"):
            session_filter["faculty_id"] = user["faculty_profile"]["id"]
        updated_sessions = db.update_many(
            "attendance_sessions",
            session_filter,
            {"$set": {"is_released": int(payload.is_released), "updated_at": utc_now()}},
        )
        log_audit(db, user["id"], user["role"], "BULK_RELEASE_ATTENDANCE", "attendance_sessions", str(updated_sessions))
    return {"updated_sessions": updated_sessions, "is_released": payload.is_released}
