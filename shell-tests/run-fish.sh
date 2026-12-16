#!/bin/sh
. "$(dirname "$0")/setup.sh"
set +e
fish "$ROOT/shell-tests/test_fish.fish" && PASSES=$((PASSES + 1)) || FAILS=$((FAILS + 1))
finish
