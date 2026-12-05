# KrishiNetra

Smart India Hackathon 2026 project for **SIH26131: Early detection and management of crop diseases and pest infestations**.

KrishiNetra is planned as an agricultural intelligence platform combining crop disease and pest screening, weather-based risk forecasting, geospatial hotspot monitoring, expert validation, localized farmer advisories, IPM guidance, notifications, and government analytics. Karnataka is the localization focus. Farmer-facing support is planned in English and Kannada.

## Approved technology choices

- Frontend: React, Vite, TypeScript, Tailwind CSS, React Router, Recharts, Leaflet, and OpenStreetMap.
- Backend: Python 3.12, FastAPI, Pydantic, SQLAlchemy, and Alembic.
- Database: PostgreSQL with PostGIS.
- AI/ML: PyTorch is the recommended framework. Dataset licensing and provenance must be audited before any dataset is downloaded or used.
- Weather: Open-Meteo.

The initial model-development priorities are maize and tomato, subject to suitable, properly licensed data. This is a model-development priority, not a restriction on platform crop coverage.

## Current workspace status

The Phase 0 Git baseline and Python 3.12 virtual environment are established. PostgreSQL 18.6 and PostGIS 3.6.2 are installed locally; `krishinetra_dev`, the `krishinetra_migrator` and `krishinetra_app` roles, and the migrator-owned `app` schema are configured and verified. The FastAPI backend foundation is implemented, dependencies are installed with `uv`, and `uv.lock` is maintained. Both roles passed connectivity checks. Alembic revision `0001_backend_foundation` is applied and verified in `app.alembic_version`; the existing PostGIS schemas and all five PostGIS extensions were verified present afterward. Phase 2 checks passed: 15 tests, Ruff, formatting, and Python compilation. Backup/restore verification remains pending, and the GDAL_DATA warning remains unresolved. See [recovery and setup notes](docs/RECOVERY.md).

Phase 3 adds typed SQLAlchemy models and an app-schema-only revision `0002_core_database_design`; the revision has **not** been applied. GeoAlchemy2 0.20.0 is declared and locked, and `uv sync --locked --extra dev` succeeded. The safe suite passed (45 passed, 2 skipped); PostgreSQL integration tests passed separately (2 passed, zero warnings). Ruff, formatting, compilation, and `git diff --check` passed. The model design and review notes are in [docs/DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md).

## Python environment

From the repository root in PowerShell, recreate the Python 3.12 environment and sync the locked dependencies:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install 'uv>=0.6,<1'
uv sync --locked --extra dev
```

The project environment uses Python 3.12. Dependencies are declared in `pyproject.toml` and locked in `uv.lock`; update the lock deliberately with `uv lock`, then sync with `uv sync --locked --extra dev`.

## Database

PostgreSQL with PostGIS is the required database. The local development database is `krishinetra_dev` on `127.0.0.1:5432`. Runtime and migration connectivity were verified for `krishinetra_app` and `krishinetra_migrator`, respectively. Revision `0001_backend_foundation` is recorded in `app.alembic_version`; see [recovery and setup notes](docs/RECOVERY.md) for permissions and recovery guidance. Do not use SQLite as the project database.

## Data and privacy

Do not commit credentials, `.env` files, raw farmer images, downloaded datasets, model weights, or generated artifacts. Keep dataset manifests with the project and store data files outside Git. Demo records must clearly distinguish simulated data, actual model predictions, weather-derived risk assessments, and expert-validated findings.

## Recovery & Setup Guides

- For clean-checkout, local environment, database, and data recovery guidance, see [docs/RECOVERY.md](docs/RECOVERY.md).
- For ML environment, 14-crop seeding, model training/evaluation, and local full-stack startup instructions, see [docs/ML_AND_SETUP_GUIDE.md](docs/ML_AND_SETUP_GUIDE.md).
