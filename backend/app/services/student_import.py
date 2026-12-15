"""Bulk student account generation from CSV or Excel.

The importer is deliberately strict and never overwrites an existing account:

1. The header row must contain name, roll_number, email, department and section.
2. Each row is sanitized and validated independently.
3. Duplicate roll numbers/emails inside the same file are rejected together.
4. Rows whose roll number, username, or email already exist are skipped.
5. Valid rows receive a random temporary password, a hashed password, and
   ``must_change_password = 1``.

Only password hashes are written to MongoDB. The plain-text temporary passwords
are returned to the caller in memory so the route can create a one-time CSV.
"""
from __future__ import annotations

import csv
import io
import logging
import os
import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from openpyxl import load_workbook

from app.core.config import settings
from app.core.security import generate_temporary_password, hash_password
from app.database.db import Database, DuplicateKeyError, log_audit, utc_now

logger = logging.getLogger(__name__)

REQUIRED_COLUMNS = ("name", "roll_number", "email", "department", "section")
ALLOWED_COLUMNS = frozenset(REQUIRED_COLUMNS) | {"batch_year"}

# Canonical names plus common spreadsheet aliases. Header normalization also
# converts spaces/hyphens to underscores before this lookup.
COLUMN_ALIASES = {
    "name": "name",
    "full_name": "name",
    "student_name": "name",
    "roll_number": "roll_number",
    "roll_no": "roll_number",
    "rollno": "roll_number",
    "roll": "roll_number",
    "email": "email",
    "email_address": "email",
    "mail": "email",
    "department": "department",
    "dept": "department",
    "branch": "department",
    "section": "section",
    "section_name": "section",
    "sec": "section",
    "batch_year": "batch_year",
    "batch": "batch_year",
    "batch_year_label": "batch_year",
}

EMAIL_PATTERN = re.compile(
    r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
    r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+"
    r"[A-Za-z]{2,63}$"
)
ROLL_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{1,39}$")


class ImportFileError(Exception):
    """A file-level problem that prevents row parsing (HTTP 4xx)."""

    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


@dataclass
class ParsedRow:
    row_number: int
    values: dict[str, str]


@dataclass
class PreparedStudent:
    row_number: int
    name: str
    roll_number: str
    username: str
    email: str
    department: str
    section: str
    batch_year: str


@dataclass
class RowReport:
    row_number: int
    status: str = "error"  # error | skipped | created
    name: str = ""
    roll_number: str = ""
    email: str = ""
    department: str = ""
    section: str = ""
    message: str = ""
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "row_number": self.row_number,
            "status": self.status,
            "name": self.name,
            "roll_number": self.roll_number,
            "email": self.email,
            "department": self.department,
            "section": self.section,
            "message": self.message,
            "errors": self.errors,
        }


@dataclass
class ImportResult:
    batch_id: int
    filename: str
    total_rows: int
    created_count: int
    skipped_count: int
    error_count: int
    reports: list[dict[str, Any]]
    credentials: list[dict[str, str]]


