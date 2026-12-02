# BasisArbitrager frontend: static UI behind nginx, /api proxied to the backend. Build context = project root.
ARG DEBIAN_TAG=trixie-slim

# ---- 1. dependencies: nginx only
FROM debian:${DEBIAN_TAG} AS dependencies
RUN apt-get update \
 && apt-get install -y --no-install-recommends nginx \
 && rm -rf /var/lib/apt/lists/* /etc/nginx/sites-enabled /etc/nginx/conf.d/* /var/www/html

# ---- 2. build: the UI has no bundler; the artifact is the tree plus pre-compressed .gz copies (nginx gzip_static)
FROM debian:${DEBIAN_TAG} AS build
WORKDIR /build
COPY frontend/ ./site/
RUN rm -rf site/docker \
 && find site -type f \( -name '*.js' -o -name '*.css' -o -name '*.html' -o -name '*.svg' -o -name '*.json' \) \
      -exec gzip -9 -k {} +

# ---- 3. runtime: nginx + built site, non-root on :8080. nginx config (conf/ and certs/) is mounted by docker compose from docker/config/nginx/
FROM dependencies AS runtime
COPY --from=build /build/site /srv/frontend
ARG APP_UID=1000
ARG APP_GID=1000
RUN groupadd --system --gid ${APP_GID} basisarbitrager \
 && useradd --system --uid ${APP_UID} --gid ${APP_GID} --no-create-home --shell /usr/sbin/nologin basisarbitrager \
 && mkdir -p /tmp/nginx /run/basisarbitrager && chown basisarbitrager:basisarbitrager /tmp/nginx /run/basisarbitrager
USER basisarbitrager
EXPOSE 8080
CMD ["nginx", "-c", "/etc/nginx/conf/nginx.conf", "-e", "/dev/stderr", "-g", "daemon off;"]
