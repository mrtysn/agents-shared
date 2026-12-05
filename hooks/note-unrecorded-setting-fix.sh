#!/bin/zsh
# Stop hook: when a turn changed an app or system preference and wrote no fix note, ask once per session
# that the fix be recorded before the turn ends.
#
# The failure it prevents: the user and an agent work out which setting does something, the agent sets it,
# the user closes the session, and the next session works it out again. docs/on-demand/fix-notes.md says
# where such a fix is written; that text arrives at the first preference call, and this hook checks at the
# end of the turn that it was acted on.
#
# It fires when all of these hold:
#   - stop_hook_active is false,
#   - since the user's last typed prompt, a Bash call changed a preference: `defaults write|delete|import`
#     (with or without -currentHost), `PlistBuddy -c` with Set, Add or Delete, an `agent-ui-clicker` click
#     or key, or a System Settings pane opened by its x-apple.systempreferences address,
#   - no call in that turn touched a fix note (a path holding /fixes/, or check-fixes.py),
#   - it has not fired in this session before (a marker under $CLAUDE_CONFIG_DIR/rule-injection/).
# A shell hook cannot tell a fix from a tool's own test writing a preference, so the reason says to end the
# turn unchanged when nothing was fixed for the user. Any read failure lets the stop through. No network,
# no model call.
#
# Covers docs/on-demand/fix-notes.md. Cases: hooks/tests/run-note-unrecorded-setting-fix.sh.

setopt extendedglob   # the session id check below uses ##
HERE=${0:A:h}
READER=${TRANSCRIPT_READER:-$HERE/../scripts/extract-session-text.py}
STATE=${CLAUDE_CONFIG_DIR:-$HOME/.claude}/rule-injection

INPUT=$(cat)
command -v jq >/dev/null 2>&1 || exit 0
[[ $(print -rn -- "$INPUT" | jq -r '.stop_hook_active // false' 2>/dev/null) == true ]] && exit 0
TRANSCRIPT=$(print -rn -- "$INPUT" | jq -r '.transcript_path // empty' 2>/dev/null)
SESSION=$(print -rn -- "$INPUT" | jq -r '.session_id // empty' 2>/dev/null)
[[ -r $TRANSCRIPT && -r $READER && $SESSION == [A-Za-z0-9._-]## ]] || exit 0
MARK=$STATE/fix-notes-stop.$SESSION
[[ -e $MARK ]] && exit 0

ROWS=$(python3 "$READER" "$TRANSCRIPT" --kinds user,calls --json --max-chars 0 2>/dev/null) || exit 0

VERDICT=$(print -r -- "$ROWS" | python3 -I -c '
import json, re, sys
rows = []
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    try:
        r = json.loads(line)
    except ValueError:
        continue
    if not r.get("sidechain"):
        rows.append(r)
prompts = [i for i, r in enumerate(rows)
           if r.get("group") == "user" and r.get("origin") == "human" and not r.get("meta")]
if not prompts:
    print("pass"); sys.exit()
START = r"(?:^|[;&|(`\n])\s*"
CHANGE = re.compile(START + r"defaults\s+(?:-currentHost\s+)?(?:write|delete|import)\s"
                    r"|PlistBuddy\s+-c\s+.?(?:Set|Add|Delete)\b"
                    r"|" + START + r"agent-ui-clicker\s+(?:click|key|type)\b"
                    r"|x-apple\.systempreferences")
NOTE = re.compile(r"/fixes/|check-fixes\.py")
changed = noted = False
for r in rows[prompts[-1] + 1:]:
    if r.get("group") != "calls":
        continue
    given = r.get("input")
    if isinstance(given, dict):
        given = "\n".join(str(v) for v in given.values())
    text = (r.get("text") or "") + "\n" + (given if isinstance(given, str) else "")
    if NOTE.search(text):
        noted = True
    elif r.get("tool") == "Bash" and CHANGE.search(text):
        changed = True
print("ask" if changed and not noted else "pass")
' 2>/dev/null) || exit 0

[[ $VERDICT == ask ]] || exit 0
mkdir -p $STATE 2>/dev/null && : > $MARK 2>/dev/null || exit 0
DOC=$HERE/../docs/on-demand/fix-notes.md
jq -cn --arg r "This turn changed an app or system preference and wrote no fix note. If that change solved a problem for the user (which setting does it, where it lives, a quirk and its way around), record it now as ${DOC:A} says: the entry in the app's file, checked with check-fixes.py, committed; then end the turn by repeating your answer as the last text. If nothing was fixed for the user (a tool's own test, a value put back), end the turn as it was. This is asked once per session." '{decision: "block", reason: $r}'
