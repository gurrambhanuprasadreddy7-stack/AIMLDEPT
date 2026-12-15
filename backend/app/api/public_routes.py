"""Public website endpoints: CMS settings, stats, academics, faculty, labs, research, projects, placements, events, gallery, search, contact."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.database.db import contains, db_session, utc_now

router = APIRouter(prefix="/public", tags=["Public Website"])


class ContactEnquiryCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=160)
    phone: str = Field(default="", max_length=30)
    subject: str = Field(..., min_length=3, max_length=200)
    message: str = Field(..., min_length=10, max_length=3000)


def _load_settings_map(db) -> dict:
    rows = db.find(
        "department_settings",
        projection={"key": 1, "value_json": 1},
    )
    return {r["key"]: r["value_json"] for r in rows}


@router.get("/overview")
def get_department_overview():
    with db_session() as db:
        cfg = _load_settings_map(db)
        live_counts = {
            "students_in_db": db.count("students"),
            "faculty_in_db": db.count("faculty", {"is_published": 1}),
            "publications_in_db": db.count("research_publications"),
            "projects_in_db": db.count("student_projects"),
            "events_in_db": db.count("events"),
        }
        announcements = db.find(
            "announcements",
            {"audience": {"$in": ["ALL", "PUBLIC"]}},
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
        upcoming_events = db.find(
            "events",
            {"status": {"$in": ["UPCOMING", "ONGOING"]}},
            sort=[("event_date", 1)],
            limit=4,
        )
    return {
        "settings": cfg,
        "live_counts": live_counts,
        "announcements": announcements,
        "upcoming_events": upcoming_events,
    }


@router.get("/academics")
def get_academics(category: Optional[str] = None, semester: Optional[int] = None, q: Optional[str] = None):
    with db_session() as db:
        cfg = _load_settings_map(db)
        query: dict = {"is_published": 1, "is_portal_only": 0}
        if category:
            query["category"] = category
        if semester is not None:
            query["semester_number"] = semester
        if q:
            query["$or"] = [
                {"title": contains(q)},
                {"subject_code": contains(q)},
                {"description": contains(q)},
            ]
        docs = db.find(
            "academic_documents",
            query,
            projection={
                "id": 1,
                "title": 1,
                "category": 1,
                "year_of_study": 1,
                "semester_number": 1,
                "subject_code": 1,
                "description": 1,
                "file_name": 1,
                "created_at": 1,
            },
            sort=[("created_at", -1)],
        )
    return {"program": cfg.get("academics_program", {}), "documents": docs}


@router.get("/documents/{doc_id}/download")
def download_academic_document(doc_id: int):
    with db_session() as db:
        doc = db.find_one(
            "academic_documents",
            {"id": doc_id, "is_published": 1, "is_portal_only": 0},
        )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    file_path = Path(doc["file_path"])
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="Stored file not found on disk.")
    return FileResponse(path=str(file_path), filename=doc["file_name"], media_type="application/pdf")


@router.get("/faculty")
def list_public_faculty(q: Optional[str] = None):
    with db_session() as db:
        query: dict = {"is_published": 1}
        if q:
            query["$or"] = [
                {"name": contains(q)},
                {"designation": contains(q)},
                {"specialization": contains(q)},
            ]
        rows = db.find("faculty", query, sort=[("id", 1)])
    for r in rows:
        for field in ("publications_json", "certifications_json", "achievements_json"):
            r[field.replace("_json", "")] = r.pop(field, [])
    return {"faculty": rows}


@router.get("/faculty/{faculty_id}")
def get_faculty_profile(faculty_id: int):
    with db_session() as db:
        row = db.find_one("faculty", {"id": faculty_id, "is_published": 1})
    if not row:
        raise HTTPException(status_code=404, detail="Faculty profile not found.")
    for field in ("publications_json", "certifications_json", "achievements_json"):
        row[field.replace("_json", "")] = row.pop(field, [])
    return row


@router.get("/laboratories")
def list_laboratories():
    with db_session() as db:
        rows = db.find("laboratories", sort=[("id", 1)])
    for r in rows:
        for field in ("equipment_json", "software_json", "experiments_json", "outcomes_json"):
            r[field.replace("_json", "")] = r.pop(field, [])
    return {"laboratories": rows}


@router.get("/laboratories/{slug}")
def get_laboratory(slug: str):
    with db_session() as db:
        row = db.find_one("laboratories", {"slug": slug})
    if not row:
        raise HTTPException(status_code=404, detail="Laboratory not found.")
    for field in ("equipment_json", "software_json", "experiments_json", "outcomes_json"):
        row[field.replace("_json", "")] = row.pop(field, [])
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
    with db_session() as db:
        query: dict = {}
        if domain:
            query["domain"] = domain
        pubs = db.find("research_publications", query, sort=[("year", -1), ("id", -1)])
    return {"domains": domains, "publications": pubs}


@router.get("/projects")
def list_student_projects():
    with db_session() as db:
        rows = db.find("student_projects", sort=[("id", -1)])
    for r in rows:
        r["technologies"] = r.pop("technologies_json", [])
        r["team_members"] = r.pop("team_members_json", [])
    return {"projects": rows}


@router.get("/placements")
def list_placements():
    with db_session() as db:
        records = db.find(
            "placement_records",
            sort=[("academic_year", -1), ("id", -1)],
        )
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
    with db_session() as db:
        query: dict = {}
        if status:
            query["status"] = status.upper()
        if category:
            query["category"] = category
        rows = db.find("events", query, sort=[("event_date", -1)])
        announcements = db.find(
            "announcements",
            {"audience": {"$in": ["ALL", "PUBLIC"]}},
            sort=[("is_pinned", -1), ("created_at", -1)],
        )
    for r in rows:
        r["photos"] = r.pop("photos_json", [])
    return {"events": rows, "announcements": announcements}


@router.get("/gallery")
def list_gallery(category: Optional[str] = None, media_type: Optional[str] = None):
    with db_session() as db:
        query: dict = {}
        if category:
            query["category"] = category
        if media_type:
            query["media_type"] = media_type.upper()
        items = db.find(
            "gallery_items",
            query,
            sort=[("created_at", -1), ("id", -1)],
        )
    return {"items": items}


@router.get("/search")
def global_public_search(q: str = Query(..., min_length=2)):
    with db_session() as db:
        faculty = db.find(
            "faculty",
            {
                "is_published": 1,
                "$or": [{"name": contains(q)}, {"specialization": contains(q)}],
            },
            projection={"id": 1, "name": 1, "designation": 1},
            limit=5,
        )
        labs = db.find(
            "laboratories",
            {"$or": [{"name": contains(q)}, {"introduction": contains(q)}]},
            projection={"slug": 1, "name": 1},
            limit=5,
        )
        docs = db.find(
            "academic_documents",
            {
                "is_published": 1,
                "$or": [{"title": contains(q)}, {"subject_code": contains(q)}],
            },
            projection={"id": 1, "title": 1, "category": 1},
            limit=5,
        )
        events = db.find(
            "events",
            {"$or": [{"title": contains(q)}, {"description": contains(q)}]},
            projection={"id": 1, "title": 1, "category": 1, "event_date": 1},
            limit=5,
        )
    return {"query": q, "faculty": faculty, "laboratories": labs, "documents": docs, "events": events}


@router.post("/contact", status_code=201)
def submit_contact_enquiry(payload: ContactEnquiryCreate):
    with db_session() as db:
        eid = db.insert(
            "contact_enquiries",
            {
                "name": payload.name.strip(),
                "email": payload.email.strip(),
                "phone": payload.phone.strip(),
                "subject": payload.subject.strip(),
                "message": payload.message.strip(),
                "status": "NEW",
                "created_at": utc_now(),
            },
        )
    return {"id": eid, "message": "Your enquiry has been received by the Department of AI&ML."}


@router.get("/important-announcements")
def list_active_important_announcements():
    """Returns active important announcements whose scheduled end date (expires_at) has not passed."""
    now = utc_now()
    with db_session() as db:
        rows = db.find(
            "announcements",
            {"is_important": 1},
            projection={
                "id": 1,
                "title": 1,
                "body": 1,
                "audience": 1,
                "expires_at": 1,
                "created_at": 1,
            },
            sort=[("is_pinned", -1), ("id", -1)],
        )
    rows = [
        row
        for row in rows
        if row.get("expires_at") in (None, "") or row["expires_at"] >= now
    ]
    return {"announcements": rows}
