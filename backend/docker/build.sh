#!/usr/bin/env bash
# Build the BasisArbitrager backend image: build to a tar, load it into the local docker images, delete the tar.
# Usage: backend/docker/build.sh      version and base image tag come from build.env next to this script
# The image is tagged <version> and latest (docker compose runs latest).
set -euo pipefail
HERE="$(dirname "$(readlink -f "$0")")"
ROOT="$(readlink -f "$HERE/../..")"
NAME=basisarbitrager-backend
set -a; . "$HERE/build.env"; set +a   # VERSION, DEBIAN_TAG, APP_UID, APP_GID
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
TAR="$TMP/$NAME.tar"

docker buildx build \
  --file "$HERE/Dockerfile" \
  --build-arg "DEBIAN_TAG=$DEBIAN_TAG" \
  --build-arg "APP_UID=$APP_UID" \
  --build-arg "APP_GID=$APP_GID" \
  --build-arg "VERSION=$VERSION" \
  --tag "$NAME:$VERSION" \
  --tag "$NAME:latest" \
  --output "type=docker,dest=$TAR" \
  "$ROOT"

docker load --input "$TAR"
echo "loaded $NAME:$VERSION and $NAME:latest (tar removed)"
