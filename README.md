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

The Phase 0 Git baseline and Python 3.12 virtual environment are established. Docker Desktop and WSL2 were not available in the environment checks; firmware virtualization status remains unknown. PostgreSQL/PostGIS setup has not been installed or configured. See [recovery and setup notes](docs/RECOVERY.md).

## Python environment

From the repository root in PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python --version
```

The project environment should report Python 3.12. No application dependencies are defined or installed yet.

## Database

PostgreSQL with PostGIS is the required database. The local setup method is pending Phase 0 suitability checks: Docker Desktop/WSL2 if supported and suitable, otherwise a compatible native PostgreSQL/PostGIS installation. Do not use SQLite as the project database.

## Data and privacy

Do not commit credentials, `.env` files, raw farmer images, downloaded datasets, model weights, or generated artifacts. Keep dataset manifests with the project and store data files outside Git. Demo records must clearly distinguish simulated data, actual model predictions, weather-derived risk assessments, and expert-validated findings.

## Recovery

For clean-checkout, local environment, database, and data recovery guidance, see [docs/RECOVERY.md](docs/RECOVERY.md). Keep phase checkpoints in Git and follow the ignore rules before adding local data.
