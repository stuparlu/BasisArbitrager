#!/bin/sh
# BasisArbitrager database container: PostgreSQL on a UNIX SOCKET only (no TCP). `entrypoint.sh health` is the container healthcheck.
set -eu
DATA=/var/lib/basisarbitrager
PGDATA="$DATA/pgdata"
SOCK="${DB_SOCKET_DIR:-/run/basisarbitrager-db}"
NAME="${DB_NAME:-basisarbitrager}"
ROLE="${DB_USER:-basisarbitrager}"          # must equal the OS user (peer authentication)
export PATH="$(ls -d /usr/lib/postgresql/*/bin | tail -n 1):$PATH"

[ "${1:-}" = health ] && exec pg_isready -q -h "$SOCK" -U "$ROLE" -d "$NAME"

if [ ! -s "$PGDATA/PG_VERSION" ]; then
  echo "initialising PostgreSQL in $PGDATA (role $ROLE, database $NAME)"
  initdb -D "$PGDATA" -U "$ROLE" --encoding=UTF8 --locale=C.UTF-8 --auth-local=peer --auth-host=reject >/dev/null
  postgres --single -D "$PGDATA" -c config_file="$PGDATA/postgresql.conf" postgres <<SQL >/dev/null
CREATE DATABASE "$NAME" OWNER "$ROLE";
SQL
fi
# listen_addresses is empty: there is no TCP port at all
exec postgres -D "$PGDATA" -c listen_addresses= -c unix_socket_directories="$SOCK" -c unix_socket_permissions=0770
