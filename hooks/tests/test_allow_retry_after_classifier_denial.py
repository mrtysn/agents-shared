"""Cases for hooks/allow-retry-after-classifier-denial.py: first denial retried, a repeat not."""
import json, os, subprocess, sys, tempfile

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "allow-retry-after-classifier-denial.py")


def run(payload, cache):
    out = subprocess.run([sys.executable, HOOK], input=payload, capture_output=True, text=True,
                         env={**os.environ, "XDG_CACHE_HOME": cache}).stdout.strip()
    return json.loads(out)["hookSpecificOutput"]["retry"] if out else None


def denial(command, session="s1"):
    return json.dumps({"hook_event_name": "PermissionDenied", "session_id": session, "tool_name": "Bash",
                       "tool_input": {"command": command}, "reason": "[Test]"})


with tempfile.TemporaryDirectory() as cache:
    cases = [
        ("first denial of a command is retried", run(denial("a && b"), cache), True),
        ("the same command denied again is not", run(denial("a && b"), cache), None),
        ("a split command is retried", run(denial("a"), cache), True),
        ("the same command in another session is retried", run(denial("a && b", "s2"), cache), True),
        ("another event prints nothing", run(json.dumps({"hook_event_name": "Stop"}), cache), None),
        ("bad input prints nothing", run("junk", cache), None),
    ]
failed = [name for name, got, want in cases if got != want]
for name, got, want in cases:
    print(("ok   " if got == want else "FAIL ") + name)
print(f"allow-retry-after-classifier-denial: {len(cases) - len(failed)} passed, {len(failed)} failed")
sys.exit(1 if failed else 0)
