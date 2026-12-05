#!/usr/bin/env bash
# Build the four BasisArbitrager images (data, backend, frontend, tests) from the Dockerfiles in <component>/docker/ and load them into the
# local docker images, tagged <version> and latest (versions come from <component>/docker/build.env). Takes no arguments.
# The docker repo (../docker) then runs them: docker compose up -d
set -euo pipefail
HERE="$(dirname "$(readlink -f "$0")")"

for c in data backend frontend tests; do
  echo "==> $c"
  bash "$HERE/$c/docker/build.sh"
done

echo
docker images --format '{{.Repository}}:{{.Tag}}  {{.ID}}  {{.Size}}' | grep '^basisarbitrager-' | sort
