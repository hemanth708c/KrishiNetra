# KrishiNetra Setup, ML Training, and Operations Guide

## 1. Prerequisites
- **Python**: 3.12 (`py -3.12`)
- **Node.js**: 20+ with `npm`
- **PostgreSQL + PostGIS**: Local instance on `127.0.0.1:5432`
- **GPU (optional for inference, recommended for training)**: NVIDIA CUDA-capable GPU (verified on NVIDIA GeForce RTX 3050 Laptop GPU 6 GB VRAM)

## 2. Backend & ML Environment Setup (PowerShell)
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install 'uv>=0.6,<1'
.\.venv\Scripts\uv.exe sync --locked --extra dev
# Install CUDA 12.6 PyTorch + Torchvision + Pillow (if using NVIDIA GPU)
.\.venv\Scripts\uv.exe pip install --python .\.venv\Scripts\python.exe torch torchvision --index-url https://download.pytorch.org/whl/cu126
.\.venv\Scripts\uv.exe pip install --python .\.venv\Scripts\python.exe pillow
```

## 3. Database Seeding (14-Crop Catalogue)
Dry-run inspection (no DB writes):
```powershell
$env:PYTHONPATH = '.;services/api'
.\.venv\Scripts\python.exe -m krishinetra_api.db.seed_crops
```

Apply seed to `krishinetra_auth_test` as `krishinetra_migrator`:
```powershell
$env:PYTHONPATH = '.;services/api'
.\.venv\Scripts\python.exe -m krishinetra_api.db.seed_crops --apply --database krishinetra_auth_test
```

## 4. Dataset & Leakage-Free Splits
- Source archive: `archive.zip` (preserved unchanged in repository root).
- Extracted source images: `ml/data/raw/new_plant_diseases_augmented/source/` (33 unlabelled images kept separate in `unlabelled_test/`).
- Leakage-verified group split manifest (seed 42): `ml/data/processed/new_plant_diseases_augmented_splits.json` (`61,486` train / `13,184` val / `13,197` test; 0 shared source IDs and 0 shared SHA-256 hashes across splits).
- 38-class mapping across 14 crops: `ml/training/class_mapping.py` (with `tomato__spider_mites_two_spotted_spider_mite` classified as `task="pest"`).

## 5. Model Benchmarking, Training & Evaluation
10% 1-epoch architecture comparison benchmark (`resnet50` vs `efficientnet_b0`):
```powershell
$env:PYTHONPATH = '.;services/api'
.\.venv\Scripts\python.exe -m ml.training.benchmark --fraction 0.10 --batch-size 16 --num-workers 0
```

Full training + held-out test evaluation + model selection:
```powershell
$env:PYTHONPATH = '.;services/api'
.\.venv\Scripts\python.exe -m ml.training.run_full_training --epochs 5 --batch-size 16
```

Generated artifacts (git-ignored, stored outside source control):
- Per-architecture runs: `ml/artifacts/runs/<arch>/` (`model.pt`, `metadata.json`, `training_history.json`)
- Held-out test evaluation & plots: `ml/artifacts/evaluation/` (`*_test_eval.json`, `*_training_curves.png`, `*_confusion_matrix.png`, `model_comparison_report.json`)
- Selected deployment model: `ml/artifacts/selected_model/` (`model.pt`, `metadata.json`, `selection_report.json`)

## 6. Running the Application Locally
### Backend (FastAPI on `http://127.0.0.1:8000`)
Set environment variables from `.env.example` (never hardcode real secrets in files tracked by Git), then run:
```powershell
$env:PYTHONPATH = '.;services/api'
$env:KRISHINETRA_DB_NAME = 'krishinetra_auth_test'
$env:KRISHINETRA_RUNTIME_ENVIRONMENT = 'development'
$env:KRISHINETRA_MODEL_ARTIFACT_DIR = 'ml/artifacts/selected_model'
# Set KRISHINETRA_AUTH_SIGNING_SECRET to a >=32-byte random secret in your shell
.\.venv\Scripts\python.exe -m krishinetra_api
```
You will be prompted securely for the `krishinetra_app` database password.

### Frontend (React + Vite on `http://localhost:5173`)
```powershell
Set-Location apps\web
npm install
npm run dev
```

## 7. Verification Commands
Backend unit & API tests:
```powershell
.\.venv\Scripts\python.exe -m pytest services\api\tests --ignore-glob="*postgres*" -q
```
Frontend typecheck, lint, tests, and production build:
```powershell
Set-Location apps\web
npm run typecheck; npm run lint; npm run test; npm run build
```
