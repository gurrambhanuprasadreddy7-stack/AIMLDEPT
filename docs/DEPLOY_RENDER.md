# Deploy on Render (native runtimes, no Docker)

This guide deploys the platform as two Render services:

| Service | What it runs | URL |
| --- | --- | --- |
| `vemu-aiml-api` | FastAPI backend, MongoDB Atlas database, uploads/backups on disk (coding disabled) | `https://vemu-aiml-api.onrender.com` |
| `vemu-aiml-web` | React/Vite frontend built and served from Render's CDN | `https://vemu-aiml-web.onrender.com` |

The API stores its data in **MongoDB Atlas** and keeps uploaded files and backup
archives on a **persistent disk** mounted at `/var/data`. The frontend is a free
static site that calls the API cross-origin, so the backend CORS list is pinned
to the frontend URL.

> **Cost:** MongoDB Atlas offers a free M0 cluster that is sufficient for a
> single department. The persistent disk for uploads and backups requires a paid
> Render instance: the Blueprint uses the `0.5c-512mb` plan (about **$7/month**)
> plus a **1 GB disk** (about $0.25/month). The static site is free. Render free
> web services cannot attach disks and their filesystem is wiped on every
> restart/spin-down, so a free instance would lose uploaded files and backup
> archives (the MongoDB database in Atlas survives independently).

## 1. One-click Blueprint deploy

Sign in to [Render](https://dashboard.render.com) with GitHub, then use:

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/gurrambhanuprasadreddy957-svg/vemu-AI-ML)

Or manually:

1. Create a **MongoDB Atlas** cluster (free M0 is fine), a database user, and
   allow Render to connect under **Network Access** (Render outbound IPs are
   dynamic, so allow `0.0.0.0/0` or your static egress range). Copy the
   `mongodb+srv://...` connection string.
2. Dashboard → **New** → **Blueprint**.
3. Connect the GitHub repo `gurrambhanuprasadreddy957-svg/vemu-AI-ML`.
4. When prompted for `MONGODB_URI`, paste the Atlas connection string (include
   a database name or rely on `MONGODB_DB=vemu_aiml`).
5. Review the two services and the 1 GB disk, then click **Apply**.
6. Wait for both builds to finish (API roughly 2–4 minutes, static site 1–2).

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
   token together with the Super Admin, HOD, and Faculty details (full name,
   unique email, and a strong unique password for each).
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
- Confirm a coding submission returns HTTP 503 while coding is disabled.

## 4. Code execution on Render

Coding execution is **disabled** in this Blueprint. Render's native runtime
cannot provide the Docker sandbox required for production, and running untrusted
code in the API process is not an acceptable fallback. The API returns HTTP 503
for coding submissions while `CODING_EXECUTION_ENABLED=false`.

To enable coding, deploy the executor on a Docker-capable Linux VPS using
[DEPLOYMENT_GODADDY.md](DEPLOYMENT_GODADDY.md), build the
`backend/executor/Dockerfile` sandbox image, and point the API at it over a
private network with `EXECUTOR_SERVICE_URL` and a matching
`EXECUTOR_SHARED_SECRET`. Never expose port 8100 publicly.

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
| MongoDB database | MongoDB Atlas cluster, database `vemu_aiml` (`MONGODB_URI` / `MONGODB_DB`) |
| Uploaded documents/images | `/var/data/uploads/` |
| Backup archives | `/var/data/backups/` |
| Disk snapshots | Render **Disk** page, daily, retained 7 days |
| Logs | Render **Logs** page |

Render's daily snapshots restore the **entire disk** (uploads and backup
archives). The MongoDB database lives in Atlas and is protected separately:
enable Atlas backups/snapshots for your cluster tier and take an
application-level backup (database snapshot + uploads) from the Render **Shell**
(paid services only):

```bash
cd /opt/render/project/src/backend
BACKUP_DIR=/var/data/backups python backup_cli.py create
python backup_cli.py verify /var/data/backups/vemu-backup-*.zip
```

