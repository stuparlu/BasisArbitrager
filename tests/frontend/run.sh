#!/bin/sh
# Frontend checks: every *.test.mjs runs in jsdom against /app/frontend/js with a fake WebSocket and a stubbed fetch. Exit code 1 when one fails.
cd "$(dirname "$0")" || exit 2
rc=0
for t in *.test.mjs; do
  echo "--- $t"
  node "$t" || rc=1
done
exit $rc
