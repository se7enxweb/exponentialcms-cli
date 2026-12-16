#!/bin/sh
# exp init sh in a POSIX shell (dash, busybox sh): functions and the prompt variable; there is no completion API.
# Usage: dash shell-tests/test_sh.sh
. "$(dirname "$0")/setup.sh"
set +e
eval "$(exp init sh)"
expcd /blog
check "expcd" "/blog" "$(exp pwd)"
check "EXP_PROMPT" "mock:/blog" "$EXP_PROMPT"
check "exp_prompt" "mock:/blog" "$(exp_prompt)"
check "no completion in sh" "POSIX sh has no completion" "$(exp init sh)"
check "ls" "hello-world" "$(exp ls)"
finish
