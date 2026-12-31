#!/usr/bin/env python3
# DESC: PostToolUse and PostToolUseFailure hook (Bash) — after a commit 1Password failed to sign, says whether the app runs and what to do
"""Say which 1Password state a failed signed commit is in.

Where git signs commits through 1Password (gpg.ssh.program = op-ssh-sign), a failed signature prints
`error: 1Password: <reason>` and `fatal: failed to write commit object`. The reason varies ("failed to
fill whole buffer", "agent returned an error") and does not say why. Three causes look the same: the app
is not running; it runs but is locked; it runs and its approval prompt was dismissed or timed out. An
agent once told the user to "unlock 1Password" when the app was not running at all (2026-12-02; see
docs/provenance/end-every-turn-with-a-next-step.md).

A command that only prints such lines (a transcript, a log) failed at nothing: the note needs a git command that
signs in the call, or a call that failed itself, as a script that commits does.

After a Bash call whose output holds such a line, this hook checks one thing, read-only: whether a
process named 1Password runs (`pgrep -x 1Password`). It adds one `additionalContext` note for that state.
Locked and prompt-unanswered cannot be told apart without asking 1Password, which shows a prompt on the
user's screen, so the running note names both. It never blocks and keeps no state: each failure gets the
note for the state at that moment. Fails open. PGREP overrides the pgrep path, for tests.
"""

import json
import os
import re
import subprocess
import sys

SIGN_ERROR = re.compile(r"(?m)^error: 1Password: ?(?P<reason>[^\n]*)")
WHAT = re.compile(r"fatal: failed to (?:write (?:commit|tag) object|sign)|failed to sign")
# a git command that writes a signed object: git, its own options, then the verb
SIGNS = re.compile(r"(?<![\w.-])git(?:\s+-[cC]\s+(?:\"[^\"]*\"|'[^']*'|\S+)|\s+--?[\w-]+(?:=\S+)?)*"
                   r"\s+(?:commit|tag|merge|rebase|cherry-pick|revert|am|pull|stash)(?![\w-])")
LAUNCH = "open-app-for-user -a 1Password"


def texts(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from texts(v)
    elif isinstance(value, list):
        for v in value:
            yield from texts(v)


def app_running():
    """True or False from pgrep; None when pgrep cannot answer."""
    try:
        r = subprocess.run([os.environ.get("PGREP", "pgrep"), "-x", "1Password"], capture_output=True, timeout=3)
    except Exception:
        return None
    return {0: True, 1: False}.get(r.returncode)


NOT_RUNNING = (
    'Git\'s signature through 1Password failed ("error: 1Password: {reason}"), and the 1Password app is not '
    "running: no process named 1Password. Signing needs the app, so do not tell the user to unlock it. "
    "Start it yourself: `" + LAUNCH + "`. Then end the turn with, under 'Your steps:', "
    "1. Unlock 1Password. 2. Reply here. Retry the commit once after the reply, as the same command. "
    "Do not commit unsigned and do not change git's signing settings."
)
RUNNING = (
    'Git\'s signature through 1Password failed ("error: 1Password: {reason}"). The 1Password app is running, '
    "so the request reached it and was not approved: either the app is locked, or its approval prompt was "
    "dismissed or timed out. Nothing read-only tells those two apart, so do not name one. End the turn with, "
    "under 'Your steps:', 1. Unlock 1Password if it is locked. 2. Reply here; the commit is retried then and "
    "its prompt needs your Touch ID or password. Retry once after the reply, as the same command, and not in a "
    "loop. Do not commit unsigned and do not change git's signing settings."
)
UNKNOWN = (
    'Git\'s signature through 1Password failed ("error: 1Password: {reason}"), and this hook could not tell '
    "whether the 1Password app is running. Check with `pgrep -x 1Password` before telling the user anything: "
    "not running, start it with `" + LAUNCH + "`; running, it is locked or its prompt went "
    "unanswered. Do not commit unsigned and do not change git's signing settings."
)


def main():
    try:
        payload = json.load(sys.stdin)
        if payload.get("tool_name") != "Bash":
            return
        text = "\n".join(texts([payload.get("tool_response"), payload.get("error")]))
        m = SIGN_ERROR.search(text)
        if not m or not WHAT.search(text):
            return
        command = str((payload.get("tool_input") or {}).get("command") or "")
        if payload.get("hook_event_name") != "PostToolUseFailure" and not SIGNS.search(command):
            return
        reason = m.group("reason").strip()[:80] or "no reason given"
        state = app_running()
        note = (NOT_RUNNING if state is False else RUNNING if state else UNKNOWN).format(reason=reason)
        print(json.dumps({"hookSpecificOutput": {"hookEventName": payload.get("hook_event_name") or "PostToolUse",
                                                 "additionalContext": note}}))
    except Exception:
        return


if __name__ == "__main__":
    main()
