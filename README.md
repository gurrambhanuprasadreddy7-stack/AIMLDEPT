# VEMU Institute of Technology — Department of AI&ML Platform

A full-stack departmental public website and academic management ecosystem for the
**Department of Artificial Intelligence and Machine Learning (AI&ML)** at VEMU
Institute of Technology.

The repository contains a React/TypeScript frontend, a FastAPI backend, and a
separate code-execution service. Local development runs without Docker; production
coding execution uses a locked-down Docker sandbox.

![VEMU AI&ML Platform overview](docs/vemu-aiml-platform-overview.jpeg)

## What is implemented

### Public website
- Home page with the bundled VEMU campus photograph, navy overlay, department
  highlights, stats, notices, events, gallery preview, and calls to action.
- About, Academics, Faculty directory and profiles, Laboratories and laboratory
  detail pages, Research, Student Activities, Placements, Events, Gallery, and
  Contact pages.
- All institutional content that is not officially supplied is stored as a
  clearly labelled placeholder that an administrator can replace.

### Portals and RBAC
Five roles are enforced by the backend and reflected in the frontend:
`SUPER_ADMIN`, `HOD`, `FACULTY`, `STUDENT`, and `PLACEMENT_COORDINATOR`.

- Student portal: profile, attendance, year materials, placement preparation,
  MCQ exams, coding exams, results, timetable/fees, campus hub, and notifications.
- Faculty portal: attendance marking, reports, year materials, content and
  question-bank management.
- HOD portal: attendance reports, corrections, content, year materials, and
  departmental oversight.
- Placement coordinator portal: placement preparation, content, and reports.
- Admin portal: users/roles, website content, faculty, labs, events, announcements,
  publications, projects, placements, enquiries, question banks, coding problems,
  settings, audit logs, and Excel/PDF exports.

Public admin registration is disabled. The first Super Admin is created once with
a setup token.

### Academic modules
- Attendance with Present/Absent/On Duty marking, duplicate protection, edit
  windows, HOD corrections, threshold warnings, and Excel/PDF exports.
- MCQ examinations with categories, timed attempts, auto-save, question palette,
  backend-only grading, and result review.
- Coding examinations in C, Python 3, and Java with sample runs, hidden tests,
  partial marking, and a locally bundled Monaco editor.
- Placement preparation, aptitude/technical question banks, reports, and
  administrative content management.

## Stack

| Layer | Technology |
| --- | --- |
| Frontend | React 18, TypeScript, Vite, Tailwind CSS |
| Backend | Python, FastAPI, JWT, MongoDB (PyMongo) |
| Code execution | Separate FastAPI executor; Docker sandbox in production, process limits for local development |
| Exports | openpyxl (Excel), ReportLab (PDF) |
| Fonts | Self-hosted Inter and Poppins WOFF2 files |
| Editor | Monaco bundled locally and lazy-loaded with the exam pages |

## Local development (Windows, Linux, or macOS — no Docker)

The backend requires **MongoDB**: either a local server (`mongodb://127.0.0.1:27017`)
or a MongoDB Atlas cluster. Set `MONGODB_URI` (and `MONGODB_DB`, default
`vemu_aiml`) in `backend/.env` or the environment. On first use the launcher
creates `backend/.env` from `.env.example`, which defaults to a local MongoDB;
edit `MONGODB_URI` there if you use Atlas.

### Quick start (recommended)

Install **Python 3.10+** and **Node.js 18+**, then run this from the project root
(the folder that contains `run.py`, `backend`, and `frontend`):

```bash
# Linux/macOS
python3 run.py

# Windows PowerShell / Command Prompt
py run.py
```

The launcher creates `backend/.venv` and installs dependencies when needed,
creates `backend/.env` with fresh secrets on first use, starts the executor, API,
and frontend, and prints:

- the local URL: `http://127.0.0.1:5173`
- the LAN URL for phones and other laptops: `http://<computer-ip>:5173`

Use `py run.py --check` (Windows) or `python3 run.py --check` (Linux/macOS) to
validate the environment without starting services. On Windows you can also double-click `START_LOCAL.bat`; on Linux/macOS
run `bash START_LOCAL.sh` (or make it executable with `chmod +x` first).

Starting `run.py` again while the platform is already up prints the existing
URLs and exits cleanly instead of failing with a port conflict. If a previous
run left only some services behind, a new start reports which process holds the
port. Stop the services with:

```bash
py run.py --stop        # Windows
python3 run.py --stop   # Linux/macOS
```

To stop and immediately start a fresh copy, use `--restart` instead.
`--free-ports` remains an alias for `--stop`. Stopping only affects listeners
that look like development servers (`uvicorn`, `vite`, `npm`, `node`, or
`python`); other services are reported and left untouched.

