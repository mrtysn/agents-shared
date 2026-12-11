# clo's shell init, sourced by .zshrc beside the clo script (found through its symlink:
# `${commands[clo]:A:h}/clo-init.zsh`). `clo --init zsh` prints this same file, for a shell that
# evals it instead; sourcing it directly saves starting clo on every new shell.
# A program cannot change its parent shell's folder, so the clo function runs clo, then cds to
# the folder the session was launched in.
fclo() { clo f "$@"; }
clo() {
    local f rc d
    f="$(mktemp "${TMPDIR:-/tmp}/clo.XXXXXX")" || return
    CLO_CD_FILE="$f" command clo "$@"
    rc=$?
    d="$(cat -- "$f" 2>/dev/null)"
    command rm -f -- "$f"
    [[ -n "$d" && -d "$d" && "$d" != "$PWD" ]] && cd -- "$d"
    return $rc
}
_clo() {
    local -a names
    local first=2
    [[ ${words[2]:-} == (-a|--account) ]] && first=4
    if [[ ${words[2]:-} == (-a|--account) ]] && (( CURRENT == 3 )); then
        compadd -- ${(f)"$(command clo --account-names 2>/dev/null)"}
    elif (( CURRENT == first )); then
        names=(f here launch ${(f)"$(command clo --repo-names 2>/dev/null)"})
        compadd -- $names 1 2 3 4
        (( first == 2 )) && compadd -- -a --account
    else
        compadd -- 1 2 3 4 --prompt
    fi
}
(( $+functions[compdef] )) && compdef _clo clo fclo
