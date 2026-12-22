#!/usr/bin/env python3
# DESC: Stop hook — refuses, once, a reply that hands over a file path the user cannot Cmd-click, or a `! <command>` for the Claude Code prompt
"""Refuse, once, a reply that hands over a path the user cannot Cmd-click.

The failure this prevents: an agent handed over two screenshots as scratchpad paths of about 135
characters, each on its own line. In a 117-column tmux pane each path wrapped onto two rows, so
Cmd-click took only the fragment on the clicked row, and iTerm does not Cmd-click a path under
/private anyway. The user: "i cant cmd click them, why not? … i need links like these to be always
cmd+clickable".

A path is handed over when it stands alone: a line, a list item or a table cell holding nothing but
the path (in backticks or angle brackets, or bare). Paths inside fenced code blocks are commands or
quoted output, and paths inside a sentence are read, not clicked; neither is checked. A handed-over
path is unclickable when it is longer than LIMIT characters (it wraps) or lies under /tmp, /private
or /var/folders (iTerm does not Cmd-click it, and it vanishes with the session). A line where prose
follows the path is a sentence, and a path the reply already gives an `open -R` line for is reachable:
neither is refused (2026-12-16: 5 of 14 refusals in two weeks were these).

A path or command an earlier refusal of this hook already named (its "Stop hook feedback:" row in the
transcript) is not refused again: in a long unattended run the rows that wake the agent (a queued
sub-agent hand-back, a scheduled prompt) carry no origin, so the checked text reaches back to the
last typed prompt (2026-12-22: one path refused three times, twice for replies without it).

It never stops a path from being given. It blocks only when stop_hook_active is false, so the
continuation always passes: an agent whose file cannot move (a system log, a file a tool expects
where it is, a deep repo path) gives it anyway on the next try, with an `open -R` line to reach it.
Any read failure lets the stop through. No network, no model call.

Only the reply this Stop ends is checked: the assistant text after the last row that started a turn
(starts_turn), so a path an earlier reply held is not refused again on each later Stop.

It also refuses, once, a reply that hands the user a command to type into the Claude Code prompt
with `!` (an inline code span, or a line in a code block, opening with `!`, a space, then a command
or a VAR= assignment): Claude Code's built-in instructions suggest that form, and the user runs
commands in their own terminal (`cd <absolute folder> && <command>`). `#!`, `!=`, `if ! cmd` and
`[[ ! -e` cannot match: either no space follows the `!` or it is not first; quoted output such as
`! Needs authentication` fails the first-word test.

Covers claude/rules/absolute-paths-for-handoff.md. Cases: hooks/tests/run-refuse-unclickable-path-in-reply.sh.
"""

import json
import os
import re
import subprocess
import sys

