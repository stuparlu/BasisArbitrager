# BasisArbitrager backend (FastAPI + collector), listens on a unix socket (/run/basisarbitrager/backend.sock), no TCP port. Build context = project root (see build.sh).
ARG DEBIAN_TAG=trixie-slim

# ---- 1. dependencies: python venv with the pinned requirements, nothing else
FROM debian:${DEBIAN_TAG} AS dependencies
RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 python3-venv \
 && rm -rf /var/lib/apt/lists/*
RUN python3 -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
COPY backend/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

# ---- 2. build: assemble the application tree, byte-compile it and prove the SQLite migrations apply (fails the build otherwise)
FROM dependencies AS build
WORKDIR /build
COPY backend/ ./app/backend/
COPY data/migrations ./app/data/migrations
RUN rm -rf app/backend/docker app/backend/logs \
 && find app -name __pycache__ -prune -exec rm -rf {} + \
 && python -m compileall -q app/backend \
 && python -c "import glob, sqlite3; c = sqlite3.connect(':memory:'); [c.executescript(open(f).read()) for f in sorted(glob.glob('app/data/migrations/sqlite/*.sql'))]; assert not c.execute('PRAGMA foreign_key_check').fetchall()" \
 && mkdir -p app/frontend          # app.py mounts <root>/frontend at import; the UI itself is served by the frontend image

# ---- 3. runtime: python interpreter + venv + built app, non-root
FROM debian:${DEBIAN_TAG} AS runtime
ARG APP_UID=1000
ARG APP_GID=1000
ARG VERSION=dev
RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 \
 && rm -rf /var/lib/apt/lists/* \
 && groupadd --system --gid ${APP_GID} basisarbitrager \
 && useradd --system --uid ${APP_UID} --gid ${APP_GID} --no-create-home --shell /usr/sbin/nologin basisarbitrager \
 && mkdir -p /var/lib/basisarbitrager /run/basisarbitrager /run/basisarbitrager-db && chown basisarbitrager:basisarbitrager /var/lib/basisarbitrager /run/basisarbitrager /run/basisarbitrager-db
COPY --from=dependencies /opt/venv /opt/venv
COPY --from=build /build/app /app
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DB_CONNECTION_TYPE=sqlite \
    BASISARBITRAGER_DB=/var/lib/basisarbitrager/arb.db \
    DB_SOCKET_DIR=/run/basisarbitrager-db \
    DB_NAME=basisarbitrager \
    DB_USER=basisarbitrager \
    BASISARBITRAGER_VERSION=${VERSION}
WORKDIR /app
USER basisarbitrager
HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
  CMD ["python", "-c", "import socket as k; s = k.socket(k.AF_UNIX); s.settimeout(4); s.connect('/run/basisarbitrager/backend.sock'); s.sendall(b'GET /api/health HTTP/1.0\\r\\n\\r\\n'); assert s.recv(16).split()[1] == b'200'"]
CMD ["python", "-m", "uvicorn", "backend.app:app", "--uds", "/run/basisarbitrager/backend.sock"]
