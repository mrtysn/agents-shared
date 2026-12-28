"""Cases for end-turn-for-queued-slash-command.py, run on transcripts built here."""

import json
import os
import subprocess
import sys
import tempfile

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "end-turn-for-queued-slash-command.py")
CACHE = tempfile.mkdtemp()


def q(op, content, ts="2026-11-12T14:17:15.307Z"):
    return {"type": "queue-operation", "operation": op, "timestamp": ts, "sessionId": "s", "content": content}


def run(rows, event, tool, tool_input=None, name="t"):
    path = os.path.join(CACHE, name + ".jsonl")
    with open(path, "w") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
    payload = {"hook_event_name": event, "tool_name": tool, "transcript_path": path, "tool_input": tool_input or {}}
    out = subprocess.run([sys.executable, "-I", HOOK], input=json.dumps(payload), text=True, capture_output=True,
                         env={**os.environ, "XDG_CACHE_HOME": CACHE}).stdout
    return json.loads(out)["hookSpecificOutput"] if out.strip() else None


fails = 0


def check(name, ok):
    global fails
    print(("ok   " if ok else "FAIL ") + name)
    fails += not ok


queued = [q("enqueue", "/pattern-discovery-agent-fix")]
r = run(queued, "PreToolUse", "AskUserQuestion")
check("a question is refused while a slash command is queued", r and r["permissionDecision"] == "deny"
      and "/pattern-discovery-agent-fix" in r["permissionDecisionReason"])
r = run([q("enqueue", "/pattern-discovery-agent-fix why did this problem occur")], "PreToolUse", "AskUserQuestion")
check("the refusal names the command, not the words typed after it or a time",
      r and "/pattern-discovery-agent-fix" in r["permissionDecisionReason"]
      and "why did this problem occur" not in r["permissionDecisionReason"]
      and "UTC" not in r["permissionDecisionReason"])
r = run(queued, "PreToolUse", "Skill", {"skill": "pattern-discovery-agent-fix"})
check("invoking the queued skill is refused", r and r["permissionDecision"] == "deny"
      and "UTC" not in r["permissionDecisionReason"])
check("another skill is let through", run(queued, "PreToolUse", "Skill", {"skill": "vet-fable"}) is None)
check("other tools are let through before the call", run(queued, "PreToolUse", "Bash") is None)
r = run(queued, "PostToolUse", "Bash", name="once")
check("after a tool call the agent is told to end the turn", r and "end the turn" in r["additionalContext"])
check("the note comes once per command", run(queued, "PostToolUse", "Bash", name="once") is None)
check("a delivered command is not pending",
      run(queued + [{"type": "queue-operation", "operation": "dequeue", "timestamp": "2026-11-12T14:35:56Z"}],
          "PreToolUse", "AskUserQuestion") is None)
check("a dequeue takes the head of the queue, not a later command",
      run([q("enqueue", "plain text first")] + queued + [{"type": "queue-operation", "operation": "dequeue"}],
          "PreToolUse", "AskUserQuestion") is not None)
check("a removed cross-session message whose remove lacks its hop-chain leaves the queue",
      run([q("enqueue", '<cross-session-message from="x" hop-chain="ab12" from-name="peer">\nhi'),
           q("remove", '<cross-session-message from="x" from-name="peer">\nhi')] + queued
          + [{"type": "queue-operation", "operation": "dequeue"}], "PreToolUse", "AskUserQuestion") is None)
no_content = {"type": "queue-operation", "operation": "enqueue", "timestamp": "2026-11-12T14:17:15.307Z"}
dequeue = {"type": "queue-operation", "operation": "dequeue"}
check("an enqueue without content, matched by a remove, does not take the dequeue meant for a command",
      run([no_content, q("remove", "a pasted log, recorded only on its remove record"), q("enqueue", "/x"), dequeue],
          "PreToolUse", "AskUserQuestion") is None)
check("a command-name entry after the dequeue also ends the wait",
      run([no_content, q("enqueue", "/x"), dequeue,
           {"type": "user", "message": {"role": "user", "content": "<command-name>/x</command-name>"}}],
          "PreToolUse", "AskUserQuestion") is None)
check("a command still queued behind an empty-content enqueue stays pending",
      run([no_content, q("enqueue", "/x")], "PreToolUse", "AskUserQuestion") is not None)
check("a plain-text queued message is not a command",
      run([q("enqueue", "also, how do I detach?")], "PreToolUse", "AskUserQuestion") is None)
check("a queue pulled back into the prompt is not pending",
      run(queued + [q("popAll", "/pattern-discovery-agent-fix")], "PreToolUse", "AskUserQuestion") is None)
ask_reload = {"questions": [{"question": "This session can't load them until you type /reload-plugins.\n\nGo on?",
                             "options": [{"label": "I'll reload, then go", "description": ""}]}]}
