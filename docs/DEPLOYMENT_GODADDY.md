# Production Deployment & GoDaddy Custom Domain Guide

This guide deploys:

- **Frontend**: static files from `frontend/dist` on Cloudflare Pages, Netlify,
  Vercel, or an Nginx static host.
- **Backend**: an Ubuntu 22.04/24.04 VPS running a `systemd` service behind
  Nginx and Let's Encrypt HTTPS.
- **Code executor**: the same VPS, using a locked-down Docker container
  (`--network none`, read-only root filesystem, dropped capabilities).
- **Database**: **MongoDB** (MongoDB Atlas or a self-hosted MongoDB server),
  configured with `MONGODB_URI` and `MONGODB_DB`. See
  [Database](#10-database) for connection and backup details.

## Before you start: honest production status

1. The data layer uses PyMongo in `backend/app/database/db.py` and talks
   exclusively to MongoDB. Configure a reachable MongoDB server or Atlas cluster
   through `MONGODB_URI`; the API refuses to start in production if
   `MONGODB_URI` or `MONGODB_DB` is missing or malformed.
2. Coding execution in production requires Docker. Set
   `EXECUTOR_SANDBOX=docker` and build the sandbox image below. If the host cannot
   run Docker, set `EXECUTOR_SANDBOX=disabled`; the API will return HTTP 503 for
   coding submissions instead of running student code unsandboxed.
3. Campus photography, faculty details, placements, and institutional statistics
   remain clearly labelled placeholders until an administrator replaces them with
   verified data.
4. Production must set `ENVIRONMENT=production` (enables production security
   behavior and disables API docs) and use unique secrets.

## 1. Server prerequisites

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip nginx \
  certbot python3-certbot-nginx curl docker.io
sudo systemctl enable --now docker
```

The C, Python, and Java toolchains live inside the sandbox image, not on the
host. Verify Docker:

```bash
docker version
```

Node.js 18+ is only needed on the machine that builds the frontend; it is not
required on the API server.

### MongoDB

Use either **MongoDB Atlas** (recommended, managed backups and no database
maintenance on the VPS) or a self-hosted MongoDB 7 server:

- **Atlas:** create a cluster (the free M0 tier is enough for one department),
  create a database user, add the VPS public IP under **Network Access**, and
  copy the `mongodb+srv://...` connection string.
- **Self-hosted:** install MongoDB Community from MongoDB's official apt
  repository for your Ubuntu release, bind it to `127.0.0.1`, create an
  application user, and use a URI such as
  `mongodb://vemu:<url-encoded-password>@127.0.0.1:27017/?authSource=admin`.

Set `MONGODB_URI` and `MONGODB_DB=vemu_aiml` in `backend/.env` below. Never expose
the database port to the public internet.

## 2. Create service users and deploy the code

```bash
sudo useradd --system --create-home --shell /usr/sbin/nologin vemu
sudo usermod -aG docker vemu
sudo mkdir -p /opt/vemu-aiml
sudo chown -R vemu:vemu /opt/vemu-aiml
```

Upload or clone the project so the backend lives at
`/opt/vemu-aiml/backend`. Then:

```bash
sudo -u vemu python3 -m venv /opt/vemu-aiml/backend/.venv
sudo -u vemu /opt/vemu-aiml/backend/.venv/bin/pip install --upgrade pip
sudo -u vemu /opt/vemu-aiml/backend/.venv/bin/pip install -r /opt/vemu-aiml/backend/requirements.txt
```

Build the sandbox image:

```bash
cd /opt/vemu-aiml
sudo docker build -t vemu-executor:latest backend/executor
sudo docker run --rm vemu-executor:latest gcc --version
sudo docker run --rm vemu-executor:latest python3 --version
sudo docker run --rm vemu-executor:latest javac -version
```

Create `/opt/vemu-aiml/backend/.env` from `.env.example` and set at least:

```ini
ENVIRONMENT=production
JWT_SECRET_KEY=<64-byte random value>
ADMIN_SETUP_TOKEN=<one-time random value>
CORS_ORIGINS=https://aiml.vemu.org,https://students.vemu.org
TRUST_PROXY_HEADERS=true
EXECUTOR_SERVICE_URL=http://127.0.0.1:8100
EXECUTOR_SHARED_SECRET=<long random value>
EXECUTOR_MAX_CONCURRENCY=2
EXECUTOR_SANDBOX=docker
EXECUTOR_DOCKER_IMAGE=vemu-executor:latest
CODING_EXECUTION_ENABLED=true
MONGODB_URI=mongodb+srv://<user>:<password>@<cluster>.mongodb.net/?retryWrites=true&w=majority
MONGODB_DB=vemu_aiml
# Self-hosted example instead of Atlas:
# MONGODB_URI=mongodb://vemu:<url-encoded-password>@127.0.0.1:27017/?authSource=admin
UPLOAD_DIR=/var/lib/vemu-aiml/uploads
BACKUP_DIR=/var/backups/vemu-aiml
```

Keep uploads and backups outside the application directory so a deploy does not
overwrite them:

```bash
sudo mkdir -p /var/lib/vemu-aiml /var/backups/vemu-aiml
sudo chown -R vemu:vemu /var/lib/vemu-aiml /var/backups/vemu-aiml
```

With `ENVIRONMENT=production`, the backend refuses to start if a secret is still a
`CHANGE_ME` placeholder, if CORS contains `*`, if an alert webhook lacks HTTPS or
a signing secret, or if the executor is not explicitly sandboxed. This is
intentional: a failed start is safer than a silent downgrade.

Generate secrets with:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(64))"
```

Restrict the environment file:

```bash
sudo chown vemu:vemu /opt/vemu-aiml/backend/.env
sudo chmod 600 /opt/vemu-aiml/backend/.env
```

Initialize the clean schema (no demo accounts, sample question banks, or sample
student records):

```bash
cd /opt/vemu-aiml/backend
sudo -u vemu env ENVIRONMENT=production .venv/bin/python app/database/init_db.py
```

This seeds institutional placeholder content, roles, and academic scaffolding only.
Create the first Super Admin through the one-time setup token, then add real users
and content from the admin portal.

## 3. systemd services

Create `/etc/systemd/system/vemu-executor.service`:

```ini
[Unit]
Description=VEMU AI&ML Isolated Code Execution Service
After=network.target docker.service
Requires=docker.service

