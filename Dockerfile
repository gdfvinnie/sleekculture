# Production image for sleekculture — one process serves the storefront,
# the API and /#/admin. Used by Render (render.yaml) and any Docker host.
#
#   docker build -t sleekculture .
#   docker run -p 10000:10000 -v sleekculture-data:/app/data \
#     -e ADMIN_EMAIL=you@example.com -e ADMIN_PASSWORD=... sleekculture
#
# Build settings:
#   SITE_URL  absolute public address baked into canonical/og/robots/sitemap
#             (e.g. https://sleekculture.ng). Defaults to the GitHub Pages URL.
#   BASE_PATH "/" unless the site is served from a sub-folder.

# ---- Build stage -----------------------------------------------------------
FROM node:22-slim AS build
WORKDIR /app

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund

# The frontend files, plus scripts/ — `npm run build` runs
# ../scripts/write-site-meta.mjs and ../scripts/write-404.mjs.
COPY frontend/ ./frontend-src/
COPY scripts/ ./scripts/

WORKDIR /app/frontend-src
ARG SITE_URL=""
ARG BASE_PATH="/"
ENV SITE_URL=${SITE_URL} \
    BASE_PATH=${BASE_PATH}
RUN npm run build


# ---- Runtime stage ---------------------------------------------------------
FROM python:3.12-slim
WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# waitress is the production WSGI server (backend/serve.py)
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY backend/ ./backend/
COPY --from=build /app/frontend-src/dist ./frontend/dist

# Persistent state (SQLite DB + uploaded images) lives on the mounted volume
# at /app/data so products, orders and photos survive redeploys. Without a
# disk, Render's filesystem is wiped on every deploy — see render.yaml.
ENV DATA_DIR=/app/data \
    COOKIE_SECURE=1
EXPOSE 10000

WORKDIR /app/backend
CMD ["python", "serve.py"]
