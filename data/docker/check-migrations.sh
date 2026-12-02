#!/bin/sh
# Build-time proof that the PostgreSQL migrations are valid: apply them to a throwaway server on a unix socket.
set -eu
M="${1:?migrations dir}"
export PATH="$(ls -d /usr/lib/postgresql/*/bin | tail -n 1):$PATH"
W="$(mktemp -d)"
initdb -D "$W/pg" -U basisarbitrager -A trust >/dev/null
pg_ctl -D "$W/pg" -o "-c listen_addresses= -c unix_socket_directories=$W" -w -l "$W/pg.log" start >/dev/null
for f in "$M"/postgres/*.sql; do psql -h "$W" -U basisarbitrager -d postgres -v ON_ERROR_STOP=1 -1 -q -f "$f"; done
pg_ctl -D "$W/pg" -m fast stop >/dev/null
echo "postgres migrations ok"
