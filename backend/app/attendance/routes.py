"""Attendance Management System: Faculty marking, Student self-dashboard, HOD/Admin reports & Excel/PDF exports."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from app.core.auth import get_current_user, require_roles
from app.core.config import settings
from app.database.db import db_session, log_audit, row_to_dict, rows_to_dicts, utc_now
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


def _get_thresholds(conn) -> tuple[float, float, int]:
    row = conn.execute("SELECT value_json FROM department_settings WHERE key = 'attendance_thresholds'").fetchone()
    if row:
        cfg = json.loads(row["value_json"])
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
    with db_session() as conn:
        years = rows_to_dicts(conn.execute("SELECT * FROM academic_years ORDER BY id DESC").fetchall())
        semesters = rows_to_dicts(conn.execute("SELECT * FROM semesters ORDER BY semester_number ASC").fetchall())
        sections = rows_to_dicts(conn.execute("SELECT * FROM sections ORDER BY id ASC").fetchall())
        if user["role"] == "FACULTY" and user.get("faculty_profile"):
            subjects = rows_to_dicts(
                conn.execute("SELECT * FROM subjects WHERE faculty_id = ? ORDER BY code ASC", (user["faculty_profile"]["id"],)).fetchall()
            )
        else:
            subjects = rows_to_dicts(conn.execute("SELECT * FROM subjects ORDER BY code ASC").fetchall())
    return {"academic_years": years, "semesters": semesters, "sections": sections, "subjects": subjects}


@router.get("/section-students")
def get_students_for_section(
    section_id: int,
    user: dict = Depends(require_roles("FACULTY", "HOD", "SUPER_ADMIN")),
):
    with db_session() as conn:
        students = rows_to_dicts(
            conn.execute(
                """
                SELECT s.id, s.roll_number, u.full_name, u.email
                FROM students s
                JOIN users u ON u.id = s.user_id
                WHERE s.section_id = ? AND u.is_active = 1
                ORDER BY s.roll_number ASC
                """,
                (section_id,),
            ).fetchall()
        )
    return {"students": students}


@router.post("/sessions", status_code=201)
def create_attendance_session(
    payload: AttendanceSessionCreate,
    user: dict = Depends(require_roles("FACULTY", "HOD", "SUPER_ADMIN")),
):
    with db_session() as conn:
        subject = row_to_dict(conn.execute("SELECT * FROM subjects WHERE id = ?", (payload.subject_id,)).fetchone())
        if not subject:
            raise HTTPException(status_code=404, detail="Subject not found.")

        faculty_id = None
        if user["role"] == "FACULTY":
            fac = user.get("faculty_profile")
            if not fac or (subject["faculty_id"] and subject["faculty_id"] != fac["id"]):
                raise HTTPException(status_code=403, detail="You are not assigned to this subject.")
            faculty_id = fac["id"]
        else:
            faculty_id = subject["faculty_id"]
            if not faculty_id:
                fac_row = conn.execute("SELECT id FROM faculty ORDER BY id ASC LIMIT 1").fetchone()
                if not fac_row:
                    raise HTTPException(status_code=400, detail="No faculty profile linked to this subject.")
                faculty_id = fac_row["id"]

        dup = conn.execute(
            "SELECT id FROM attendance_sessions WHERE section_id = ? AND subject_id = ? AND session_date = ? AND period_number = ?",
            (payload.section_id, payload.subject_id, payload.session_date, payload.period_number),
        ).fetchone()
        if dup:
            raise HTTPException(
                status_code=409,
                detail="Attendance session already exists for this section, subject, date, and period.",
            )

        now = utc_now()
        cur = conn.execute(
            """
            INSERT INTO attendance_sessions
              (academic_year_id, semester_id, section_id, subject_id, faculty_id, session_date, period_number, topic_covered, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.academic_year_id,
                payload.semester_id,
                payload.section_id,
                payload.subject_id,
                faculty_id,
                payload.session_date,
                payload.period_number,
                payload.topic_covered,
                now,
                now,
            ),
        )
        session_id = cur.lastrowid

        for rec in payload.records:
            conn.execute(
                """
                INSERT INTO attendance_records (session_id, student_id, status, remarks, updated_by, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (session_id, rec.student_id, rec.status, rec.remarks, user["id"], now),
            )

        log_audit(
            conn,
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
    with db_session() as conn:
        sess = row_to_dict(conn.execute("SELECT * FROM attendance_sessions WHERE id = ?", (session_id,)).fetchone())
        if not sess:
            raise HTTPException(status_code=404, detail="Attendance session not found.")

        _, _, edit_window_hours = _get_thresholds(conn)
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
            conn.execute(
                """
                UPDATE attendance_records SET status = ?, remarks = ?, updated_by = ?, updated_at = ?
                WHERE session_id = ? AND student_id = ?
                """,
                (rec.status, rec.remarks, user["id"], now, session_id, rec.student_id),
            )
        conn.execute("UPDATE attendance_sessions SET updated_at = ? WHERE id = ?", (now, session_id))
        log_audit(conn, user["id"], user["role"], "UPDATE_ATTENDANCE", "attendance_session", str(session_id), {"updated_count": len(records)})
    return {"message": "Attendance session updated."}


@router.post("/corrections", status_code=201)
def request_attendance_correction(
    payload: AttendanceCorrectionCreate,
    user: dict = Depends(require_roles("FACULTY", "HOD", "SUPER_ADMIN")),
):
    with db_session() as conn:
        rec = row_to_dict(conn.execute("SELECT * FROM attendance_records WHERE id = ?", (payload.attendance_record_id,)).fetchone())
        if not rec:
            raise HTTPException(status_code=404, detail="Attendance record not found.")
        cur = conn.execute(
            """
            INSERT INTO attendance_corrections (attendance_record_id, requested_by, previous_status, requested_status, reason, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (rec["id"], user["id"], rec["status"], payload.requested_status, payload.reason, utc_now()),
        )
        cid = cur.lastrowid
        log_audit(conn, user["id"], user["role"], "REQUEST_ATTENDANCE_CORRECTION", "attendance_correction", str(cid))
    return {"correction_id": cid, "status": "PENDING"}


@router.post("/corrections/{correction_id}/review")
def review_attendance_correction(
    correction_id: int,
    payload: AttendanceCorrectionDecision,
    user: dict = Depends(require_roles("HOD", "SUPER_ADMIN")),
):
    with db_session() as conn:
        corr = row_to_dict(conn.execute("SELECT * FROM attendance_corrections WHERE id = ?", (correction_id,)).fetchone())
        if not corr:
            raise HTTPException(status_code=404, detail="Correction request not found.")
        now = utc_now()
        conn.execute(
            "UPDATE attendance_corrections SET approval_status = ?, reviewed_by = ?, reviewed_at = ? WHERE id = ?",
            (payload.decision, user["id"], now, correction_id),
        )
        if payload.decision == "APPROVED":
            conn.execute(
                "UPDATE attendance_records SET status = ?, updated_by = ?, updated_at = ? WHERE id = ?",
                (corr["requested_status"], user["id"], now, corr["attendance_record_id"]),
            )
        log_audit(conn, user["id"], user["role"], f"CORRECTION_{payload.decision}", "attendance_correction", str(correction_id))
    return {"correction_id": correction_id, "status": payload.decision}


@router.get("/student/me")
def get_my_attendance(user: dict = Depends(require_roles("STUDENT"))):
    stu = user.get("student_profile")
    if not stu:
        raise HTTPException(status_code=404, detail="Student profile not found.")
    student_id = stu["id"]
    with db_session() as conn:
        warn_t, crit_t, _ = _get_thresholds(conn)
        rows = rows_to_dicts(
            conn.execute(
                """
                SELECT ar.id, ar.status, ar.remarks, s.session_date, s.period_number, s.topic_covered,
                       sub.id AS subject_id, sub.code AS subject_code, sub.name AS subject_name
                FROM attendance_records ar
                JOIN attendance_sessions s ON s.id = ar.session_id
                JOIN subjects sub ON sub.id = s.subject_id
                WHERE ar.student_id = ? AND s.is_released = 1
                ORDER BY s.session_date DESC, s.period_number DESC
                """,
                (student_id,),
            ).fetchall()
        )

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


def _build_report_rows(conn, section_id: Optional[int], subject_id: Optional[int], shortage_only: bool):
    warn_t, crit_t, _ = _get_thresholds(conn)
    sql = """
        SELECT st.roll_number, u.full_name, sec.name AS section_name,
               COUNT(ar.id) AS conducted,
               SUM(CASE WHEN ar.status IN ('PRESENT', 'ON_DUTY') THEN 1 ELSE 0 END) AS attended
        FROM students st
        JOIN users u ON u.id = st.user_id
        LEFT JOIN sections sec ON sec.id = st.section_id
        LEFT JOIN attendance_records ar ON ar.student_id = st.id
        LEFT JOIN attendance_sessions s ON s.id = ar.session_id
        WHERE 1=1
    """
    params: list = []
    if section_id is not None:
        sql += " AND st.section_id = ?"
        params.append(section_id)
    if subject_id is not None:
        sql += " AND s.subject_id = ?"
        params.append(subject_id)
    sql += " GROUP BY st.id ORDER BY st.roll_number ASC"
    raw = rows_to_dicts(conn.execute(sql, params).fetchall())
    result = []
    for r in raw:
        conducted = int(r["conducted"] or 0)
        attended = int(r["attended"] or 0)
        pct = round((attended / conducted) * 100.0, 2) if conducted > 0 else 0.0
        alert = _classify_alert(pct, warn_t, crit_t) if conducted > 0 else "NORMAL"
        if shortage_only and not (conducted > 0 and pct < warn_t):
            continue
        result.append({
            "roll_number": r["roll_number"],
            "student_name": r["full_name"],
            "section": r["section_name"] or "-",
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
    with db_session() as conn:
        rows, warn_t, crit_t = _build_report_rows(conn, section_id, subject_id, shortage_only)
        total_sessions = conn.execute("SELECT COUNT(*) FROM attendance_sessions").fetchone()[0]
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
    with db_session() as conn:
        rows, warn_t, crit_t = _build_report_rows(conn, section_id, subject_id, shortage_only)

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
    with db_session() as conn:
        cur = conn.execute(
            """
            INSERT INTO leave_od_requests (student_id, request_type, from_date, to_date, reason, proof_url)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (stu["id"], payload.request_type, payload.from_date, payload.to_date, payload.reason, payload.proof_url),
        )
        rid = cur.lastrowid
    return {"id": rid, "status": "PENDING"}


@router.get("/leave-od")
def list_leave_od_requests(user: dict = Depends(require_roles("STUDENT", "FACULTY", "HOD", "SUPER_ADMIN"))):
    with db_session() as conn:
        if user["role"] == "STUDENT":
            stu = user.get("student_profile")
            rows = rows_to_dicts(conn.execute("SELECT * FROM leave_od_requests WHERE student_id = ? ORDER BY id DESC", (stu["id"],)).fetchall())
        else:
            rows = rows_to_dicts(
                conn.execute(
                    """
                    SELECT lr.*, s.roll_number, u.full_name
                    FROM leave_od_requests lr
                    JOIN students s ON s.id = lr.student_id
                    JOIN users u ON u.id = s.user_id
                    ORDER BY lr.id DESC
                    """
                ).fetchall()
            )
    return {"requests": rows}


@router.post("/leave-od/{req_id}/review")
def review_leave_od_request(
    req_id: int,
    payload: LeaveOdReview,
    user: dict = Depends(require_roles("FACULTY", "HOD", "SUPER_ADMIN")),
):
    if payload.decision not in ("APPROVED", "REJECTED"):
        raise HTTPException(status_code=422, detail="decision must be APPROVED or REJECTED.")
    with db_session() as conn:
        req = row_to_dict(conn.execute("SELECT * FROM leave_od_requests WHERE id = ?", (req_id,)).fetchone())
        if not req:
            raise HTTPException(status_code=404, detail="Leave/OD request not found.")
        now = utc_now()
        conn.execute(
            "UPDATE leave_od_requests SET status = ?, reviewed_by = ?, reviewed_at = ? WHERE id = ?",
            (payload.decision, user["id"], now, req_id),
        )
        updated_records = 0
        if payload.decision == "APPROVED" and req["request_type"] == "ON_DUTY":
            cur = conn.execute(
                """
                UPDATE attendance_records
                SET status = 'ON_DUTY', remarks = 'Approved OD Request', updated_by = ?, updated_at = ?
                WHERE student_id = ? AND status = 'ABSENT' AND session_id IN (
                    SELECT id FROM attendance_sessions WHERE session_date BETWEEN ? AND ?
                )
                """,
                (user["id"], now, req["student_id"], req["from_date"], req["to_date"]),
            )
            updated_records = cur.rowcount
        log_audit(conn, user["id"], user["role"], f"LEAVE_OD_{payload.decision}", "leave_od_request", str(req_id))
    return {"id": req_id, "status": payload.decision, "attendance_records_updated_to_od": updated_records}


@router.post("/alerts/dispatch")
def dispatch_low_attendance_alerts(user: dict = Depends(require_roles("FACULTY", "HOD", "SUPER_ADMIN"))):
    """Create notifications for all students below warning/critical attendance thresholds."""
    with db_session() as conn:
        rows, warn_t, crit_t = _build_report_rows(conn, None, None, shortage_only=True)
        dispatched = 0
        for r in rows:
            stu = conn.execute("SELECT user_id FROM students WHERE roll_number = ?", (r["roll_number"],)).fetchone()
            if stu:
                conn.execute(
                    "INSERT INTO notifications (user_id, target_role, title, message) VALUES (?, 'STUDENT', ?, ?)",
                    (
                        stu["user_id"],
                        f"Attendance {r['status']} Alert ({r['percentage']}%)",
                        f"Your attendance is currently {r['percentage']}% ({r['attended']}/{r['conducted']}). Required minimum is {warn_t}%.",
                    ),
                )
                dispatched += 1
        log_audit(conn, user["id"], user["role"], "DISPATCH_ATTENDANCE_ALERTS", "notifications", str(dispatched))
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
    with db_session() as conn:
        sess = row_to_dict(conn.execute("SELECT * FROM attendance_sessions WHERE id = ?", (session_id,)).fetchone())
        if not sess:
            raise HTTPException(status_code=404, detail="Attendance session not found.")
        if user["role"] == "FACULTY":
            fac = user.get("faculty_profile")
            if not fac or sess["faculty_id"] != fac["id"]:
                raise HTTPException(status_code=403, detail="You can only release your own attendance sessions.")
        conn.execute(
            "UPDATE attendance_sessions SET is_released = ?, updated_at = ? WHERE id = ?",
            (int(is_released), utc_now(), session_id),
        )
        log_audit(conn, user["id"], user["role"], "RELEASE_ATTENDANCE_SESSION", "attendance_session", str(session_id), {"is_released": is_released})
    return {"session_id": session_id, "is_released": is_released}


@router.post("/release")
def bulk_release_attendance(
    payload: BulkReleaseRequest,
    user: dict = Depends(require_roles("FACULTY", "HOD", "SUPER_ADMIN")),
):
    """Release attendance sessions for a section/subject so students can view them."""
    with db_session() as conn:
        sql = "UPDATE attendance_sessions SET is_released = ?, updated_at = ? WHERE 1=1"
        params: list = [int(payload.is_released), utc_now()]
        if payload.section_id is not None:
            sql += " AND section_id = ?"
            params.append(payload.section_id)
        if payload.subject_id is not None:
            sql += " AND subject_id = ?"
            params.append(payload.subject_id)
        if user["role"] == "FACULTY" and user.get("faculty_profile"):
            sql += " AND faculty_id = ?"
            params.append(user["faculty_profile"]["id"])
        cur = conn.execute(sql, params)
        log_audit(conn, user["id"], user["role"], "BULK_RELEASE_ATTENDANCE", "attendance_sessions", str(cur.rowcount))
    return {"updated_sessions": cur.rowcount, "is_released": payload.is_released}
