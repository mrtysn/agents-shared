#!/usr/bin/env python3
"""Self-check for count-quality-signals.py on made-up rows. Run: python3 scripts/tests/test_count_quality_signals.py"""
import importlib.util
import pathlib

spec = importlib.util.spec_from_file_location("c", pathlib.Path(__file__).resolve().parent.parent / "count-quality-signals.py")
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)


def row(label, text, origin=None, meta=False, session="s"):
    return {"label": label, "text": text, "origin": origin, "meta": meta, "session": session, "time": "2026-01-01T00:00"}


cases = [
    (row("META", "Stop hook feedback:\nend with a question", meta=True), ["refusals"]),
    (row("RESULT", "PreToolUse:Bash hook error: [long command]: BLOCKED: rm x"), ["tool_blocks"]),
    (row("RESULT", "PreToolUse:Bash hook error: [long command]: BLOCKED once: this is the first\naction in this session"), []),
    (row("RESULT", "ordinary output"), []),
    (row("USER", "[Request interrupted by user]"), ["interrupts"]),
    (row("USER", "LOCO", "human"), ["unclear"]),
    (row("USER", "say it simpler", "human"), ["unclear"]),
    (row("USER", "what about the second file", "human"), []),
    (row("USER", "I told you to use the other branch", "human"), ["corrections"]),
    (row("USER(queued)", "continue"), ["nudges"]),
    (row("USER", "<command-name>/ask-open-decisions</command-name>", "human"), ["unasked"]),
    (row("USER", "<local-command-stdout>why did you</local-command-stdout>"), []),
    (row("USER", "<task-notification> why did you stop"), []),
    (row("USER", "why did you stop", "peer"), []),
    (row("CALL mcp__claude-artifacts__publish_version", "{}"), ["publishes"]),
    (row("CALL Bash", "publish_version"), []),
]
bad = [(r["label"], r["text"], want, c.signals(r)) for r, want in cases if c.signals(r) != want]
assert not bad, bad

got = c.rates(c.count([row("ASSISTANT", "one two three"), row("USER", "LOCO", "human"), row("USER", "thanks", "human")]))
assert (got["prompts"], got["unclear"], got["reply_words"]) == (2, 50.0, 3), got
assert c.rates(c.count([]))["refusals"] is None
print("count-quality-signals: ok")
