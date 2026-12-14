"""Extended Academic Workflows: Assignments, Internal Grading, and CO-PO Attainment Reports."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from app.core.auth import require_roles
from app.database.db import db_session, log_audit, row_to_dict, rows_to_dicts, utc_now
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
    with db_session() as conn:
        cur = conn.execute(
            """
            INSERT INTO assignments (subject_id, title, description, co_code, po_codes, max_marks, due_date, created_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (payload.subject_id, payload.title, payload.description, payload.co_code, payload.po_codes, payload.max_marks, payload.due_date, user["id"]),
        )
        aid = cur.lastrowid
        log_audit(conn, user["id"], user["role"], "CREATE_ASSIGNMENT", "assignment", str(aid))
    return {"id": aid, "co_code": payload.co_code}


@router.get("/assignments")
def list_assignments(user: dict = Depends(require_roles("STUDENT", "FACULTY", "HOD", "SUPER_ADMIN"))):
    with db_session() as conn:
        rows = rows_to_dicts(
            conn.execute(
                """
                SELECT a.*, s.code AS subject_code, s.name AS subject_name
                FROM assignments a
                LEFT JOIN subjects s ON s.id = a.subject_id
                ORDER BY a.id DESC
                """
            ).fetchall()
        )
        if user["role"] == "STUDENT" and user.get("student_profile"):
            sid = user["student_profile"]["id"]
            subs = {
                r["assignment_id"]: r
                for r in rows_to_dicts(
                    conn.execute("SELECT * FROM assignment_submissions WHERE student_id = ?", (sid,)).fetchall()
                )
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
    with db_session() as conn:
        asgn = row_to_dict(conn.execute("SELECT * FROM assignments WHERE id = ?", (assignment_id,)).fetchone())
        if not asgn:
            raise HTTPException(status_code=404, detail="Assignment not found.")
        conn.execute(
            """
            INSERT INTO assignment_submissions (assignment_id, student_id, submission_text, submitted_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(assignment_id, student_id) DO UPDATE SET
              submission_text = excluded.submission_text,
              submitted_at = excluded.submitted_at
            """,
            (assignment_id, stu["id"], payload.submission_text, utc_now()),
        )
        sub = row_to_dict(
            conn.execute("SELECT id FROM assignment_submissions WHERE assignment_id = ? AND student_id = ?", (assignment_id, stu["id"])).fetchone()
        )
    return {"submission_id": sub["id"], "status": "SUBMITTED"}


@router.post("/submissions/{submission_id}/grade")
def grade_assignment_submission(
    submission_id: int,
    payload: AssignmentGrade,
    user: dict = Depends(require_roles("FACULTY", "HOD", "SUPER_ADMIN")),
):
    with db_session() as conn:
        sub = row_to_dict(conn.execute("SELECT * FROM assignment_submissions WHERE id = ?", (submission_id,)).fetchone())
        if not sub:
            raise HTTPException(status_code=404, detail="Submission not found.")
        conn.execute(
            "UPDATE assignment_submissions SET marks_obtained = ?, feedback = ?, graded_by = ? WHERE id = ?",
            (payload.marks_obtained, payload.feedback, user["id"], submission_id),
        )
        log_audit(conn, user["id"], user["role"], "GRADE_ASSIGNMENT", "assignment_submission", str(submission_id))
    return {"submission_id": submission_id, "marks_obtained": payload.marks_obtained}


@router.get("/co-po-attainment")
def get_co_po_attainment(user: dict = Depends(require_roles("FACULTY", "HOD", "SUPER_ADMIN"))):
    with db_session() as conn:
        rows = rows_to_dicts(
            conn.execute(
                """
                SELECT a.co_code, a.po_codes, COUNT(sub.id) AS submissions,
                       COALESCE(AVG(CASE WHEN sub.marks_obtained IS NOT NULL THEN (sub.marks_obtained * 100.0 / a.max_marks) END), 0) AS avg_attainment_pct
                FROM assignments a
                LEFT JOIN assignment_submissions sub ON sub.assignment_id = a.id
                GROUP BY a.co_code, a.po_codes
                ORDER BY a.co_code ASC
                """
            ).fetchall()
        )
    for r in rows:
        r["avg_attainment_pct"] = round(float(r["avg_attainment_pct"]), 2)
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
    with db_session() as conn:
        sql = """
            SELECT ad.id, ad.title, ad.category, ad.year_of_study, ad.subject_code, ad.description,
                   ad.file_name, ad.created_at, u.full_name AS uploaded_by_name
            FROM academic_documents ad
            LEFT JOIN users u ON u.id = ad.uploaded_by
            WHERE ad.is_portal_only = 1 AND ad.category IN ('Timetable', 'Syllabus')
        """
        params: list = []
        if year_of_study is not None:
            sql += " AND ad.year_of_study = ?"
            params.append(year_of_study)
        if category:
            sql += " AND ad.category = ?"
            params.append(category)
        sql += " ORDER BY ad.year_of_study ASC, ad.category ASC, ad.id DESC"
        rows = rows_to_dicts(conn.execute(sql, params).fetchall())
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

    with db_session() as conn:
        cur = conn.execute(
            """
            INSERT INTO academic_documents
              (title, category, year_of_study, subject_code, description, file_name, file_path, uploaded_by, is_portal_only, is_published)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, 1)
            """,
            (title.strip(), category, year_of_study, subject_code.strip(), description.strip(), safe_name, str(dest), user["id"]),
        )
        doc_id = cur.lastrowid
        log_audit(conn, user["id"], user["role"], "UPLOAD_YEAR_MATERIAL", "academic_document", str(doc_id), {"year": year_of_study, "category": category})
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
    with db_session() as conn:
        existing = row_to_dict(conn.execute("SELECT * FROM academic_documents WHERE id = ? AND is_portal_only = 1", (doc_id,)).fetchone())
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
        conn.execute(
            """
            UPDATE academic_documents
            SET title = ?, category = ?, year_of_study = ?, description = ?, file_name = ?, file_path = ?
            WHERE id = ?
            """,
            (title.strip(), category, year_of_study, description.strip(), file_name, file_path, doc_id),
        )
        log_audit(conn, user["id"], user["role"], "UPDATE_YEAR_MATERIAL", "academic_document", str(doc_id))
    return {"id": doc_id, "updated": True}


@router.delete("/year-materials/{doc_id}")
def delete_year_material(
    doc_id: int,
    user: dict = Depends(require_roles("FACULTY", "HOD", "SUPER_ADMIN")),
):
    with db_session() as conn:
        existing = row_to_dict(conn.execute("SELECT * FROM academic_documents WHERE id = ? AND is_portal_only = 1", (doc_id,)).fetchone())
        if not existing:
            raise HTTPException(status_code=404, detail="Year material not found.")
        conn.execute("DELETE FROM academic_documents WHERE id = ?", (doc_id,))
        p = Path(existing["file_path"])
        if p.is_file():
            p.unlink(missing_ok=True)
        log_audit(conn, user["id"], user["role"], "DELETE_YEAR_MATERIAL", "academic_document", str(doc_id))
    return {"deleted": True}


@router.get("/year-materials/{doc_id}/download")
def download_year_material(
    doc_id: int,
    user: dict = Depends(require_roles("STUDENT", "FACULTY", "HOD", "PLACEMENT_COORDINATOR", "SUPER_ADMIN")),
):
    with db_session() as conn:
        doc = row_to_dict(conn.execute("SELECT * FROM academic_documents WHERE id = ? AND is_portal_only = 1", (doc_id,)).fetchone())
    if not doc:
        raise HTTPException(status_code=404, detail="Material not found.")
    file_path = Path(doc["file_path"])
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="PDF file missing on disk.")
    return FileResponse(path=str(file_path), filename=doc["file_name"], media_type="application/pdf")
