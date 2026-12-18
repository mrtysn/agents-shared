#!/usr/bin/env python3
# DESC: PermissionDenied hook — lets the agent retry an auto-mode denial once; claude/rules/auto-mode-denials.md says when to
"""Let an auto-mode denial be retried once.

A denial from the auto-mode classifier judges one command for the reason it states
(claude/rules/auto-mode-denials.md). An agent that reads it as "agents may not do this" hands a
step the task needs to the user instead. This hook answers the first denial of each distinct
command in a session with `retry: true`, so Claude Code tells the model it may retry. The rule
says when to: only a command the task needs, without what the user did not ask for, never the
refused part done another way. The classifier judges the retry again; nothing is reversed here.
The same command denied again gets no retry.

Once per command per session, marked by a hash under
${XDG_CACHE_HOME:-~/.cache}/agents-shared/allow-retry-after-classifier-denial/. Fails open: any
error prints nothing, and the denial stands.
"""

import hashlib
import json
import os
import sys


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except Exception:
        return
    if event.get("hook_event_name") != "PermissionDenied":
        return
    session = str(event.get("session_id") or "none")
    call = json.dumps({"tool": event.get("tool_name"), "input": event.get("tool_input")}, sort_keys=True)
    key = hashlib.sha256(f"{session}\n{call}".encode()).hexdigest()
    cache = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    folder = os.path.join(cache, "agents-shared", "allow-retry-after-classifier-denial")
    marker = os.path.join(folder, key)
    try:
        os.makedirs(folder, exist_ok=True)
        if os.path.exists(marker):
            return
        with open(marker, "w"):
            pass
    except OSError:
        return
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PermissionDenied", "retry": True}}))


if __name__ == "__main__":
    main()