Download the archive with SCP or Magic Wormhole (Render Shell supports both),
then delete local copies from the disk. Restore only while the service is stopped:

```bash
python backup_cli.py restore /var/data/backups/vemu-backup-YYYYMMDD-HHMMSS.zip --force
```

Restore validates the archive, saves a `pre-restore-*.json` snapshot of the
existing MongoDB database in `BACKUP_DIR`, replaces the collections, and keeps
the previous uploads as `uploads.pre-restore`.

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
| `MONGODB_URI` | MongoDB Atlas connection string (secret, set in the Dashboard) |
| `MONGODB_DB` | `vemu_aiml` |
| `UPLOAD_DIR` | `/var/data/uploads` |
| `CORS_ORIGINS` | Frontend origin(s), comma-separated |
| `JWT_SECRET_KEY` | Generated by the Blueprint |
| `ADMIN_SETUP_TOKEN` | Generated; rotate after the first admin exists |
| `EXECUTOR_SHARED_SECRET` | Generated; must match any external executor |
| `EXECUTOR_SANDBOX` | `disabled` on Render; use `docker` on a VPS |
| `CODING_EXECUTION_ENABLED` | `false` on Render; coding endpoints return 503 |
| `BACKUP_DIR` | `/var/data/backups` |
| `BACKUP_RETENTION_DAYS` | `14` |
| `RATE_LIMIT_PER_MINUTE` | Default `120`. Raise it if an entire campus shares one NAT IP. |
| `MAX_UPLOAD_MB` | Default `15` |

The backend uses MongoDB exclusively. `MONGODB_URI` must be a valid
`mongodb://` or `mongodb+srv://` connection string, and `MONGODB_DB` names the
database to use.

## 9. Troubleshooting

| Symptom | Check |
| --- | --- |
| Build fails during `pip install` | Render build logs; pin `PYTHON_VERSION=3.12.9`; confirm `backend/requirements.txt` |
| Build fails during `npm ci` | `frontend/package-lock.json` must be committed and in sync with `package.json` |
| Deploy passes but health check fails | API logs; `uvicorn app.main:app` must bind `0.0.0.0` and `$PORT`; `/health` must return 200 |
| Health check says database `unavailable` | Check `MONGODB_URI` credentials (URL-encode special characters), that the cluster is running, and that Atlas Network Access permits Render |
| CORS error in the browser | `CORS_ORIGINS` must exactly match the browsed frontend origin, including `https://` and custom domains |
| Uploaded images 404 | `VITE_API_BASE_URL` must point at the API; rebuild the static site after changing it |
| 502 on the first request | Cold start or a crashed instance; open the API logs |
| Setup says admin already exists | The first Super Admin was already created; use `/login` |
| Coding submissions return `503` | Coding is disabled on Render; deploy the Docker executor on a VPS and enable it |

## 10. Production checklist

- [ ] Both services deployed and the API `/health` returns 200 with `"database": "ok"`.
- [ ] First Super Admin created; `ADMIN_SETUP_TOKEN` rotated afterwards.
- [ ] `JWT_SECRET_KEY` and `EXECUTOR_SHARED_SECRET` are the generated values.
- [ ] `CORS_ORIGINS` lists only real frontend origins.
- [ ] MongoDB Atlas cluster reachable from Render, with backups/snapshots enabled.
- [ ] Disk mounted at `/var/data`; uploads and backup archives survive a redeploy.
- [ ] Atlas backup/snapshot and an external `backup_cli.py` archive tested.
- [ ] `EXECUTOR_SANDBOX=disabled` and `CODING_EXECUTION_ENABLED=false`, or a
      Docker executor configured on a VPS.
- [ ] Placeholder faculty, labs, statistics, and placement data replaced with
      verified department information.
- [ ] Custom domain TLS active (if configured).