[Service]
User=vemu
Group=vemu
WorkingDirectory=/opt/vemu-aiml/backend
EnvironmentFile=/opt/vemu-aiml/backend/.env
ExecStart=/opt/vemu-aiml/backend/.venv/bin/uvicorn executor.executor_service:app --host 127.0.0.1 --port 8100 --workers 1
Restart=always
RestartSec=3
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
```

The `vemu` user is in the `docker` group so the executor can start sandbox
containers. Membership in `docker` is host-root-equivalent; keep the executor
process, its secret, and the host otherwise locked down. Never expose port 8100.

Create `/etc/systemd/system/vemu-backend.service`:

```ini
[Unit]
Description=VEMU AI&ML FastAPI Backend
After=network.target vemu-executor.service
Requires=vemu-executor.service

[Service]
User=vemu
Group=vemu
WorkingDirectory=/opt/vemu-aiml/backend
EnvironmentFile=/opt/vemu-aiml/backend/.env
# Keep one API worker so the in-process rate-limit and one-time credential
# stores stay consistent. Use a shared store before adding workers.
ExecStart=/opt/vemu-aiml/backend/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
Restart=always
RestartSec=3
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
```

Enable and start both:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now vemu-executor vemu-backend
sudo systemctl status vemu-executor vemu-backend
curl http://127.0.0.1:8000/health
```

`/health` returns `503` if the database or upload directory is unavailable, so a
load balancer or uptime monitor can detect a broken instance.

## 4. Nginx reverse proxy and HTTPS

Create `/etc/nginx/sites-available/api-aiml.vemu.org`:

```nginx
server {
    listen 80;
    server_name api-aiml.vemu.org;

    client_max_body_size 20m;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        # Overwrite, do not append: the API trusts the last X-Forwarded-For
        # entry, so a client-supplied header must be discarded here.
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        # Coding submissions can run several test cases; keep this longer than
        # the executor client's 300-second maximum.
        proxy_read_timeout 360s;
        proxy_send_timeout 360s;
    }
}
```

Enable it and issue a certificate:

```bash
sudo ln -s /etc/nginx/sites-available/api-aiml.vemu.org /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
sudo certbot --nginx -d api-aiml.vemu.org
```

Set these production values:

- Backend `.env`: `CORS_ORIGINS=https://aiml.vemu.org,https://students.vemu.org`
- Backend `.env`: `TRUST_PROXY_HEADERS=true` (Nginx overwrites `X-Forwarded-For`)
- Frontend build: `VITE_API_BASE_URL=https://api-aiml.vemu.org`
- Keep `client_max_body_size` above `MAX_UPLOAD_MB`; the API enforces the exact
  per-file limit.

## 5. Build and publish the frontend

On the build machine:

```bash
cd frontend
cp .env.example .env
# Edit .env:
# VITE_API_BASE_URL=https://api-aiml.vemu.org
npm ci
npm run build
```

Upload the contents of `frontend/dist` to your static host. Configure an SPA
fallback so every non-file route returns `index.html`:

