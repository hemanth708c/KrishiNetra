FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app:/app/services/api

WORKDIR /app

# Install CPU-only PyTorch + Torchvision first to keep image size minimal
RUN pip install --no-cache-dir \
    --index-url https://download.pytorch.org/whl/cpu \
    torch torchvision

# Install API dependencies
COPY pyproject.toml /app/pyproject.toml
COPY services/api /app/services/api
RUN pip install --no-cache-dir ".[dev]" --no-deps || true
RUN pip install --no-cache-dir \
    "fastapi>=0.115,<1" \
    "pydantic-settings>=2.6,<3" \
    "sqlalchemy>=2.0,<3" \
    "geoalchemy2>=0.20,<0.21" \
    "phonenumbers>=9.0.44,<10" \
    "pwdlib[argon2]>=0.4.2,<0.5" \
    "PyJWT>=2.15.1,<3" \
    "psycopg[binary]>=3.2,<4" \
    "uvicorn>=0.34,<1" \
    "alembic>=1.14,<2" \
    "python-multipart>=0.0.12" \
    "pillow>=10.0"

# Copy trained ResNet50 model artifacts and 38-class mapping
COPY ml/__init__.py /app/ml/__init__.py
COPY ml/training/__init__.py /app/ml/training/__init__.py
COPY ml/training/class_mapping.py /app/ml/training/class_mapping.py
COPY ml/artifacts/selected_model /app/ml/artifacts/selected_model

RUN mkdir -p /var/data/krishinetra-uploads

EXPOSE 8000

CMD ["sh", "-c", "uvicorn krishinetra_api.asgi:create_production_app --factory --host 0.0.0.0 --port ${PORT:-8000}"]
