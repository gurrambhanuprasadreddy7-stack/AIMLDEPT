"""Public website endpoints: CMS settings, stats, academics, faculty, labs, research, projects, placements, events, gallery, search, contact."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.core.config import settings
from app.database.db import db_session, row_to_dict, rows_to_dicts, utc_now

router = APIRouter(prefix="/public", tags=["Public Website"])


class ContactEnquiryCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=160)
    phone: str = Field(default="", max_length=30)
    subject: str = Field(..., min_length=3, max_length=200)
    message: str = Field(..., min_length=10, max_length=3000)


def _load_settings_map(conn) -> dict:
    rows = conn.execute("SELECT key, value_json FROM department_settings").fetchall()
    return {r["key"]: json.loads(r["value_json"]) for r in rows}


@router.get("/overview")
def get_department_overview():
    with db_session() as conn:
        cfg = _load_settings_map(conn)
        live_counts = {
            "students_in_db": conn.execute("SELECT COUNT(*) FROM students").fetchone()[0],
            "faculty_in_db": conn.execute("SELECT COUNT(*) FROM faculty WHERE is_published = 1").fetchone()[0],
            "publications_in_db": conn.execute("SELECT COUNT(*) FROM research_publications").fetchone()[0],
            "projects_in_db": conn.execute("SELECT COUNT(*) FROM student_projects").fetchone()[0],
            "events_in_db": conn.execute("SELECT COUNT(*) FROM events").fetchone()[0],
        }
        announcements = rows_to_dicts(
            conn.execute(
                "SELECT id, title, body, audience, is_pinned, created_at FROM announcements WHERE audience IN ('ALL', 'PUBLIC') ORDER BY is_pinned DESC, created_at DESC LIMIT 6"
            ).fetchall()
        )
        upcoming_events = rows_to_dicts(
            conn.execute(
                "SELECT * FROM events WHERE status IN ('UPCOMING', 'ONGOING') ORDER BY event_date ASC LIMIT 4"
            ).fetchall()
        )
    return {
        "settings": cfg,
        "live_counts": live_counts,
        "announcements": announcements,
        "upcoming_events": upcoming_events,
    }


@router.get("/academics")
def get_academics(category: Optional[str] = None, semester: Optional[int] = None, q: Optional[str] = None):
    with db_session() as conn:
        cfg = _load_settings_map(conn)
        sql = "SELECT id, title, category, year_of_study, semester_number, subject_code, description, file_name, created_at FROM academic_documents WHERE is_published = 1 AND is_portal_only = 0"
        params: list = []
        if category:
            sql += " AND category = ?"
            params.append(category)
        if semester is not None:
            sql += " AND semester_number = ?"
            params.append(semester)
        if q:
            sql += " AND (title LIKE ? OR subject_code LIKE ? OR description LIKE ?)"
            like = f"%{q}%"
            params.extend([like, like, like])
        sql += " ORDER BY created_at DESC"
        docs = rows_to_dicts(conn.execute(sql, params).fetchall())
    return {"program": cfg.get("academics_program", {}), "documents": docs}


@router.get("/documents/{doc_id}/download")
def download_academic_document(doc_id: int):
    with db_session() as conn:
        doc = row_to_dict(
            conn.execute("SELECT * FROM academic_documents WHERE id = ? AND is_published = 1 AND is_portal_only = 0", (doc_id,)).fetchone()
        )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    file_path = Path(doc["file_path"])
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="Stored file not found on disk.")
    return FileResponse(path=str(file_path), filename=doc["file_name"], media_type="application/pdf")


@router.get("/faculty")
def list_public_faculty(q: Optional[str] = None):
    with db_session() as conn:
        sql = "SELECT * FROM faculty WHERE is_published = 1"
        params: list = []
        if q:
            sql += " AND (name LIKE ? OR designation LIKE ? OR specialization LIKE ?)"
            like = f"%{q}%"
            params.extend([like, like, like])
        sql += " ORDER BY id ASC"
        rows = rows_to_dicts(conn.execute(sql, params).fetchall())
    for r in rows:
        for field in ("publications_json", "certifications_json", "achievements_json"):
            r[field.replace("_json", "")] = json.loads(r.pop(field, "[]"))
    return {"faculty": rows}


@router.get("/faculty/{faculty_id}")
def get_faculty_profile(faculty_id: int):
    with db_session() as conn:
        row = row_to_dict(
            conn.execute("SELECT * FROM faculty WHERE id = ? AND is_published = 1", (faculty_id,)).fetchone()
        )
    if not row:
        raise HTTPException(status_code=404, detail="Faculty profile not found.")
    for field in ("publications_json", "certifications_json", "achievements_json"):
        row[field.replace("_json", "")] = json.loads(row.pop(field, "[]"))
    return row


@router.get("/laboratories")
def list_laboratories():
    with db_session() as conn:
        rows = rows_to_dicts(conn.execute("SELECT * FROM laboratories ORDER BY id ASC").fetchall())
    for r in rows:
        for field in ("equipment_json", "software_json", "experiments_json", "outcomes_json"):
            r[field.replace("_json", "")] = json.loads(r.pop(field, "[]"))
    return {"laboratories": rows}


@router.get("/laboratories/{slug}")
def get_laboratory(slug: str):
    with db_session() as conn:
        row = row_to_dict(conn.execute("SELECT * FROM laboratories WHERE slug = ?", (slug,)).fetchone())
    if not row:
        raise HTTPException(status_code=404, detail="Laboratory not found.")
    for field in ("equipment_json", "software_json", "experiments_json", "outcomes_json"):
        row[field.replace("_json", "")] = json.loads(row.pop(field, "[]"))
    return row


@router.get("/research")
def list_research(domain: Optional[str] = None):
    domains = [
        "Artificial Intelligence",
        "Machine Learning",
        "Deep Learning",
        "Natural Language Processing",
        "Computer Vision",
        "Data Science",
        "Generative AI",
        "Robotics",
        "Intelligent Automation",
    ]
    with db_session() as conn:
        sql = "SELECT * FROM research_publications"
        params: list = []
        if domain:
            sql += " WHERE domain = ?"
            params.append(domain)
        sql += " ORDER BY year DESC, id DESC"
        pubs = rows_to_dicts(conn.execute(sql, params).fetchall())
    return {"domains": domains, "publications": pubs}


@router.get("/projects")
def list_student_projects():
    with db_session() as conn:
        rows = rows_to_dicts(conn.execute("SELECT * FROM student_projects ORDER BY id DESC").fetchall())
    for r in rows:
        r["technologies"] = json.loads(r.pop("technologies_json", "[]"))
        r["team_members"] = json.loads(r.pop("team_members_json", "[]"))
    return {"projects": rows}


@router.get("/placements")
def list_placements():
    with db_session() as conn:
        records = rows_to_dicts(conn.execute("SELECT * FROM placement_records ORDER BY academic_year DESC, id DESC").fetchall())
    return {
        "records": records,
        "training_tracks": [
            "Quantitative Aptitude & Logical Reasoning",
            "Technical Core (DSA, DBMS, OS, CN, AI&ML)",
            "C, Python & Java Coding Assessments",
            "Mock Technical & HR Interviews",
            "Resume Building & Career Guidance",
        ],
    }


@router.get("/events")
def list_events(status: Optional[str] = None, category: Optional[str] = None):
    with db_session() as conn:
        sql = "SELECT * FROM events WHERE 1=1"
        params: list = []
        if status:
            sql += " AND status = ?"
            params.append(status.upper())
        if category:
            sql += " AND category = ?"
            params.append(category)
        sql += " ORDER BY event_date DESC"
        rows = rows_to_dicts(conn.execute(sql, params).fetchall())
        announcements = rows_to_dicts(
            conn.execute("SELECT * FROM announcements WHERE audience IN ('ALL', 'PUBLIC') ORDER BY is_pinned DESC, created_at DESC").fetchall()
        )
    for r in rows:
        r["photos"] = json.loads(r.pop("photos_json", "[]"))
    return {"events": rows, "announcements": announcements}


@router.get("/gallery")
def list_gallery(category: Optional[str] = None, media_type: Optional[str] = None):
    with db_session() as conn:
        sql = "SELECT * FROM gallery_items WHERE 1=1"
        params: list = []
        if category:
            sql += " AND category = ?"
            params.append(category)
        if media_type:
            sql += " AND media_type = ?"
            params.append(media_type.upper())
        sql += " ORDER BY created_at DESC, id DESC"
        items = rows_to_dicts(conn.execute(sql, params).fetchall())
    return {"items": items}


@router.get("/search")
def global_public_search(q: str = Query(..., min_length=2)):
    like = f"%{q}%"
    with db_session() as conn:
        faculty = rows_to_dicts(
            conn.execute("SELECT id, name, designation FROM faculty WHERE is_published = 1 AND (name LIKE ? OR specialization LIKE ?) LIMIT 5", (like, like)).fetchall()
        )
        labs = rows_to_dicts(
            conn.execute("SELECT slug, name FROM laboratories WHERE name LIKE ? OR introduction LIKE ? LIMIT 5", (like, like)).fetchall()
        )
        docs = rows_to_dicts(
            conn.execute("SELECT id, title, category FROM academic_documents WHERE is_published = 1 AND (title LIKE ? OR subject_code LIKE ?) LIMIT 5", (like, like)).fetchall()
        )
        events = rows_to_dicts(
            conn.execute("SELECT id, title, category, event_date FROM events WHERE title LIKE ? OR description LIKE ? LIMIT 5", (like, like)).fetchall()
        )
    return {"query": q, "faculty": faculty, "laboratories": labs, "documents": docs, "events": events}


@router.post("/contact", status_code=201)
def submit_contact_enquiry(payload: ContactEnquiryCreate):
    with db_session() as conn:
        cur = conn.execute(
            "INSERT INTO contact_enquiries (name, email, phone, subject, message) VALUES (?, ?, ?, ?, ?)",
            (payload.name.strip(), payload.email.strip(), payload.phone.strip(), payload.subject.strip(), payload.message.strip()),
        )
        eid = cur.lastrowid
    return {"id": eid, "message": "Your enquiry has been received by the Department of AI&ML."}


@router.get("/important-announcements")
def list_active_important_announcements():
    """Returns active important announcements whose scheduled end date (expires_at) has not passed."""
    now = utc_now()
    with db_session() as conn:
        rows = rows_to_dicts(
            conn.execute(
                """
                SELECT id, title, body, audience, expires_at, created_at
                FROM announcements
                WHERE is_important = 1
                  AND (expires_at IS NULL OR expires_at = '' OR expires_at >= ?)
                ORDER BY is_pinned DESC, id DESC
                """,
                (now,),
            ).fetchall()
        )
    return {"announcements": rows}
