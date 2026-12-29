#!/bin/bash
# DESC: PreToolUse hook on AskUserQuestion: refuses a question while an orchestrated run has work pending
#
# Covers claude/skills/orchestrate-a-run ("never block on the owner"). A held AskUserQuestion stops the turn
# until the user answers, and nothing wakes the session meanwhile: no agent's notice and no heartbeat. Runs
# sat for hours that way. The question goes on the run's pending form instead.
#
# Refused (exit 2) when both hold:
#   - a run is marked active: the session's own marker `~/.claude/run-markers/<session-id>` (a run kept in a project
#     record; `run=` names its state folder; found from any working folder, and read by no other session), or a file
#     `.private/run-active` in the working folder or one above it. Its first line may be `session=<id>`: the
#     question of another session in the same project then passes. A marker alone is not enough, since a crashed
#     run leaves it behind. A closed run keeps its marker, with a `closed=` line, so agents started after the
#     close are covered too,
#   - the session has pending background work (scripts/session-pending-work.sh: an agent or workflow that has not
#     reported, a live background shell or monitor). The heartbeat's cron is not counted. After the close only
#     agents and workflows count: the run's own open form is a live shell.
# Passed otherwise, and always when the payload, jq or the checker is missing (it fails open).
#
# A session marker with no `run=` line is malformed: passed, with one stderr line.
#
# The refusal names the run's pending form, `decisions/pending.json` in the run's state folder (`run=`, or `.private/`), as where the question goes, and
# how to end a marker whose run is over.
#
# SESSION_PENDING_WORK replaces the checker and RUN_MARKERS_DIR the markers folder, for tests. Cases: hooks/tests/run-refuse-question-while-run-has-work.sh.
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

# The session's own marker, ~/.claude/run-markers/<session-id> (project=, run=): a run kept in a project's record,
# found from any working folder. The walk up below is for repos with one run.
MARKERS=${RUN_MARKERS_DIR:-$HOME/.claude/run-markers}
MARKER=""
STATE=""
if [ -n "$SESSION" ] && [ -f "$MARKERS/$SESSION" ]; then
    MARKER=$MARKERS/$SESSION
    STATE=$(tr -d '\r' < "$MARKER" 2>/dev/null | sed -n 's/^run=//p' | head -n 1)
    if [ -z "$STATE" ]; then
        echo "run marker $MARKER has no run= line: ignored; rewrite it with project= and run= (claude/skills/orchestrate-a-run/setup.md)" >&2
        exit 0
    fi
fi

# Else the nearest marker above the working folder.
if [ -z "$MARKER" ]; then
    d=$(cd "$DIR" 2>/dev/null && pwd -P) || exit 0
    while [ -n "$d" ]; do
        if [ -f "$d/.private/run-active" ]; then MARKER=$d/.private/run-active; break; fi
        [ "$d" = / ] && break
        d=$(dirname "$d")
    done
    [ -n "$MARKER" ] || exit 0

    OWNER=$(sed -n '1s/^session=//p' "$MARKER" 2>/dev/null | tr -d '[:space:]')
    if [ -n "$OWNER" ] && [ -n "$SESSION" ] && [ "$OWNER" != "$SESSION" ]; then exit 0; fi
fi

PENDING=$("$CHECK" --session "$SESSION" --transcript "$TRANSCRIPT" 2>/dev/null) || exit 0
# A closed run: its form and page servers must not refuse every later question.
if grep -q '^closed=' "$MARKER" 2>/dev/null; then PENDING=$(printf '%s\n' "$PENDING" | grep -E '^(agent|workflow) '); fi
PENDING=$(printf '%s\n' "$PENDING" | head -n 3)
[ -n "$PENDING" ] || exit 0

[ -n "${STATE:-}" ] || STATE=$(dirname "$MARKER")
{
    echo "BLOCKED: a run is active here ($MARKER) and this session still has work pending:"
    printf '%s\n' "$PENDING" | sed 's/^/  - /'
    echo "An AskUserQuestion holds the turn until the user answers, and nothing wakes the session meanwhile (no agent notice, no heartbeat)."
    echo "Do not ask now. Write 'Stopped for the user: <question>; options <...>; recommended <...>' into the task's entry in $STATE/session-log.md,"
    echo "add the question to the run's pending form ($STATE/decisions/pending.json, or pending.md without project-lifecycle), and go on with the recommended answer or with other work."
    echo "Open the form as soon as its questions are ready, while other work goes on: it holds no turn (claude/skills/orchestrate-a-run/SKILL.md, Never block on the user)."
    echo "If this run is over and only leftover work is pending, stop that work or wait for its notice, then ask. A marker of a run that will never continue: delete $MARKER."
} >&2
exit 2
