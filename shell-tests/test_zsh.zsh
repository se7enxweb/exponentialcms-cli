# Completion in zsh, through a real completion system in a pseudo terminal (zpty): every candidate _exp adds is
# captured with its description. Usage: zsh shell-tests/test_zsh.zsh (after setup: see run-zsh.sh)
zmodload zsh/zpty
typeset -i fails=0

capture() { # capture LINE: the candidates zsh offers for LINE<Tab>, "value -- description" per line
  zpty z zsh -f -i
  zpty -w z "PS1= ; PROMPT_EOL_MARK= ; unsetopt zle_bracketed_paste 2>/dev/null"
  zpty -w z "fpath=($EXP_ZSH_FUNCS \$fpath); autoload -Uz compinit; compinit -u -D"
  zpty -w z 'zstyle ":completion:*" list-grouped false; zstyle ":completion:*" insert-tab false'
  zpty -w z 'compprefuncs=( __n ); comppostfuncs=( __n exit ); __n() { print -r -- $'"'"'\x01'"'"' }'
  zpty -w z 'compadd() {
    if [[ ${@[1,(i)(-|--)]} == *-(O|A|D)\ * ]]; then builtin compadd "$@"; return $?; fi
    typeset -a __hits __dscr; local i
    if (( $@[(I)-d] )); then local __t=${@[$[${@[(i)-d]}+1]]}; __dscr=( "${(@P)__t}" ); fi
    builtin compadd -A __hits "$@"
    for i in {1..$#__hits}; do print -r -- "${__hits[$i]} -- ${__dscr[$i]}"; done
  }'
  zpty -w z "bindkey '^I' complete-word"
  zpty -n -w z "$1"$'\t'
  local line out="" seen=0
  while zpty -r z line; do
    [[ $line == *$'\x01'* ]] && { (( seen++ )); (( seen == 2 )) && break; continue }
    (( seen == 1 )) && out+="${line//$'\r'/}"$'\n'
  done
  zpty -d z
  print -r -- "$out"
}
check() {
  if [[ "$3" == *"$2"* ]]; then print "PASS $1"; else print "FAIL $1\n  expected: [$2]\n  actual:   [$3]"; fails+=1; fi
}
check commands "ls -- ls" "$(capture 'exp l')"
check "command descriptions" "-- list the content below a location" "$(capture 'exp l')"
check options "--sort -- --sort" "$(capture 'exp ls --so')"
check "option descriptions" "-- sort by" "$(capture 'exp ls --so')"
check "option values" "name" "$(capture 'exp ls --sort na')"
check content "recipes/ -- recipes/" "$(capture 'exp cat /rec')"
check "content descriptions" "-- Recipes (ng_category)" "$(capture 'exp cat /rec')"
check "content item" "power-up-smoothie -- power-up-smoothie" "$(capture 'exp cat /recipes/po')"
check "content item description" "-- Power-up Smoothie (ng_recipe)" "$(capture 'exp cat /recipes/po')"
check profiles "mock" "$(capture 'exp site use m')"
eval "$(exp init zsh --no-completion)"
expcd /blog
check expcd "mock:/blog" "$(exp_prompt)"
exit $fails
