# Production Deployment & GoDaddy Custom Domain Guide (No Docker)

This guide deploys the platform without Docker:

- **Frontend**: static files from `frontend/dist` on Cloudflare Pages, Netlify,
  Vercel, or an Nginx static host.
- **Backend + isolated executor**: an Ubuntu 22.04/24.04 VPS running two
  `systemd` services behind Nginx and Let's Encrypt HTTPS.
- **Database**: **SQLite**, persisted on the VPS. PostgreSQL is not wired into the
  data layer yet; see [Database status](#database-status) before planning a
  managed PostgreSQL deployment.

## Before you start: honest production status

1. The current data layer uses `sqlite3` in
   `backend/app/database/db.py`. `DATABASE_URL` is reserved but is **not read** by
   the data layer. Do not deploy against PostgreSQL expecting it to work without
   completing the migration described below.
2. The code executor is isolated from the main FastAPI process, but the sandbox has
   not been independently security-audited. Keep port `8100` on loopback, run the
   executor as an unprivileged user, and test the controls on this exact host.
3. Campus photography, faculty details, placements, and institutional statistics
   remain clearly labelled placeholders until an administrator replaces them with
   verified data.
4. Production must set `ENVIRONMENT=production` (enables production security
   behavior and disables API docs) and use unique secrets.

## 1. Server prerequisites

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip gcc default-jdk nginx \
  certbot python3-certbot-nginx sqlite3 curl
```

Verify the toolchains used by the coding executor:

```bash
gcc --version
python3 --version
javac -version
java -version
```

`gcc` is required for C submissions, and a full JDK (not only a JRE) is required
for Java submissions. If a compiler is missing, the executor returns a clear
`INTERNAL_EVALUATION_ERROR` instead of silently failing.

Node.js 18+ is only needed on the machine that builds the frontend; it is not
required on the API server.

## 2. Create service users and deploy the code

```bash
sudo useradd --system --create-home --shell /usr/sbin/nologin vemu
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
SQLITE_PATH=/opt/vemu-aiml/backend/vemu_aiml.db
UPLOAD_DIR=/opt/vemu-aiml/backend/uploads
```

With `ENVIRONMENT=production`, the backend refuses to start if any of the three
secrets is still a `CHANGE_ME` placeholder or is too short. This is intentional:
a failed start is safer than a deployment that accepts forged tokens.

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
After=network.target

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
# Keep one API worker while SQLite is the database. Increase only after
# migrating to PostgreSQL or confirming your write concurrency is safe.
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

The executor must remain bound to `127.0.0.1`. Do not open port `8100` in the
firewall or Nginx.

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
locally, and the site makes no external font or editor-CDN requests.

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
`ADMIN_SETUP_TOKEN` configured in `.env`, a real admin email, and a strong unique
password.

Equivalent API request:

```bash
curl -X POST https://api-aiml.vemu.org/api/v1/auth/setup-admin \
  -H "Content-Type: application/json" \
  -d '{
    "setup_token": "YOUR_ONE_TIME_SETUP_TOKEN",
    "email": "admin@vemu.org",
    "full_name": "Department Super Admin",
    "password": "StrongUniquePassword!2026"
  }'
```

The endpoint refuses a second Super Admin with HTTP `409`. After setup, rotate the
setup token and restart the backend. Keep the admin password in a password
manager; there is no public admin registration.

## 8. Backups and operations

SQLite backup (safe while the service is running):

```bash
sudo mkdir -p /var/backups/vemu-aiml
sudo sqlite3 /opt/vemu-aiml/backend/vemu_aiml.db \
  ".backup '/var/backups/vemu-aiml/vemu_$(date +%F).db'"
sudo tar -czf "/var/backups/vemu-aiml/uploads_$(date +%F).tar.gz" \
  -C /opt/vemu-aiml/backend uploads
```

Daily cron example:

```cron
0 2 * * * sqlite3 /opt/vemu-aiml/backend/vemu_aiml.db ".backup '/var/backups/vemu-aiml/vemu_$(date +\%F).db'" && tar -czf "/var/backups/vemu-aiml/uploads_$(date +\%F).tar.gz" -C /opt/vemu-aiml/backend uploads
```

Copy backups off the server and test restoration periodically. Do **not** use
`pg_dump` while the platform is on SQLite.

Useful operations:

```bash
sudo journalctl -u vemu-backend -f
sudo journalctl -u vemu-executor -f
sudo systemctl restart vemu-backend vemu-executor
curl https://api-aiml.vemu.org/health
```

Update procedure:

1. Back up SQLite and uploads.
2. Update code and run `pip install -r requirements.txt`.
3. Run backend tests on a staging database.
4. Rebuild the frontend with the production API URL and redeploy `dist`.
5. Restart both services and run an authenticated smoke test.

## 9. Database status

The platform currently supports **SQLite only**. `app/database/db.py` imports
`sqlite3` directly and the schema uses SQLite-specific SQL. The `DATABASE_URL`
setting is reserved for a future migration and has no effect.

For the planned PostgreSQL move, the work includes:

1. Replace the raw `sqlite3` connection/session layer with SQLAlchemy or a
   PostgreSQL driver and convert `?` placeholders to the chosen style.
2. Port SQLite-specific schema definitions and date handling.
3. Re-test transactions, uniqueness constraints, and report queries under
   concurrent writes.
4. Move uploads to object storage if multiple API instances are used.
5. Switch backups from `.backup` to `pg_dump`.

Until that work is complete and tested, use SQLite on a persistent disk with
regular backups. A single backend worker is recommended to avoid write-lock
contention.

## 10. Production checklist

- [ ] `ENVIRONMENT=production` and API docs disabled.
- [ ] Unique `JWT_SECRET_KEY`, `ADMIN_SETUP_TOKEN`, and
      `EXECUTOR_SHARED_SECRET`; `.env` mode `600`. Startup fails fast if a
      placeholder secret is left in place.
- [ ] `TRUST_PROXY_HEADERS=true` and Nginx overwrites `X-Forwarded-For`.
- [ ] Exactly one Super Admin created; setup token rotated afterwards.
- [ ] No demo accounts present in production.
- [ ] CORS contains only the real frontend origins.
- [ ] Nginx HTTPS works; HTTP redirects to HTTPS.
- [ ] Port `8100` is loopback-only and blocked externally.
- [ ] GCC, Python 3, and JDK verified on the executor host.
- [ ] Executor timeout and memory limits tested with C, Python, and Java.
- [ ] C/Python/Java submissions tested through the UI.
- [ ] SQLite file and uploads are on persistent storage and included in backups.
- [ ] All public and portal routes smoke-tested on the deployed domain.
- [ ] Placeholder faculty, labs, stats, and placement records replaced with
      verified department data.
