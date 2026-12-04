# CareSlot production image (architecture §7, platform document §5). Three stages: the theme CSS, the Python
# packages from uv.lock, and a small runtime that runs as a non-root user. Base image tags looked up on Docker Hub.

# 1. Theme: static/css/app.css is build output (not in git) — Tailwind builds it from static/src/app.css.
FROM node:24.23.0-slim AS css
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build:css

# 2. Python packages, exactly as locked in uv.lock (no dev tools).
FROM python:3.12.16-slim AS deps
COPY --from=ghcr.io/astral-sh/uv:0.13.12 /uv /bin/uv
ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_PYTHON_DOWNLOADS=0 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# 3. Runtime: the code is owned by root and read-only to the app user.
FROM python:3.12.16-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH=/opt/venv/bin:$PATH
RUN useradd --system --uid 10001 --no-create-home careslot
WORKDIR /app
COPY --from=deps /opt/venv /opt/venv
COPY . .
COPY --from=css /app/static/css/app.css static/css/app.css
USER careslot
EXPOSE 8000
# Liveness: /healthz answers while the process does (no database needed). Readiness is /readyz, task PLAT-001.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=4)"]
CMD ["gunicorn", "careslot.wsgi:application", "--bind", "0.0.0.0:8000"]
