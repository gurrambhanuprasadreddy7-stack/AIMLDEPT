"""Normalized SQLite database connection manager (with PostgreSQL migration schema in models/)."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Generator, Iterable, Optional

from app.core.config import settings


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_connection(db_path: Optional[str] = None) -> sqlite3.Connection:
    path = db_path or settings.SQLITE_PATH
    # A configured production path (for example /var/data/vemu.db) may not
    # exist yet on a fresh host. Creating the parent keeps startup deterministic.
    if path and path != ":memory:" and not path.startswith("file:"):
        Path(path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(
        path,
        check_same_thread=False,
        timeout=30.0,
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 30000;")
    conn.execute("PRAGMA journal_mode = WAL;")
    # WAL with NORMAL is durable across application crashes and much faster
    # than FULL while remaining safe for this single-writer deployment.
    conn.execute("PRAGMA synchronous = NORMAL;")
    return conn


@contextmanager
def db_session(db_path: Optional[str] = None) -> Generator[sqlite3.Connection, None, None]:
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def rows_to_dicts(rows: Iterable[sqlite3.Row]) -> list[dict[str, Any]]:
    return [dict(r) for r in rows]


def row_to_dict(row: Optional[sqlite3.Row]) -> Optional[dict[str, Any]]:
    return dict(row) if row is not None else None


SCHEMA_SQL = """
-- ==================== USER MANAGEMENT & RBAC ====================
CREATE TABLE IF NOT EXISTS roles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL DEFAULT '',
    permissions_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE,
    -- Students log in with their roll number (lowercase). Staff accounts keep
    -- this column NULL and continue to use email.
    username TEXT,
    full_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('SUPER_ADMIN', 'HOD', 'FACULTY', 'STUDENT', 'PLACEMENT_COORDINATOR')),
    is_active INTEGER NOT NULL DEFAULT 1,
    -- 1 means the account is holding an admin-issued temporary password and
    -- must set a new password before using any other authenticated endpoint.
    must_change_password INTEGER NOT NULL DEFAULT 0,
    password_changed_at TEXT,
    -- Incremented when all existing tokens must be invalidated (password
    -- change, admin reset, or explicit sign-out of every session).
    token_version INTEGER NOT NULL DEFAULT 0,
    phone TEXT DEFAULT '',
    avatar_url TEXT DEFAULT '',
    last_login_at TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_users_role ON users(role);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    actor_role TEXT NOT NULL DEFAULT '',
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT DEFAULT '',
    details_json TEXT NOT NULL DEFAULT '{}',
    ip_address TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs(created_at);

-- ==================== ACADEMIC STRUCTURE ====================
CREATE TABLE IF NOT EXISTS academic_years (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    label TEXT NOT NULL UNIQUE,
    is_current INTEGER NOT NULL DEFAULT 0,
    start_date TEXT,
    end_date TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS semesters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    academic_year_id INTEGER NOT NULL REFERENCES academic_years(id) ON DELETE CASCADE,
    semester_number INTEGER NOT NULL CHECK(semester_number BETWEEN 1 AND 8),
    label TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    UNIQUE(academic_year_id, semester_number)
);

CREATE TABLE IF NOT EXISTS sections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    semester_id INTEGER NOT NULL REFERENCES semesters(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    capacity INTEGER NOT NULL DEFAULT 60,
    UNIQUE(semester_id, name)
);

