#!/usr/bin/env python3
# DESC: PreToolUse/PostToolUse hook — tells the agent to end its turn when the user has queued a slash command
"""End the turn when the user has queued a slash command.

Claude Code folds a plain-text message the user queues mid-turn into the running turn, but holds
a queued slash command until the turn ends. The agent never sees it, and a turn kept open by more
work, or by the AskUserQuestion that claude/rules/end-every-turn-with-a-next-step.md asks for,
keeps the user waiting on their own command.

  PostToolUse, any tool   once per queued command, a note: finish this step, end the turn in text
  PreToolUse AskUserQuestion   refused while a command is queued: a question keeps the turn open
  PreToolUse Skill for the queued command   refused: the queue runs it at turn end, so it would run twice
  PreToolUse AskUserQuestion asking the user to type a slash command   refused, queued or not: the answer
                              arrives before the command runs, so the agent acts on a step not yet taken

Queue state comes from scripts/transcript_items.py (pending_queued_commands), never parsed here.
The once-per-command marker lives under ${XDG_CACHE_HOME:-~/.cache}/agents-shared/end-turn-for-queued-slash-command/.
Fails open: any error lets the call through with no note.
"""

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
from transcript_items import pending_queued_commands  # noqa: E402


ASKS_TO_TYPE_SLASH = re.compile(r"\b(?:type|run|enter)s?\s+`?(/[a-z][\w:-]*)(?![\w:-]|[/.][\w~])", re.I)
# "You'd type /x", "you will run /x": a modal before the verb describes how a command would be
# used once it exists (an option proposing to build it), not a step asked of the user now
# (2026-12-09: an option "You'd type /draft-message-for-user in any session" was refused).
MODAL_BEFORE = re.compile(r"(?:'d|'ll|\b(?:would|will|can|could))\s+$", re.I)
# "Run /x" with no "you" before it is the agent offering to start x itself, which is fine when x is a skill or
# command it can call with the Skill tool (2026-12-17: an option "Run /pattern-discovery-agent-fix for this case"
# was refused, and the agent then handed the user a skill it could have started). "type" and "enter" stay refused.
AGENT_VERB = re.compile(r"^run", re.I)
# "You run /x in a new list mode", "you type /x once it is built": the words after the command say it does not
# exist yet, so this too describes a use to come (2026-12-28: such an option refused a round of four questions).
NOT_BUILT_YET = re.compile(r"^`?[^.;\n]{0,40}?\b(?:in (?:a|its|the) new\b|(?:once|when|after) (?:it|this|that)(?: is|'s) (?:built|added|there)\b)", re.I)
YOU_BEFORE = re.compile(r"\byou\b[\w' ]{0,12}$", re.I)


def agent_can_start(name, cwd):
    """True when /name is a skill or command the agent can call with the Skill tool: found in the config folder
    or the session's project .claude/, and not marked disable-model-invocation."""
    config = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
    roots = [config] + ([os.path.join(cwd, ".claude")] if cwd else [])
    for root in roots:
        for path in (os.path.join(root, "skills", name, "SKILL.md"), os.path.join(root, "commands", name + ".md")):
            try:
                with open(path, encoding="utf-8") as fh:
                    head = fh.read(2000)
            except OSError:
                continue
            return not re.search(r"^disable-model-invocation:\s*true\b", head, re.M)
    return False


def slash_asked_for(tool_input, cwd=""):
    """The slash command an AskUserQuestion asks the user to type, or None."""
    texts = []
    for q in (tool_input or {}).get("questions") or []:
        texts.append(str(q.get("question", "")))
        for o in q.get("options") or []:
            texts += [str(o.get("label", "")), str(o.get("description", ""))]
    text = "\n".join(texts)
    for m in ASKS_TO_TYPE_SLASH.finditer(text):
        before = text[max(0, m.start() - 24):m.start()]
        if MODAL_BEFORE.search(before[-12:]) or NOT_BUILT_YET.match(text[m.end():]):
            continue
        if AGENT_VERB.match(m.group(0)) and not YOU_BEFORE.search(before) \
                and agent_can_start(m.group(1).lstrip("/"), cwd):
            continue
        return m.group(1)
    return None


def command_name(content):
    return content.split()[0].lstrip("/")


def message(p, opener):
    cmd = p["content"].split()[0]
    return (f"{opener}The user queued `{cmd}`. Claude Code runs a queued slash command only when this turn ends. "
            f"Finish the current step, commit it, and end the turn with a short text report. "
            f"No AskUserQuestion, and do not run `{cmd}` yourself.")


def marker_dir():
    base = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(base, "agents-shared", "end-turn-for-queued-slash-command")


def main():
    data = json.load(sys.stdin)
    path = data.get("transcript_path") or ""
    if data.get("hook_event_name") == "PreToolUse" and data.get("tool_name") == "AskUserQuestion":
        cmd = slash_asked_for(data.get("tool_input"), data.get("cwd") or "")
        if cmd:
            reason = (f"Not as a question: this asks the user to type `{cmd}`. First check your own skill list: if "
                      f"`{cmd}` is a skill you can call with the Skill tool, word the option as your own action "
                      f"(\"I start the {cmd.lstrip('/')} skill\") and ask again. Only the user can type it otherwise, "
                      f"and their answer reaches you before "
                      f"the command runs, because Claude Code runs a typed slash command only once your turn ends. "
                      f"End the turn in text asking them to type `{cmd}`, and continue when its output appears "
                      f"in the conversation. If `{cmd}` is a file path and not a command, reword the question so the "
                      f"path does not follow type, run or enter.")
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                                     "permissionDecision": "deny",
                                                     "permissionDecisionReason": reason}}))
            return
    if not os.path.isfile(path):
        return
    pending = pending_queued_commands(path)
    if not pending:
        return
    event, tool = data.get("hook_event_name"), data.get("tool_name")
    if event == "PreToolUse":
        reason = None
        if tool == "AskUserQuestion":
            reason = message(pending[0], "Not now: ")
        elif tool == "Skill":
            skill = str((data.get("tool_input") or {}).get("skill", "")).lstrip("/")
            hit = next((p for p in pending if command_name(p["content"]) == skill), None)
            if hit:
                reason = (f"`/{skill}` is queued and runs when this turn ends; invoking it "
                          f"here runs it twice. End the turn with a short text report instead.")
        if reason:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                                     "permissionDecision": "deny",
                                                     "permissionDecisionReason": reason}}))
        return
    if event == "PostToolUse":
        session = os.path.basename(path).removesuffix(".jsonl")
        os.makedirs(marker_dir(), exist_ok=True)
        marker = os.path.join(marker_dir(), session)
        try:
            with open(marker, encoding="utf-8") as fh:
                told = set(fh.read().split("\n"))
        except FileNotFoundError:
            told = set()
        new = [p for p in pending if p["time"] not in told]
        if not new:
            return
        with open(marker, "a", encoding="utf-8") as fh:
            fh.write("".join(p["time"] + "\n" for p in new))
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                                 "additionalContext": message(new[0], "")}}))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
