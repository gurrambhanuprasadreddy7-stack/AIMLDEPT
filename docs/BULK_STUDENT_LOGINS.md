# Bulk Student Login Generation

This module lets a **Super Admin** upload a CSV or Excel roster and create
student accounts with one-time temporary credentials.

- Username: roll number in lowercase (for example `25aiml101`)
- Temporary password: random 10 characters with mixed case and digits
- Stored password: PBKDF2-HMAC-SHA256 hash only (never plain text)
- `must_change_password = 1` on every newly generated account
- Existing roll numbers, usernames, and emails are **skipped**, never overwritten
- Credentials CSV can be downloaded **exactly once**
- Only `SUPER_ADMIN` can import rosters or reset student passwords

## 1. Database schema

The relevant new/changed tables are created automatically at startup. Existing
SQLite databases receive additive migrations, so no manual migration is needed.

```sql
-- Existing users table, extended for roll-number login and first-login policy.
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE,
    username TEXT,                     -- lowercase roll number for students; NULL for staff
    full_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,       -- PBKDF2-SHA256, never a plain-text password
    role TEXT NOT NULL CHECK(role IN (
        'SUPER_ADMIN', 'HOD', 'FACULTY', 'STUDENT', 'PLACEMENT_COORDINATOR'
    )),
    is_active INTEGER NOT NULL DEFAULT 1,
    must_change_password INTEGER NOT NULL DEFAULT 0,
    password_changed_at TEXT,
    phone TEXT DEFAULT '',
    avatar_url TEXT DEFAULT '',
    last_login_at TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Case-insensitive uniqueness; multiple NULL usernames remain allowed.
CREATE UNIQUE INDEX idx_users_username_nocase
    ON users(username COLLATE NOCASE);

-- Existing students table, extended with the roster section label.
CREATE TABLE students (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    roll_number TEXT NOT NULL UNIQUE,  -- stored uppercase
    department TEXT NOT NULL DEFAULT 'Artificial Intelligence and Machine Learning',
    section TEXT NOT NULL DEFAULT '',  -- text label from the uploaded roster
    academic_year_id INTEGER REFERENCES academic_years(id) ON DELETE SET NULL,
    semester_id INTEGER REFERENCES semesters(id) ON DELETE SET NULL,
    section_id INTEGER REFERENCES sections(id) ON DELETE SET NULL,
    batch_year TEXT DEFAULT '',
    cgpa REAL DEFAULT 0.0,
    mentor_faculty_id INTEGER REFERENCES faculty(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Audit metadata for each upload. report_json holds the row-by-row report.
-- Temporary passwords are deliberately absent from this table.
CREATE TABLE student_import_batches (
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
```

Upgrade statements for an older database:

```sql
ALTER TABLE users ADD COLUMN username TEXT;
ALTER TABLE users ADD COLUMN must_change_password INTEGER NOT NULL DEFAULT 0;
ALTER TABLE users ADD COLUMN password_changed_at TEXT;
ALTER TABLE students ADD COLUMN section TEXT NOT NULL DEFAULT '';
CREATE UNIQUE INDEX IF NOT EXISTS idx_users_username_nocase
    ON users(username COLLATE NOCASE);
```

## 2. Required file format

Accepted files: `.csv`, `.xlsx`, `.xlsm` (legacy `.xls` must be saved as `.xlsx`).

The header row must contain these five columns (case-insensitive; common aliases
such as `full_name`, `dept`, and `roll_no` are also accepted):

| Column | Required | Rules |
| --- | --- | --- |
| `name` | yes | 2-120 characters |
| `roll_number` | yes | 2-40 characters; letters, digits, `_`, `-`; stored uppercase |
| `email` | yes | valid email address; stored lowercase |
| `department` | yes | 2-120 characters |
| `section` | yes | 1-40 characters (`A`, `B`, or `Section A`) |
| `batch_year` | no | up to 20 characters |

> Excel tip: format the `roll_number` column as **Text** before entering values.
> Otherwise Excel may drop leading zeros or turn long roll numbers into
> scientific notation.

CSV template: [`backend/samples/students_bulk_import.csv`](../backend/samples/students_bulk_import.csv)
(it contains only the header row so no fictitious students are shipped):

```csv
name,roll_number,email,department,section
Student Full Name,ROLL_NUMBER,student@institution.edu,Department Name,Section A
```

Validation behaviour:

- Missing required columns reject the whole file with HTTP `422`.
- Invalid emails, empty fields, bad roll formats, and duplicate roll numbers or
  emails are reported per row. **All rows in an internal duplicate group are
  rejected**, so there is no arbitrary winner.
- Rows that already exist in the database are reported as `skipped`.
- Valid rows are still created even if other rows fail validation.
- The response includes a row-by-row `report` with `status` equal to `created`,
  `skipped`, or `error`.
- Each new row is hashed with PBKDF2, so very large rosters take longer. Split
  them if your reverse proxy has a short request timeout.

## 3. API endpoints

