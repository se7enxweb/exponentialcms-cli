#!/usr/bin/env bash
# Completion and helpers in bash: the same file runs on bash 3.2 (macOS, bash:3.2) and bash 5 (bash:5).
# Usage: bash shell-tests/test_bash.sh
. "$(dirname "$0")/setup.sh"
set +e
echo "bash $BASH_VERSION"
eval "$(exp init bash)"

# complete LINE: run _exp as bash would for the cursor at the end of LINE; print COMPREPLY one per line
complete_line() {
    COMP_LINE="$1"
    COMP_POINT=${#1}
    # bash splits words at spaces and at COMP_WORDBREAKS (= and : among them)
    local IFS=$' \t\n'
    COMP_WORDS=( $(printf '%s' "$1" | sed 's/=/ = /g') )
    case "$1" in *" ") COMP_WORDS[${#COMP_WORDS[@]}]="" ;; esac
    case "$1" in *=) COMP_WORDS[${#COMP_WORDS[@]}]="" ;; esac
    COMP_CWORD=$(( ${#COMP_WORDS[@]} - 1 ))
    COMPREPLY=()
    _exp
    local c
    for c in "${COMPREPLY[@]}"; do printf '[%s]\n' "$c"; done
}

check "registered" "complete -o nospace -F _exp exp" "$(complete -p exp)"
check "commands" "[ls ]" "$(complete_line 'exp l')"
check "subcommands" "[use ]" "$(complete_line 'exp site u')"
check "options" "[--sort ]" "$(complete_line 'exp ls --so')"
check "option values" "[name ]" "$(complete_line 'exp ls --sort na')"
check "option=value (COMP_WORDBREAKS)" "[name ]" "$(complete_line 'exp ls --sort=na')"
check "content container" "[/recipes/]" "$(complete_line 'exp cat /rec')"
check "content item" "[/recipes/power-up-smoothie ]" "$(complete_line 'exp cat /recipes/po')"
check "relative after cd" "[images/]" "$(exp cd /media; complete_line 'exp ls im')"
check "profiles" "[mock ]" "$(complete_line 'exp site use m')"
mkdir -p "$WORK/files/sub" && touch "$WORK/files/photo.jpg"
check "files" "[$WORK/files/photo.jpg ]" "$(complete_line "exp upload $WORK/files/ph")"
check "directories" "[$WORK/files/sub/]" "$(complete_line "exp upload $WORK/files/su")"
expcd /recipes
check "expcd + prompt" "mock:/recipes" "$(exp_prompt)"
check "EXP_PROMPT" "mock:/recipes" "$EXP_PROMPT"
check "pwd after expcd" "/recipes" "$(exp pwd)"
finish
