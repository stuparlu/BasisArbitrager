#!/usr/bin/env bash
# trade-hydra server control. Usage: ./start.sh {start|stop|restart|status} [port]   (port: argument, else env TRADE_HYDRA_PORT, else 8765)
# Serves API + frontend on http://127.0.0.1:<port> (default 8765). PID and log live in backend/logs/.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
VENV="${TRADE_HYDRA_VENV:-/home/luka/.venvs/trade-hydra}"
CMD="${1:-}"; PORT="${2:-${TRADE_HYDRA_PORT:-8765}}"
RUN=backend/logs; PID="$RUN/server.pid"; LOG="$RUN/server.log"
mkdir -p "$RUN"

running() { [ -f "$PID" ] && kill -0 "$(cat "$PID")" 2>/dev/null; }

do_start() {
  if running; then echo "already running (pid $(cat "$PID"))"; return 0; fi
  if [ ! -x "$VENV/bin/python" ]; then
    echo "venv missing, creating $VENV"
    python3 -m venv "$VENV"; "$VENV/bin/pip" install -r backend/requirements.txt
  fi
  nohup "$VENV/bin/python" -m uvicorn backend.app:app --host 127.0.0.1 --port "$PORT" >"$LOG" 2>&1 &
  echo $! >"$PID"
  for _ in $(seq 1 50); do
    grep -q "Uvicorn running on" "$LOG" 2>/dev/null && { echo "started pid $(cat "$PID") on http://127.0.0.1:$PORT"; return 0; }
    running || { echo "failed to start, see $LOG"; rm -f "$PID"; return 1; }
    sleep 0.2
  done
  echo "no ready signal yet, see $LOG"
}

do_stop() {
  if ! running; then echo "not running"; rm -f "$PID"; return 0; fi
  p=$(cat "$PID"); kill "$p"
  for _ in $(seq 1 50); do kill -0 "$p" 2>/dev/null || break; sleep 0.2; done
  kill -0 "$p" 2>/dev/null && kill -9 "$p"
  rm -f "$PID"; echo "stopped"
}

case "$CMD" in
  start)   do_start ;;
  stop)    do_stop ;;
  restart) do_stop; do_start ;;
  status)  running && echo "running (pid $(cat "$PID"))" || echo "not running" ;;
  *) echo "usage: $0 {start|stop|restart|status} [port]"; exit 2 ;;
esac