All routes are under `/api/v1`. Administrator routes require a
`SUPER_ADMIN` bearer token.

The bundled frontend integrates this module: the login page accepts an email or
roll number and prompts for the mandatory password change, while the Super Admin
People panel uploads CSV/XLSX rosters and offers the one-time credentials
download (or temporary-password generation on reset).

| Method | Path | Access | Purpose |
| --- | --- | --- | --- |
| `POST` | `/admin/students/imports` | Super Admin | Upload CSV/XLSX and generate accounts |
| `POST` | `/admin/students/bulk-import` | Super Admin | Deprecated alias; uses the same new roster format |
| `GET` | `/admin/students/imports` | Super Admin | List recent import batches |
| `GET` | `/admin/students/imports/{batch_id}` | Super Admin | Read the retained row-by-row report |
| `GET` | `/admin/students/imports/{batch_id}/credentials?token=...` | Super Admin | One-time credentials CSV download |
| `POST` | `/admin/students/{student_id}/reset-password` | Super Admin | Generate a new temporary password (omit body) |
| `POST` | `/auth/login` | Public | Login with `username` or `email` + password |
| `POST` | `/auth/change-password` | Authenticated | Mandatory first-login password change |
| `POST` | `/auth/refresh` | Public | Refresh an access token |

### Upload response

```json
{
  "batch_id": 7,
  "filename": "students_bulk_import.csv",
  "total_rows": 5,
  "created": 4,
  "skipped": 1,
  "errors": 0,
  "report": [
    {
      "row_number": 2,
      "status": "created",
      "name": "Aarav Sharma",
      "roll_number": "25AIML101",
      "email": "aarav.sharma@example.edu",
      "department": "Artificial Intelligence and Machine Learning",
      "section": "A",
      "message": "Student account created. The temporary password is in the one-time credentials CSV.",
      "errors": []
    }
  ],
  "credentials_file": {
    "url": "/api/v1/admin/students/imports/7/credentials?token=...",
    "expires_in_seconds": 300,
    "one_time": true,
    "warning": "Download this file immediately. The link stops working after the first successful download or when it expires."
  }
}
```

The credentials CSV has exactly two columns:

```csv
username,temporary_password
25aiml101,Kp7vR2mXq9
```

The second download attempt returns `410 Gone`. If the link is lost, re-upload
the affected rows (existing accounts are skipped) or use the per-student reset
endpoint.

## 4. Example requests

Set variables first (PowerShell syntax shown; bash equivalents follow):

```powershell
$API = "http://127.0.0.1:8000/api/v1"
$ADMIN_TOKEN = "<paste access_token from admin login>"
```

### 4.1 Admin login (existing email-based login still works)

```bash
curl -X POST http://127.0.0.1:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@example.edu","password":"<ADMIN_PASSWORD>"}'
```

```powershell
$login = Invoke-RestMethod -Method Post -Uri "$API/auth/login" `
  -ContentType "application/json" `
  -Body (@{ email = "admin@example.edu"; password = "<ADMIN_PASSWORD>" } | ConvertTo-Json)
$ADMIN_TOKEN = $login.access_token
```

### 4.2 Create and upload a roster

Copy the header-only template and add the real student rows in Excel or a text
editor:

```bash
cp backend/samples/students_bulk_import.csv roster.csv
# Add rows using the columns shown in section 2, then:
curl -X POST http://127.0.0.1:8000/api/v1/admin/students/imports \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  -F "file=@roster.csv"
```

```powershell
Copy-Item "backend\samples\students_bulk_import.csv" "roster.csv"
# Add rows using the columns shown in section 2, then:
$result = Invoke-RestMethod -Method Post -Uri "$API/admin/students/imports" `
  -Headers @{ Authorization = "Bearer $ADMIN_TOKEN" } `
  -Form @{ file = Get-Item "roster.csv" }
$result | ConvertTo-Json -Depth 10
```

To test Excel instead, send `roster.xlsx`; the parser uses the first worksheet.

### 4.3 Download credentials once

Use the relative URL from `credentials_file.url`:

```bash
curl -L "http://127.0.0.1:8000/api/v1/admin/students/imports/7/credentials?token=<TOKEN>" \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  -o student_credentials_batch_7.csv
```

Second request:

```bash
# HTTP 410 Gone - intentionally unavailable
curl -i "http://127.0.0.1:8000/api/v1/admin/students/imports/7/credentials?token=<TOKEN>" \
  -H "Authorization: Bearer $ADMIN_TOKEN"
```

### 4.4 Student login with roll-number username

```bash
curl -X POST http://127.0.0.1:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"25aiml101","password":"Kp7vR2mXq9"}'
```

Example response:

```json
{
  "access_token": "...",
  "refresh_token": "...",
  "token_type": "bearer",
  "must_change_password": true,
  "user": {
    "id": 42,
    "email": "aarav.sharma@example.edu",
    "username": "25aiml101",
    "full_name": "Aarav Sharma",
    "role": "STUDENT",
    "must_change_password": true
  }
}
```