- Cloudflare Pages: automatic for a Vite SPA.
- Netlify: add `/* /index.html 200`.
- Nginx: use `try_files $uri $uri/ /index.html;`.
- Vercel: automatic for Vite.

The build is self-contained: Inter/Poppins fonts and Monaco Editor are bundled
locally, and the site makes no external font or editor-CDN requests. Serve it
with the security headers in `deploy/nginx-frontend-security.conf` (or the
equivalent headers in your static host). Update `connect-src`, `img-src`, and
`media-src` in that policy if the API hostname differs, and keep
`worker-src 'self' blob:` so Monaco's language workers continue to load.

## 6. GoDaddy DNS

In **GoDaddy → My Products → DNS Management** for the college domain:

1. **Public frontend (`aiml.vemu.org`)**: add a `CNAME` record for `aiml`
   pointing to the static host target (for example
   `vemu-aiml.pages.dev`).
2. **API (`api-aiml.vemu.org`)**: add an `A` record pointing to the VPS public
   IPv4 address.
3. **Student portal (`students.vemu.org`)**: add a `CNAME` record for `students`
   pointing to the same frontend target.

Verify DNS:

```bash
dig aiml.vemu.org
dig api-aiml.vemu.org
dig students.vemu.org
```

Add both frontend hostnames as custom domains in the static host and allow them in
backend CORS. The router detects `students.*` and sends visitors to
`/student/login` and the student portal.

## 7. First Super Admin

Open `https://aiml.vemu.org/admin/setup` and submit the same
`ADMIN_SETUP_TOKEN` configured in `.env`, together with the Super Admin, HOD,
and Faculty account details (unique email and a strong unique password for each).
All three accounts and the linked HOD/Faculty profiles are created in one step.

Equivalent API request:

```bash
curl -X POST https://api-aiml.vemu.org/api/v1/auth/setup-admin \
  -H "Content-Type: application/json" \
  -d '{
    "setup_token": "YOUR_ONE_TIME_SETUP_TOKEN",
    "email": "admin@vemu.org",
    "full_name": "Department Super Admin",
    "password": "StrongUniquePassword!2026",
    "hod": {
      "email": "hod@vemu.org",
      "full_name": "Head of Department",
      "password": "StrongHodPassword!2026"
    },
    "faculty": {
      "email": "faculty@vemu.org",
      "full_name": "Faculty Member",
      "password": "StrongFacultyPassword!2026"
    }
  }'
```

The endpoint refuses a second Super Admin with HTTP `409`. After setup, rotate the
setup token and restart the backend. Keep the admin password in a password
manager; there is no public admin registration.

## 8. Backups and restore

The platform ships a backup command that snapshots every MongoDB collection to
Extended JSON, hashes the snapshot, and stores the database snapshot plus all
uploads in one verified ZIP archive:

```bash
cd /opt/vemu-aiml/backend
sudo -u vemu .venv/bin/python backup_cli.py create
sudo -u vemu .venv/bin/python backup_cli.py list
```

Install the provided daily timer:

```bash
sudo cp /opt/vemu-aiml/deploy/vemu-backup.service /etc/systemd/system/
sudo cp /opt/vemu-aiml/deploy/vemu-backup.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now vemu-backup.timer
sudo systemctl list-timers vemu-backup.timer
```

The timer runs at 02:30 with a random delay and keeps 14 days by default
(`BACKUP_RETENTION_DAYS`). Verify a backup at any time:

```bash
sudo -u vemu .venv/bin/python backup_cli.py verify /var/backups/vemu-aiml/vemu-backup-YYYYMMDD-HHMMSS.zip
```

Copy archives off the server. For example, with `rclone` configured for an
encrypted remote:

```bash
sudo -u vemu rclone copy /var/backups/vemu-aiml remote:vemu-backups --min-age 0
```

Test a restore on a staging host:

```bash
sudo systemctl stop vemu-backend vemu-executor
cd /opt/vemu-aiml/backend
sudo -u vemu .venv/bin/python backup_cli.py restore \
  /var/backups/vemu-aiml/vemu-backup-YYYYMMDD-HHMMSS.zip --force
sudo systemctl start vemu-backend vemu-executor
curl https://api-aiml.vemu.org/health
```

Restore validates the archive, writes a `pre-restore-*.json` snapshot of the
existing MongoDB database into `BACKUP_DIR`, replaces the collections (including
indexes and id counters), and keeps the previous uploads as
`uploads.pre-restore`. Always stop both services before restoring and take a
fresh backup first. In addition to `backup_cli.py`, enable your MongoDB
provider's own backups/snapshots (for example Atlas Cloud Backup). Super Admins
can also create, verify, and download archives from `/api/v1/admin/backups`, but
restore is intentionally CLI-only.

