# KrishiNetra

**AI-Assisted Crop Disease Screening, Weather Intelligence, and Privacy-Preserving Regional Surveillance Platform**

KrishiNetra is a full-stack bilingual (**English** and **Kannada**) agricultural decision-support web application built with **React**, **TypeScript**, **FastAPI**, **PostgreSQL/PostGIS**, and **PyTorch (ResNet50)**. It helps farmers screen leaf photographs across 14 crops, monitor local 7-day Open-Meteo weather forecasts, evaluate environmental disease suitability across 21 literature-backed rules, and view privacy-preserving regional disease activity maps.

---

## Key Features

- **ResNet50 Leaf-Disease Screening (38 Classes / 14 Crops):**
  - Supports **Apple, Bell Pepper, Blueberry, Cherry, Grape, Maize, Orange, Peach, Potato, Raspberry, Soybean, Squash, Strawberry, and Tomato**.
  - Automatic AI screening on report submission with image validation (JPEG/PNG/WebP, size limits, path-safe private UUID storage), `0.70` confidence threshold (`uncertain` guardrail), crop-mismatch confirmation, top candidate probabilities, and bilingual non-diagnostic guidance.
  - Benchmark evaluation on the held-out dataset test split (`13,197` samples): **99.78% accuracy**, **0.9978 macro-F1**, and **0.0012 ECE** (see `ml/artifacts/selected_model/selection_report.json`). *Note: Dataset split accuracy does not guarantee equivalent accuracy on uncontrolled field photos; Orange and Squash also have no healthy class in the 38-class dataset.*
- **Environmental Disease-Risk Assessment (21 Rules / 10 Crops):**
  - Evaluates current temperature, ambient relative humidity, and precipitation against 21 curated rules sourced from ICAR (*IJAgS*, *ICAR-NRCG Pune*, *ICAR-CPRI / Potato Journal*), agricultural university extensions, and plant pathology literature.
  - Explicitly treats ambient humidity as a macro-weather suitability proxy (not measured leaf wetness) and retains 4 unsupported diseases (`grape/esca_black_measles`, `orange/huanglongbing_citrus_greening`, `tomato/tomato_yellow_leaf_curl_virus`, `tomato/tomato_mosaic_virus`) without fabricating thresholds.
- **Weather & Farm Location Management:**
  - Supports browser geolocation, manual coordinate entry, and interactive **Leaflet / OpenStreetMap** selection to fetch localized current conditions and 7-day forecasts from **Open-Meteo**.
- **Privacy-Preserving Disease Map:**
  - Aggregates georeferenced reports into coarse `0.25°` PostGIS grid cells, enforced by minimum privacy thresholds (`>= 5` reports from `>= 2` distinct farmers) so individual farm coordinates are never exposed publicly.
- **Complete Bilingual Localization (English & Kannada):**
  - Centralized frontend translation system driven by the farmer's `preferred_language` across navigation, registration/profile, 14-crop catalogue, reports, weather, insights, and disease map.
- **Authentication & Data Isolation:**
  - **Argon2id** password hashing, **JWT** bearer authentication, role-based access control, and strict farmer ownership checks across reports, locations, and uploaded leaf images.

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 19, TypeScript, Vite, Tailwind CSS v4, React Router, Axios, Leaflet, Recharts, Lucide Icons |
| **Backend** | Python 3.12, FastAPI, Uvicorn, Pydantic v2, SQLAlchemy 2.0, GeoAlchemy2, Alembic, psycopg 3 |
| **Database** | PostgreSQL with PostGIS spatial extension (`SRID 4326`, isolated `app` schema) |
| **Machine Learning** | PyTorch, Torchvision (`ResNet50`, `224x224` ImageNet normalization), Pillow |
| **Security** | `pwdlib[argon2]` (Argon2id), `PyJWT`, MIME/size/path-traversal validation, explicit CORS & rate limiting |
| **External Data** | Open-Meteo Weather Forecast API, OpenStreetMap tiles |
| **Testing & Tooling** | `pytest`, `httpx2`, `ruff`, TypeScript (`tsc`), ESLint, Vitest, React Testing Library |

---

## Repository Structure

