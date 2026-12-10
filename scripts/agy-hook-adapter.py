#!/usr/bin/env python3
# DESC: Run one Claude Code hook under Antigravity CLI (agy): translate agy's hook input to Claude Code's, run the hook, translate its answer back
"""agy-hook-adapter.py EVENT HOOK [ARGS...]

Called from the hooks.json that sync-agy-config.zsh writes. EVENT is the Claude Code event
name the hook was written for (PreToolUse, PostToolUse, SessionStart, Stop). HOOK is the
hook's path; ARGS are passed through.

agy -> Claude Code input:
  conversationId -> session_id, transcriptPath -> transcript_path, cwd, hook_event_name,
  toolCall.name -> tool_name (run_command Bash, read_file Read, write_file Write,
  edit_file Edit), toolCall.args -> tool_input (command, file_path, content, old_string,
  new_string; unknown args are kept as they are).

Claude Code -> agy answer:
  exit 2 (stderr is the reason), permissionDecision deny or decision block -> deny;
  permissionDecision ask -> ask; additionalContext or systemMessage on SessionStart ->
  injectSteps.systemMessage; Stop with decision block -> {"decision": "continue", reason}.
  Any other exit, or a hook that crashes, allows, as Claude Code does for a non-2 exit.

Fail closed: a PreToolUse hook for a shell tool whose command cannot be found in agy's
arguments denies the call, since every shell guard allows on an empty command.

AGY_HOOK_ADAPTER_LOG=FILE appends each raw agy input to FILE (to learn agy's arg names).
"""
import json
import os
import subprocess
import sys

TOOL_NAMES = {
    "run_command": "Bash",
    "read_file": "Read",
    "view_file": "Read",
    "write_file": "Write",
    "write_to_file": "Write",
    "edit_file": "Edit",
    "replace_file_content": "Edit",
    "grep_search": "Grep",
    "search_files": "Grep",
    "find_by_name": "Grep",
}

# Claude Code field <- agy argument names, first present wins
ARG_KEYS = {
    "command": ("command", "CommandLine", "commandLine", "cmd"),
    "file_path": ("file_path", "filePath", "AbsolutePath", "absolutePath", "TargetFile", "targetFile", "path"),
    "content": ("content", "CodeContent", "codeContent"),
    "old_string": ("old_string", "oldString", "TargetContent", "targetContent"),
    "new_string": ("new_string", "newString", "ReplacementContent", "replacementContent"),
    "path": ("path", "SearchPath", "searchPath", "SearchDirectory", "directory"),
    "pattern": ("pattern", "Query", "query", "Pattern"),
}


def to_tool_input(args):
    if not isinstance(args, dict):
        return {}
    out = dict(args)
    for cc_key, names in ARG_KEYS.items():
        for name in names:
            if args.get(name) not in (None, ""):
                out[cc_key] = args[name]
                break
    return out


def to_claude_input(event, data):
    call = data.get("toolCall") or {}
    agy_tool = call.get("name") or ""
    cc = {
        "session_id": data.get("conversationId") or "",
        "transcript_path": data.get("transcriptPath") or "",
        "cwd": data.get("cwd") or os.getcwd(),
        "hook_event_name": event,
        "harness": "agy",
    }
    if event in ("PreToolUse", "PostToolUse"):
        cc["tool_name"] = TOOL_NAMES.get(agy_tool, agy_tool)
        cc["tool_input"] = to_tool_input(call.get("args"))
    if event == "Stop":
        cc["stop_hook_active"] = bool(data.get("continuationActive"))
    if data.get("lastUserInput"):
        cc["prompt"] = data["lastUserInput"]
    return cc


def parse_json(text):
    text = (text or "").strip()
    if not text.startswith("{"):
        return {}
    try:
        value = json.loads(text)
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def to_agy_answer(event, code, stdout, stderr):
    out = parse_json(stdout)
    specific = out.get("hookSpecificOutput") or {}
    reason = (specific.get("permissionDecisionReason") or out.get("reason")
              or (stderr or "").strip() or stdout.strip())
    if event == "PreToolUse":
        decision = specific.get("permissionDecision")
        if code == 2 or decision == "deny" or out.get("decision") == "block":
            return {"decision": "deny", "reason": reason}
        if decision == "ask":
            return {"decision": "ask", "reason": reason}
        return {"decision": "allow"}
    if event == "Stop":
        if code == 2 or out.get("decision") == "block":
            return {"decision": "continue", "reason": reason}
        return {}
    if event == "SessionStart":
        text = "\n\n".join(t for t in (out.get("systemMessage"), specific.get("additionalContext")) if t)
        if not text and code == 0 and stdout.strip() and not out:
            text = stdout.strip()
        return {"injectSteps": [{"systemMessage": text}]} if text else {}
    return {}


def main(argv):
    if len(argv) < 3:
        print("usage: agy-hook-adapter.py EVENT HOOK [ARGS...]", file=sys.stderr)
        return 2
    event, hook = argv[1], argv[2:]
    raw = sys.stdin.read()
    log = os.environ.get("AGY_HOOK_ADAPTER_LOG")
    if log:
        with open(log, "a") as fh:
            fh.write(raw.strip() + "\n")
    data = parse_json(raw)
    cc = to_claude_input(event, data)

    if (event == "PreToolUse" and cc.get("tool_name") == "Bash"
            and not cc["tool_input"].get("command")):
        args = sorted((data.get("toolCall") or {}).get("args") or {})
        print(json.dumps({"decision": "deny", "reason":
              f"agy-hook-adapter: no command found in {cc.get('tool_name')} arguments {args}; "
              "add its name to ARG_KEYS in agents-shared/scripts/agy-hook-adapter.py"}))
        return 0

    env = dict(os.environ)
    env.setdefault("AGENTS_SHARED_DIR", os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
    env.setdefault("AGENTS_SHARED", env["AGENTS_SHARED_DIR"])
    env["AGENT_HARNESS"] = "agy"
    try:
        proc = subprocess.run(hook, input=json.dumps(cc), capture_output=True, text=True,
                              env=env, cwd=cc["cwd"] if os.path.isdir(cc["cwd"]) else None, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as err:
        if event == "PreToolUse" and cc.get("tool_name") == "Bash":
            print(json.dumps({"decision": "deny", "reason": f"agy-hook-adapter: hook {hook[0]} could not run: {err}"}))
        else:
            print(json.dumps(to_agy_answer(event, 1, "", "")))
        return 0
    if proc.stderr and proc.returncode not in (0, 2):
        sys.stderr.write(proc.stderr)
    print(json.dumps(to_agy_answer(event, proc.returncode, proc.stdout, proc.stderr)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
