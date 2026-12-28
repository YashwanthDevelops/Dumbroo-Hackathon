# Stage 1: Build the React/Vite frontend
FROM node:22-slim AS frontend-builder
WORKDIR /app/frontend

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
RUN VITE_BASE_PATH=/app/ npm run build

# Stage 2: Python 3.12 FastAPI runtime serving API, landing page (/), and app (/app/)
FROM python:3.12-slim AS runtime
WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    PORT=8000 \
    CIVITAS_DB_PATH=/tmp/civitas/civitas.db

COPY pyproject.toml ./
COPY backend/ ./backend/
RUN pip install --no-cache-dir .

COPY website/ ./website/
COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

RUN mkdir -p /tmp/civitas

EXPOSE 8000

CMD ["sh", "-c", "python -m uvicorn backend.api.app:app --host 0.0.0.0 --port ${PORT:-8000}"]
