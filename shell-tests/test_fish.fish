# Completion and helpers in fish. Usage: fish shell-tests/test_fish.fish (after setup: see run-fish.sh)
exp init fish | source
set -l fails 0
function check -a name expected actual
    if string match -q -- "*$expected*" "$actual"
        echo "PASS $name"
    else
        echo "FAIL $name"; echo "  expected: [$expected]"; echo "  actual:   [$actual]"
        set -g __exp_fails 1
    end
end
set -g __exp_fails 0
check commands "ls	list the content below a location" (complete -C'exp l' | string join \n)
check options "--sort" (complete -C'exp ls --so' | string join \n)
check "option values" "name" (complete -C'exp ls --sort n' | string join \n)
check content "/recipes/" (complete -C'exp cat /rec' | string join \n)
check "content item" "/recipes/power-up-smoothie	Power-up Smoothie (ng_recipe)" (complete -C'exp cat /recipes/po' | string join \n)
expcd /media
check expcd "mock:/media" (exp_prompt)
check relative "images/" (complete -C'exp ls im' | string join \n)
exit $__exp_fails
