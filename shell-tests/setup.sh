#!/bin/sh
# Prepares a shell test run: installs exp (from dist/*.whl when present, else the source tree) into a venv,
# starts the stand-in site and adds it as the profile "mock". Sourced by the per-shell drivers, POSIX sh only.
set -e
ROOT=$(cd "$(dirname "$0")/.." && pwd)
WORK=${EXP_TEST_WORK:-$(mktemp -d)}
export EXP_CONFIG_DIR="$WORK/config" EXP_STATE_DIR="$WORK/state" EXP_CACHE_DIR="$WORK/cache" EXP_NO_KEYRING=1
if [ -z "${EXP_TEST_NO_INSTALL:-}" ]; then
    python3 -m venv "$WORK/venv"
    if ls "$ROOT"/dist/*.whl >/dev/null 2>&1; then
        "$WORK/venv/bin/pip" install -q "$ROOT"/dist/*.whl
    else
        "$WORK/venv/bin/pip" install -q "$ROOT"
    fi
    PATH="$WORK/venv/bin:$PATH"
fi
export PATH
PORT=${EXP_TEST_PORT:-18765}
python3 "$ROOT/tests/mockserver.py" "$PORT" > "$WORK/mock.log" 2>&1 &
MOCK_PID=$!
i=0
until exp site add mock "http://127.0.0.1:$PORT" --use >/dev/null 2>&1; do
    i=$((i + 1)); [ $i -lt 50 ] || { echo "FAIL the stand-in site did not start"; cat "$WORK/mock.log"; exit 1; }
    sleep 0.2
done
FAILS=0
PASSES=0
check() { # check NAME EXPECTED ACTUAL: ACTUAL contains EXPECTED (as a line or substring)
    case "$3" in
        *"$2"*) PASSES=$((PASSES + 1)); echo "PASS $1" ;;
        *) FAILS=$((FAILS + 1)); echo "FAIL $1"; echo "  expected: [$2]"; echo "  actual:   [$3]" ;;
    esac
}
finish() {
    kill "$MOCK_PID" 2>/dev/null || true
    echo "$PASSES passed, $FAILS failed"
    [ "$FAILS" -eq 0 ]
}
