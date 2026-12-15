"""MongoDB data-access layer for the VEMU AI&ML platform.

The application stores one MongoDB collection per entity and keeps the numeric
``id`` field exposed by the HTTP API. IDs are allocated from an atomic
``counters`` collection so the React frontend and existing links keep working
unchanged.

JSON-shaped fields (``*_json``) are stored as native MongoDB arrays/objects.
Dates and audit stamps remain ISO-8601 UTC strings.
"""
from __future__ import annotations

import os
import re
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Generator, Iterable, Optional

from pymongo import ASCENDING, DESCENDING, MongoClient, ReturnDocument
from pymongo.database import Database as PyMongoDatabase
from pymongo.errors import DuplicateKeyError, PyMongoError  # noqa: F401  (re-exported)

from app.core.config import settings


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def contains(text: str) -> dict[str, str]:
    """Case-insensitive substring filter helper."""
    return {"$regex": re.escape(text), "$options": "i"}


# ---------------------------------------------------------------------------
# Client management
# ---------------------------------------------------------------------------
_client: Optional[MongoClient] = None


def _create_client() -> MongoClient:
    """Create the shared PyMongo client.

    ``USE_MONGOMOCK=1`` is honoured by the automated test suite so it can run
    without a MongoDB server. Production always uses a real MongoClient.
    """
    if os.getenv("USE_MONGOMOCK", "").strip().lower() in {"1", "true", "yes", "on"}:
        import mongomock  # type: ignore[import-not-found]

        return mongomock.MongoClient()  # type: ignore[return-value]

    return MongoClient(
        settings.MONGODB_URI,
        serverSelectionTimeoutMS=settings.MONGODB_SERVER_SELECTION_TIMEOUT_MS,
        connectTimeoutMS=settings.MONGODB_SERVER_SELECTION_TIMEOUT_MS,
        socketTimeoutMS=30000,
        maxPoolSize=50,
        retryWrites=True,
        uuidRepresentation="standard",
    )


def get_client() -> MongoClient:
    global _client
    if _client is None:
        _client = _create_client()
    return _client


def get_database(name: Optional[str] = None) -> PyMongoDatabase:
    return get_client()[name or settings.MONGODB_DB]


def close_client() -> None:
    """Close and forget the shared client (used by tests and shutdown)."""
    global _client
    if _client is not None:
        try:
            _client.close()
        finally:
            _client = None


