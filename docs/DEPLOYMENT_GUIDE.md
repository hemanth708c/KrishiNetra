# KrishiNetra Production Deployment Guide

## 1. Recommended Architecture
- **Frontend:** Vercel Hobby (`$0/month`) — builds `apps/web` (`npm run build`), serves static assets + 34 MB hero MP4 videos (under Vercel's 100 MB/file limit and 100 GB/month bandwidth), uses `apps/web/vercel.json` for SPA routing, and sets `VITE_API_BASE_URL` to the backend HTTPS URL.
- **Backend + ML Inference:** Render Standard (`$25/month`, `2 GB RAM`, `1 vCPU`) or Railway Hobby (`$5/month` base + metered RAM at `$10/GB/month`, approx. `$12–$18/month` for `~1–1.2 GB` active RAM).
  - **Why 512 MB Free Tiers Fail:** Loading PyTorch + ResNet50 (`90.26 MB` weights) consumes **779.4 MB RSS** immediately at startup (`48.8 MB` -> `779.4 MB`), with inference peak reaching `~900 MB–1.2 GB`. Any `512 MB` instance (Render Free/Starter) will fail with an Out-Of-Memory (`OOM`) kill.
- **Database:** Dedicated Managed PostgreSQL with **PostGIS** enabled (e.g., **Neon Free Tier** `1 GB` storage / `100 CU-hours/mo` or **Supabase Free Tier** `500 MB` storage). **Never** reuse `krishinetra_dev`, `krishinetra_test`, or `krishinetra_auth_test`.
- **Private Image Storage:** `LocalImageStorage` writes outside public web directories to `KRISHINETRA_STORAGE_LOCAL_ROOT`. On Render Standard, attach a Persistent Disk (`$0.25/GB/month`, e.g. `5 GB` = `$1.25/month`) at `/var/data/krishinetra-uploads`. For multi-instance horizontal scaling later, implement `ImageStorage` with private S3 / Cloudflare R2.

## 2. Database Provisioning & Guarded Migration Plan (Execute Only With Explicit Approval)
1. Provision a **brand-new** PostgreSQL database with PostGIS support (e.g. `<prod_db>`).
2. Enable PostGIS and create the `app` schema and least-privilege roles (`krishinetra_migrator` for DDL, `krishinetra_app` for runtime DML):
   ```sql
   CREATE EXTENSION IF NOT EXISTS postgis;
   CREATE SCHEMA IF NOT EXISTS app;
   ```
3. Run Alembic migrations against the production database (using `KRISHINETRA_EXPECTED_DB=<prod_db>` and `alembic upgrade head` via a migration-safe URL).
4. Seed the 14 canonical crops only (`python -m krishinetra_api.db.seed_crops` against the new production DB). Do **not** seed fake farmer profiles, reports, or disease clusters.

## 3. Publishing Steps (Manual Execution After Approval)
1. Create the managed PostgreSQL + PostGIS database and apply migrations + crop seed.
2. Deploy the backend container (`Dockerfile` / `render.yaml`) with all environment variables from `docs/env.production.example`.
3. Verify `GET https://<backend-host>/health/live` and `GET https://<backend-host>/health/ready` return `200 OK`.
4. Deploy `apps/web` to Vercel (Root Directory: `apps/web`, Build Command: `npm run build`, Output Directory: `dist`, `VITE_API_BASE_URL=https://<backend-host>`).
5. Set `KRISHINETRA_RUNTIME_CORS_ALLOWED_ORIGINS=https://<your-app>.vercel.app` on the backend and verify login, crop catalogue, leaf-image screening, weather, 21-rule insights, and disease map end-to-end over HTTPS.
