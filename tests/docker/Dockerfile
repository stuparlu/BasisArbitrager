# BasisArbitrager tests image. Build context = the app root (see build.sh). Three kinds of tests, run by tests/docker/run-tests.sh:
#   tests/backend   pytest suite on the scratch postgres of the tests-db service (it empties its database: never the stack's)
#   tests/frontend  jsdom checks of frontend/js with a fake WebSocket (node)
#   tests/e2e       live checks of the running stack over HTTP + websocket + a headless Chromium (only when TEST_ADMIN_PASSWORD is set)
ARG DEBIAN_TAG=trixie-slim

# ---- 1. dependencies: python venv with the pinned requirements (runtime, pytest, playwright) and node for the jsdom checks
FROM debian:${DEBIAN_TAG} AS dependencies
RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 python3-venv nodejs npm \
 && rm -rf /var/lib/apt/lists/*
RUN python3 -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
COPY backend/requirements.txt /tmp/backend-requirements.txt
COPY backend/requirements-dev.txt /tmp/backend-requirements-dev.txt
COPY tests/requirements.txt /tmp/tests-requirements.txt
RUN pip install --no-cache-dir -r /tmp/backend-requirements.txt -r /tmp/backend-requirements-dev.txt -r /tmp/tests-requirements.txt

# ---- 2. build: assemble the tree the suites expect (backend/, data/migrations/, frontend/, tests/), install the jsdom modules, byte-compile,
#      and prove the python suites can be collected (fails the build otherwise)
FROM dependencies AS build
WORKDIR /build
COPY backend/ ./app/backend/
COPY data/migrations ./app/data/migrations
COPY frontend/ ./app/frontend/
COPY tests/ ./app/tests/
RUN rm -rf app/backend/docker app/backend/logs \
 && find app -name __pycache__ -prune -exec rm -rf {} + \
 && chmod +x app/tests/docker/run-tests.sh app/tests/frontend/run.sh \
 && (cd app/tests/frontend && npm install --omit=dev --no-audit --no-fund) \
 && python -m compileall -q app/backend app/tests/backend app/tests/e2e app/tests/layout \
 && cd app && BASISARBITRAGER_TEST_DB=scratch python -m pytest tests/backend tests/e2e tests/layout --collect-only -q -p no:cacheprovider > /dev/null \
 && find /build/app -name __pycache__ -prune -exec rm -rf {} +

# ---- 3. runtime: python + node + chromium, the venv and the tree, non-root
FROM debian:${DEBIAN_TAG} AS runtime
ARG APP_UID=1000
ARG APP_GID=1000
ARG VERSION=dev
RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 nodejs chromium fonts-liberation \
 && rm -rf /var/lib/apt/lists/* \
 && groupadd --system --gid ${APP_GID} basisarbitrager \
 && useradd --system --uid ${APP_UID} --gid ${APP_GID} --create-home --shell /usr/sbin/nologin basisarbitrager
COPY --from=dependencies /opt/venv /opt/venv
COPY --from=build /build/app /app
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DB_NAME=basisarbitrager \
    DB_USER=basisarbitrager \
    BASISARBITRAGER_VERSION=${VERSION}
WORKDIR /app
USER basisarbitrager
ENTRYPOINT ["/app/tests/docker/run-tests.sh"]