Login accepts the roll number in `username`, `identifier`, or even the legacy
`email` field, so the existing frontend does not need a separate endpoint.

### 4.5 Forced first-login password change

Before changing the password, normal portal endpoints return `403` with
`X-Password-Change-Required: true`. `/auth/me` and `/auth/change-password`
remain available. The login and refresh responses also include
`must_change_password` and the same `X-Password-Change-Required` header.

```bash
curl -X POST http://127.0.0.1:8000/api/v1/auth/change-password \
  -H "Authorization: Bearer $STUDENT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"current_password":"Kp7vR2mXq9","new_password":"AaravSecure2026"}'
```

The response clears the flag and returns a fresh token pair:

```json
{
  "message": "Password changed successfully.",
  "must_change_password": false,
  "access_token": "...",
  "refresh_token": "...",
  "token_type": "bearer"
}
```

### 4.6 Admin reset: generate a new temporary password

Omit the request body. The temporary password is returned **once** in this
response and is never stored in plain text.

```bash
curl -X POST http://127.0.0.1:8000/api/v1/admin/students/42/reset-password \
  -H "Authorization: Bearer $ADMIN_TOKEN"
```

```json
{
  "student_id": 42,
  "roll_number": "25AIML101",
  "username": "25aiml101",
  "temporary_password": "Rt6nW4pYc8",
  "must_change_password": true,
  "message": "A new temporary password was generated. Deliver it to the student securely; it will not be shown again."
}
```

The legacy explicit-reset body is still supported and creates a permanent
password without forcing a change. Explicit passwords must meet the same policy
(at least 8 characters with lowercase, uppercase, and a digit):

```bash
curl -X POST http://127.0.0.1:8000/api/v1/admin/students/42/reset-password \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"new_password":"AdminChosen2026"}'
```

### 4.7 Role enforcement

```bash
# Student token attempting an admin import -> 403
curl -X POST http://127.0.0.1:8000/api/v1/admin/students/imports \
  -H "Authorization: Bearer $STUDENT_TOKEN" \
  -F "file=@roster.csv"
```

### 4.8 Error examples

Missing column (`department`):

```json
{
  "detail": "Missing required column(s): department. Expected header: name,roll_number,email,department,section"
}
```

Invalid email and duplicate roll number are returned inside the normal upload
response:

```json
{
  "row_number": 4,
  "status": "error",
  "roll_number": "25AIML103",
  "email": "not-an-email",
  "errors": [
    "email 'not-an-email' is not a valid email address.",
    "Duplicate roll_number '25AIML103' also appears on row(s) 5. Every duplicate is rejected."
  ],
  "message": "Row rejected. Correct the listed issue(s) and re-upload."
}
```

## 5. Rate limiting and sanitization

- Login failures are limited to **5 per (IP + identifier)** and **25 per IP**
  in a rolling 15-minute window. A blocked request returns `429` with a
  `Retry-After` header. The counters are process-local, matching the current
  single-process deployment; use a shared store if running multiple workers.
- Unknown accounts and wrong passwords return the same `401` message to prevent
  account enumeration. A dummy password verification keeps timing comparable.
- All values are trimmed, Unicode-normalised, stripped of control characters,
  length-checked, and inserted with parameterized SQL.
- Uploaded files are limited to 15 MB and 1000 data rows by default.
- Temporary passwords are generated with `secrets`, always contain lowercase,
  uppercase, and digits, and are hashed with PBKDF2-HMAC-SHA256 (260,000
  iterations, random per-user salt).
- Passwords are never written to audit logs, API reports, or SQLite.

Configurable environment variables:

```dotenv
LOGIN_MAX_FAILED_ATTEMPTS=5
LOGIN_IP_MAX_FAILED_ATTEMPTS=25
LOGIN_FAILURE_WINDOW_SECONDS=900
BULK_IMPORT_MAX_ROWS=1000
CREDENTIAL_LINK_TTL_SECONDS=300
```

## 6. One-time credentials storage

The generated credentials CSV is kept only in process memory for 300 seconds
(configurable). The download endpoint deletes the entry before returning the
response, which guarantees exactly-once delivery. This is appropriate for the
current single-process deployment. If the API is later scaled to multiple
workers, move the one-time store to Redis or another shared store. Restarting
the API invalidates outstanding links safely; use individual password resets or
re-upload the roster (existing rows are skipped) if that happens.

## 7. Implementation files

- `backend/app/services/student_import.py` — CSV/XLSX parsing, validation,
  account creation, row reports
- `backend/app/services/credential_vault.py` — one-time credentials vault
- `backend/app/core/rate_limit.py` — login failure limiter
- `backend/app/api/admin_routes.py` — import/reset endpoints
- `backend/app/api/auth_routes.py` — username/email login, forced password change
- `backend/app/core/auth.py` — first-login endpoint guard
- `backend/app/database/db.py` — schema and idempotent migrations
- `backend/tests/test_platform.py` — end-to-end tests for the module
