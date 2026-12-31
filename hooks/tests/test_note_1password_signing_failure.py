"""Cases for hooks/note-1password-signing-failure.py. pgrep is replaced by a script that exits 0, 1 or 2."""

import json
import os
import subprocess
import sys
import tempfile

HOOK = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "note-1password-signing-failure.py")
BUFFER = "error: 1Password: failed to fill whole buffer\n\nfatal: failed to write commit object\n"
AGENT = "Exit code 128\nerror: 1Password: agent returned an error\n\nfatal: failed to write commit object\n"


def fake_pgrep(folder, code):
    path = os.path.join(folder, f"pgrep-{code}")
    with open(path, "w") as f:
        f.write(f"#!/bin/sh\nexit {code}\n")
    os.chmod(path, 0o755)
    return path


def run(payload, pgrep):
    out = subprocess.run([sys.executable, "-I", HOOK], input=payload if isinstance(payload, str) else json.dumps(payload),
                         capture_output=True, text=True, env={**os.environ, "PGREP": pgrep})
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)["hookSpecificOutput"]["additionalContext"] if out.stdout.strip() else None


def ok(command="git commit -m x -- a.txt", stdout="", stderr=""):
    return {"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_input": {"command": command},
            "tool_response": {"stdout": stdout, "stderr": stderr, "interrupted": False}}


def failed(error):
    return {"hook_event_name": "PostToolUseFailure", "tool_name": "Bash",
            "tool_input": {"command": "git commit -m x -- a.txt"}, "error": error}


# (name, payload, pgrep exit code, words the note must hold, words it must not hold; None = no note)
CASES = [
    ("not running, failure event", failed(BUFFER), 1,
     ["not running", "open-app-for-user -a 1Password", "failed to fill whole buffer", "Your steps:"], ["locked or"]),
    ("not running, chained command exits 0", ok(stdout=BUFFER + " M a.txt\n"), 1, ["not running", "Unlock 1Password"], []),
    ("running: locked or prompt unanswered", failed(AGENT), 0,
     ["is running", "locked", "dismissed or timed out", "agent returned an error"], ["not running", "open-app-for-user"]),
    ("pgrep cannot answer", failed(BUFFER), 2, ["could not tell", "pgrep -x 1Password"], []),
    ("a tag signature", failed("error: 1Password: failed to fill whole buffer\nfatal: failed to write tag object\n"), 1,
     ["not running"], []),
    ("other signing failure", failed("error: gpg failed to sign the data\nfatal: failed to write commit object\n"), 1, None, []),
    ("1Password named in a log line", ok(command="git log", stdout="docs: note the 1Password setup\n"), 1, None, []),
    ("error line with no git failure", ok(command="cat notes.md", stdout="error: 1Password: example in a doc\n"), 1, None, []),
    ("a transcript that holds the failure", ok(command="extract-session-text.py 1a2b --tool Bash", stdout="== RESULT\n" + BUFFER), 1, None, []),
    ("the failure printed", ok(command="printf 'error: 1Password: x\\n'; git log -1", stdout=BUFFER), 1, None, []),
    ("git with options in front", ok(command='cd x && git -C "/a b" -c user.name=T commit -F m.txt 2>&1 | tail -5', stdout=BUFFER), 1,
     ["not running"], []),
    ("a rebase that signs", ok(command="git rebase origin/main | tail -3", stdout=BUFFER), 1, ["not running"], []),
    ("a script that commits and stops", {**failed(BUFFER), "tool_input": {"command": "tools/publish.zsh"}}, 1, ["not running"], []),
    ("not Bash", {"tool_name": "Read", "tool_response": BUFFER}, 1, None, []),
    ("garbage stdin", "{", 1, None, []),
]


def main():
    fails = 0
    with tempfile.TemporaryDirectory() as d:
        for name, payload, code, want, never in CASES:
            note = run(payload, fake_pgrep(d, code))
            good = (note is None) if want is None else (note is not None and all(w in note for w in want)
                                                        and not any(w in note for w in never))
            if not good:
                fails += 1
                print(f"FAIL  {name}: {note!r}")
    print(f"{len(CASES) - fails}/{len(CASES)} passed")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
