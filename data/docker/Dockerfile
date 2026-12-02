# BasisArbitrager database image: PostgreSQL on a UNIX SOCKET only (no TCP), data in /var/lib/basisarbitrager/pgdata.
# PostgreSQL only; SQLite is a file handled inside the backend image. Build context = project root (see build.sh).
ARG DEBIAN_TAG=trixie-slim

# ---- 1. dependencies: PostgreSQL server (no default cluster is created; the entrypoint runs initdb itself)
FROM debian:${DEBIAN_TAG} AS dependencies
ENV DEBIAN_FRONTEND=noninteractive
RUN mkdir -p /etc/postgresql-common \
 && echo 'create_main_cluster = false' > /etc/postgresql-common/createcluster.conf \
 && apt-get update \
 && apt-get install -y --no-install-recommends -o Dpkg::Options::=--force-confold postgresql \
 && rm -rf /var/lib/apt/lists/*

# ---- 2. build: prove that every PostgreSQL migration applies on a real server, then assemble the entrypoint
FROM dependencies AS build
RUN useradd --create-home checker
WORKDIR /build
COPY data/migrations/postgres ./migrations/postgres
COPY data/docker/entrypoint.sh data/docker/check-migrations.sh ./
RUN chmod +x entrypoint.sh check-migrations.sh && runuser -u checker -- ./check-migrations.sh /build/migrations \
 && mkdir -p /out && cp entrypoint.sh /out/

# ---- 3. runtime: postgres + entrypoint, non-root
FROM dependencies AS runtime
ARG APP_UID=1000
ARG APP_GID=1000
RUN groupadd --system --gid ${APP_GID} basisarbitrager \
 && useradd --system --uid ${APP_UID} --gid ${APP_GID} --no-create-home --shell /usr/sbin/nologin basisarbitrager \
 && mkdir -p /var/lib/basisarbitrager /run/basisarbitrager-db && chown basisarbitrager:basisarbitrager /var/lib/basisarbitrager /run/basisarbitrager-db
COPY --from=build /out/entrypoint.sh /usr/local/bin/entrypoint.sh
ENV DB_SOCKET_DIR=/run/basisarbitrager-db \
    DB_NAME=basisarbitrager \
    DB_USER=basisarbitrager
VOLUME ["/var/lib/basisarbitrager", "/run/basisarbitrager-db"]
USER basisarbitrager
STOPSIGNAL SIGINT
HEALTHCHECK --interval=10s --timeout=5s --start-period=30s --retries=6 CMD ["/usr/local/bin/entrypoint.sh", "health"]
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
