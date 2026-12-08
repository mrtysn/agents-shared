"""Cases for refuse-agent-writes-to-decision-answers.py."""
import json
import os
import subprocess
import sys

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "refuse-agent-writes-to-decision-answers.py")
CASES = [
    ("Write", {"file_path": "/x/f.answers.json"}, 2),
    ("Edit", {"file_path": "/x/f.answers.json"}, 2),
    ("Write", {"file_path": "/home/u/.claude/decision-receipts/a.json"}, 2),
    ("Write", {"file_path": "/x/f.html"}, 0),
    ("Bash", {"command": "cat /x/f.answers.json"}, 0),
    ("Bash", {"command": "ls ~/.claude/decision-receipts"}, 0),
    ("Bash", {"command": "echo '{}' > /x/f.answers.json"}, 2),
    ("Bash", {"command": "cp a.json ~/.claude/decision-receipts/b.json"}, 2),
    ("Bash", {"command": "python3 -c \"open('f.answers.json','w').write('{}')\""}, 2),
    ("Bash", {"command": "rm /x/f.answers.json"}, 2),
    ("Bash", {"command": "sed -i s/a/b/ f.answers.json"}, 2),
    ("Bash", {"command": "git status"}, 0),
    ("Bash", {"command": 3}, 0),
]


def main():
    failed = 0
    for name, inp, want in CASES:
        got = subprocess.run([sys.executable, "-I", HOOK], input=json.dumps({"tool_name": name, "tool_input": inp}),
                             text=True, capture_output=True).returncode
        if got != want:
            failed += 1
            print("FAIL  %s %r: want %s, got %s" % (name, inp, want, got))
    bad = subprocess.run([sys.executable, "-I", HOOK], input="not json", text=True, capture_output=True).returncode
    if bad != 2:
        failed += 1
        print("FAIL  unreadable input must be refused")
    print("%d cases, %d failed" % (len(CASES) + 1, failed))
    sys.exit(1 if failed else 0)


main()