# ---------------------------------------------------------------------------
# Database helper
# ---------------------------------------------------------------------------
class Database:
    """Small, explicit wrapper around PyMongo used by every module.

    Inserts return the new integer id, updates return the number of *matched*
    documents, and deletes return the deleted count.
    """

    def __init__(self, database: PyMongoDatabase) -> None:
        self.database = database

    # -- collections ------------------------------------------------------
    def collection(self, name: str):
        return self.database[name]

    def next_id(self, name: str) -> int:
        counter = self.database["counters"].find_one_and_update(
            {"_id": f"id:{name}"},
            {"$inc": {"seq": 1}},
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return int(counter["seq"])

    # -- inserts ----------------------------------------------------------
    def insert(self, name: str, document: dict[str, Any]) -> int:
        doc = dict(document)
        if "id" not in doc:
            doc["id"] = self.next_id(name)
        self.database[name].insert_one(doc)
        return int(doc.get("id", 0))

    def insert_many(self, name: str, documents: Iterable[dict[str, Any]]) -> list[int]:
        docs: list[dict[str, Any]] = []
        ids: list[int] = []
        for document in documents:
            doc = dict(document)
            if "id" not in doc:
                doc["id"] = self.next_id(name)
            docs.append(doc)
            ids.append(int(doc.get("id", 0)))
        if docs:
            self.database[name].insert_many(docs, ordered=True)
        return ids

    def upsert(self, name: str, filter: dict[str, Any], document: dict[str, Any]) -> int:
        """Insert the document when the filter matches nothing, else update it.

        The returned id is the existing/new row id. ``document`` itself must not
        contain Mongo operators.
        """
        existing = self.database[name].find_one(filter, {"id": 1})
        if existing:
            self.database[name].update_one({"_id": existing["_id"]}, {"$set": document})
            return int(existing.get("id", 0))

        doc = dict(document)
        if "id" not in doc:
            doc["id"] = self.next_id(name)
        # Re-check with an upsert to avoid a race between find and insert.
        try:
            self.database[name].update_one(
                filter,
                {"$setOnInsert": doc},
                upsert=True,
            )
        except DuplicateKeyError:
            pass
        stored = self.database[name].find_one(filter, {"id": 1})
        return int(stored.get("id", 0)) if stored else int(doc["id"])

    # -- reads ------------------------------------------------------------
    def find_one(
        self,
        name: str,
        filter: Optional[dict[str, Any]] = None,
        *,
        projection: Optional[dict[str, Any]] = None,
        sort: Optional[list[tuple[str, int]]] = None,
    ) -> Optional[dict[str, Any]]:
        doc = self.database[name].find_one(
            filter or {}, projection=projection, sort=sort
        )
        if doc is not None:
            doc.pop("_id", None)
        return doc

    def find(
        self,
        name: str,
        filter: Optional[dict[str, Any]] = None,
        *,
        projection: Optional[dict[str, Any]] = None,
        sort: Optional[list[tuple[str, int]]] = None,
        limit: int = 0,
        skip: int = 0,
    ) -> list[dict[str, Any]]:
        cursor = self.database[name].find(filter or {}, projection=projection)
        if sort:
            cursor = cursor.sort(sort)
        if skip:
            cursor = cursor.skip(skip)
        if limit:
            cursor = cursor.limit(limit)
        docs = list(cursor)
        for doc in docs:
            doc.pop("_id", None)
        return docs

    def count(
        self, name: str, filter: Optional[dict[str, Any]] = None
    ) -> int:
        return int(self.database[name].count_documents(filter or {}))

    def exists(self, name: str, filter: dict[str, Any]) -> bool:
        return (
            self.database[name].find_one(filter, {"_id": 1}) is not None
        )

    def distinct(self, name: str, field: str, filter: Optional[dict[str, Any]] = None) -> list:
        return list(self.database[name].distinct(field, filter or {}))

    # -- updates ----------------------------------------------------------
    @staticmethod
    def _normalize_update(updates: dict[str, Any]) -> dict[str, Any]:
        if any(key.startswith("$") for key in updates):
            return updates
        return {"$set": updates}

    def update_one(
        self,
        name: str,
        filter: dict[str, Any],
        updates: dict[str, Any],
        *,
        upsert: bool = False,
    ) -> int:
        result = self.database[name].update_one(
            filter, self._normalize_update(updates), upsert=upsert
        )
        matched = int(result.matched_count)
        if upsert and result.upserted_id is not None:
            matched = 1
        return matched

    def update_many(
        self,
        name: str,
        filter: dict[str, Any],
        updates: dict[str, Any],
    ) -> int:
        result = self.database[name].update_many(
            filter, self._normalize_update(updates)
        )
        return int(result.matched_count)

    def increment(
        self,
        name: str,
        filter: dict[str, Any],
        field: str,
        amount: int = 1,
        *,
        set_fields: Optional[dict[str, Any]] = None,
    ) -> Optional[dict[str, Any]]:
        update: dict[str, Any] = {"$inc": {field: amount}}
        if set_fields:
            update["$set"] = set_fields
        doc = self.database[name].find_one_and_update(
            filter, update, return_document=ReturnDocument.AFTER
        )
        if doc is not None:
            doc.pop("_id", None)
        return doc

    # -- deletes ----------------------------------------------------------
    def delete_one(self, name: str, filter: dict[str, Any]) -> int:
        result = self.database[name].delete_one(filter)
        return int(result.deleted_count)

    def delete_many(self, name: str, filter: dict[str, Any]) -> int:
        result = self.database[name].delete_many(filter)
        return int(result.deleted_count)

    def drop_all(self) -> None:
        for collection in self.database.list_collection_names():
            self.database[collection].drop()


@contextmanager
def db_session(db_name: Optional[str] = None) -> Generator[Database, None, None]:
    """Yield a MongoDB-backed database helper.

    MongoDB operations are atomic per document, so there is no commit/rollback
    here. Multi-document workflows use ordered writes and compensating deletes
    where a transaction would otherwise be required.
    """
    yield Database(get_database(db_name))


def rows_to_dicts(rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    return [dict(row) for row in rows]


def row_to_dict(row: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
    return dict(row) if row is not None else None


# ---------------------------------------------------------------------------
# Schema / index management
# ---------------------------------------------------------------------------
# Collections that own auto-increment integer ids. Every one gets a unique
# index on ``id`` plus any application-level uniqueness rules.
ID_COLLECTIONS = (
    "users",
    "roles",
    "audit_logs",
    "academic_years",
    "semesters",
    "sections",
    "faculty",
    "students",
    "student_import_batches",
    "subjects",
    "enrollments",
    "academic_documents",
    "attendance_sessions",
    "attendance_records",
    "attendance_corrections",
    "question_categories",
    "questions",
    "exams",
    "exam_questions",
    "exam_assignments",
    "exam_attempts",
    "student_answers",
    "coding_problems",
    "coding_test_cases",
    "exam_coding_problems",
    "coding_submissions",
    "question_papers",
    "leave_od_requests",
    "assignments",
    "assignment_submissions",
    "student_certificates",
    "proctoring_events",
    "parent_student_links",
    "fee_scholarship_notices",
    "timetable_slots",
    "semester_results",
    "alert_dispatches",
    "laboratories",
    "research_publications",
    "student_projects",
    "events",
    "announcements",
    "gallery_items",
    "placement_records",
    "contact_enquiries",
    "notifications",
)

# collection -> list of (fields, index options)
UNIQUE_INDEXES: dict[str, list[tuple[list[str], dict[str, Any]]]] = {
    "roles": [(["name"], {})],
    "department_settings": [(["key"], {})],
    "users": [
        (
            ["email"],
            {"collation": {"locale": "en", "strength": 2}},
        ),
        (
            ["username"],
            {
                "partialFilterExpression": {"username": {"$type": "string"}},
                "collation": {"locale": "en", "strength": 2},
            },
        ),
    ],
    "academic_years": [(["label"], {})],
    "semesters": [(["academic_year_id", "semester_number"], {})],
    "sections": [(["semester_id", "name"], {})],
    "faculty": [
        (["employee_code"], {}),
        (["email"], {}),
        (
            ["user_id"],
            {"partialFilterExpression": {"user_id": {"$type": "int"}}},
        ),
    ],
    "students": [(["user_id"], {}), (["roll_number"], {})],
    "subjects": [(["code"], {})],
    "enrollments": [(["student_id", "subject_id"], {})],
    "attendance_sessions": [
        (["section_id", "subject_id", "session_date", "period_number"], {})
    ],
    "attendance_records": [(["session_id", "student_id"], {})],
    "question_categories": [(["name"], {})],
    "exam_questions": [(["exam_id", "question_id"], {})],
    "exam_assignments": [(["exam_id", "student_id"], {})],
    "student_answers": [(["attempt_id", "question_id"], {})],
    "coding_problems": [(["slug"], {})],
    "exam_coding_problems": [(["exam_id", "problem_id"], {})],
    "parent_student_links": [(["parent_user_id", "student_id"], {})],
    "timetable_slots": [(["section_id", "day_of_week", "period_number"], {})],
    "semester_results": [
        (["student_id", "semester_number", "subject_code"], {})
    ],
    "laboratories": [(["slug"], {})],
}

# Non-unique indexes for frequently filtered fields.
SECONDARY_INDEXES: dict[str, list[list[str]]] = {
    "users": [["role"]],
    "students": [["section_id"], ["semester_id"]],
    "attendance_sessions": [["session_date"], ["subject_id"], ["section_id"]],
    "attendance_records": [["student_id"]],
    "questions": [["category_id"]],
    "exam_attempts": [["student_id"], ["exam_id"]],
    "coding_test_cases": [["problem_id"]],
    "coding_submissions": [["student_id"], ["attempt_id"], ["problem_id"]],
    "exam_questions": [["exam_id"]],
    "exam_coding_problems": [["exam_id"]],
    "audit_logs": [["created_at"]],
    "student_import_batches": [["created_at"]],
    "notifications": [["user_id"]],
    "academic_documents": [["category"], ["uploaded_by"]],
}


def _sync_counters(db: Database) -> None:
    """Make sure every counter is at least the current maximum id."""
    counters = db.collection("counters")
    for name in ID_COLLECTIONS:
        latest = list(
            db.collection(name).find({}, {"id": 1}).sort("id", DESCENDING).limit(1)
        )
        max_id = int(latest[0].get("id", 0)) if latest else 0
        if max_id > 0:
            counters.update_one(
                {"_id": f"id:{name}"}, {"$max": {"seq": max_id}}, upsert=True
            )
        else:
            counters.update_one(
                {"_id": f"id:{name}"}, {"$setOnInsert": {"seq": 0}}, upsert=True
            )


def init_schema(db_name: Optional[str] = None) -> None:
    """Create indexes and synchronise id counters. Safe to run on every start."""
    db = Database(get_database(db_name))
    for name in ID_COLLECTIONS:
        db.collection(name).create_index([("id", ASCENDING)], name="ux_id", unique=True)
    for name, indexes in UNIQUE_INDEXES.items():
        for fields, options in indexes:
            db.collection(name).create_index(
                [(field, ASCENDING) for field in fields],
                name="ux_" + "_".join(fields),
                unique=True,
                **options,
            )
    for name, indexes in SECONDARY_INDEXES.items():
        for fields in indexes:
            db.collection(name).create_index(
                [(field, ASCENDING) for field in fields],
                name="ix_" + "_".join(fields),
            )
    _sync_counters(db)


def log_audit(
    db: Database,
    actor_user_id: Optional[int],
    actor_role: str,
    action: str,
    resource_type: str,
    resource_id: str = "",
    details: Optional[dict[str, Any]] = None,
    ip_address: str = "",
) -> int:
    """Insert an audit log entry and return its id."""
    return db.insert(
        "audit_logs",
        {
            "actor_user_id": actor_user_id,
            "actor_role": actor_role,
            "action": action,
            "resource_type": resource_type,
            "resource_id": str(resource_id),
            "details_json": details or {},
            "ip_address": ip_address,
            "created_at": utc_now(),
        },
    )


__all__ = [
    "Database",
    "DuplicateKeyError",
    "PyMongoError",
    "close_client",
    "contains",
    "db_session",
    "get_client",
    "get_database",
    "init_schema",
    "log_audit",
    "row_to_dict",
    "rows_to_dicts",
    "utc_now",
]
