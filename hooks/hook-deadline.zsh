# Sourced by a slow Stop hook, never wired on its own: leave a record when the hook nears the timeout settings.json
# gives it. Claude Code kills a hook at its timeout and records it like a pass, so a check can stop running and
# nothing says so (2026-12-16: the idle check was killed on every stop of one session for twelve days).
#
#   watch_hook_deadline NAME SECONDS SESSION     sets DEADLINE_PID; the caller kills it on EXIT
#
# SECONDS after the call, if the hook still runs: a line in hook-overruns.jsonl, and one notification per hook and
# session. HOOK_DEADLINE_S replaces SECONDS and HOOK_STATE_DIR the folder, for tests; NOTIFY_CMD the notifier.
watch_hook_deadline() {
  local name=$1 after=${HOOK_DEADLINE_S:-$2} session=${3:-unknown}
  local dir=${HOOK_STATE_DIR:-${XDG_STATE_HOME:-$HOME/.local/state}/agents-shared} notify=${NOTIFY_CMD:-$HOME/bin/notify}
  # no descriptor of the hook's is held open: Claude Code would wait on it
  (
    sleep $after
    mkdir -p $dir
    jq -cn --arg ts "$(date -u +%Y-%m-%dT%H:%M:%SZ)" --arg h "$name" --arg s "$session" --argjson a "$after" \
      '{ts: $ts, hook: $h, session_id: $s, still_running_after_s: $a}' >> $dir/hook-overruns.jsonl
    mkdir $dir/overrun-told-$name-$session && [[ -x $notify ]] \
      && $notify hook-overrun 1 "The $name hook is running close to its time limit and may be killed unchecked."
  ) </dev/null >/dev/null 2>&1 &!
  DEADLINE_PID=$!
}
