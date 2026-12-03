#!/usr/bin/env python3
# DESC: SubagentStop hook — refuses once a subagent's hand-back while background commands it started still run, and names them
"""Refuse, once, a subagent finishing while its own background commands still run.

A subagent that hands back with a commit gate, a test suite or a server still going leaves
it running with nobody reading its result (and a `pgrep` wait left behind can match itself).
The refusal names each command and offers three ways on: wait for its completion notice,
stop it (TaskStop), or hand back naming each command left running and why. A second
hand-back (`stop_hook_active`) passes. Nothing is stopped by the hook.

Whose commands: the ids in the agent's own transcript (`agent_transcript_path`): a Bash call
that went to the background records `backgroundTaskId` in its tool result, a Monitor says
"Monitor started (task <id>". They are intersected with `background_tasks`, which the input
scopes to the whole session, so the main session's commands and other agents' never match.
A fork is skipped (its transcript can carry its parent's ids). Fails open on any error.
"""
import json
import re
import sys

MONITOR = re.compile(r"Monitor started \(task (\w+)")


def own_task_ids(path):
    ids = set()
    with open(path, encoding="utf-8") as f:
        for line in f:
            if "backgroundTaskId" not in line and "Monitor started" not in line:
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            res = entry.get("toolUseResult")
            if isinstance(res, dict) and isinstance(res.get("backgroundTaskId"), str):
                ids.add(res["backgroundTaskId"])
            content = (entry.get("message") or {}).get("content")
            if isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "tool_result":
                        text = block.get("content")
                        if isinstance(text, list):
                            text = " ".join(b.get("text", "") for b in text if isinstance(b, dict))
                        m = MONITOR.search(text) if isinstance(text, str) else None
                        if m:
                            ids.add(m.group(1))
    return ids


def main():
    try:
        data = json.load(sys.stdin)
        if data.get("stop_hook_active") or data.get("agent_type") == "fork":
            return 0
        path = data.get("agent_transcript_path") or ""
        running = [t for t in data.get("background_tasks") or []
                   if t.get("status") == "running" and t.get("type") in ("shell", "monitor")]
        if not path or not running:
            return 0
        mine = own_task_ids(path)
        left = [t for t in running if t.get("id") in mine]
    except Exception:
        return 0
    if not left:
        return 0
    lines = []
    for t in left:
        what = (t.get("command") or t.get("description") or "").replace("\n", " ")[:140]
        lines.append(f"  {t['id']} ({t.get('type')}): {what}")
    print("BLOCKED: you are handing back while background commands you started still run:\n"
          + "\n".join(lines)
          + "\nEither wait for the command's completion notice (never a polling loop), stop it"
          " with TaskStop, or hand back again naming each command left running and why"
          " (for example a commit gate that will wake you when it ends). A second hand-back passes.",
          file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
