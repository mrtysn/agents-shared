#!/bin/bash
# DESC: PreToolUse hook on AskUserQuestion: refuses a question while an orchestrated run has work pending
#
# Covers claude/skills/orchestrate-a-run ("never block on the owner"). A held AskUserQuestion stops the turn
# until the user answers, and nothing wakes the session meanwhile: no agent's notice and no heartbeat. Runs
# sat for hours that way. The question goes on the run's pending form instead.
#
# Refused (exit 2) when both hold:
#   - a run is marked active: a file `.private/run-active` in the working folder or one above it. Its first line may
#     be `session=<id>`: the question of another session in the same project then passes. A marker alone is not
#     enough, since a crashed run leaves it behind,
#   - the session has pending background work (scripts/session-pending-work.sh: an agent or workflow that has not
#     reported, a live background shell or monitor). The heartbeat's cron is not counted.
# Passed otherwise, and always when the payload, jq or the checker is missing (it fails open).
#
# The refusal names the run's pending form, `.private/decisions/pending.json`, as where the question goes, and
# how to end a marker whose run is over.
#
# SESSION_PENDING_WORK replaces the checker, for tests. Cases: hooks/tests/run-refuse-question-while-run-has-work.sh.
# Bash, not zsh, to match the hooks beside it.

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
CHECK=${SESSION_PENDING_WORK:-$HERE/../scripts/session-pending-work.sh}

command -v jq >/dev/null 2>&1 || exit 0
INPUT=$(cat)
[ "$(printf '%s' "$INPUT" | jq -r '.tool_name // empty' 2>/dev/null)" = AskUserQuestion ] || exit 0
SESSION=$(printf '%s' "$INPUT" | jq -r '.session_id // empty' 2>/dev/null)
TRANSCRIPT=$(printf '%s' "$INPUT" | jq -r '.transcript_path // empty' 2>/dev/null)
DIR=$(printf '%s' "$INPUT" | jq -r '.cwd // empty' 2>/dev/null)
[ -n "$DIR" ] && [ -d "$DIR" ] || DIR=$PWD
[ -x "$CHECK" ] || exit 0

# The nearest marker above the working folder.
MARKER=""
d=$(cd "$DIR" 2>/dev/null && pwd -P) || exit 0
while [ -n "$d" ]; do
    if [ -f "$d/.private/run-active" ]; then MARKER=$d/.private/run-active; break; fi
    [ "$d" = / ] && break
    d=$(dirname "$d")
done
[ -n "$MARKER" ] || exit 0

OWNER=$(sed -n '1s/^session=//p' "$MARKER" 2>/dev/null | tr -d '[:space:]')
if [ -n "$OWNER" ] && [ -n "$SESSION" ] && [ "$OWNER" != "$SESSION" ]; then exit 0; fi

PENDING=$("$CHECK" --session "$SESSION" --transcript "$TRANSCRIPT" 2>/dev/null | head -n 3) || exit 0
[ -n "$PENDING" ] || exit 0

STATE=$(dirname "$MARKER")
{
    echo "BLOCKED: a run is active here ($MARKER) and this session still has work pending:"
    printf '%s\n' "$PENDING" | sed 's/^/  - /'
    echo "An AskUserQuestion holds the turn until the user answers, and nothing wakes the session meanwhile (no agent notice, no heartbeat)."
    echo "Do not ask now. Write 'Stopped for the user: <question>; options <...>; recommended <...>' into the task's entry in $STATE/session-log.md,"
    echo "add the question to the run's pending form ($STATE/decisions/pending.json, or pending.md without project-lifecycle), and go on with the recommended answer or with other work."
    echo "The form is opened when no work is left that does not wait on an answer (claude/skills/orchestrate-a-run/SKILL.md, Never block on the user)."
    echo "If the run is over, its close removes the marker: delete $MARKER, then ask."
} >&2
exit 2
