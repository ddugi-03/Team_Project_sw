# syntax=docker/dockerfile:1
FROM node:24-bookworm-slim AS frontend
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
ARG DEMO_MODE=true
ENV VITE_API_BASE_URL=/ VITE_DEMO_MODE=${DEMO_MODE}
RUN npm run build

FROM python:3.12-slim AS runtime
ARG DEMO_MODE=true
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    OLLAMA_DEMO_MODE=${DEMO_MODE} \
    OLLAMA_BASE_URL=http://host.docker.internal:11434 \
    EMBEDDING_BASE_URL=http://host.docker.internal:11434 \
    EMBEDDING_MODEL=bge-m3 AI_DEBUG_RAW_RESPONSE=false \
    BOARD_DB_PATH=/app/data/idea-note.sqlite3
WORKDIR /app
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/data && chown appuser:appuser /app/data
COPY backend/app ./app
COPY backend/main.py backend/web_app.py ./
COPY --from=frontend /build/frontend/dist ./web
USER appuser
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/openapi.json', timeout=3)"
CMD ["uvicorn", "web_app:app", "--host", "0.0.0.0", "--port", "8000"]