r = run([], "PreToolUse", "AskUserQuestion", ask_reload)
check("a question asking the user to type a slash command is refused with nothing queued",
      r and r["permissionDecision"] == "deny" and "/reload-plugins" in r["permissionDecisionReason"])
r = run([], "PreToolUse", "AskUserQuestion",
        {"questions": [{"question": "Pick one", "options": [{"label": "A", "description": "then you run `/compact`"}]}]})
check("an option asking for a slash command is refused too", r and r["permissionDecision"] == "deny")
check("a question that only names a path is let through",
      run([], "PreToolUse", "AskUserQuestion",
          {"questions": [{"question": "Edit /etc/hosts or run the tests?", "options": []}]}) is None)
check("a question that asks to run a script by absolute path is let through",
      run([], "PreToolUse", "AskUserQuestion",
          {"questions": [{"question": "It rebuilds when you run /Users/x/dev/make-brand-kit.zsh by hand.\n\nGo on?", "options": []}]}) is None)
r = run([], "PreToolUse", "AskUserQuestion",
        {"questions": [{"question": "Pick one", "options": [{"label": "A", "description": "then type /compact."}]}]})
check("a slash command followed by a full stop is still refused", r and r["permissionDecision"] == "deny")
check("an option describing how a command would be used once built is let through",
      run([], "PreToolUse", "AskUserQuestion",
          {"questions": [{"question": "Build the skill?", "options": [
              {"label": "Make it a command", "description": "You'd type /draft-message-for-user in any session."},
              {"label": "Later", "description": "Once built, you will run /draft-message-for-user."}]}]}) is None)
r = run([], "PreToolUse", "AskUserQuestion",
        {"questions": [{"question": "You'd type /a later, but first type /reload-plugins.\n\nGo on?", "options": []}]})
check("a modal on one mention does not hide a real ask beside it",
      r and r["permissionDecision"] == "deny" and "/reload-plugins" in r["permissionDecisionReason"])
# "Run /x" where x is a skill the agent can start itself passes; unknown, user-only, "you run" and "type" stay refused.
CONFIG, PROJECT = tempfile.mkdtemp(), tempfile.mkdtemp()
for root, name, extra in ((CONFIG, "fake-skill", ""), (os.path.join(PROJECT, ".claude"), "fake-proj-skill", ""),
                          (CONFIG, "fake-user-only", "disable-model-invocation: true\n")):
    os.makedirs(os.path.join(root, "skills", name))
    with open(os.path.join(root, "skills", name, "SKILL.md"), "w") as fh:
        fh.write(f"---\nname: {name}\ndescription: x\n{extra}---\nbody\n")


def ask(description):
    payload = {"hook_event_name": "PreToolUse", "tool_name": "AskUserQuestion", "transcript_path": "", "cwd": PROJECT,
               "tool_input": {"questions": [{"question": "Next?", "options": [
                   {"label": "Go (Recommended)", "description": description}, {"label": "Stop here", "description": "x"}]}]}}
    out = subprocess.run([sys.executable, "-I", HOOK], input=json.dumps(payload), text=True, capture_output=True,
                         env={**os.environ, "XDG_CACHE_HOME": CACHE, "CLAUDE_CONFIG_DIR": CONFIG}).stdout
    return json.loads(out)["hookSpecificOutput"] if out.strip() else None


check("run /x for a skill in the config folder passes", ask("Run /fake-skill for this case.") is None)
check("run /x for a skill of the project passes", ask("Run /fake-proj-skill now.") is None)
check("run /x for a user-only skill is refused", (ask("Run /fake-user-only") or {}).get("permissionDecision") == "deny")
check("run /x for an unknown name is refused", (ask("Run /not-installed") or {}).get("permissionDecision") == "deny")
check("you run /x is refused", (ask("then you run /fake-skill") or {}).get("permissionDecision") == "deny")
check("you run /x in a new mode describes a feature", ask("You run /fake-user-only in a new list mode to work through them.") is None)
check("you type /x once it is built describes a feature", ask("You type `/not-installed` once it is built.") is None)
check("a new thing in the next sentence does not excuse a request",
      (ask("Now you run /fake-user-only. It opens in a new tab.") or {}).get("permissionDecision") == "deny")
check("you run /x in a terminal is refused", (ask("you run /fake-user-only in the other terminal") or {}).get("permissionDecision") == "deny")
check("type /x is refused even for an agent skill", (ask("type /fake-skill") or {}).get("permissionDecision") == "deny")
check("the refusal says to check the skill list first",
      "First check your own skill list" in (ask("Run /not-installed") or {}).get("permissionDecisionReason", ""))
check("an unreadable transcript fails open",
      subprocess.run([sys.executable, "-I", HOOK], input="{", text=True, capture_output=True).returncode == 0)

print(f"end-turn-for-queued-slash-command: {fails} failed")
sys.exit(1 if fails else 0)
