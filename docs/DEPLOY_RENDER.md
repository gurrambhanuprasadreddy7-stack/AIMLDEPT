# Deploy on Render (native runtimes, no Docker)

This guide deploys the platform as two Render services:

| Service | What it runs | URL |
| --- | --- | --- |
| `vemu-aiml-api` | FastAPI backend, SQLite database, uploads, isolated code-executor subprocess | `https://vemu-aiml-api.onrender.com` |
| `vemu-aiml-web` | React/Vite frontend built and served from Render's CDN | `https://vemu-aiml-web.onrender.com` |

The API stores its SQLite database and uploaded files on a **persistent disk**
mounted at `/var/data`. The frontend is a free static site that calls the API
cross-origin, so the backend CORS list is pinned to the frontend URL.

> **Cost:** persistent disks require a paid instance. The Blueprint uses the
> `0.5c-512mb` plan (about **$7/month**) plus a **1 GB disk** (about $0.25/month).
> The static site is free. Render free web services cannot attach disks, and
> their filesystem is wiped on every restart/spin-down, so a free instance would
> lose the database, admin account, and uploads.

## 1. One-click Blueprint deploy

Sign in to [Render](https://dashboard.render.com) with GitHub, then use:

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/gurrambhanuprasadreddy957-svg/vemu-AI-ML)

Or manually:

1. Dashboard → **New** → **Blueprint**.
2. Connect the GitHub repo `gurrambhanuprasadreddy957-svg/vemu-AI-ML`.
3. Review the two services and the 1 GB disk, then click **Apply**.
4. Wait for both builds to finish (API roughly 2–4 minutes, static site 1–2).

The Blueprint is [`render.yaml`](../render.yaml). It generates `JWT_SECRET_KEY`,
`ADMIN_SETUP_TOKEN`, and `EXECUTOR_SHARED_SECRET` automatically.

### If a service name is taken

The URLs above are derived from the service names. If Render reports that a
name is unavailable, change both names in `render.yaml` and update:

- `CORS_ORIGINS` on the API service → `https://<new-web-name>.onrender.com`
- `VITE_API_BASE_URL` on the static site → `https://<new-api-name>.onrender.com`

Then push the change and sync the Blueprint.

## 2. First Super Admin

1. Open the API health check: `https://vemu-aiml-api.onrender.com/health`
   → `{"status":"healthy",...}`.
2. In Render → **vemu-aiml-api** → **Environment**, reveal and copy
   `ADMIN_SETUP_TOKEN`.
3. Open `https://vemu-aiml-web.onrender.com/admin/setup` and submit the setup
   token, admin email, full name, and a strong unique password.
4. After the first Super Admin exists, rotate the setup token:
   **Environment** → edit `ADMIN_SETUP_TOKEN` to a new random value → **Save**.
   This triggers a short redeploy. The old token can no longer create an admin.

The setup endpoint refuses a second Super Admin, and there is no public admin
registration.

## 3. Verify the deployment

- Home page loads at `https://vemu-aiml-web.onrender.com`.
- Deep link works (for example `/about`) — the Blueprint rewrites SPA routes to
  `index.html`.
- Login works and the browser console shows no CORS errors.
- Upload a gallery image in the admin portal and confirm it displays. Public
  gallery media is served from `/uploads/images/...` on the API origin; the
  frontend resolves it against `VITE_API_BASE_URL`. Portal-only documents are
  never exposed by the static upload route.
