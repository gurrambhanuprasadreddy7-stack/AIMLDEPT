"""Extended Academic Workflows: Assignments, Internal Grading, and CO-PO Attainment Reports."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from app.core.auth import require_roles
from app.database.db import db_session, log_audit, utc_now
from app.services.reports import generate_excel_report, generate_pdf_report

router = APIRouter(prefix="/academics-ext", tags=["Assignments & CO-PO Attainment"])


class AssignmentCreate(BaseModel):
    subject_id: Optional[int] = None
    title: str = Field(..., min_length=3)
    description: str = ""
    co_code: str = "CO1"
    po_codes: str = "PO1,PO2"
    max_marks: float = Field(default=10.0, gt=0)
    due_date: str


class AssignmentSubmit(BaseModel):
    submission_text: str = Field(..., min_length=2)


class AssignmentGrade(BaseModel):
    marks_obtained: float = Field(..., ge=0)
    feedback: str = ""


@router.post("/assignments", status_code=201)
def create_assignment(
    payload: AssignmentCreate,
    user: dict = Depends(require_roles("FACULTY", "HOD", "SUPER_ADMIN")),
):
    with db_session() as db:
        aid = db.insert(
            "assignments",
            {
                "subject_id": payload.subject_id,
                "title": payload.title,
                "description": payload.description,
                "co_code": payload.co_code,
                "po_codes": payload.po_codes,
                "max_marks": payload.max_marks,
                "due_date": payload.due_date,
                "created_by": user["id"],
                "created_at": utc_now(),
            },
        )
        log_audit(db, user["id"], user["role"], "CREATE_ASSIGNMENT", "assignment", str(aid))
    return {"id": aid, "co_code": payload.co_code}


@router.get("/assignments")
def list_assignments(user: dict = Depends(require_roles("STUDENT", "FACULTY", "HOD", "SUPER_ADMIN"))):
    with db_session() as db:
        rows = db.find("assignments", sort=[("id", -1)])
        subject_ids = [r["subject_id"] for r in rows if r.get("subject_id") is not None]
        subjects = (
            {
                s["id"]: s
                for s in db.find(
                    "subjects",
                    {"id": {"$in": subject_ids}},
                    projection={"id": 1, "code": 1, "name": 1},
                )
            }
            if subject_ids
            else {}
        )
        for r in rows:
            subject = subjects.get(r.get("subject_id"))
            r["subject_code"] = subject["code"] if subject else None
            r["subject_name"] = subject["name"] if subject else None
        if user["role"] == "STUDENT" and user.get("student_profile"):
            sid = user["student_profile"]["id"]
            subs = {
                s["assignment_id"]: s
                for s in db.find("assignment_submissions", {"student_id": sid})
            }
            for r in rows:
                r["my_submission"] = subs.get(r["id"])
    return {"assignments": rows}


@router.post("/assignments/{assignment_id}/submit", status_code=201)
def submit_assignment(
    assignment_id: int,
    payload: AssignmentSubmit,
    user: dict = Depends(require_roles("STUDENT")),
):
    stu = user.get("student_profile")
    with db_session() as db:
        asgn = db.find_one("assignments", {"id": assignment_id})
        if not asgn:
            raise HTTPException(status_code=404, detail="Assignment not found.")
        now = utc_now()
        existing = db.find_one(
            "assignment_submissions",
            {"assignment_id": assignment_id, "student_id": stu["id"]},
            projection={"id": 1},
        )
        if existing:
            db.update_one(
                "assignment_submissions",
                {"id": existing["id"]},
                {"$set": {"submission_text": payload.submission_text, "submitted_at": now}},
            )
            submission_id = existing["id"]
        else:
            submission_id = db.insert(
                "assignment_submissions",
                {
                    "assignment_id": assignment_id,
                    "student_id": stu["id"],
                    "submission_text": payload.submission_text,
                    "file_path": "",
                    "marks_obtained": None,
                    "feedback": "",
                    "graded_by": None,
                    "submitted_at": now,
                },
            )
    return {"submission_id": submission_id, "status": "SUBMITTED"}


@router.post("/submissions/{submission_id}/grade")
def grade_assignment_submission(
    submission_id: int,
    payload: AssignmentGrade,
    user: dict = Depends(require_roles("FACULTY", "HOD", "SUPER_ADMIN")),
):
    with db_session() as db:
        sub = db.find_one("assignment_submissions", {"id": submission_id})
        if not sub:
            raise HTTPException(status_code=404, detail="Submission not found.")
        db.update_one(
            "assignment_submissions",
            {"id": submission_id},
            {
                "$set": {
                    "marks_obtained": payload.marks_obtained,
                    "feedback": payload.feedback,
                    "graded_by": user["id"],
                }
            },
        )
        log_audit(db, user["id"], user["role"], "GRADE_ASSIGNMENT", "assignment_submission", str(submission_id))
    return {"submission_id": submission_id, "marks_obtained": payload.marks_obtained}


@router.get("/co-po-attainment")
def get_co_po_attainment(user: dict = Depends(require_roles("FACULTY", "HOD", "SUPER_ADMIN"))):
    with db_session() as db:
        assignments = db.find("assignments", sort=[("id", 1)])
        assignment_ids = [a["id"] for a in assignments]
        submissions = (
            db.find("assignment_submissions", {"assignment_id": {"$in": assignment_ids}})
            if assignment_ids
            else []
        )
        subs_by_assignment: dict[int, list[dict]] = {}
        for sub in submissions:
            subs_by_assignment.setdefault(sub["assignment_id"], []).append(sub)

        groups: dict[tuple, dict] = {}
        for asgn in assignments:
            key = (asgn["co_code"], asgn["po_codes"])
            bucket = groups.get(key)
            if bucket is None:
                bucket = {
                    "co_code": asgn["co_code"],
                    "po_codes": asgn["po_codes"],
                    "submissions": 0,
                    "percentage_total": 0.0,
                    "graded": 0,
                }
                groups[key] = bucket
            max_marks = asgn.get("max_marks")
            for sub in subs_by_assignment.get(asgn["id"], []):
                bucket["submissions"] += 1
                marks = sub.get("marks_obtained")
                if marks is not None and max_marks:
                    bucket["percentage_total"] += float(marks) * 100.0 / float(max_marks)
                    bucket["graded"] += 1

        rows = []
        for bucket in groups.values():
            avg = (
                bucket["percentage_total"] / bucket["graded"]
                if bucket["graded"]
                else 0.0
            )
            rows.append(
                {
                    "co_code": bucket["co_code"],
                    "po_codes": bucket["po_codes"],
                    "submissions": bucket["submissions"],
                    "avg_attainment_pct": round(float(avg), 2),
                }
            )
        rows.sort(key=lambda r: r["co_code"] or "")
    return {"attainment": rows}


@router.get("/co-po-attainment/export")
def export_co_po_attainment(
    format: str = "xlsx",
    user: dict = Depends(require_roles("HOD", "SUPER_ADMIN")),
):
    data = get_co_po_attainment(user)["attainment"]
    headers = ["Course Outcome", "Mapped POs", "Graded Submissions", "Avg Attainment (%)"]
    matrix = [[r["co_code"], r["po_codes"], r["submissions"], r["avg_attainment_pct"]] for r in data]
    if format.lower() == "pdf":
        pdf_bytes = generate_pdf_report("CO-PO Attainment Report", "NBA / NAAC Outcomes Summary", headers, matrix or [["-", "-", 0, 0]])
        return Response(content=pdf_bytes, media_type="application/pdf", headers={"Content-Disposition": 'attachment; filename="vemu_aiml_co_po_attainment.pdf"'})
    xlsx_bytes = generate_excel_report("CO-PO Attainment Report", headers, matrix)
    return Response(content=xlsx_bytes, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": 'attachment; filename="vemu_aiml_co_po_attainment.xlsx"'})


import re
import secrets
from pathlib import Path
from fastapi import File, Form, UploadFile
from fastapi.responses import FileResponse
from app.core.config import settings
from app.core.uploads import read_upload_validated


@router.get("/year-materials")
def list_year_timetables_and_syllabi(
    year_of_study: Optional[int] = None,
    category: Optional[str] = None,
    user: dict = Depends(require_roles("STUDENT", "FACULTY", "HOD", "PLACEMENT_COORDINATOR", "SUPER_ADMIN")),
):
    """Portal-only 4-year B.Tech Timetable & Syllabus listing (hidden from public website)."""
    with db_session() as db:
        conditions: list[dict] = [
            {"is_portal_only": 1},
            {"category": {"$in": ["Timetable", "Syllabus"]}},
        ]
        if year_of_study is not None:
            conditions.append({"year_of_study": year_of_study})
        if category:
            conditions.append({"category": category})
        docs = db.find(
            "academic_documents",
            {"$and": conditions},
            projection={
                "id": 1,
                "title": 1,
                "category": 1,
                "year_of_study": 1,
                "subject_code": 1,
                "description": 1,
                "file_name": 1,
                "created_at": 1,
                "uploaded_by": 1,
            },
            sort=[("year_of_study", 1), ("category", 1), ("id", -1)],
        )
        uploader_ids = [d["uploaded_by"] for d in docs if d.get("uploaded_by") is not None]
        uploaders = (
            {
                u["id"]: u.get("full_name")
                for u in db.find(
                    "users",
                    {"id": {"$in": uploader_ids}},
                    projection={"id": 1, "full_name": 1},
                )
            }
            if uploader_ids
            else {}
        )
        rows = [
            {
                "id": d["id"],
                "title": d["title"],
                "category": d["category"],
                "year_of_study": d.get("year_of_study"),
                "subject_code": d.get("subject_code"),
                "description": d.get("description"),
                "file_name": d["file_name"],
                "created_at": d.get("created_at"),
                "uploaded_by_name": uploaders.get(d.get("uploaded_by")),
            }
            for d in docs
        ]
    return {"materials": rows}


@router.post("/year-materials", status_code=201)
async def upload_year_material(
    title: str = Form(...),
    category: str = Form(...),
    year_of_study: int = Form(...),
    subject_code: str = Form(default=""),
    description: str = Form(default=""),
    file: UploadFile = File(...),
    user: dict = Depends(require_roles("FACULTY", "HOD", "SUPER_ADMIN")),
):
    if category not in ("Timetable", "Syllabus"):
        raise HTTPException(status_code=422, detail="Category must be Timetable or Syllabus.")
    if year_of_study not in (1, 2, 3, 4):
        raise HTTPException(status_code=422, detail="year_of_study must be 1, 2, 3, or 4.")
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are permitted.")
    content = await read_upload_validated(
        file, allowed={"pdf"}, label="Year material"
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
                "year_of_study": year_of_study,
                "semester_number": None,
                "subject_code": subject_code.strip(),
                "description": description.strip(),
                "file_name": safe_name,
                "file_path": str(dest),
                "uploaded_by": user["id"],
                "is_portal_only": 1,
                "is_published": 1,
                "created_at": utc_now(),
            },
        )
        log_audit(db, user["id"], user["role"], "UPLOAD_YEAR_MATERIAL", "academic_document", str(doc_id), {"year": year_of_study, "category": category})
    return {"id": doc_id, "year_of_study": year_of_study, "category": category, "file_name": safe_name}


@router.put("/year-materials/{doc_id}")
async def update_year_material(
    doc_id: int,
    title: str = Form(...),
    category: str = Form(...),
    year_of_study: int = Form(...),
    description: str = Form(default=""),
    file: UploadFile | None = File(default=None),
    user: dict = Depends(require_roles("FACULTY", "HOD", "SUPER_ADMIN")),
):
    if category not in ("Timetable", "Syllabus") or year_of_study not in (1, 2, 3, 4):
        raise HTTPException(status_code=422, detail="Invalid category or B.Tech year.")
    with db_session() as db:
        existing = db.find_one("academic_documents", {"id": doc_id, "is_portal_only": 1})
        if not existing:
            raise HTTPException(status_code=404, detail="Year material not found.")
        file_name = existing["file_name"]
        file_path = existing["file_path"]
        if file is not None and file.filename:
            if not file.filename.lower().endswith(".pdf"):
                raise HTTPException(status_code=400, detail="Only PDF files are permitted.")
            content = await read_upload_validated(
                file, allowed={"pdf"}, label="Year material"
            )
            safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(file.filename).name)
            stored_name = f"{secrets.token_hex(6)}_{safe_name}"
            dest = settings.UPLOAD_DIR / "documents" / stored_name
            dest.write_bytes(content)
            file_name = safe_name
            file_path = str(dest)
        db.update_one(
            "academic_documents",
            {"id": doc_id},
            {
                "$set": {
                    "title": title.strip(),
                    "category": category,
                    "year_of_study": year_of_study,
                    "description": description.strip(),
                    "file_name": file_name,
                    "file_path": file_path,
                }
            },
        )
        log_audit(db, user["id"], user["role"], "UPDATE_YEAR_MATERIAL", "academic_document", str(doc_id))
    return {"id": doc_id, "updated": True}


@router.delete("/year-materials/{doc_id}")
def delete_year_material(
    doc_id: int,
    user: dict = Depends(require_roles("FACULTY", "HOD", "SUPER_ADMIN")),
):
    with db_session() as db:
        existing = db.find_one("academic_documents", {"id": doc_id, "is_portal_only": 1})
        if not existing:
            raise HTTPException(status_code=404, detail="Year material not found.")
        db.delete_one("academic_documents", {"id": doc_id})
        p = Path(existing["file_path"])
        if p.is_file():
            p.unlink(missing_ok=True)
        log_audit(db, user["id"], user["role"], "DELETE_YEAR_MATERIAL", "academic_document", str(doc_id))
    return {"deleted": True}


@router.get("/year-materials/{doc_id}/download")
def download_year_material(
    doc_id: int,
    user: dict = Depends(require_roles("STUDENT", "FACULTY", "HOD", "PLACEMENT_COORDINATOR", "SUPER_ADMIN")),
):
    with db_session() as db:
        doc = db.find_one("academic_documents", {"id": doc_id, "is_portal_only": 1})
    if not doc:
        raise HTTPException(status_code=404, detail="Material not found.")
    file_path = Path(doc["file_path"])
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="PDF file missing on disk.")
    return FileResponse(path=str(file_path), filename=doc["file_name"], media_type="application/pdf")
