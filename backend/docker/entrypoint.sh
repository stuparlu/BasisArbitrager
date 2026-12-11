#!/bin/sh
# BasisArbitrager backend container. The application writes ONLY to the log files; this entrypoint makes the container's output
# follow /app/backend/logs/server.log, so `docker logs` shows exactly the records of that file, in its format, and nothing else.
# -n 0: a (re)started container does not replay the history already in the file.
set -eu
LOGS=/app/backend/logs
mkdir -p "$LOGS" 2>/dev/null || true
touch "$LOGS/server.log" 2>/dev/null || true
tail -F -n 0 "$LOGS/server.log" &
exec "$@"
