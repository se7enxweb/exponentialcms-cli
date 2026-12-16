#!/bin/sh
. "$(dirname "$0")/setup.sh"
set +e
mkdir -p "$WORK/zfuncs" && exp completion zsh > "$WORK/zfuncs/_exp"
export EXP_ZSH_FUNCS="$WORK/zfuncs"
zsh -f "$ROOT/shell-tests/test_zsh.zsh" && PASSES=$((PASSES + 1)) || FAILS=$((FAILS + 1))
finish
