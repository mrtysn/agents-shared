#!/bin/bash
# Exit 0 when the Bash command given as the first argument is obviously read-only, 1 when it may change state.
# Shared by hooks/refuse-requested-content-before-tool-call.sh (PreToolUse) and hooks/refuse-idle-end-of-turn.sh (Stop).
# A script, not a sourced file: the Stop hook is zsh and the function below relies on bash word splitting.
# Cases: hooks/tests/run-refuse-requested-content-before-tool-call.sh (the work-readonly and Bash cases).

# True when a Bash command is obviously read-only. A quoted string becomes one word with its operators (& | ; < > ( ) `)
# and spaces taken out, so a quoted program path stays the command's first word and a pattern like "a|b" splits
# nothing. The rest is split into simple commands, and each one's first word (after env assignments and cd) must be a
# known reader. Anything unknown counts as changing.
# A command substitution, $(…) or backticks, quoted or not, runs its own command: that command is checked too.
# 2026-12-17: dropping quoted strings whole made `"$AGENTS_SHARED/scripts/extract-session-text.py" <id>` read as a
# command named by the id, and a quoted grep pattern with a pipe split one reader into two; of 91 refusals of a call
# after a mid-turn message in 30 days, many were reads the checker could not place. `echo "$(touch x)"` and
# `echo $(touch x)` also passed as reads, since a substitution's command was never looked at.
QUOTES_TO_WORDS='
    s{\x27([^\x27]*)\x27|"([^"]*)"}{
        my ($q, @subs) = (defined $1 ? $1 : $2);
        if (!defined $1) { push @subs, $1 while $q =~ s/\$\(([^()]*)\)//; push @subs, $1 while $q =~ s/`([^`]*)`//; }
        $q =~ s/[&|;<>()`]//g; $q =~ s/\s+/_/g;
        "Q$q" . join("", map { " ; $_ ; " } @subs)
    }ge;
    s/\$\(/ ; /g; s/`/ ; /g; s/\)/ ; /g;'
# Programs of this machine that only run the command after them (a sandbox wrapper): the command behind one is
# judged, not the wrapper. One program name per line, # for a comment; shape in scripts/command-wrappers.local.example.
WRAPPERS=" $(grep -vE '^[[:space:]]*(#|$)' "${XDG_CONFIG_HOME:-$HOME/.config}/agents-shared/command-wrappers.local" 2>/dev/null | tr -s '[:space:]' ' ') "
bash_is_readonly() {
    local cmd=$1 stripped seg w sub
    [ -n "$cmd" ] || return 0
    stripped=$(printf '%s' "$cmd" | perl -pe "$QUOTES_TO_WORDS")
    # output redirection to a file (not /dev/null or an fd copy) changes state
    stripped=$(printf '%s' "$stripped" | sed -E 's#[0-9]*>&[0-9-]+##g; s#&>>?[[:space:]]*/dev/null##g; s#[0-9]*>>?[[:space:]]*/dev/null##g')
    case "$stripped" in *\>*) return 1 ;; esac
    while IFS= read -r seg; do
        seg=$(printf '%s' "$seg" | sed -E 's/^[[:space:]]+//; s/^(\(|\{)[[:space:]]*//; s/^([A-Za-z_][A-Za-z0-9_]*=[^[:space:]]*[[:space:]]+)+//')
        [ -n "$seg" ] || continue
        set -f; set -- $seg; set +f
        while [ $# -gt 1 ]; do case "$WRAPPERS" in *" ${1##*/} "*) shift ;; *) break ;; esac; done
        w=${1##*/}; sub=${2:-}
        case "$w" in
            cd|ls|cat|head|tail|grep|egrep|rg|wc|jq|pwd|stat|which|file|tree|du|df|ps|date|echo|printf|sort|uniq|cut|tr|awk|basename|dirname|realpath|readlink|test|\[|true|false|nl|column|lsof|pgrep|uptime|whoami|hostname|uname|env|type|command|fi|then|else|done|do|for|if|while|\)|\}) ;;
            shasum|md5|cksum|mdfind|mdls|diff|cmp|comm|xxd|od|hexdump|strings|sleep|seq|sw_vers|ioreg|system_profiler|tac|rev|fold|fmt|otool) ;;
            defaults) case "$sub" in read|read-type|domains|find) ;; *) return 1 ;; esac ;;
            tmux) case "$sub" in capture-pane|capturep|list-sessions|ls|list-windows|list-panes|display-message|display|show-options|has-session) ;; *) return 1 ;; esac ;;
            plutil) case "$sub" in -p|-lint) ;; *) return 1 ;; esac ;;
            sips) case "$sub" in -g|--getProperty) ;; *) return 1 ;; esac ;;
            launchctl) case "$sub" in list|print|print-disabled) ;; *) return 1 ;; esac ;;
            pmset) [ "$sub" = -g ] || return 1 ;;
            codesign) case "$sub" in -d|-dv|-dvv|-dvvv|--display|-v|-vv|--verify) ;; *) return 1 ;; esac ;;
            # The transcript readers and surveys in this repo's scripts/, run directly: they only read, unless told to
            # write a file with --out.
            extract-session-text.py|find-repeated-user-prompts.py|survey-stop-hook-refusals.py)
                case " $* " in *" --out"*) return 1 ;; esac ;;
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
                case "${sub##*/}" in extract-session-text.py|find-repeated-user-prompts.py|survey-stop-hook-refusals.py) ;; *) return 1 ;; esac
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