CREATE TABLE IF NOT EXISTS faculty (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER UNIQUE REFERENCES users(id) ON DELETE SET NULL,
    employee_code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    designation TEXT NOT NULL,
    qualifications TEXT NOT NULL DEFAULT '',
    specialization TEXT NOT NULL DEFAULT '',
    experience_years REAL NOT NULL DEFAULT 0,
    email TEXT NOT NULL UNIQUE,
    photo_url TEXT DEFAULT '',
    research_interests TEXT NOT NULL DEFAULT '',
    publications_json TEXT NOT NULL DEFAULT '[]',
    certifications_json TEXT NOT NULL DEFAULT '[]',
    achievements_json TEXT NOT NULL DEFAULT '[]',
    bio TEXT NOT NULL DEFAULT '',
    is_placeholder INTEGER NOT NULL DEFAULT 0,
    is_portal_only INTEGER NOT NULL DEFAULT 0,
    is_published INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS students (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    roll_number TEXT NOT NULL UNIQUE,
    department TEXT NOT NULL DEFAULT 'Artificial Intelligence and Machine Learning',
    -- Text label supplied by bulk imports (for example "A" or "Section A").
    -- section_id remains the optional normalized foreign key.
    section TEXT NOT NULL DEFAULT '',
    academic_year_id INTEGER REFERENCES academic_years(id) ON DELETE SET NULL,
    semester_id INTEGER REFERENCES semesters(id) ON DELETE SET NULL,
    section_id INTEGER REFERENCES sections(id) ON DELETE SET NULL,
    batch_year TEXT DEFAULT '',
    cgpa REAL DEFAULT 0.0,
    mentor_faculty_id INTEGER REFERENCES faculty(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_students_roll ON students(roll_number);
CREATE INDEX IF NOT EXISTS idx_students_section ON students(section_id);

-- Audit metadata for bulk login generation. Plain-text temporary passwords
-- are NEVER stored here; only the validation/result report is retained.
CREATE TABLE IF NOT EXISTS student_import_batches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uploaded_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    original_filename TEXT NOT NULL DEFAULT '',
    total_rows INTEGER NOT NULL DEFAULT 0,
    created_count INTEGER NOT NULL DEFAULT 0,
    skipped_count INTEGER NOT NULL DEFAULT 0,
    error_count INTEGER NOT NULL DEFAULT 0,
    report_json TEXT NOT NULL DEFAULT '[]',
    credentials_downloaded_at TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_student_import_created ON student_import_batches(created_at);

CREATE TABLE IF NOT EXISTS subjects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    semester_id INTEGER REFERENCES semesters(id) ON DELETE SET NULL,
    faculty_id INTEGER REFERENCES faculty(id) ON DELETE SET NULL,
    credits INTEGER NOT NULL DEFAULT 3,
    subject_type TEXT NOT NULL DEFAULT 'Theory'
);

CREATE TABLE IF NOT EXISTS enrollments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
    section_id INTEGER REFERENCES sections(id) ON DELETE SET NULL,
    enrolled_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(student_id, subject_id)
);

CREATE TABLE IF NOT EXISTS academic_documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    category TEXT NOT NULL CHECK(category IN (
        'Syllabus', 'Curriculum', 'Academic Regulations', 'Academic Calendar',
        'Timetable', 'Course Material', 'Lab Manual', 'Question Paper', 'Study Material'
    )),
    year_of_study INTEGER CHECK(year_of_study BETWEEN 1 AND 4),
    semester_number INTEGER,
    subject_code TEXT DEFAULT '',
    description TEXT DEFAULT '',
    file_name TEXT NOT NULL,
    file_path TEXT NOT NULL,
    uploaded_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    is_portal_only INTEGER NOT NULL DEFAULT 0,
    is_published INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ==================== ATTENDANCE MANAGEMENT ====================
CREATE TABLE IF NOT EXISTS attendance_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    academic_year_id INTEGER NOT NULL REFERENCES academic_years(id) ON DELETE CASCADE,
    semester_id INTEGER NOT NULL REFERENCES semesters(id) ON DELETE CASCADE,
    section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
    subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
    faculty_id INTEGER NOT NULL REFERENCES faculty(id) ON DELETE CASCADE,
    session_date TEXT NOT NULL,
    period_number INTEGER NOT NULL CHECK(period_number BETWEEN 1 AND 8),
    topic_covered TEXT DEFAULT '',
    locked INTEGER NOT NULL DEFAULT 0,
    is_released INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(section_id, subject_id, session_date, period_number)
);
CREATE INDEX IF NOT EXISTS idx_att_sessions_date ON attendance_sessions(session_date);

CREATE TABLE IF NOT EXISTS attendance_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL REFERENCES attendance_sessions(id) ON DELETE CASCADE,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    status TEXT NOT NULL CHECK(status IN ('PRESENT', 'ABSENT', 'ON_DUTY')),
    remarks TEXT DEFAULT '',
    updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(session_id, student_id)
);
CREATE INDEX IF NOT EXISTS idx_att_records_student ON attendance_records(student_id);

