"""Student Domain Portal API: complete college-aligned student profile, subjects, timetable, attendance & exam overview."""
from __future__ import annotations

import io

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from app.core.auth import require_roles
from app.database.db import db_session, utc_now

router = APIRouter(prefix="/student", tags=["Student Domain Portal"])


@router.get("/overview")
def get_student_college_overview(user: dict = Depends(require_roles("STUDENT"))):
    stu = user.get("student_profile")
    if not stu:
        raise HTTPException(status_code=404, detail="Student profile not found.")
    student_id = stu["id"]

    with db_session() as db:
        student = db.find_one("students", {"id": student_id})
        details = None
        if student:
            user_row = db.find_one("users", {"id": student.get("user_id")})
            if user_row:
                academic_year = None
                if student.get("academic_year_id") is not None:
                    academic_year = db.find_one(
                        "academic_years", {"id": student["academic_year_id"]}
                    )
                semester = None
                if student.get("semester_id") is not None:
                    semester = db.find_one(
                        "semesters", {"id": student["semester_id"]}
                    )
                section = None
                if student.get("section_id") is not None:
                    section = db.find_one(
                        "sections", {"id": student["section_id"]}
                    )
                mentor = None
                if student.get("mentor_faculty_id") is not None:
                    mentor = db.find_one(
                        "faculty", {"id": student["mentor_faculty_id"]}
                    )

                if section is not None and section.get("name") is not None:
                    section_name = section["name"]
                else:
                    section_name = student.get("section")

                details = {
                    "id": student["id"],
                    "roll_number": student["roll_number"],
                    "department": student["department"],
                    "batch_year": student.get("batch_year"),
                    "cgpa": student.get("cgpa"),
                    "full_name": user_row["full_name"],
                    "email": user_row["email"],
                    "phone": user_row.get("phone"),
                    "academic_year_label": academic_year.get("label") if academic_year else None,
                    "semester_number": semester.get("semester_number") if semester else None,
                    "semester_label": semester.get("label") if semester else None,
                    "section_name": section_name,
                    "mentor_name": mentor.get("name") if mentor else None,
                    "mentor_email": mentor.get("email") if mentor else None,
                    "mentor_designation": mentor.get("designation") if mentor else None,
                }

        enrollments = db.find(
            "enrollments",
            {"student_id": student_id},
            projection={"subject_id": 1},
        )
        subject_ids = [
            enrollment["subject_id"]
            for enrollment in enrollments
            if enrollment.get("subject_id") is not None
        ]
        subjects_by_id: dict[int, dict] = {}
        if subject_ids:
            subjects_by_id = {
                subject["id"]: subject
                for subject in db.find(
                    "subjects",
                    {"id": {"$in": subject_ids}},
                    projection={
                        "id": 1,
                        "code": 1,
                        "name": 1,
                        "credits": 1,
                        "subject_type": 1,
                        "faculty_id": 1,
                    },
                )
            }

        faculty_ids = [
            subject["faculty_id"]
            for subject in subjects_by_id.values()
            if subject.get("faculty_id") is not None
        ]
        faculty_by_id: dict[int, dict] = {}
        if faculty_ids:
            faculty_by_id = {
                faculty["id"]: faculty
                for faculty in db.find(
                    "faculty",
                    {"id": {"$in": faculty_ids}},
                    projection={"id": 1, "name": 1, "email": 1},
                )
            }

        enrolled_subjects = []
        for enrollment in enrollments:
            subject = subjects_by_id.get(enrollment.get("subject_id"))
            if not subject:
                continue
            faculty_row = faculty_by_id.get(subject.get("faculty_id"))
            enrolled_subjects.append(
                {
                    "id": subject["id"],
                    "code": subject["code"],
                    "name": subject["name"],
                    "credits": subject.get("credits"),
                    "subject_type": subject.get("subject_type"),
                    "faculty_name": faculty_row.get("name") if faculty_row else None,
                    "faculty_email": faculty_row.get("email") if faculty_row else None,
                }
            )
        enrolled_subjects.sort(key=lambda row: row["code"])

        timetables_and_calendars = db.find(
            "academic_documents",
            {
                "is_published": 1,
                "category": {
                    "$in": [
                        "Timetable",
                        "Academic Calendar",
                        "Academic Regulations",
                        "Syllabus",
                    ]
                },
            },
            projection={
                "id": 1,
                "title": 1,
                "category": 1,
                "semester_number": 1,
                "subject_code": 1,
                "file_name": 1,
                "created_at": 1,
            },
            sort=[("created_at", -1)],
            limit=10,
        )

        upcoming_exams = db.find(
            "exams",
            {"is_published": 1},
            projection={
                "id": 1,
                "title": 1,
                "exam_mode": 1,
                "question_count": 1,
                "duration_minutes": 1,
                "total_marks": 1,
                "start_time": 1,
                "end_time": 1,
            },
            sort=[("start_time", 1)],
            limit=6,
        )

        notices = db.find(
            "announcements",
            {"audience": {"$in": ["ALL", "STUDENTS"]}},
            projection={
                "id": 1,
                "title": 1,
                "body": 1,
                "audience": 1,
                "is_pinned": 1,
                "created_at": 1,
            },
            sort=[("is_pinned", -1), ("created_at", -1)],
            limit=6,
        )

    return {
        "student": details,
        "enrolled_subjects": enrolled_subjects,
        "college_schedules": timetables_and_calendars,
        "upcoming_exams": upcoming_exams,
        "announcements": notices,
    }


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
    with db_session() as db:
        cid = db.insert(
            "student_certificates",
            {
                "student_id": stu["id"],
                "title": payload.title,
                "issuer": payload.issuer,
                "issue_date": payload.issue_date,
                "credential_url": payload.credential_url,
                "verification_status": "PENDING",
                "verified_by": None,
                "created_at": utc_now(),
            },
        )
    return {"id": cid, "verification_status": "PENDING"}