def _cell_text(value: Any) -> str:
    """Convert a spreadsheet cell to clean text without control characters."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    # openpyxl/CSV may parse a numeric roll number as 12345.0.
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    text = unicodedata.normalize("NFKC", str(value))
    text = "".join(ch if ch.isprintable() else " " for ch in text)
    return re.sub(r"\s+", " ", text).strip()


def _normalize_header(value: Any) -> str:
    text = _cell_text(value).lower()
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


def _canonical_header(value: Any) -> str:
    normalized = _normalize_header(value)
    return COLUMN_ALIASES.get(normalized, normalized)


def _csv_matrix(text: str) -> list[list[str]]:
    """Parse CSV with comma/semicolon/tab auto-detection."""
    sample = text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    return [list(row) for row in csv.reader(io.StringIO(text), dialect)]


def _excel_matrix(raw: bytes) -> list[list[Any]]:
    try:
        workbook = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    except Exception as exc:
        raise ImportFileError(
            "The Excel file could not be read. Upload a valid .xlsx workbook.",
            status_code=400,
        ) from exc
    try:
        sheet = workbook.active
        if sheet is None:
            raise ImportFileError("The Excel workbook does not contain a worksheet.")
        try:
            return [list(row) for row in sheet.iter_rows(values_only=True)]
        except Exception as exc:
            raise ImportFileError(
                "The active Excel worksheet could not be read.", status_code=400
            ) from exc
    finally:
        workbook.close()


def _rows_from_matrix(matrix: list[list[Any]]) -> list[ParsedRow]:
    """Map a raw header+data matrix to canonical column names."""
    header_index = next(
        (
            index
            for index, row in enumerate(matrix)
            if any(_cell_text(cell) for cell in row)
        ),
        None,
    )
    if header_index is None:
        raise ImportFileError("The uploaded file is empty.")

    header_row = matrix[header_index]
    column_indexes: dict[str, int] = {}
    for index, raw_header in enumerate(header_row):
        canonical = _canonical_header(raw_header)
        if canonical not in ALLOWED_COLUMNS:
            continue
        if canonical in column_indexes:
            raise ImportFileError(
                f"Duplicate column '{canonical}' in the header row. "
                "Use one column per required field."
            )
        column_indexes[canonical] = index

    missing = [column for column in REQUIRED_COLUMNS if column not in column_indexes]
    if missing:
        raise ImportFileError(
            "Missing required column(s): "
            + ", ".join(missing)
            + ". Expected header: name,roll_number,email,department,section"
        )

    parsed: list[ParsedRow] = []
    for offset, row in enumerate(matrix[header_index + 1 :], start=header_index + 2):
        # Silently ignore completely blank rows (common at the end of files).
        if not any(_cell_text(cell) for cell in row):
            continue
        values = {
            column: _cell_text(row[index]) if index < len(row) else ""
            for column, index in column_indexes.items()
        }
        parsed.append(ParsedRow(row_number=offset, values=values))

    if not parsed:
        raise ImportFileError("The file contains a header row but no student data rows.")
    if len(parsed) > settings.BULK_IMPORT_MAX_ROWS:
        raise ImportFileError(
            f"The file contains {len(parsed)} data rows; the maximum is "
            f"{settings.BULK_IMPORT_MAX_ROWS}. Split it into smaller files."
        )
    return parsed


def parse_student_file(filename: str, raw: bytes) -> list[ParsedRow]:
    """Parse and validate the file envelope, returning canonical data rows."""
    safe_name = Path(filename or "").name
    extension = Path(safe_name).suffix.lower()
    if extension not in {".csv", ".xlsx", ".xlsm"}:
        raise ImportFileError(
            "Unsupported file type. Upload a .csv, .xlsx, or .xlsm file "
            "(legacy .xls files must be saved as .xlsx).",
            status_code=400,
        )
    if not raw:
        raise ImportFileError("The uploaded file is empty.")
    if len(raw) > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise ImportFileError(
            f"The file exceeds the {settings.MAX_UPLOAD_MB} MB upload limit.",
            status_code=413,
        )

    if extension == ".csv":
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ImportFileError(
                "CSV files must be UTF-8 encoded. Export the sheet as "
                "'CSV UTF-8' and try again."
            ) from exc
        if "\x00" in text:
            raise ImportFileError("The CSV file contains invalid binary data.")
        try:
            matrix = _csv_matrix(text)
        except csv.Error as exc:
            raise ImportFileError(
                "The CSV file could not be parsed. Check the delimiter and quoting."
            ) from exc
    else:
        matrix = _excel_matrix(raw)

    return _rows_from_matrix(matrix)


def _validate_text(
    value: str,
    field_name: str,
    min_length: int,
    max_length: int,
    errors: list[str],
) -> str:
    text = _cell_text(value)
    if not text:
        errors.append(f"{field_name} is required.")
    elif len(text) < min_length:
        errors.append(f"{field_name} must be at least {min_length} characters.")
    elif len(text) > max_length:
        errors.append(f"{field_name} must be at most {max_length} characters.")
    return text


def _ci_exact(value: str) -> dict[str, str]:
    """Case-insensitive exact-match filter (replaces ``COLLATE NOCASE``)."""
    return {"$regex": f"^{re.escape(value)}$", "$options": "i"}


def validate_student_rows(
    conn: Database,
    rows: list[ParsedRow],
) -> tuple[list[PreparedStudent], list[RowReport]]:
    """Validate every row and return prepared inserts plus a row-by-row report."""
    reports: dict[int, RowReport] = {}
    normalized: dict[int, dict[str, str]] = {}
    roll_groups: dict[str, list[int]] = {}
    email_groups: dict[str, list[int]] = {}

    for row in rows:
        values = row.values
        name = _cell_text(values.get("name", ""))
        department = _cell_text(values.get("department", ""))
        section = _cell_text(values.get("section", ""))
        batch_year = _cell_text(values.get("batch_year", ""))
        if len(batch_year) > 20:
            batch_year = batch_year[:20]

        roll_input = _cell_text(values.get("roll_number", ""))
        roll_number = roll_input.upper()
        email = _cell_text(values.get("email", "")).lower()

        normalized[row.row_number] = {
            "name": name,
            "roll_number": roll_number,
            "email": email,
            "department": department,
            "section": section,
            "batch_year": batch_year,
        }
        if roll_number:
            roll_groups.setdefault(roll_number, []).append(row.row_number)
        if email:
            email_groups.setdefault(email, []).append(row.row_number)

    duplicate_rolls = {key for key, nums in roll_groups.items() if len(nums) > 1}
    duplicate_emails = {key for key, nums in email_groups.items() if len(nums) > 1}

    prepared: list[PreparedStudent] = []
    for row in rows:
        values = row.values
        data = normalized[row.row_number]
        errors: list[str] = []

        name = _validate_text(values.get("name", ""), "name", 2, 120, errors)
        roll_input = _cell_text(values.get("roll_number", ""))
        roll_number = roll_input.upper()
        username = roll_number.lower()
        if not roll_input:
            errors.append("roll_number is required.")
        elif not ROLL_PATTERN.fullmatch(roll_input):
            errors.append(
                "roll_number must be 2-40 characters and contain only letters, "
                "numbers, underscores, or hyphens."
            )
        email = _cell_text(values.get("email", "")).lower()
        if not email:
            errors.append("email is required.")
        elif (
            len(email) > 254
            or len(email.split("@", 1)[0]) > 64
            or ".." in email
            or not EMAIL_PATTERN.fullmatch(email)
        ):
            display_email = email[:80]
            errors.append(f"email '{display_email}' is not a valid email address.")
        department = _validate_text(
            values.get("department", ""), "department", 2, 120, errors
        )
        section = _validate_text(values.get("section", ""), "section", 1, 40, errors)

        if roll_number in duplicate_rolls:
            other_rows = ", ".join(
                str(num) for num in roll_groups[roll_number] if num != row.row_number
            )
            errors.append(
                f"Duplicate roll_number '{roll_number}' also appears on row(s) "
                f"{other_rows}. Every duplicate is rejected."
            )
        if email in duplicate_emails:
            other_rows = ", ".join(
                str(num) for num in email_groups[email] if num != row.row_number
            )
            errors.append(
                f"Duplicate email '{email}' also appears on row(s) {other_rows}. "
                "Every duplicate is rejected."
            )

        report = RowReport(
            row_number=row.row_number,
            name=data["name"],
            roll_number=data["roll_number"],
            email=data["email"],
            department=data["department"],
            section=data["section"],
            errors=errors,
        )

        if errors:
            report.status = "error"
            report.message = "Row rejected. Correct the listed issue(s) and re-upload."
            reports[row.row_number] = report
            continue

        # Existing data is never overwritten. Roll number, username, and email
        # are all checked case-insensitively.
        existing_roll = conn.exists(
            "students", {"roll_number": _ci_exact(roll_number)}
        )
        existing_user = conn.exists(
            "users",
            {
                "$or": [
                    {"email": _ci_exact(email)},
                    {"username": _ci_exact(username)},
                ]
            },
        )
        skip_reasons: list[str] = []
        if existing_roll:
            skip_reasons.append(f"Roll number '{roll_number}' is already registered.")
        if existing_user:
            skip_reasons.append(
                f"Email '{email}' or username '{username}' is already in use."
            )
        if skip_reasons:
            report.status = "skipped"
            report.message = " ".join(skip_reasons) + " Existing accounts are not overwritten."
            reports[row.row_number] = report
            continue

        report.status = "pending"
        reports[row.row_number] = report
        prepared.append(
            PreparedStudent(
                row_number=row.row_number,
                name=name,
                roll_number=roll_number,
                username=username,
                email=email,
                department=department,
                section=section,
                batch_year=data["batch_year"],
            )
        )

    return prepared, [reports[row.row_number] for row in rows]


def _hash_credentials(count: int) -> list[tuple[str, str]]:
    """Generate and hash temporary passwords, parallelizing the expensive KDF."""
    def _one() -> tuple[str, str]:
        temporary_password = generate_temporary_password(10)
        return temporary_password, hash_password(temporary_password)

    if count < 8:
        return [_one() for _ in range(count)]

    workers = min(4, max(1, (os.cpu_count() or 2) // 2))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(lambda _: _one(), range(count)))


def _resolve_section_id(
    conn: Database, section: str, cache: dict[str, Optional[int]]
) -> Optional[int]:
    key = section.strip().lower()
    if key in cache:
        return cache[key]
    candidates = {key, f"section {section.strip()}".lower()}
    rows = conn.find(
        "sections",
        {"$or": [{"name": _ci_exact(value)} for value in candidates]},
        projection={"id": 1},
    )
    # The roster has no semester information, so only link the normalized
    # section_id when the label identifies exactly one section. The plain text
    # ``students.section`` value is always stored regardless.
    ids = {int(row["id"]) for row in rows if row.get("id") is not None}
    value = ids.pop() if len(ids) == 1 else None
    cache[key] = value
    return value


def _rollback_imported_user(conn: Database, user_id: Optional[int]) -> None:
    """Compensate a partially-created import row (MongoDB has no savepoints).

    The importer creates the ``users`` document first and then its ``students``
    document. If the second write (or any later step) fails, delete both so the
    row is rolled back cleanly.
    """
    if user_id is None:
        return
    try:
        conn.delete_many("students", {"user_id": user_id})
        conn.delete_one("users", {"id": user_id})
    except Exception:
        logger.exception("Failed to roll back bulk student user %s", user_id)


def process_student_import(
    conn: Database,
    admin_user: dict[str, Any],
    filename: str,
    raw: bytes,
    ip_address: str = "",
) -> ImportResult:
    """Run the complete import using ordered writes with compensating deletes."""
    safe_filename = Path(filename or "students").name[:200]
    parsed_rows = parse_student_file(safe_filename, raw)
    prepared, reports = validate_student_rows(conn, parsed_rows)
    report_by_row = {report.row_number: report for report in reports}

    hashes = _hash_credentials(len(prepared))
    credentials: list[dict[str, str]] = []
    section_cache: dict[str, Optional[int]] = {}

    for student, (temporary_password, password_hash) in zip(prepared, hashes):
        report = report_by_row[student.row_number]
        user_id: Optional[int] = None
        try:
            now = utc_now()
            user_id = conn.insert(
                "users",
                {
                    "email": student.email,
                    "username": student.username,
                    "full_name": student.name,
                    "password_hash": password_hash,
                    "role": "STUDENT",
                    "is_active": 1,
                    "must_change_password": 1,
                    "password_changed_at": None,
                    "token_version": 0,
                    "phone": "",
                    "avatar_url": "",
                    "last_login_at": None,
                    "created_at": now,
                    "updated_at": now,
                },
            )
            section_id = _resolve_section_id(conn, student.section, section_cache)
            conn.insert(
                "students",
                {
                    "user_id": user_id,
                    "roll_number": student.roll_number,
                    "department": student.department,
                    "section": student.section,
                    "section_id": section_id,
                    "batch_year": student.batch_year,
                    "academic_year_id": None,
                    "semester_id": None,
                    "cgpa": 0.0,
                    "mentor_faculty_id": None,
                    "created_at": utc_now(),
                    "updated_at": utc_now(),
                },
            )
            report.status = "created"
            report.message = (
                "Student account created. The temporary password is in the "
                "one-time credentials CSV."
            )
            credentials.append(
                {
                    "username": student.username,
                    "temporary_password": temporary_password,
                }
            )
        except DuplicateKeyError:
            _rollback_imported_user(conn, user_id)
            report.status = "error"
            report.message = (
                "The account could not be created because a unique field "
                "conflicts with an existing record."
            )
        except Exception:
            _rollback_imported_user(conn, user_id)
            logger.exception(
                "Failed to create bulk student row %s (roll=%s)",
                student.row_number,
                student.roll_number,
            )
            report.status = "error"
            report.message = "An unexpected error prevented this account from being created."

    created_count = sum(1 for report in reports if report.status == "created")
    skipped_count = sum(1 for report in reports if report.status == "skipped")
    error_count = sum(1 for report in reports if report.status == "error")
    report_payload = [report.to_dict() for report in reports]

    batch_id = conn.insert(
        "student_import_batches",
        {
            "uploaded_by": admin_user["id"],
            "original_filename": safe_filename,
            "total_rows": len(reports),
            "created_count": created_count,
            "skipped_count": skipped_count,
            "error_count": error_count,
            "report_json": report_payload,
            "credentials_downloaded_at": None,
            "created_at": utc_now(),
        },
    )
    log_audit(
        conn,
        admin_user["id"],
        admin_user["role"],
        "BULK_GENERATE_STUDENT_LOGINS",
        "student_import_batch",
        str(batch_id),
        {
            "filename": safe_filename,
            "created": created_count,
            "skipped": skipped_count,
            "errors": error_count,
        },
        ip_address,
    )

    return ImportResult(
        batch_id=batch_id,
        filename=safe_filename,
        total_rows=len(reports),
        created_count=created_count,
        skipped_count=skipped_count,
        error_count=error_count,
        reports=report_payload,
        credentials=credentials,
    )