CREATE TABLE IF NOT EXISTS attendance_corrections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    attendance_record_id INTEGER NOT NULL REFERENCES attendance_records(id) ON DELETE CASCADE,
    requested_by INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    previous_status TEXT NOT NULL,
    requested_status TEXT NOT NULL CHECK(requested_status IN ('PRESENT', 'ABSENT', 'ON_DUTY')),
    reason TEXT NOT NULL,
    approval_status TEXT NOT NULL DEFAULT 'PENDING' CHECK(approval_status IN ('PENDING', 'APPROVED', 'REJECTED')),
    reviewed_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    reviewed_at TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ==================== MCQ EXAMINATIONS ====================
CREATE TABLE IF NOT EXISTS question_categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    group_name TEXT NOT NULL DEFAULT 'Technical'
);

CREATE TABLE IF NOT EXISTS questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category_id INTEGER NOT NULL REFERENCES question_categories(id) ON DELETE CASCADE,
    statement TEXT NOT NULL,
    option_a TEXT NOT NULL,
    option_b TEXT NOT NULL,
    option_c TEXT NOT NULL,
    option_d TEXT NOT NULL,
    correct_option TEXT NOT NULL CHECK(correct_option IN ('A', 'B', 'C', 'D')),
    explanation TEXT NOT NULL DEFAULT '',
    difficulty TEXT NOT NULL DEFAULT 'MEDIUM' CHECK(difficulty IN ('EASY', 'MEDIUM', 'HARD')),
    marks REAL NOT NULL DEFAULT 1.0,
    negative_marks REAL NOT NULL DEFAULT 0.0,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_questions_cat ON questions(category_id);

CREATE TABLE IF NOT EXISTS exams (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    exam_mode TEXT NOT NULL DEFAULT 'MCQ' CHECK(exam_mode IN ('MCQ', 'CODING', 'COMBINED')),
    question_count INTEGER NOT NULL DEFAULT 25,
    duration_minutes INTEGER NOT NULL DEFAULT 30,
    total_marks REAL NOT NULL DEFAULT 25.0,
    negative_marking_enabled INTEGER NOT NULL DEFAULT 0,
    passing_percentage REAL NOT NULL DEFAULT 40.0,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    academic_year_id INTEGER REFERENCES academic_years(id) ON DELETE SET NULL,
    semester_id INTEGER REFERENCES semesters(id) ON DELETE SET NULL,
    max_attempts INTEGER NOT NULL DEFAULT 1,
    randomize_questions INTEGER NOT NULL DEFAULT 1,
    randomize_options INTEGER NOT NULL DEFAULT 1,
    show_solutions_after_submit INTEGER NOT NULL DEFAULT 0,
    sections_config_json TEXT NOT NULL DEFAULT '[]',
    is_published INTEGER NOT NULL DEFAULT 0,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS exam_questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    exam_id INTEGER NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    section_name TEXT NOT NULL DEFAULT 'General',
    order_index INTEGER NOT NULL DEFAULT 0,
    UNIQUE(exam_id, question_id)
);


CREATE TABLE IF NOT EXISTS exam_assignments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    exam_id INTEGER NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    UNIQUE(exam_id, student_id)
);

CREATE TABLE IF NOT EXISTS exam_attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    exam_id INTEGER NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    attempt_number INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'IN_PROGRESS' CHECK(status IN ('IN_PROGRESS', 'SUBMITTED', 'EVALUATED')),
    started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    submitted_at TEXT,
    time_taken_seconds INTEGER DEFAULT 0,
    mcq_score REAL NOT NULL DEFAULT 0.0,
    coding_score REAL NOT NULL DEFAULT 0.0,
    total_score REAL NOT NULL DEFAULT 0.0,
    max_score REAL NOT NULL DEFAULT 0.0,
    percentage REAL NOT NULL DEFAULT 0.0,
    passed INTEGER NOT NULL DEFAULT 0,
    summary_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_exam_attempts_student ON exam_attempts(student_id);

CREATE TABLE IF NOT EXISTS student_answers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    attempt_id INTEGER NOT NULL REFERENCES exam_attempts(id) ON DELETE CASCADE,
    question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    selected_option TEXT CHECK(selected_option IN ('A', 'B', 'C', 'D')),
    is_marked_for_review INTEGER NOT NULL DEFAULT 0,
    is_correct INTEGER,
    marks_awarded REAL DEFAULT 0.0,
    saved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(attempt_id, question_id)
);

