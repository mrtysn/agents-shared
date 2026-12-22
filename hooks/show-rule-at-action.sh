#!/bin/bash
# DESC: PreToolUse hook — shows a rule's full text the first time its trigger fires in a session
#
# A rule that applies only when a particular tool call is made does not have to sit in
# every session's context. Its full text lives in docs/on-demand/<id>.md, and a row in
# hooks/rule-triggers.tsv says which tool call brings it up. This hook is registered once
# in settings.json; moving another rule out of claude/rules/ is a new row and a new doc,
# never another settings edit.
#
# Row columns, tab-separated (blank lines and # lines are skipped):
#   id       the doc is docs/on-demand/<id>.md, and the id names the once-per-session marker;
#            failing that, docs/on-demand/personal/<id>.md, used only on the personal profile
#   tools    ERE matched against the whole tool name: Bash, Write|Edit, SendMessage ...
#   field    what the pattern is matched against: command, file_path, content, url, to
#            (a SendMessage recipient), or none (every call of the tool matches; pattern
#            is ignored). `command-unquoted` is `command` with the contents of every
#            single- and double-quoted string blanked to `_` (the quote characters stay,
#            escaped quotes and a $'...' string are handled), so a separator-anchored
#            pattern such as `(^|[;&|(`])[[:space:]]*open[[:space:]]` cannot fire on text
#            that only sits inside a grep pattern or a commit message. Not blanked, since
#            the shell runs it: a string after `sh -c`, `bash -c`, `zsh -c`... or `eval`,
#            and `$(...)` or backticks inside a double-quoted string. A heredoc body is
#            blanked line by line too, unless a shell reads it. A command whose quotes do
#            not balance is matched with its strings as they are.
#            The exclude column always sees the raw command. Use it only on a row whose
#            pattern is anchored to a command position: a pattern that looks for text
#            meant to be quoted (a path, a script body) would never match.
#   pattern  ERE on that field, matched line by line as grep -E would; perl runs it, so it must
#            mean the same to both (hooks/tests/run-match-rule-triggers.sh checks every row)
#   exclude  ERE on the same field that cancels a match, or `-` for none
#   mode     deny-once  the call is refused (exit 2) with the text, and the same action
#                       goes through when re-issued; for a rule that has to fire before
#                       the action
#            note-once  the call goes ahead and the text is added to the model's context
#                       (hookSpecificOutput.additionalContext)
#   scope    optional. `main` fires the row only in the main conversation, not inside a
#            sub-agent (a sub-agent's hook input carries `agent_id`); anything else, or
#            nothing, fires it everywhere.
#
# Fires at most once per rule per session and per agent: a sub-agent carries its parent's
# session_id, so the marker is named for the session id plus the agent id (empty in the
# main conversation), and a sub-agent's first trip does not use up the parent's. Markers
# are files under $CLAUDE_CONFIG_DIR/rule-injection/, pruned after 14 days; when one cannot
# be written the call is not refused and no text is added. A missing doc file does nothing.
#
# Bash, not zsh, to match the hooks beside it. Written for bash 3.2 (macOS /bin/bash).

set -e

INPUT=$(cat)
TOOL=$(printf '%s' "$INPUT" | jq -r '.tool_name // empty')
SESSION=$(printf '%s' "$INPUT" | jq -r '.session_id // empty')
AGENT=$(printf '%s' "$INPUT" | jq -r '.agent_id // empty')
[ -n "$TOOL" ] || exit 0

HERE=$(cd "$(dirname "$(readlink "${BASH_SOURCE[0]}" 2>/dev/null || printf '%s' "${BASH_SOURCE[0]}")")" && pwd)   # through a symlink in the config folder too
TRIGGERS=${RULE_TRIGGERS:-$HERE/rule-triggers.tsv}
DOCS="$HERE/../docs/on-demand"
STATE=${CLAUDE_CONFIG_DIR:-$HOME/.claude}/rule-injection
[ -r "$TRIGGERS" ] || exit 0

