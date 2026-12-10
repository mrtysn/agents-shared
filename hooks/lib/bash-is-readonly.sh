#!/bin/bash
# Exit 0 when the Bash command given as the first argument is obviously read-only, 1 when it may change state.
# Shared by hooks/refuse-requested-content-before-tool-call.sh (PreToolUse) and hooks/refuse-idle-end-of-turn.sh (Stop).
# A script, not a sourced file: the Stop hook is zsh and the function below relies on bash word splitting.
# Cases: hooks/tests/run-refuse-requested-content-before-tool-call.sh (the work-readonly and Bash cases).

# True when a Bash command is obviously read-only. Quoted strings are dropped, the rest is split into simple commands,
# and each one's first word (after env assignments and cd) must be a known reader. Anything unknown counts as changing.
bash_is_readonly() {
    local cmd=$1 stripped seg w sub
    [ -n "$cmd" ] || return 0
    stripped=$(printf '%s' "$cmd" | sed -E "s/'[^']*'//g; s/\"[^\"]*\"//g")
    # output redirection to a file (not /dev/null or an fd copy) changes state
    stripped=$(printf '%s' "$stripped" | sed -E 's#[0-9]*>&[0-9-]+##g; s#&>>?[[:space:]]*/dev/null##g; s#[0-9]*>>?[[:space:]]*/dev/null##g')
    case "$stripped" in *\>*) return 1 ;; esac
    while IFS= read -r seg; do
        seg=$(printf '%s' "$seg" | sed -E 's/^[[:space:]]+//; s/^(\(|\{)[[:space:]]*//; s/^([A-Za-z_][A-Za-z0-9_]*=[^[:space:]]*[[:space:]]+)+//')
        [ -n "$seg" ] || continue
        set -f; set -- $seg; set +f
        w=${1##*/}; sub=${2:-}
        case "$w" in
            cd|ls|cat|head|tail|grep|egrep|rg|wc|jq|pwd|stat|which|file|tree|du|df|ps|date|echo|printf|sort|uniq|cut|tr|awk|basename|dirname|realpath|readlink|test|\[|true|false|nl|column|lsof|pgrep|uptime|whoami|hostname|uname|env|type|command|fi|then|else|done|do|for|if|while|\)|\}) ;;
            curl) case " $* " in *" -X"*|*" -d"*|*" --data"*|*" -F"*|*" --form"*|*" -T"*|*" --upload"*|*" -o"*|*" -O"*|*" --output"*|*" --remote-name"*) return 1 ;; esac ;;
            sed) case " $* " in *" -i"*|*" --in-place"*) return 1 ;; esac ;;
            find) case " $* " in *" -delete"*|*" -exec"*|*" -ok"*) return 1 ;; esac ;;
            # `git -C <dir>` and --no-pager only pick the folder and the pager. `-c key=value` can name a program
            # to run, so it is not skipped and the call counts as changing.
            git) shift
                 while [ "${1:-}" = -C ] || [ "${1:-}" = --no-pager ] || [ "${1:-}" = --no-optional-locks ]; do
                     [ "$1" = -C ] && shift
                     shift
                 done
                 case "${1:-}" in status|log|diff|show|rev-parse|ls-files|blame|describe|remote|shortlog|ls-remote|cat-file|grep|rev-list|reflog|name-rev|merge-base) ;;
                     submodule) [ "${2:-}" = status ] || return 1 ;;
                     *) return 1 ;; esac ;;
            # The transcript readers in this repo's scripts/ only read, unless told to write a file with --out.
            python|python3)
                case "${sub##*/}" in extract-session-text.py|find-repeated-user-prompts.py) ;; *) return 1 ;; esac
                case " $* " in *" --out"*) return 1 ;; esac ;;
            gh) case "${3:-}" in view|list|status|checks|diff) ;; *) return 1 ;; esac ;;
            *) return 1 ;;
        esac
    done <<EOT
$(printf '%s' "$stripped" | tr '&|;' '\n\n\n')
EOT
    return 0
}

bash_is_readonly "${1-}"