-- ==================== CODING EXAMINATIONS ====================
CREATE TABLE IF NOT EXISTS coding_problems (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    category TEXT NOT NULL DEFAULT 'Arrays',
    difficulty TEXT NOT NULL DEFAULT 'MEDIUM' CHECK(difficulty IN ('EASY', 'MEDIUM', 'HARD')),
    description TEXT NOT NULL,
    input_format TEXT NOT NULL DEFAULT '',
    output_format TEXT NOT NULL DEFAULT '',
    constraints TEXT NOT NULL DEFAULT '',
    allowed_languages_json TEXT NOT NULL DEFAULT '["c","python","java"]',
    time_limit_seconds REAL NOT NULL DEFAULT 2.0,
    memory_limit_mb INTEGER NOT NULL DEFAULT 256,
    total_marks REAL NOT NULL DEFAULT 20.0,
    partial_marking INTEGER NOT NULL DEFAULT 1,
    starter_code_json TEXT NOT NULL DEFAULT '{}',
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS coding_test_cases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    problem_id INTEGER NOT NULL REFERENCES coding_problems(id) ON DELETE CASCADE,
    input_data TEXT NOT NULL,
    expected_output TEXT NOT NULL,
    is_sample INTEGER NOT NULL DEFAULT 0,
    marks REAL NOT NULL DEFAULT 2.0,
    order_index INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_coding_tc_problem ON coding_test_cases(problem_id);

CREATE TABLE IF NOT EXISTS exam_coding_problems (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    exam_id INTEGER NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    problem_id INTEGER NOT NULL REFERENCES coding_problems(id) ON DELETE CASCADE,
    section_name TEXT NOT NULL DEFAULT 'SECTION C – CODING',
    order_index INTEGER NOT NULL DEFAULT 0,
    UNIQUE(exam_id, problem_id)
);

CREATE TABLE IF NOT EXISTS coding_submissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    attempt_id INTEGER REFERENCES exam_attempts(id) ON DELETE SET NULL,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    problem_id INTEGER NOT NULL REFERENCES coding_problems(id) ON DELETE CASCADE,
    language TEXT NOT NULL CHECK(language IN ('c', 'python', 'java')),
    source_code TEXT NOT NULL,
    is_run_only INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'PENDING',
    passed_cases INTEGER NOT NULL DEFAULT 0,
    total_cases INTEGER NOT NULL DEFAULT 0,
    marks_obtained REAL NOT NULL DEFAULT 0.0,
    max_marks REAL NOT NULL DEFAULT 0.0,
    execution_time_ms REAL DEFAULT 0.0,
    memory_kb INTEGER DEFAULT 0,
    compiler_output TEXT DEFAULT '',
    results_json TEXT NOT NULL DEFAULT '[]',
    submitted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_coding_sub_student ON coding_submissions(student_id);


CREATE TABLE IF NOT EXISTS question_papers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    subject_code TEXT DEFAULT '',
    exam_mode TEXT NOT NULL DEFAULT 'MCQ',
    total_questions INTEGER NOT NULL DEFAULT 25,
    total_marks REAL NOT NULL DEFAULT 25.0,
    question_ids_json TEXT NOT NULL DEFAULT '[]',
    coding_problem_ids_json TEXT NOT NULL DEFAULT '[]',
    instructions TEXT DEFAULT '',
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    is_approved INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);


CREATE TABLE IF NOT EXISTS leave_od_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    request_type TEXT NOT NULL CHECK(request_type IN ('ON_DUTY', 'MEDICAL_LEAVE', 'OTHER')),
    from_date TEXT NOT NULL,
    to_date TEXT NOT NULL,
    reason TEXT NOT NULL,
    proof_url TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'PENDING' CHECK(status IN ('PENDING', 'APPROVED', 'REJECTED')),
    reviewed_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    reviewed_at TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS assignments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    subject_id INTEGER REFERENCES subjects(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    co_code TEXT NOT NULL DEFAULT 'CO1',
    po_codes TEXT NOT NULL DEFAULT 'PO1,PO2',
    max_marks REAL NOT NULL DEFAULT 10.0,
    due_date TEXT NOT NULL,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS assignment_submissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    assignment_id INTEGER NOT NULL REFERENCES assignments(id) ON DELETE CASCADE,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    submission_text TEXT DEFAULT '',
    file_path TEXT DEFAULT '',
    marks_obtained REAL,
    feedback TEXT DEFAULT '',
    graded_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    submitted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(assignment_id, student_id)
);