# command_unquoted: the command with the insides of quoted strings blanked (see `field`
# above). awk walks the characters once; the program avoids a single quote so that it fits
# in a shell single-quoted string.
QUOTE_AWK='
function shellc(pre) {
    sub(/.*[;&|(`\n]/, "", pre)
    return pre ~ /(^|[[:space:]\/])(eval|(ba|z|da|k|c|fi|a)?sh[[:space:]]+(-[A-Za-z-]+[[:space:]]+)*-[A-Za-z]*c)[[:space:]]*$/
}
# The body of a heredoc is text, not commands: each of its lines becomes `_`, unless a shell reads it
# (bash <<EOF, cat <<EOF | sh, ssh host <<EOF) or the line holds a $(...) or a backtick that the shell expands.
function heredoc(line,    pre, post, tag) {
    if (!match(line, /<<-?[ \t]*[\\\047"]?[A-Za-z_][A-Za-z0-9_]*/) || substr(line, RSTART, 3) == "<<<") return
    pre = substr(line, 1, RSTART - 1); post = substr(line, RSTART + RLENGTH); tag = substr(line, RSTART, RLENGTH)
    sub(/.*[;&|(`]/, "", pre)
    hdrun = (pre ~ /(^|[ \t\/])((ba|z|da|k)?sh|ssh)([ \t]|$)/ || post ~ /\|[ \t]*([^ \t|]*\/)?((ba|z|da|k)?sh|ssh)([ \t]|$)/)
    hdtab = (tag ~ /^<<-/); hdraw = (tag ~ /[\\\047"]/)
    sub(/^<<-?[ \t]*[\\\047"]?/, "", tag); hd = tag
}
{
    line = $0; whole = whole (NR > 1 ? "\n" : "") line
    if (hd != "") {
        end = line; if (hdtab) sub(/^\t+/, "", end)
        if (end == hd) hd = ""
        else if (!hdrun && (hdraw || line !~ /\$\(|`/)) line = "_"
    } else heredoc(line)
    s = s (NR > 1 ? "\n" : "") line
}
END {
    if (hd != "") s = whole
    q = sprintf("%c", 39); n = length(s); out = ""; i = 1
    while (i <= n) {
        c = substr(s, i, 1)
        if (c == "\\") { out = out substr(s, i, 2); i += 2; continue }
        if (c != q && c != "\"") { out = out c; i++; continue }
        ansi = (c == q && i > 1 && substr(s, i - 1, 1) == "$")
        keep = shellc(substr(s, 1, i - 1))
        raw = ""; blk = ""; j = i + 1; closed = 0
        while (j <= n) {
            d = substr(s, j, 1)
            if (d == c) { closed = 1; break }
            if (d == "\\" && (c == "\"" || ansi)) { raw = raw substr(s, j, 2); blk = blk "__"; j += 2; continue }
            if (c == "\"" && d == "$" && substr(s, j + 1, 1) == "(") {
                depth = 0
                while (j <= n) {
                    e = substr(s, j, 1); raw = raw e; blk = blk e; j++
                    if (e == "(") depth++
                    else if (e == ")") { depth--; if (depth == 0) break }
                }
                continue
            }
            if (c == "\"" && d == "`") {
                raw = raw d; blk = blk d; j++
                while (j <= n) { e = substr(s, j, 1); raw = raw e; blk = blk e; j++; if (e == "`") break }
                continue
            }
            raw = raw d; blk = blk "_"; j++
        }
        if (!closed) { printf "%s", s; exit }
        out = out c (keep ? raw : blk) c; i = j + 1
    }
    printf "%s", out
}'

command_unquoted() {
    field_value command | awk "$QUOTE_AWK"
}

field_value() {
    case "$1" in
        command)   printf '%s' "$INPUT" | jq -r '.tool_input.command // empty' ;;
        file_path) printf '%s' "$INPUT" | jq -r '.tool_input.file_path // empty' ;;
        content)   printf '%s' "$INPUT" | jq -r '.tool_input.content // .tool_input.new_string // empty' ;;
        url)       printf '%s' "$INPUT" | jq -r '.tool_input.url // empty' ;;
        to)        printf '%s' "$INPUT" | jq -r '.tool_input.to // empty' ;;
        *)         printf '' ;;
    esac
}

DENY_TEXT=
NOTE_TEXT=
PROFILE_READ=
SHOW_PROFILE=

# Which rows match this call: one perl process reads every row (hooks/lib/match-rule-triggers.pl),
# given the call's fields separated by NUL bytes. Prints "id<TAB>mode" per matching row, in file order.
MATCHED=$(
    {
        printf '%s' "$INPUT" | jq -j '[.tool_input.command, .tool_input.file_path,
            (.tool_input.content // .tool_input.new_string), .tool_input.url, .tool_input.to]
            | map(if . == null or . == false then "" elif type == "string" then . else tojson end)
            | join("\u0000")'
        printf '\0'
        command_unquoted || true
    } | perl "$HERE/lib/match-rule-triggers.pl" "$TRIGGERS" "$TOOL" "$AGENT"
) || MATCHED=

while IFS=$'\t' read -r id mode; do
    [ -n "${id-}" ] || continue

    # A personal-only doc lives in docs/on-demand/personal/ and is shown only when this
    # config folder's profile is personal (scripts/agent-profile, read at most once a call).
    doc="$DOCS/$id.md"
    if [ ! -r "$doc" ] && [ -r "$DOCS/personal/$id.md" ]; then
        if [ -z "${PROFILE_READ-}" ]; then
            SHOW_PROFILE=$("$HERE/../scripts/agent-profile" 2>/dev/null || true); PROFILE_READ=1
        fi
        [ "$SHOW_PROFILE" = personal ] && doc="$DOCS/personal/$id.md"
    fi
    [ -r "$doc" ] || continue

    mark="$STATE/${SESSION:-no-session}${AGENT:+-$AGENT}-$id"
    [ -e "$mark" ] && continue
    {
        mkdir -p "$STATE" &&
        find "$STATE" -type f -mtime +14 -delete &&
        : > "$mark"
    } 2>/dev/null || continue

    text=$(cat "$doc")
    case "$mode" in
        deny-once) DENY_TEXT="$DENY_TEXT
$text
" ;;
        *)         NOTE_TEXT="$NOTE_TEXT
$text
" ;;
    esac
done <<EOF
$MATCHED
EOF

if [ -n "$DENY_TEXT" ]; then
    {
        echo "BLOCKED once: this is the first action in this session that a standing rule covers. Its full text:"
        printf '%s\n' "$DENY_TEXT$NOTE_TEXT"
        echo "Re-issue the call if it still fits the rule."
    } >&2
    exit 2
fi

if [ -n "$NOTE_TEXT" ]; then
    jq -n --arg n "A standing rule applies to what you are doing:$NOTE_TEXT" \
        '{hookSpecificOutput: {hookEventName: "PreToolUse", additionalContext: $n}}'
fi
exit 0
