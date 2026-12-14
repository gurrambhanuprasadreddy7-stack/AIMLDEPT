"""Student Domain Portal API: complete college-aligned student profile, subjects, timetable, attendance & exam overview."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from app.core.auth import require_roles
from app.database.db import db_session, row_to_dict, rows_to_dicts

router = APIRouter(prefix="/student", tags=["Student Domain Portal"])


@router.get("/overview")
def get_student_college_overview(user: dict = Depends(require_roles("STUDENT"))):
    stu = user.get("student_profile")
    if not stu:
        raise HTTPException(status_code=404, detail="Student profile not found.")
    student_id = stu["id"]

    with db_session() as conn:
        details = row_to_dict(
            conn.execute(
                """
                SELECT s.id, s.roll_number, s.department, s.batch_year, s.cgpa,
                       u.full_name, u.email, u.phone,
                       ay.label AS academic_year_label,
                       sem.semester_number, sem.label AS semester_label,
                       COALESCE(sec.name, s.section) AS section_name,
                       f.name AS mentor_name, f.email AS mentor_email, f.designation AS mentor_designation
                FROM students s
                JOIN users u ON u.id = s.user_id
                LEFT JOIN academic_years ay ON ay.id = s.academic_year_id
                LEFT JOIN semesters sem ON sem.id = s.semester_id
                LEFT JOIN sections sec ON sec.id = s.section_id
                LEFT JOIN faculty f ON f.id = s.mentor_faculty_id
                WHERE s.id = ?
                """,
                (student_id,),
            ).fetchone()
        )

        enrolled_subjects = rows_to_dicts(
            conn.execute(
                """
                SELECT sub.id, sub.code, sub.name, sub.credits, sub.subject_type,
                       f.name AS faculty_name, f.email AS faculty_email
                FROM enrollments e
                JOIN subjects sub ON sub.id = e.subject_id
                LEFT JOIN faculty f ON f.id = sub.faculty_id
                WHERE e.student_id = ?
                ORDER BY sub.code ASC
                """,
                (student_id,),
            ).fetchall()
        )

        timetables_and_calendars = rows_to_dicts(
            conn.execute(
                """
                SELECT id, title, category, semester_number, subject_code, file_name, created_at
                FROM academic_documents
                WHERE is_published = 1 AND category IN ('Timetable', 'Academic Calendar', 'Academic Regulations', 'Syllabus')
                ORDER BY created_at DESC
                LIMIT 10
                """
            ).fetchall()
        )

        upcoming_exams = rows_to_dicts(
            conn.execute(
                """
                SELECT id, title, exam_mode, question_count, duration_minutes, total_marks, start_time, end_time
                FROM exams
                WHERE is_published = 1
                ORDER BY start_time ASC
                LIMIT 6
                """
            ).fetchall()
        )

        notices = rows_to_dicts(
            conn.execute(
                """
                SELECT id, title, body, audience, is_pinned, created_at
                FROM announcements
                WHERE audience IN ('ALL', 'STUDENTS')
                ORDER BY is_pinned DESC, created_at DESC
                LIMIT 6
                """
            ).fetchall()
        )

    return {
        "student": details,
        "enrolled_subjects": enrolled_subjects,
        "college_schedules": timetables_and_calendars,
        "upcoming_exams": upcoming_exams,
        "announcements": notices,
    }


import io
from fastapi import Response
from pydantic import BaseModel, Field
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


class CertificateCreate(BaseModel):
    title: str = Field(..., min_length=2)
    issuer: str = Field(..., min_length=2)
    issue_date: str = ""
    credential_url: str = ""


class CertificateVerify(BaseModel):
    status: str


@router.post("/certificates", status_code=201)
def add_student_certificate(payload: CertificateCreate, user: dict = Depends(require_roles("STUDENT"))):
    stu = user.get("student_profile")
    with db_session() as conn:
        cur = conn.execute(
            "INSERT INTO student_certificates (student_id, title, issuer, issue_date, credential_url) VALUES (?, ?, ?, ?, ?)",
            (stu["id"], payload.title, payload.issuer, payload.issue_date, payload.credential_url),
        )
        cid = cur.lastrowid
    return {"id": cid, "verification_status": "PENDING"}


@router.get("/certificates")
def list_my_certificates(user: dict = Depends(require_roles("STUDENT"))):
    stu = user.get("student_profile")
    with db_session() as conn:
        rows = rows_to_dicts(conn.execute("SELECT * FROM student_certificates WHERE student_id = ? ORDER BY id DESC", (stu["id"],)).fetchall())
    return {"certificates": rows}


@router.post("/certificates/{cert_id}/verify")
def verify_student_certificate(
    cert_id: int,
    payload: CertificateVerify,
    user: dict = Depends(require_roles("FACULTY", "HOD", "SUPER_ADMIN")),
):
    if payload.status not in ("VERIFIED", "REJECTED"):
        raise HTTPException(status_code=422, detail="status must be VERIFIED or REJECTED.")
    with db_session() as conn:
        cur = conn.execute(
            "UPDATE student_certificates SET verification_status = ?, verified_by = ? WHERE id = ?",
            (payload.status, user["id"], cert_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Certificate not found.")
    return {"id": cert_id, "verification_status": payload.status}


@router.get("/resume/pdf")
def download_placement_resume_pdf(user: dict = Depends(require_roles("STUDENT"))):
    """Generate a standardized VEMU AI&ML Placement Resume PDF from verified student records."""
    overview = get_student_college_overview(user)
    s = overview["student"]
    subjects = overview["enrolled_subjects"]
    with db_session() as conn:
        certs = rows_to_dicts(
            conn.execute(
                "SELECT title, issuer, issue_date FROM student_certificates WHERE student_id = ? AND verification_status = 'VERIFIED'",
                (s["id"],),
            ).fetchall()
        )
        best_exam = conn.execute(
            "SELECT COALESCE(MAX(percentage), 0) FROM exam_attempts WHERE student_id = ? AND status = 'EVALUATED'",
            (s["id"],),
        ).fetchone()[0]
        accepted_coding = conn.execute(
            "SELECT COUNT(DISTINCT problem_id) FROM coding_submissions WHERE student_id = ? AND status = 'ACCEPTED' AND is_run_only = 0",
            (s["id"],),
        ).fetchone()[0]

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=40, rightMargin=40, topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()
    elements = [
        Paragraph(f"<b>{s['full_name']}</b>", styles["Title"]),
        Paragraph(f"Roll No: {s['roll_number']} | Email: {s['email']} | Batch: {s.get('batch_year') or '—'}", styles["Normal"]),
        Paragraph(f"VEMU Institute of Technology — B.Tech in {s['department']}", styles["Normal"]),
        Spacer(1, 12),
        Paragraph("<b>Academic Profile</b>", styles["Heading2"]),
        Paragraph(f"Academic Year: {s.get('academic_year_label') or '—'} | {s.get('semester_label') or '—'} ({s.get('section_name') or '—'}) | CGPA: {s.get('cgpa') or '—'}", styles["Normal"]),
        Spacer(1, 10),
        Paragraph("<b>Technical Coursework</b>", styles["Heading2"]),
        Paragraph(", ".join(f"{sub['code']} {sub['name']}" for sub in subjects) or "Core AI&ML Curriculum", styles["Normal"]),
        Spacer(1, 10),
        Paragraph("<b>Placement Assessment &amp; Coding Readiness</b>", styles["Heading2"]),
        Paragraph(f"Best Placement Exam Score: {round(float(best_exam), 2)}% | Coding Problems Solved: {accepted_coding}", styles["Normal"]),
        Spacer(1, 10),
        Paragraph("<b>Verified Certifications</b>", styles["Heading2"]),
    ]
    if certs:
        for c in certs:
            elements.append(Paragraph(f"• {c['title']} — {c['issuer']} ({c['issue_date']})", styles["Normal"]))
    else:
        elements.append(Paragraph("No verified certificates added yet.", styles["Normal"]))

    doc.build(elements)
    return Response(
        content=buf.getvalue(),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{s["roll_number"]}_VEMU_Resume.pdf"'},
    )