CREATE TABLE IF NOT EXISTS student_certificates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    issuer TEXT NOT NULL,
    issue_date TEXT NOT NULL DEFAULT '',
    credential_url TEXT DEFAULT '',
    verification_status TEXT NOT NULL DEFAULT 'PENDING' CHECK(verification_status IN ('PENDING', 'VERIFIED', 'REJECTED')),
    verified_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS proctoring_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    attempt_id INTEGER NOT NULL REFERENCES exam_attempts(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL,
    details TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);


CREATE TABLE IF NOT EXISTS parent_student_links (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    parent_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    relationship TEXT NOT NULL DEFAULT 'Parent',
    UNIQUE(parent_user_id, student_id)
);

CREATE TABLE IF NOT EXISTS fee_scholarship_notices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    notice_type TEXT NOT NULL CHECK(notice_type IN ('FEE', 'SCHOLARSHIP')),
    amount_info TEXT DEFAULT '',
    due_date TEXT DEFAULT '',
    description TEXT NOT NULL,
    target_batch TEXT DEFAULT 'ALL',
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS timetable_slots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
    day_of_week TEXT NOT NULL CHECK(day_of_week IN ('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday')),
    period_number INTEGER NOT NULL CHECK(period_number BETWEEN 1 AND 8),
    subject_code TEXT NOT NULL,
    subject_name TEXT NOT NULL,
    faculty_name TEXT DEFAULT '',
    room_no TEXT DEFAULT '',
    UNIQUE(section_id, day_of_week, period_number)
);

CREATE TABLE IF NOT EXISTS semester_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    semester_number INTEGER NOT NULL,
    subject_code TEXT NOT NULL,
    subject_name TEXT NOT NULL,
    internal_marks REAL DEFAULT 0.0,
    external_marks REAL DEFAULT 0.0,
    total_marks REAL DEFAULT 0.0,
    grade TEXT DEFAULT '',
    credits REAL DEFAULT 3.0,
    sgpa REAL DEFAULT 0.0,
    published_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(student_id, semester_number, subject_code)
);

CREATE TABLE IF NOT EXISTS alert_dispatches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    channel TEXT NOT NULL CHECK(channel IN ('IN_APP', 'SMS', 'WHATSAPP', 'EMAIL')),
    recipient TEXT NOT NULL,
    message TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'LOGGED',
    provider_detail TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ==================== PUBLIC WEBSITE & CMS ====================
