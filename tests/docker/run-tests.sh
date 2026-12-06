#!/bin/sh
# Entry point of the tests image. Runs, in this order, and exits 1 when any of them fails:
#   1. backend    pytest on the scratch postgres of the tests-db service (TEST_PG_SOCKET_DIR, required)
#   2. frontend   the jsdom checks (tests/frontend/*.test.mjs)
#   3. layout     table alignment and sideways scrolling of every page in headless Chromium (tests/layout, no stack needed)
#   4. e2e        the live checks of the running stack (tests/e2e), only when TEST_ADMIN_PASSWORD is set
# Extra arguments go to the backend pytest run.
cd /app || exit 2
: "${TEST_PG_SOCKET_DIR:?the scratch postgres socket directory (compose service tests-db) is required}"
rc=0
echo "==> backend suite on the scratch postgres at $TEST_PG_SOCKET_DIR"
DB_SOCKET_DIR="$TEST_PG_SOCKET_DIR" python -m pytest tests/backend -q -p no:cacheprovider "$@" || rc=1
echo "==> frontend checks (jsdom)"
tests/frontend/run.sh || rc=1
echo "==> layout checks (headless Chromium, stubbed API: table alignment, no sideways scrolling)"
python -m pytest tests/layout -q -p no:cacheprovider || rc=1
if [ -n "${TEST_ADMIN_PASSWORD:-}" ]; then
  echo "==> live checks against ${TEST_BASE_URL:-http://frontend:8080}"
  python -m pytest tests/e2e -v -p no:cacheprovider || rc=1
else
  echo "==> live checks skipped: set TEST_ADMIN_PASSWORD in docker/.env"
fi
[ "$rc" = 0 ] && echo "ALL TEST RUNS PASSED" || echo "TESTS FAILED"
exit $rc