> **Frontend dependencies live in `frontend/`.** Run `npm install` there, not in
> `backend/` (the backend is Python and has no `package.json`). Frontend-only npm
> commands such as `npm run build` also run in `frontend/`. From the project
> root, `npm run dev` starts the full platform through `run.py`, while
> `npm run build` and `npm run preview` forward to `frontend/`. Running
> `npm run dev` inside `frontend/` while the platform is up prints the existing
> URLs instead of a Vite "Port 5173 is already in use" error; use
> `npm run dev:force -- --port 5174` to start a second frontend on another port
> (the development CORS defaults already allow ports 5173 and 5174).

### Manual start

### 1. Backend

Windows PowerShell:
```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env and replace every CHANGE_ME value
python app\database\init_db.py
```

Linux/macOS:
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
# Edit .env and replace every CHANGE_ME value
python app/database/init_db.py
```

Start the services in two terminals:

```powershell
# Terminal 1 — isolated code execution service
python -m uvicorn executor.executor_service:app --host 127.0.0.1 --port 8100
```

```powershell
# Terminal 2 — main API
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

The API is available at `http://127.0.0.1:8000`; interactive API docs are at
`/api/docs` outside production.

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`. Normal development uses same-origin `/api/v1`
requests through the Vite proxy, so `frontend/.env` does not need an API URL.
The proxy also serves `/uploads`, and Vite listens on all interfaces so the same
frontend works on another laptop or phone.

### 3. Mobile and other laptops

1. Connect the phone/laptop to the same Wi-Fi or LAN.
2. Start the app with `py run.py` on Windows or `python3 run.py` on
   Linux/macOS (or `npm run dev` in `frontend`).
3. Open the **Network** URL printed by Vite or `run.py`, for example
   `http://192.168.1.25:5173`.
4. If the page does not load, allow **Node.js** through the computer firewall
   for the active network profile (**Private**, or **Public** if Windows marks
   the Wi-Fi that way). On Windows the first launch usually shows this prompt;
   on Linux/macOS allow the Vite port in the firewall.

Only port `5173` needs to be reachable from the phone. Vite forwards API and
upload requests to the backend on `127.0.0.1:8000`, which keeps the API and code
executor off the network. To use a separate API host instead, set
`VITE_API_BASE_URL` before building and add the frontend origin to
`CORS_ORIGINS` in `backend/.env`.

### 4. First Super Admin (clean database)

Initialization deliberately creates **no user accounts and no sample academic
records**. The first account is created once through the secure setup flow:

1. Start the app with `py run.py` on Windows or `python3 run.py` on Linux/macOS.
   On first use it creates `backend/.env` with a random `ADMIN_SETUP_TOKEN` and
   prints the token once. If you already have `backend/.env`, use the value
   already stored there.
2. Open `/admin/setup` and submit the token plus the Super Admin, HOD, and
   Faculty account details (name, unique email, and a strong password for each).
   All three accounts and their linked faculty profiles are created together.
3. Rotate or remove the setup token after the accounts exist. The endpoint returns
   `409` once a Super Admin has been created.

Additional faculty/HOD, placement coordinator, and student accounts can be created
from the admin portal, along with real department content. There are no pre-seeded
demo logins, students, attendance records, MCQs, or coding problems. The automated
test suite builds its own isolated fixtures and never touches the development
database.

The equivalent API call is documented in
[`docs/DEPLOYMENT_GODADDY.md`](docs/DEPLOYMENT_GODADDY.md).

## Deploy on Render (coding disabled)

The repository includes a Render Blueprint ([`render.yaml`](render.yaml)) that
creates two native services:

- **`vemu-aiml-api`** — FastAPI backend using MongoDB Atlas, with uploads and
  backup archives on a 1 GB persistent disk.
- **`vemu-aiml-web`** — React/Vite static site served from Render's CDN.

Coding execution is disabled in this Blueprint because Render's native runtime
cannot provide the required Docker sandbox. Use the Docker/VPS deployment to
enable C, Python, and Java submissions.

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/gurrambhanuprasadreddy957-svg/vemu-AI-ML)

A persistent disk requires a paid Render instance (about $7/month); the static
site is free. The database lives in MongoDB Atlas (the free M0 tier is enough
for a single department) or another MongoDB deployment; Render's disk stores only
uploads and backup archives. See [Deploy on Render](docs/DEPLOY_RENDER.md) for
the first-admin setup, environment variables, custom domains, backups, and
coding status and troubleshooting.

## Production safeguards

- With `ENVIRONMENT=production`, the API refuses to start if `JWT_SECRET_KEY`,
  `ADMIN_SETUP_TOKEN`, or `EXECUTOR_SHARED_SECRET` is still a placeholder or is
  too short, if CORS contains `*`, if alert delivery is misconfigured, or if the
  executor is not explicitly sandboxed. API docs and the OpenAPI schema are
  disabled.
- JWTs carry a per-user `token_version`. Password changes, admin resets, and
  explicit logout revoke every previously issued access and refresh token.
- Rate limits apply to `/api/` traffic only; health checks and uploaded media do
  not consume a client's per-minute budget.
- Every upload path enforces `MAX_UPLOAD_MB` while streaming the body and
  validates file signatures against the extension, so renamed executables and
  oversized requests are rejected.