- Run a Python and a C coding submission. See [code execution](#code-execution)
  for Java.

## 4. Code execution on Render

The API service invokes `backend/executor/worker_cli.py` as a separate process
when no HTTP executor service is running. Render's native Python runtime
includes `gcc`, `g++`, `make`, `python3`, and `sqlite3`.

| Language | Works out of the box | Notes |
| --- | --- | --- |
| Python 3 | Yes | Uses the service's Python interpreter |
| C | Yes | GCC is preinstalled on Render native runtimes |
| Java | No | Render native runtimes do not include a JDK |

For Java (or stronger isolation), deploy `backend/executor` on a host with a JDK
and set `EXECUTOR_SERVICE_URL` (for example an internal Render private service,
an Ubuntu VPS, or Docker) plus the same `EXECUTOR_SHARED_SECRET`. Keep that
executor on a private network; never expose port 8100 publicly.

The executor has resource limits and timeouts, but it has **not** been
independently security-audited. Treat it as a teaching platform control, not a
hardened public code sandbox.

## 5. Custom domain (optional)

1. Render → **vemu-aiml-web** → **Settings** → **Custom Domains** → add
   `aiml.vemu.org`.
2. At GoDaddy, add a `CNAME` record for `aiml` pointing to
   `vemu-aiml-web.onrender.com`.
3. Render issues the TLS certificate automatically.
4. Add the new origin to the API:
   **vemu-aiml-api** → **Environment** → `CORS_ORIGINS` =
   `https://aiml.vemu.org,https://vemu-aiml-web.onrender.com` → **Save**.
5. If you also add a custom API domain, update `VITE_API_BASE_URL` on the static
   site and trigger a rebuild (build-time value).

## 6. Data, disks, and backups

| Item | Location |
| --- | --- |
| SQLite database | `/var/data/vemu_aiml.db` |
| Uploaded documents/images | `/var/data/uploads/` |
| Disk snapshots | Render **Disk** page, daily, retained 7 days |
| Logs | Render **Logs** page |

Render's daily snapshots restore the **entire disk**. Before relying on them,
take an application-level backup from the Render **Shell** (paid services only):

```bash
sqlite3 /var/data/vemu_aiml.db ".backup '/var/data/vemu_backup.db'"
tar -czf /var/data/uploads_backup.tar.gz -C /var/data uploads
```

Download them with SCP or Magic Wormhole (Render Shell supports both), then
delete the copies from the disk. Restore the SQLite file only while the service
is stopped, or use `sqlite3 vemu_aiml.db ".restore 'backup.db'"` from a shell
with the app stopped.

Uploads are limited by `MAX_UPLOAD_MB` (default 15 MB). Disk size can be
increased later but **not decreased**.

## 7. Updating the site

`autoDeployTrigger: commit` is enabled. Push to `main` and Render rebuilds both
services. The disk and its data survive deploys.

A persistent disk disables zero-downtime deploys: Render stops the old instance
before starting the new one, so expect a few seconds of downtime during a deploy.

## 8. Environment variables

| Key | Value / behavior |
| --- | --- |
| `ENVIRONMENT` | `production` (disables API docs) |
| `PYTHON_VERSION` | `3.12.9` |
| `TRUST_PROXY_HEADERS` | `true` (Render forwards `X-Forwarded-For`) |
| `SQLITE_PATH` | `/var/data/vemu_aiml.db` |
| `UPLOAD_DIR` | `/var/data/uploads` |
| `CORS_ORIGINS` | Frontend origin(s), comma-separated |
| `JWT_SECRET_KEY` | Generated by the Blueprint |
| `ADMIN_SETUP_TOKEN` | Generated; rotate after the first admin exists |
| `EXECUTOR_SHARED_SECRET` | Generated; must match any external executor |
| `RATE_LIMIT_PER_MINUTE` | Default `120`. Raise it if an entire campus shares one NAT IP. |
| `MAX_UPLOAD_MB` | Default `15` |

Do not add `DATABASE_URL` expecting PostgreSQL support: the data layer is still
SQLite only (see the README's database status section).

## 9. Troubleshooting

| Symptom | Check |
| --- | --- |
| Build fails during `pip install` | Render build logs; pin `PYTHON_VERSION=3.12.9`; confirm `backend/requirements.txt` |
| Build fails during `npm ci` | `frontend/package-lock.json` must be committed and in sync with `package.json` |
| Deploy passes but health check fails | API logs; `uvicorn app.main:app` must bind `0.0.0.0` and `$PORT`; `/health` must return 200 |
| CORS error in the browser | `CORS_ORIGINS` must exactly match the browsed frontend origin, including `https://` and custom domains |
| Uploaded images 404 | `VITE_API_BASE_URL` must point at the API; rebuild the static site after changing it |
| 502 on the first request | Cold start or a crashed instance; open the API logs |
| "database is locked" | Keep one API instance and `--workers 1`; never scale a disk-backed SQLite service |
| Setup says admin already exists | The first Super Admin was already created; use `/login` |
| Java submissions return `INTERNAL_EVALUATION_ERROR` | No JDK on Render's native runtime; see [code execution](#code-execution) |

## 10. Production checklist

- [ ] Both services deployed and the API `/health` returns 200.
- [ ] First Super Admin created; `ADMIN_SETUP_TOKEN` rotated afterwards.
- [ ] `JWT_SECRET_KEY` and `EXECUTOR_SHARED_SECRET` are the generated values.
- [ ] `CORS_ORIGINS` lists only real frontend origins.
- [ ] Disk mounted at `/var/data`; database and uploads survive a redeploy.
- [ ] Daily snapshot and an external SQLite/uploads backup tested.
- [ ] Python and C coding submissions tested end-to-end.
- [ ] Placeholder faculty, labs, statistics, and placement data replaced with
      verified department information.
- [ ] Custom domain TLS active (if configured).
