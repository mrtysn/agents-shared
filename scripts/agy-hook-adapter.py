#!/usr/bin/env python3
# DESC: Run one Claude Code hook under Antigravity CLI (agy): translate agy's hook input to Claude Code's, run the hook, translate its answer back
"""agy-hook-adapter.py EVENT HOOK [ARGS...]

Called from the hooks.json that sync-agy-config.zsh writes. EVENT is the Claude Code event
name the hook was written for (PreToolUse, PostToolUse, SessionStart, Stop). HOOK is the
hook's path; ARGS are passed through.

agy -> Claude Code input:
  conversationId -> session_id, transcriptPath -> transcript_path, cwd, hook_event_name,
  toolCall.name -> tool_name (run_command and manage_task Bash, read_file and view_file Read,
  write_file and write_to_file Write, edit_file and replace_file_content Edit, grep_search,
  find_by_name and list_dir Grep), toolCall.args -> tool_input (command, file_path, content,
  old_string, new_string, path, pattern; unknown args are kept as they are). A call inside an
  agy subagent (conversationId differs from rootConversationId) carries agent_id, as Claude
  Code's subagent calls do. manage_task is checked only for send_input, as a command of its
  Input. A search over several directories runs the hook once per directory.

Claude Code -> agy answer:
  exit 2 (stderr is the reason), permissionDecision deny or decision block -> deny;
  permissionDecision ask -> force_ask (agy's plain ask is skipped by an "Always allow" the
  user gave before); additionalContext or systemMessage on SessionStart ->
  injectSteps[].systemMessage.systemMessage; Stop with decision block -> {"decision":
  "continue", reason}. Any other exit, or a hook that crashes, allows, as Claude Code does for
  a non-2 exit.

Fail closed: a PreToolUse call to a shell tool whose command, or a read tool whose path,
cannot be found in agy's arguments is denied without running the hook, since every guard
allows on an empty subject.

AGY_HOOK_ADAPTER_LOG=FILE appends each raw agy input to FILE (to learn agy's arg names).
"""
import json
import os
import subprocess
import sys

TOOL_NAMES = {
    "run_command": "Bash",
    "manage_task": "Bash",
    "read_file": "Read",
    "view_file": "Read",
    "view_file_outline": "Read",
    "write_file": "Write",
    "write_to_file": "Write",
    "edit_file": "Edit",
    "replace_file_content": "Edit",
    "multi_replace_file_content": "Edit",
    "grep_search": "Grep",
    "search_files": "Grep",
    "find_by_name": "Grep",
    "list_dir": "Grep",
}

# Claude Code field <- agy argument names, first present wins. agy 1.5.28: read_file Path,
# write_file TargetFile and CodeContent, grep_search Query and SearchPath or TargetDirectories,
# list_dir DirectoryPath, run_command CommandLine.
ARG_KEYS = {
    "command": ("command", "CommandLine", "commandLine", "cmd"),
    "file_path": ("file_path", "filePath", "FilePath", "Path", "AbsolutePath", "absolutePath",
                  "TargetFile", "targetFile", "File", "file", "path"),
    "content": ("content", "CodeContent", "codeContent"),
    "old_string": ("old_string", "oldString", "TargetContent", "targetContent"),
    "new_string": ("new_string", "newString", "ReplacementContent", "replacementContent"),
    "path": ("path", "Path", "SearchPath", "searchPath", "SearchDirectory", "DirectoryPath",
             "directoryPath", "TargetDirectories", "directory"),
    "pattern": ("pattern", "Query", "query", "Pattern"),
}


def to_tool_inputs(agy_tool, args):
    """One Claude Code tool_input per subject: a search over several directories gives one each."""
    if not isinstance(args, dict):
        return [{}]
    out = dict(args)
    many = []
    for cc_key, names in ARG_KEYS.items():
        for name in names:
            value = args.get(name)
            if value in (None, "", []):
                continue
            if isinstance(value, list):
                many = [v for v in value if isinstance(v, str) and v] if cc_key in ("path", "file_path") else many
                value = many[0] if many else value
            out[cc_key] = value
            break
    if agy_tool == "manage_task":
        action = str(args.get("Action") or args.get("action") or "").lower()
        out.pop("command", None)
        if action == "send_input":
            out["command"] = args.get("Input") or args.get("input") or ""
    if len(many) > 1:
        key = "file_path" if out.get("file_path") == many[0] else "path"
        return [dict(out, **{key: m}) for m in many]
    return [out]