- Portal-only documents are streamed through authorized endpoints; only
  `/uploads/images` is public.
- The backend sends HSTS, CSP, `nosniff`, frame-denial, referrer, permissions,
  and request-ID headers. Authenticated API responses are marked `no-store`.
- `backup_cli.py` takes a consistent, checksummed MongoDB + uploads archive,
  verifies it, applies retention, and supports a guarded restore.
- SMS/WhatsApp/email dispatches are signed and POSTed to a relay. Production
  returns `503` instead of reporting a local-only dispatch as delivered.
- The executor reads the same `backend/.env` as the API, uses a constant-time
  secret comparison, caps concurrency, caps output size, and runs production
  code in Docker with no network, a read-only root filesystem, dropped
  capabilities, and memory/PID/CPU limits.
- `.github/workflows/ci.yml` runs the backend suite, `pip check`, the frontend
  type-check/build, and repository hygiene checks on every push.

## Code execution requirements

Production uses the Docker sandbox. Build it once on the execution host:

```bash
docker build -t vemu-executor:latest backend/executor
```

The image contains Python 3, GCC, and a full JDK. Set
`EXECUTOR_SANDBOX=docker`; production refuses `auto` and refuses the unsandboxed
process runner unless `EXECUTOR_ALLOW_UNSANDBOXED=true` is set explicitly.

For local development, `EXECUTOR_SANDBOX=auto` uses Docker when the daemon is
reachable and otherwise falls back to the process runner (POSIX rlimits or
Windows Job Objects). The fallback is for development only. If the executor is
unavailable in production, coding submissions fail closed with a clear error
instead of silently running outside the sandbox.

Never expose port 8100 publicly.

## Backups

```bash
cd backend
python backup_cli.py create          # consistent DB snapshot + uploads, verified
python backup_cli.py list
python backup_cli.py verify backups/vemu-backup-YYYYMMDD-HHMMSS.zip
python backup_cli.py prune --days 30
python backup_cli.py restore backups/vemu-backup-YYYYMMDD-HHMMSS.zip --force
```

Stop the API and executor before restoring. Restore validates the archive,
replaces the MongoDB collections from the snapshot, saves the previous database
as `pre-restore-*.json` in `BACKUP_DIR`, and keeps the previous uploads as
`uploads.pre-restore`. A daily systemd timer is provided in `deploy/`.
Super Admins can also create and download archives from `/api/v1/admin/backups`.
Keep a copy off the server; a backup on the same disk does not survive disk loss.

## Verification

```bash
# Backend tests
cd backend
.venv\Scripts\python.exe -m pytest tests -q   # Windows
# .venv/bin/python -m pytest tests -q          # Linux/macOS

# Frontend production build
cd frontend
npm run build
```

At the last verification on this machine: **32 backend tests passed** and the
frontend production build succeeded without errors or warnings. The suite
includes clean-install, production-configuration, upload-signature, backup,
webhook-signing, session-revocation, and Docker-command tests. Monaco is bundled
locally and isolated in a lazy-loaded exam chunk, so the built site is
self-contained and makes no external CDN requests.

## Self-hosted assets and privacy

- Fonts are stored under `frontend/src/assets/fonts` and declared with local
  `@font-face` rules in `frontend/src/styles/fonts.css`. The application makes no
  request to Google Fonts or any other font CDN.
- Monaco Editor is installed from npm, bundled by Vite, and configured in
  `frontend/src/coding/monacoSetup.ts`. It does not load JavaScript or CSS from a
  CDN at runtime.
- The VEMU logo is bundled at `frontend/src/assets/vemu-logo.png`; the campus hero
  fallback is `frontend/src/assets/vemu-campus.jpeg`.
- Administrators can override the hero image with an official campus photo URL.

## Database status

The data-access layer uses **MongoDB** through PyMongo
(`backend/app/database/db.py`). Configure `MONGODB_URI` and `MONGODB_DB` in
`backend/.env`; `backend/.env.example` shows both Atlas (`mongodb+srv://...`)
and self-hosted (`mongodb://...`) URI examples. Collections, indexes, and numeric
`id` counters are initialized automatically at startup, and production refuses
to start when `MONGODB_URI` or `MONGODB_DB` is missing or malformed. The
automated test suite uses an in-process mongomock database (`USE_MONGOMOCK=1`),
so no MongoDB server is needed to run the tests.

## Documentation

- [Deploy on Render (no Docker)](docs/DEPLOY_RENDER.md)
- [Production deployment and GoDaddy DNS](docs/DEPLOYMENT_GODADDY.md)
- `backend/.env.example` — backend configuration template
- `frontend/.env.example` — frontend API base URL template

## Honest content policy

No official faculty names, placement figures, accreditation claims, or campus
photos are fabricated. Baseline initialization creates no demo accounts, students,
questions, or coding problems. Institutional placeholders are marked with
`is_placeholder` and the admin UI labels them for replacement. Replace placeholder
content with verified department information before publishing.