LIMIT = 100
TEMP = re.compile(r"^(?:/private)?/(?:tmp|var/folders)/|^/private/")
# A path that stands alone: optional list marker, optional ` or <, the path, optional closer and end punctuation.
ALONE = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)?[`<]?((?:/|~/)[^\s`<>|]*(?: [^\s`<>|/][^\s`<>|]*)*)[`>]?[.,;:]?\s*$")


# `! cmd` or `! VAR=x cmd`, as an inline code span or a line inside a fence
BANG_INLINE = re.compile(r"`!\s+((?:[a-z~./]|[A-Z_]+=)[^`]*)`")
BANG_LINE = re.compile(r"^\s*!\s+((?:[a-z~./]|[A-Z_]+=)\S*.*)$")


def bang_commands(text):
    found, fenced = [], False
    for line in text.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
            continue
        if fenced:
            m = BANG_LINE.match(line)
            if m:
                found.append(m.group(1).strip())
            continue
        found.extend(m.group(1).strip() for m in BANG_INLINE.finditer(line))
    return found


# A name that ends like a file or a folder: an extension or a slash
ENDS_LIKE_PATH = re.compile(r"(\.[A-Za-z0-9]{1,8}|/)$")
# The reveal line the refusal itself asks for, with the path in quotes or bare
REVEAL = re.compile(r"""^\s*open -R\s+(?:'([^']+)'|"([^"]+)"|(\S+))\s*$""", re.M)


def is_sentence(candidate):
    """True when the line is a path followed by prose ("x.html records the same exception"), which is read, not
    clicked. A spaced file name ends in an extension or a slash; prose after a path does not."""
    last = candidate.rstrip("/").rsplit("/", 1)[-1]
    if " " not in last or ENDS_LIKE_PATH.search(candidate):
        return False
    return bool(re.search(r"\.[A-Za-z0-9]{1,8} | \(", last)) or last.count(" ") >= 3


def revealed(text):
    """Paths the reply already gives an `open -R` line for."""
    return {os.path.expanduser(a or b or c) for a, b, c in REVEAL.findall(text)}


def handed_over_paths(text):
    found, fenced = [], False
    for line in text.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
            continue
        if fenced:
            continue
        cells = [c for c in line.strip().strip("|").split("|")] if line.lstrip().startswith("|") else [line]
        for cell in cells:
            m = ALONE.match(cell)
            if m and m.group(1).count("/") >= 2 and not is_sentence(m.group(1)):
                found.append(m.group(1))
    return found


def starts_turn(row):
    """True for a user row that wakes the agent for a new reply: a typed prompt (origin human), a
    background-task notification, an agent message (peer, coordinator) or an auto-continuation. Each
    carries an origin kind. A tool result, a mid-turn injection (a system reminder, an image note,
    meta rows with no origin), a queued-message record and a recap do not start a turn. In a long
    autonomous stretch the owner types nothing for hours, so counting only human rows made every
    later Stop re-check every earlier reply."""
    return (row.get("group") == "user" and bool(row.get("origin")) and not row.get("sidechain")
            and row.get("label") not in ("USER(queued)", "RECAP"))


# One phrase from each refusal this hook writes; keep them in step with the reasons in main()
PATH_MARK = "Your reply hands over a path the user cannot Cmd-click: "
BANG_MARK = "to type into the Claude Code prompt"


def earlier_refusals(rows):
    """The text of every earlier refusal by this hook in the session."""
    return "\n".join(
        r["text"] for r in rows
        if r.get("group") == "user" and r.get("meta")
        and (r.get("text") or "").startswith("Stop hook feedback:")
        and (PATH_MARK in r["text"] or BANG_MARK in r["text"]))


def why(path):
    reasons = []
    if len(path) > LIMIT:
        reasons.append(f"{len(path)} characters, so it wraps")
    if TEMP.search(path) or "/scratchpad/" in path:
        reasons.append("under a temporary folder iTerm does not Cmd-click")
    return reasons


def main():
    try:
        event = json.load(sys.stdin)
    except Exception:
        return 0
    if event.get("stop_hook_active"):
        return 0
    transcript = event.get("transcript_path") or ""
    reader = os.environ.get("TRANSCRIPT_READER") or os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "scripts", "extract-session-text.py")
    if not (os.path.isfile(transcript) and os.path.isfile(reader)):
        return 0
    try:
        out = subprocess.run([sys.executable, reader, transcript, "--kinds", "user,assistant", "--json",
                              "--max-chars", "0"], capture_output=True, text=True, timeout=20).stdout
        rows = [json.loads(l) for l in out.splitlines() if l.strip()]
    except Exception:
        return 0
    rows = [r for r in rows if not r.get("sidechain")]
    last = max((i for i, r in enumerate(rows) if starts_turn(r)), default=-1)
    if last < 0:
        return 0
    text = "\n".join(r.get("text") or "" for r in rows[last + 1:] if r.get("group") == "assistant")
    bad = []
    done = revealed(text)
    refused = earlier_refusals(rows)
    for path in handed_over_paths(text):
        if os.path.expanduser(path) in done:
            continue
        # The refusal lists paths as "<mark>p (why); q (why)"
        if re.search(rf"(?:{re.escape(PATH_MARK)}|\); ){re.escape(path)} \(", refused):
            continue
        reasons = why(path)
        if reasons and path not in [b[0] for b in bad]:
            bad.append((path, reasons))
    bangs = [b for b in bang_commands(text) if f"`! {b[:80]}`" not in refused]
    if not bad and not bangs:
        return 0
    reasons = []
    if bangs:
        shown = "; ".join(f"`! {b[:80]}`" for b in bangs[:3])
        reasons.append(
            f"Your reply hands the user {shown} {BANG_MARK}. The user runs commands in "
            "their own terminal, never with ! in this session (claude/rules/absolute-paths-for-handoff.md): rewrite "
            "each as `cd <absolute folder> && <command>` in a code block, with what they should see.")
    if not bad:
        print(json.dumps({"decision": "block", "reason": " ".join(reasons)}))
        return 0
    listed = "; ".join(f"{p} ({', '.join(r)})" for p, r in bad)
    reason = " ".join(reasons + [""]) + (
        f"{PATH_MARK}{listed}. A path over {LIMIT} characters wraps "
        "in the terminal and Cmd-click takes only one row of it; iTerm does not Cmd-click /tmp, /private or "
        "/var/folders, and those files vanish with the session (claude/rules/absolute-paths-for-handoff.md). "
        "If the file is yours to place, move or copy it to the repo's gitignored output folder (or the notebook) "
        "and give that path instead, on its own line. If it cannot move (it belongs where it is, a tool expects it "
        "there, or its repo path is simply long), keep the path as it is and add a fenced `open -R '<path>'` line "
        "under it so the user can reach it in one paste. Never drop the path."
    )
    print(json.dumps({"decision": "block", "reason": reason}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
