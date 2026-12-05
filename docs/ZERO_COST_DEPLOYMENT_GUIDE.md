# KrishiNetra — Zero-Monthly-Cost Public Demo Deployment Guide (₹0/month)

## 1. Architecture & Verified Zero-Cost Stack
| Component | Service | Recurring Cost | Key Free-Tier Limits & Notes |
| :--- | :--- | :---: | :--- |
| **Frontend** | **Vercel Hobby** | ₹0 | `100 GB/mo` bandwidth, `100 MB/file` static limit (`apps/web/vercel.json` handles SPA routing). |
| **Database** | **Neon Free Tier** | ₹0 | **PostGIS verified supported** (`CREATE EXTENSION IF NOT EXISTS postgis;`). `1 GB` storage, `100 CU-hours/mo`, scales to zero after `5 min` idle (brief wakeup delay). |
| **Backend + AI** | **Windows Laptop + Cloudflare Tunnel** | ₹0 | FastAPI + ResNet50 (`~779.4 MB` RSS) runs locally bound to `127.0.0.1:8000`. Cloudflare Tunnel (`100 MB` upload max, `100s` response timeout) exposes it over HTTPS. |
| **Image Storage** | **Local Private Disk** (`storage/private-uploads/demo`) | ₹0 | Persists across laptop restarts without a credit card. *(Cloudflare R2 offers `10 GB` free with zero egress, but requires a payment card on file).* |

### Key Operational Limitations
1. **Laptop Uptime:** Public API and AI screening are online only while your Windows laptop is powered on, awake (set Windows Sleep = *Never* when plugged in), connected to internet, and running both `scripts/start_demo_backend.ps1` and `cloudflared`.
2. **Quick Tunnel URL Changes:** `cloudflared tunnel --url http://127.0.0.1:8000` generates a random `https://*.trycloudflare.com` URL each restart (requiring updating `VITE_API_BASE_URL` on Vercel and `KRISHINETRA_RUNTIME_CORS_ALLOWED_ORIGINS` in `.env.demo`). A stable Named Tunnel requires owning a domain on Cloudflare DNS.
3. **Neon Auto-Suspend:** First request after 5 minutes of inactivity may take ~1–3 seconds while Neon wakes compute.

---

## 2. Manual Steps (Execute Only When Ready to Publish)

### Step A: Provision a Brand-New Neon PostgreSQL + PostGIS Database
1. Create a free Neon project (do **not** touch `krishinetra_dev`, `krishinetra_test`, or `krishinetra_auth_test`).
2. In the **Neon SQL Editor**, enable PostGIS and create the `app` schema:
   ```sql
   CREATE EXTENSION IF NOT EXISTS postgis;
   CREATE SCHEMA IF NOT EXISTS app;
   ```
3. Copy your Neon connection string (`?sslmode=require`) and run Alembic migrations + 14-crop seed against **that Neon database only** (never against local protected databases).

### Step B: Install & Start Cloudflare Tunnel on Windows
1. Install `cloudflared`:
   ```powershell
   winget install --id Cloudflare.cloudflared -e
   ```
2. Start a localhost-only tunnel (after starting the backend in Step D):
   ```powershell
   cloudflared tunnel --url http://127.0.0.1:8000
   ```
3. Copy the printed `https://<random>.trycloudflare.com` URL.

### Step C: Deploy Frontend to Vercel Hobby
1. Import the repository into Vercel with **Root Directory** = `apps/web`, **Build Command** = `npm run build`, **Output Directory** = `dist`.
2. Set Environment Variable: `VITE_API_BASE_URL=https://<your-tunnel-url>`.
3. Deploy and copy your Vercel domain (`https://<your-app>.vercel.app`).

### Step D: Configure `.env.demo` and Start Local Demo Backend
1. Copy `docs/env.demo.example` to `.env.demo` (git-ignored).
2. Fill in `KRISHINETRA_DATABASE_URL` (Neon), a fresh random `KRISHINETRA_AUTH_SIGNING_SECRET` (>= 32 bytes), and `KRISHINETRA_RUNTIME_CORS_ALLOWED_ORIGINS=https://<your-app>.vercel.app`.
3. Run:
   ```powershell
   .\scripts\start_demo_backend.ps1
   ```
4. Verify `https://<your-tunnel-url>/health/ready` returns `{"status":"ready","database":"ok"}` and test your Vercel URL end-to-end.