def to_claude_inputs(event, data):
    call = data.get("toolCall") or {}
    agy_tool = call.get("name") or ""
    cc = {
        "session_id": data.get("conversationId") or "",
        "transcript_path": data.get("transcriptPath") or "",
        "cwd": data.get("cwd") or os.getcwd(),
        "hook_event_name": event,
        "harness": "agy",
    }
    root = data.get("rootConversationId")
    if root and root != data.get("conversationId"):
        cc["agent_id"] = data.get("conversationId") or "agy-subagent"
    if data.get("lastUserInput"):
        cc["prompt"] = data["lastUserInput"]
    if event == "Stop":
        cc["stop_hook_active"] = bool(data.get("continuationActive"))
    if event not in ("PreToolUse", "PostToolUse"):
        return [cc]
    cc["tool_name"] = TOOL_NAMES.get(agy_tool, agy_tool)
    return [dict(cc, tool_input=ti) for ti in to_tool_inputs(agy_tool, call.get("args"))]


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
            return {"decision": "force_ask", "reason": reason}
        return {"decision": "allow"}
    if event == "Stop":
        if code == 2 or out.get("decision") == "block":
            return {"decision": "continue", "reason": reason}
        return {}
    if event == "SessionStart":
        text = "\n\n".join(t for t in (out.get("systemMessage"), specific.get("additionalContext")) if t)
        if not text and code == 0 and stdout.strip() and not out:
            text = stdout.strip()
        return {"injectSteps": [{"systemMessage": {"systemMessage": text}}]} if text else {}
    return {}


RANK = {"deny": 3, "force_ask": 2, "allow": 1}


def unseen_subject(data, cc):
    """Why a PreToolUse call must be denied unseen, or None: guards allow on an empty subject."""
    tool, tin = cc.get("tool_name"), cc.get("tool_input") or {}
    agy_tool = (data.get("toolCall") or {}).get("name") or ""
    args = sorted((data.get("toolCall") or {}).get("args") or {})
    if tool == "Bash" and not tin.get("command"):
        if agy_tool == "manage_task" and "command" not in tin:
            return None  # list, status, kill: no input reaches a shell
        return f"no command found in {agy_tool} arguments {args}"
    if tool == "Read" and not (tin.get("file_path") or tin.get("path")):
        return f"no path found in {agy_tool} arguments {args}"
    return None


def run_hook(event, hook, cc):
    env = dict(os.environ)
    env.setdefault("AGENTS_SHARED_DIR", os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
    env.setdefault("AGENTS_SHARED", env["AGENTS_SHARED_DIR"])
    env["AGENT_HARNESS"] = "agy"
    try:
        proc = subprocess.run(hook, input=json.dumps(cc), capture_output=True, text=True,
                              env=env, cwd=cc["cwd"] if os.path.isdir(cc["cwd"]) else None, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as err:
        if event == "PreToolUse" and cc.get("tool_name") in ("Bash", "Read", "Grep"):
            return {"decision": "deny", "reason": f"agy-hook-adapter: hook {hook[0]} could not run: {err}"}
        return to_agy_answer(event, 1, "", "")
    if proc.stderr and proc.returncode not in (0, 2):
        sys.stderr.write(proc.stderr)
    return to_agy_answer(event, proc.returncode, proc.stdout, proc.stderr)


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
    answer = None
    for cc in to_claude_inputs(event, data):
        if event == "PreToolUse":
            why = unseen_subject(data, cc)
            if why:
                print(json.dumps({"decision": "deny", "reason": f"agy-hook-adapter: {why}; "
                      "add its name to ARG_KEYS in agents-shared/scripts/agy-hook-adapter.py"}))
                return 0
            if cc.get("tool_name") == "Bash" and "command" not in cc["tool_input"]:
                answer = answer or {"decision": "allow"}
                continue
        this = run_hook(event, hook, cc)
        if answer is None or RANK.get(this.get("decision"), 0) > RANK.get(answer.get("decision"), 0):
            answer = this
    print(json.dumps(answer if answer is not None else {}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