@router.get("/certificates")
def list_my_certificates(user: dict = Depends(require_roles("STUDENT"))):
    stu = user.get("student_profile")
    with db_session() as db:
        rows = db.find(
            "student_certificates",
            {"student_id": stu["id"]},
            sort=[("id", -1)],
        )
    return {"certificates": rows}


@router.post("/certificates/{cert_id}/verify")
def verify_student_certificate(
    cert_id: int,
    payload: CertificateVerify,
    user: dict = Depends(require_roles("FACULTY", "HOD", "SUPER_ADMIN")),
):
    if payload.status not in ("VERIFIED", "REJECTED"):
        raise HTTPException(status_code=422, detail="status must be VERIFIED or REJECTED.")
    with db_session() as db:
        matched = db.update_one(
            "student_certificates",
            {"id": cert_id},
            {
                "$set": {
                    "verification_status": payload.status,
                    "verified_by": user["id"],
                }
            },
        )
        if matched == 0:
            raise HTTPException(status_code=404, detail="Certificate not found.")
    return {"id": cert_id, "verification_status": payload.status}


@router.get("/resume/pdf")
def download_placement_resume_pdf(user: dict = Depends(require_roles("STUDENT"))):
    """Generate a standardized VEMU AI&ML Placement Resume PDF from verified student records."""
    overview = get_student_college_overview(user)
    s = overview["student"]
    subjects = overview["enrolled_subjects"]
    with db_session() as db:
        certs = db.find(
            "student_certificates",
            {"student_id": s["id"], "verification_status": "VERIFIED"},
            projection={"title": 1, "issuer": 1, "issue_date": 1},
        )
        attempts = db.find(
            "exam_attempts",
            {"student_id": s["id"], "status": "EVALUATED"},
            projection={"percentage": 1},
        )
        best_exam = max(
            (
                float(attempt["percentage"])
                for attempt in attempts
                if attempt.get("percentage") is not None
            ),
            default=0,
        )
        accepted_coding = len(
            db.distinct(
                "coding_submissions",
                "problem_id",
                {
                    "student_id": s["id"],
                    "status": "ACCEPTED",
                    "is_run_only": 0,
                },
            )
        )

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
