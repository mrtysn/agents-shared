#!/bin/zsh
# Checks that `clo --init zsh` prints clo-init.zsh unchanged, and that sourcing that file
# defines the functions .zshrc relies on, so sourcing it and evaluating the printout agree.
set -u
here="${0:A:h}"
clo="$here/../clo"
init="$here/../clo-init.zsh"
fail=0
check() { if eval "$2"; then print -r -- "ok   $1"; else print -r -- "FAIL $1"; fail=1; fi; }

check "clo --init zsh prints clo-init.zsh" '[[ "$("$clo" --init zsh)" == "$(<"$init")" ]]'
check "clo --init with another shell is refused" '! "$clo" --init bash 2>/dev/null'
defined="$(zsh -f -c "source ${(q)init}; print -r -- \${+functions[clo]}\${+functions[fclo]}\${+functions[_clo]}")"
check "sourcing defines clo, fclo and _clo" '[[ "$defined" == 111 ]]'
check "sourcing prints nothing" '[[ -z "$(zsh -f -c "source ${(q)init}" 2>&1)" ]]'

exit $fail