CREATE TABLE IF NOT EXISTS department_settings (
    key TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS laboratories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    introduction TEXT NOT NULL DEFAULT '',
    equipment_json TEXT NOT NULL DEFAULT '[]',
    software_json TEXT NOT NULL DEFAULT '[]',
    experiments_json TEXT NOT NULL DEFAULT '[]',
    outcomes_json TEXT NOT NULL DEFAULT '[]',
    photo_url TEXT DEFAULT '',
    is_placeholder INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS research_publications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    authors TEXT NOT NULL,
    domain TEXT NOT NULL,
    publication_type TEXT NOT NULL DEFAULT 'Journal',
    venue TEXT NOT NULL DEFAULT '',
    year INTEGER NOT NULL,
    doi_or_url TEXT DEFAULT '',
    is_student_research INTEGER NOT NULL DEFAULT 0,
    is_placeholder INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS student_projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    image_url TEXT DEFAULT '',
    technologies_json TEXT NOT NULL DEFAULT '[]',
    team_members_json TEXT NOT NULL DEFAULT '[]',
    github_url TEXT DEFAULT '',
    live_demo_url TEXT DEFAULT '',
    academic_year TEXT DEFAULT '',
    is_placeholder INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    description TEXT NOT NULL,
    event_date TEXT NOT NULL,
    event_time TEXT DEFAULT '',
    venue TEXT DEFAULT '',
    poster_url TEXT DEFAULT '',
    registration_url TEXT DEFAULT '',
    photos_json TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'UPCOMING' CHECK(status IN ('UPCOMING', 'ONGOING', 'COMPLETED')),
    is_placeholder INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS announcements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    audience TEXT NOT NULL DEFAULT 'ALL',
    is_pinned INTEGER NOT NULL DEFAULT 0,
    is_important INTEGER NOT NULL DEFAULT 0,
    expires_at TEXT DEFAULT '',
    published_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS gallery_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    media_type TEXT NOT NULL DEFAULT 'IMAGE' CHECK(media_type IN ('IMAGE', 'VIDEO')),
    media_url TEXT NOT NULL,
    caption TEXT DEFAULT '',
    is_placeholder INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS placement_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    academic_year TEXT NOT NULL,
    company_name TEXT NOT NULL,
    role_title TEXT NOT NULL DEFAULT '',
    students_placed INTEGER NOT NULL DEFAULT 0,
    package_lpa TEXT DEFAULT '',
    record_type TEXT NOT NULL DEFAULT 'PLACEMENT' CHECK(record_type IN ('PLACEMENT', 'INTERNSHIP', 'ALUMNI')),
    notes TEXT DEFAULT '',
    is_placeholder INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS contact_enquiries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL,
    phone TEXT DEFAULT '',
    subject TEXT NOT NULL,
    message TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'NEW' CHECK(status IN ('NEW', 'IN_REVIEW', 'RESOLVED')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    target_role TEXT DEFAULT '',
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    is_read INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


def _table_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    """Return the column names for a SQLite table (used by additive migrations)."""
    return {str(row["name"]) for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def _apply_schema_migrations(conn: sqlite3.Connection) -> None:
    """Add new columns/indexes to databases created by earlier app versions.

    ``CREATE TABLE IF NOT EXISTS`` does not modify an existing table, so each
    new column is added explicitly. Migrations are intentionally additive and
    safe to run on every startup.
    """
    user_columns = _table_columns(conn, "users")
    if "username" not in user_columns:
        conn.execute("ALTER TABLE users ADD COLUMN username TEXT")
    if "must_change_password" not in user_columns:
        conn.execute(
            "ALTER TABLE users ADD COLUMN must_change_password INTEGER NOT NULL DEFAULT 0"
        )
    if "password_changed_at" not in user_columns:
        conn.execute("ALTER TABLE users ADD COLUMN password_changed_at TEXT")
    if "token_version" not in user_columns:
        conn.execute(
            "ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 0"
        )

    student_columns = _table_columns(conn, "students")
    if "section" not in student_columns:
        conn.execute("ALTER TABLE students ADD COLUMN section TEXT NOT NULL DEFAULT ''")

    alert_columns = _table_columns(conn, "alert_dispatches")
    if "provider_detail" not in alert_columns:
        conn.execute(
            "ALTER TABLE alert_dispatches ADD COLUMN provider_detail TEXT NOT NULL DEFAULT ''"
        )

    # Case-insensitive uniqueness for usernames. Multiple NULLs remain allowed,
    # so staff accounts without a username are unaffected.
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_username_nocase "
        "ON users(username COLLATE NOCASE)"
    )

    # Backfill usernames for pre-existing student rows (demo/existing data).
    # A username is only assigned when it is currently unused.
    rows = conn.execute(
        """
        SELECT u.id, s.roll_number
        FROM users u
        JOIN students s ON s.user_id = u.id
        WHERE u.username IS NULL OR TRIM(u.username) = ''
        """
    ).fetchall()
    for row in rows:
        username = str(row["roll_number"] or "").strip().lower()
        if not username:
            continue
        conflict = conn.execute(
            "SELECT id FROM users WHERE username = ? COLLATE NOCASE AND id != ?",
            (username, row["id"]),
        ).fetchone()
        if conflict is None:
            conn.execute(
                "UPDATE users SET username = ? WHERE id = ?",
                (username, row["id"]),
            )


def init_schema(db_path: Optional[str] = None) -> None:
    with db_session(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        _apply_schema_migrations(conn)


def log_audit(
    conn: sqlite3.Connection,
    actor_user_id: Optional[int],
    actor_role: str,
    action: str,
    resource_type: str,
    resource_id: str = "",
    details: Optional[dict[str, Any]] = None,
    ip_address: str = "",
) -> None:
    conn.execute(
        """
        INSERT INTO audit_logs (actor_user_id, actor_role, action, resource_type, resource_id, details_json, ip_address, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            actor_user_id,
            actor_role,
            action,
            resource_type,
            str(resource_id),
            json.dumps(details or {}),
            ip_address,
            utc_now(),
        ),
    )