## 9. SMS, WhatsApp, and email delivery

The platform signs every outbound alert and POSTs it to a relay you control:

```ini
ALERT_WEBHOOK_URL=https://notifications.vemu.org/vemu
ALERT_WEBHOOK_SECRET=<32+ random characters>
ALERT_TIMEOUT_SECONDS=10
```

The relay receives JSON and must verify:

```text
X-VEMU-Signature: sha256=<hex HMAC-SHA256 of the exact request body>
```

Example verification in Python:

```python
import hashlib, hmac
expected = "sha256=" + hmac.new(
    secret.encode(), raw_body, hashlib.sha256
).hexdigest()
assert hmac.compare_digest(expected, request.headers["X-VEMU-Signature"])
```

Point the relay at Twilio, WhatsApp Business, SES, or your institution's SMTP
gateway. In production, an unconfigured relay returns HTTP `503` for SMS,
WhatsApp, and email dispatches; the platform never reports a message as sent when
it was only written to the local database. `IN_APP` alerts are always stored.

## 10. Database

The platform uses **MongoDB** through PyMongo (`backend/app/database/db.py`).
`MONGODB_URI` selects either MongoDB Atlas or a self-hosted server, and
`MONGODB_DB` names the database (default `vemu_aiml`). At startup the backend
creates the application collections, indexes, and atomic numeric-id counters
automatically; no manual schema migration is needed. With
`ENVIRONMENT=production`, startup fails fast if `MONGODB_URI` is missing,
malformed, or still contains a `CHANGE_ME` placeholder, or if `MONGODB_DB` is
empty.

Operational notes:

- Enable backups on your MongoDB deployment (Atlas Cloud Backup/snapshots, or
  `mongodump`/replica-set snapshots for self-hosted) in addition to
  `backup_cli.py`, which covers both the database and uploaded files.
- The automated test suite runs against an in-process mongomock database when
  `USE_MONGOMOCK=1` is set, so it needs no MongoDB server.
- Rate-limit counters and the one-time credentials vault are process-local and
  fit a single API worker. Use a shared store such as Redis before scaling the
  API to multiple workers or instances.
- If you run multiple API instances, move uploads to shared object storage as
  well.

## 11. Operations and upgrades

```bash
sudo journalctl -u vemu-backend -f
sudo journalctl -u vemu-executor -f
sudo systemctl restart vemu-backend vemu-executor
curl https://api-aiml.vemu.org/health
```

Update procedure:

1. Run `backup_cli.py create` and copy the archive off the server.
2. Update code, rebuild the Docker sandbox image if it changed, and install
   `requirements.txt`.
3. Run the full test suite on a staging database.
4. Rebuild the frontend with the production API URL and redeploy `dist`.
5. Restart both services and run an authenticated smoke test.

## 12. Production checklist

- [ ] `ENVIRONMENT=production` and API docs disabled.
- [ ] Unique `JWT_SECRET_KEY`, `ADMIN_SETUP_TOKEN`, and
      `EXECUTOR_SHARED_SECRET`; `.env` mode `600`. Startup fails fast if a
      placeholder secret is left in place.
- [ ] `TRUST_PROXY_HEADERS=true` and Nginx overwrites `X-Forwarded-For`.
- [ ] Exactly one Super Admin created; setup token rotated afterwards.
- [ ] No demo accounts present in production.
- [ ] CORS contains only the real frontend origins.
- [ ] Nginx HTTPS works; HTTP redirects to HTTPS.
- [ ] Frontend sends the CSP and cache headers from
      `deploy/nginx-frontend-security.conf`.
- [ ] Port `8100` is loopback-only and blocked externally.
- [ ] `EXECUTOR_SANDBOX=docker`, the sandbox image builds, and port 8100 is not
      publicly reachable.
- [ ] Docker sandbox tested with a submission that tries network access and
      filesystem writes; both must fail inside the container.
- [ ] Executor timeout, memory, PID, and output limits tested with C, Python, and
      Java.
- [ ] C/Python/Java submissions tested through the UI.
- [ ] `vemu-backup.timer` enabled, a restore tested on staging, and archives
      copied off the server.
- [ ] Alert webhook configured with a 32+ character secret and verified against
      `X-VEMU-Signature`.
- [ ] MongoDB configured (Atlas or self-hosted) with backups enabled; uploads
      and backup archives are on persistent storage.
- [ ] `pip check` and the GitHub Actions CI workflow pass before deploying.
- [ ] All public and portal routes smoke-tested on the deployed domain.
- [ ] Placeholder faculty, labs, stats, and placement records replaced with
      verified department data.