```text
KrishiNetra/
├── apps/web/                     # React + TypeScript + Vite frontend (with vercel.json)
├── services/api/
│   ├── krishinetra_api/
│   │   ├── api/routes/           # Auth, crops, farmers, geospatial, health, insights, predictions, reports, weather
│   │   ├── api/schemas/          # Pydantic request/response contracts
│   │   ├── core/                 # Config, settings, DB URL & security validators
│   │   ├── db/                   # Base, session helpers, 14-crop canonical seed script
│   │   ├── models/               # SQLAlchemy ORM models (7 app.* tables)
│   │   ├── security/             # Argon2id, JWT, rate limiting, safe prompts
│   │   └── services/             # ResNet50 inference, weather, 21-rule risk, geospatial, storage
│   ├── migrations/versions/      # Alembic revisions 0001–0004
│   └── tests/                    # Backend unit & API test suites
├── ml/
│   ├── training/                 # Dataset split, ResNet50/EfficientNet-B0 training, 38-class mapping
│   ├── evaluation/               # Confusion matrix & test-split evaluation
│   └── artifacts/
│       ├── selected_model/       # Deployed ResNet50 weights (model.pt) & metadata.json
│       └── evaluation/           # Held-out evaluation reports and plots
├── docs/                         # Setup, ML, production, and zero-cost deployment guides & env templates
├── scripts/                      # Demo backend & Cloudflare Tunnel sync scripts
├── Dockerfile                    # Production container definition (CPU PyTorch + FastAPI)
├── render.yaml                   # Render Standard blueprint (2 GB RAM + persistent disk)
└── pyproject.toml                # Python dependencies, pytest, and Ruff configuration
```

---

## Local Development Setup

### Prerequisites
- **Python 3.12**
- **Node.js 20+** and **npm**
- **PostgreSQL** with the **PostGIS** extension enabled

### 1. Environment & Python Setup

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install 'uv>=0.6,<1'
uv sync --locked --extra dev
```

Copy `.env.example` to `.env` and fill in your local database settings and a random 32+ byte `KRISHINETRA_AUTH_SIGNING_SECRET`. Never commit `.env` files.

### 2. Database Migrations & Crop Seeding

Ensure PostGIS and the `app` schema exist in your target database, run Alembic revisions `0001`–`0004`, and seed the 14 canonical crops (`services/api/krishinetra_api/db/seed_crops.py`).

### 3. Start Backend & Frontend

```powershell
# Backend (FastAPI on http://127.0.0.1:8000)
$env:PYTHONPATH = ".;services/api"
.\.venv\Scripts\python.exe -m krishinetra_api

# Frontend (Vite dev server on http://localhost:5173, in apps/web)
cd apps/web
npm install
npm run dev
```

---

## Verification & Quality Checks

Run backend and frontend checks locally:

```powershell
# Backend lint, formatting, compilation, and unit/API tests
.\.venv\Scripts\python.exe -m compileall -q services/api/krishinetra_api
.\.venv\Scripts\python.exe -m ruff check services/api
.\.venv\Scripts\python.exe -m ruff format --check services/api
.\.venv\Scripts\python.exe -m pytest services/api/tests --ignore-glob="*_postgres.py" -q

# Frontend typecheck, lint, unit tests, and production build
cd apps/web
npx tsc --noEmit
npm run lint
npm test -- --run
npm run build
```

---

## Deployment Guides

- [docs/ZERO_COST_DEPLOYMENT_GUIDE.md](docs/ZERO_COST_DEPLOYMENT_GUIDE.md) — Vercel Hobby + Neon PostgreSQL (PostGIS) + local FastAPI via Cloudflare Tunnel
- [docs/DEPLOYMENT_GUIDE.md](docs/DEPLOYMENT_GUIDE.md) — Containerized cloud deployment (`>= 2 GB RAM` recommended for PyTorch ResNet50 inference)
- [docs/ML_AND_SETUP_GUIDE.md](docs/ML_AND_SETUP_GUIDE.md) — ML dataset setup, model benchmarking, and class mapping details

---

## Agricultural & Safety Disclaimer

KrishiNetra provides **preliminary AI leaf-image screening** and **weather-based environmental suitability indicators** for informational and educational support only. Neither tool confirms field disease presence or replaces laboratory diagnostics. Farmers should consult a qualified agronomist or local **Krishi Vigyan Kendra (KVK)** expert before applying chemical treatments.
