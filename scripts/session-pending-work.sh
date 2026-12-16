#!/bin/zsh
# DESC: List the background work one Claude Code session still has pending: unreported agents and workflows, live background shells
#
# usage: session-pending-work.sh --session ID --transcript PATH
#
# Prints one line per pending item and exits 0; prints nothing when nothing is pending. Exits 0 with no
# output when the transcript cannot be read: a caller that blocks on this output fails open.
#
# Pending means one of:
#   agent     an Agent spawn that is not set to run in the foreground, or a SendMessage that resumed an agent,
#             in any turn, whose hand-back or task notification has not come (matched by id, never counted;
#             a spawn counts only once its launch receipt names an agent id, so a spawn a PreToolUse hook
#             refused is not a launch);
#   workflow  a Workflow launched in any turn whose task notification has not come;
#   shell     a live background shell, Monitor or orphan of this session, from the process table
#             (scripts/list-session-background-shells.sh), which also finds watchers launched turns ago.
#
# A ScheduleWakeup or CronCreate is not pending work here: a heartbeat is armed for a whole run, so counting it
# would make the answer always yes. hooks/refuse-idle-end-of-turn.sh keeps its own copy of the agent and
# workflow matching, written first; it can call this script instead.
#
# SESSION_SHELLS_LISTER and TRANSCRIPT_READER replace the two helpers, for tests.
# No network, no model call.

HERE=${0:A:h}
READER=${TRANSCRIPT_READER:-$HERE/extract-session-text.py}
SHELLS=${SESSION_SHELLS_LISTER:-$HERE/list-session-background-shells.sh}

session="" transcript=""
while (( $# )); do
  case "$1" in
    --session) session="${2:-}"; shift 2 ;;
    --transcript) transcript="${2:-}"; shift 2 ;;
    -h|--help) sed -n '2,/^# No network/p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) print -u2 "unknown argument: $1"; exit 2 ;;
  esac
done

# with neither there is nothing to check, and a silent exit 0 would read as "nothing pending"
if [[ -z $session && -z $transcript ]]; then
  print -u2 "session-pending-work: give --session ID --transcript PATH"
  exit 2
fi

command -v jq >/dev/null 2>&1 || exit 0

if [[ -r $transcript && -r $READER ]]; then
  ROWS=$(python3 "$READER" "$transcript" --kinds user,assistant,agents,calls,tools --launch-receipts --json --max-chars 400 2>/dev/null) || ROWS=""
  if [[ -n $ROWS ]]; then
    print -r -- "$ROWS" | jq -rs '
      [ .[] | select(type == "object" and (.sidechain | not)) ] as $rows
      # looked up by id, never rescanned per launch (43s on a session with 742 spawns, 2026-12-16)
      | (reduce range(0; $rows | length) as $i ({}; $rows[$i] as $r
           | if $r.group != "user" then . else
               reduce ($r.text // "" | capture("<agent-message from=\"(?<id>[^\"]+)\"").id, capture("<task-id>(?<id>[^<]+)</task-id>").id,
                       capture("<tool-use-id>(?<id>[^<]+)</tool-use-id>").id) as $id (.; .[$id] = $i) end)) as $reportedAt
      | (reduce ($rows[] | select(.label == "RESULT Agent")) as $x ({};
           reduce ($x.text // "" | capture("agentId: (?<id>[A-Za-z0-9]+)").id) as $id (.; .[$x.tool_use_id // ""] += [ $id ]))) as $receipts
      | ([ range(0; $rows | length) as $i | $rows[$i] as $r
           | if $r.label == "AGENT-SPAWN" and (($r.input.run_in_background // true) != false) then
               ($receipts[$r.tool_use_id // ""] // []) as $receipt
               | if ($receipt | length) == 0 then empty
                 else { i: $i, what: "agent \($receipt[0])", keys: ([ $r.tool_use_id ] + $receipt) } end
             elif $r.label == "RESULT SendMessage" and (($r.text // "") | test("resumedAgentId")) then
               ([ $r.text | capture("\"resumedAgentId\":\\s*\"(?<id>[^\"]+)\"").id ]) as $rid
               | { i: $i, what: "agent \($rid[0] // "resumed")", keys: ([ $r.tool_use_id ] + $rid) }
             elif $r.label == "TOOL-RESULT Workflow" and (($r.text // "") | test("Task ID: ")) then
               ([ $r.text | capture("Task ID: (?<id>[A-Za-z0-9_-]+)").id ]) as $wid
               | { i: $i, what: "workflow \($wid[0])", keys: $wid }
             else empty end ]) as $launches
      | $launches[] | . as $l
      | select(any($l.keys[] | strings; ($reportedAt[.] // -1) > $l.i) | not)
      | "\(.what) has not reported"' 2>/dev/null
  fi
fi

if [[ -n $session && -x $SHELLS ]]; then
  [[ -n $("$SHELLS" --session "$session" 2>/dev/null) ]] && print -r -- "shell of this session is still running"
fi
exit 0
