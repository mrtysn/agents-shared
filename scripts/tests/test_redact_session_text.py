#!/usr/bin/env python3
"""Tests for scripts/redact-session-text.py, on a made-up config folder."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "redact-session-text.py"
SID = "11111111-2222-3333-4444-555555555555"
PRIVATE = "/made-up/private-repo"
NAME = "Zorblatt"  # the made-up client name the patterns file lists
failures = []


def check(label, ok):
    print(("ok   " if ok else "FAIL ") + label)
    if not ok:
        failures.append(label)


def row(role, content, **extra):
    return dict({"type": role, "message": {"role": role, "content": content}}, **extra)


def build(root, old=True):
    proj = root / "projects" / "p"
    side = proj / SID
    (side / "subagents").mkdir(parents=True)
    (side / "tool-results").mkdir()
    hist = root / "file-history" / SID
    hist.mkdir(parents=True)
    (root / "sessions").mkdir()
    rows = [
        row("user", "please read the notes"),
        row("assistant", [
            {"type": "thinking", "thinking": "the file names %s" % NAME, "signature": "sig"},
            {"type": "text", "text": "Reading it."},
            {"type": "tool_use", "id": "toolu_a", "name": "Read", "input": {"file_path": PRIVATE + "/notes.md"}},
        ]),
        row("user", [{"type": "tool_result", "tool_use_id": "toolu_a", "content": "a private line with no listed name"}],
            toolUseResult={"file": {"filePath": PRIVATE + "/notes.md", "content": "a private line with no listed name"}}),
        row("assistant", [
            {"type": "tool_use", "id": "toolu_b", "name": "Edit",
             "input": {"file_path": PRIVATE + "/notes.md", "old_string": "x" * 400, "new_string": "short"}},
            {"type": "tool_use", "id": "toolu_c", "name": "Read", "input": {"file_path": "/elsewhere/public.md"}},
        ]),
        row("user", [{"type": "tool_result", "tool_use_id": "toolu_c", "content": "a public line"}]),
        row("assistant", [{"type": "text", "text": "The client is %s, as the file says." % NAME}]),
        row("assistant", [{"type": "text", "text": "Unrelated answer."}]),
        {"type": "file-history-snapshot",
         "snapshot": {"trackedFileBackups": {PRIVATE + "/notes.md": {"backupFileName": "aaaa@v1"},
                                             "/elsewhere/public.md": {"backupFileName": "bbbb@v1"}}}},
    ]
    transcript = proj / (SID + ".jsonl")
    transcript.write_text("\n".join(json.dumps(r) for r in rows) + "\nnot json at all\n")
    (side / "subagents" / "agent-x.jsonl").write_text(json.dumps(
        row("assistant", [{"type": "text", "text": "sub-agent saw %s" % NAME}])) + "\n")
    (side / "tool-results" / "toolu_a.txt").write_text("saved private output")
    (side / "tool-results" / "other.txt").write_text("saved public output")
    (hist / "aaaa@v1").write_text("copy of the private file")
    (hist / "bbbb@v1").write_text("copy of a public file")
    (hist / "cccc@v1").write_text("a copy elsewhere that names %s" % NAME)
    if old:
        past = time.time() - 3600
        os.utime(transcript, (past, past))
    patterns = root / "patterns.txt"
    patterns.write_text("# made-up\n%s\n" % NAME)
    return transcript, side, hist, patterns


def run(root, patterns, *more):
    return subprocess.run([sys.executable, str(SCRIPT), SID, "--under", PRIVATE, "--patterns", str(patterns),
                           "--config-dir", str(root), *more], capture_output=True, text=True)


with tempfile.TemporaryDirectory() as tmp:
    root = pathlib.Path(tmp)
    transcript, side, hist, patterns = build(root)
    before = transcript.read_text()

    dry = run(root, patterns)
    check("dry run exits 0", dry.returncode == 0)
    check("dry run changes nothing", transcript.read_text() == before)
    check("dry run prints counts, never the name", "would redact" in dry.stdout and NAME not in dry.stdout)

    done = run(root, patterns, "--apply")
    after = transcript.read_text()
    lines = after.split("\n")
    check("apply exits 0", done.returncode == 0)
    check("apply never prints the name", NAME not in done.stdout + done.stderr)
    check("same number of lines", len(lines) == len(before.split("\n")))
    check("the name is gone from the transcript", NAME not in after)
    check("the private result is gone", "a private line with no listed name" not in after)
    check("the long edit input is gone", "x" * 400 not in after)
    check("the path of the private file is kept", PRIVATE + "/notes.md" in after)
    check("the public result is kept", "a public line" in after)
    check("an untouched row is byte-identical", before.split("\n")[6] == lines[6] and before.split("\n")[0] == lines[0])
    check("the unparsable line is kept as it was", "not json at all" in lines)
    parsed = [json.loads(l) for l in lines if l.strip().startswith("{")]
    check("every rewritten line is valid JSON", len(parsed) == 8)
    check("the thinking block is dropped, its neighbours kept",
          [b["type"] for b in parsed[1]["message"]["content"]] == ["text", "tool_use"])
    check("the name is gone from the sub-agent log", NAME not in (side / "subagents" / "agent-x.jsonl").read_text())
    check("the saved result of the private call is blanked",
          "saved private output" not in (side / "tool-results" / "toolu_a.txt").read_text())
    check("another saved result is kept", (side / "tool-results" / "other.txt").read_text() == "saved public output")
    check("the copy of the private file is blanked", "private" not in (hist / "aaaa@v1").read_text())
    check("the copy of a public file is kept", (hist / "bbbb@v1").read_text() == "copy of a public file")
    check("a copy that names the name is blanked", NAME not in (hist / "cccc@v1").read_text())

    past = time.time() - 3600
    os.utime(transcript, (past, past))  # the rewrite made it recent, which is refused
    again = run(root, patterns, "--apply")
    check("a second run finds nothing left", "redacted 0 rows" in again.stdout and transcript.read_text() == after)

with tempfile.TemporaryDirectory() as tmp:
    root = pathlib.Path(tmp)
    transcript, side, hist, patterns = build(root, old=False)
    before = transcript.read_text()
    recent = run(root, patterns, "--apply")
    check("a transcript written just now is refused", recent.returncode == 1 and "refused" in recent.stdout)
    check("and left unchanged", transcript.read_text() == before)

with tempfile.TemporaryDirectory() as tmp:
    root = pathlib.Path(tmp)
    transcript, side, hist, patterns = build(root)
    (root / "sessions" / "1.json").write_text(json.dumps({"sessionId": SID, "pid": os.getpid()}))
    before = transcript.read_text()
    live = run(root, patterns, "--apply")
    check("a session with a live pid is refused", live.returncode == 1 and "running" in live.stdout)
    check("and left unchanged", transcript.read_text() == before)
    check("the refusal names the flag for a session scrubbing itself", "--include-running" in live.stdout)
    forced = run(root, patterns, "--apply", "--include-running")
    check("with --include-running the live session is rewritten",
          forced.returncode == 0 and "redacted" in forced.stdout and NAME not in transcript.read_text())

with tempfile.TemporaryDirectory() as tmp:
    # A running session appends a row after the log was read and before it is replaced.
    import importlib.util
    spec = importlib.util.spec_from_file_location("redact_session_text", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    root = pathlib.Path(tmp)
    transcript, side, hist, patterns = build(root)
    late = json.dumps(row("user", "a row written while the rewrite ran")) + "\n"
    red = mod.Redactor([PRIVATE], mod.load_patterns(str(patterns)))
    flagged = red.flagged_ids

    def flag_then_append(rows):
        with open(transcript, "a") as f:
            f.write(late)
        return flagged(rows)

    red.flagged_ids = flag_then_append
    mod.redact_log(transcript, red, True)
    after = transcript.read_text()
    check("a row appended during the rewrite is carried over", after.endswith(late) and after.count(late) == 1)
    check("and the name is still gone", NAME not in after)

print("%d failed" % len(failures))
sys.exit(1 if failures else 0)
