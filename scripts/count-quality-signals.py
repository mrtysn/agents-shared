#!/usr/bin/env python3
"""Count, per 100 typed prompts, the signs that agents are following the rules less well.

Made to judge a cut to the instructions every session loads: record the rates before the cut, compare after.

  refusals      a Stop hook refused the end of a turn (end-every-turn-with-a-next-step, drafting-messages, ...)
  tool_blocks   a rule's hook refused a tool call. A rule text shown once per session is not counted
  interrupts    the user stopped the agent mid-turn or rejected a call
  unclear       the user said the answer could not be followed (LOCO, SIMPLER, a lone "what", "i dont get")
  corrections   the user repeated or disputed an instruction ("I said", "I told you", "why did you", ...)
  nudges        the user had to push the agent on ("continue", "why did you stop")
  unasked       the user had to ask for the open decisions as questions (/ask-open-decisions, "ask me the questions")
  reply_words   the median length of the reply a typed prompt answers (a word count, no rate)
  publishes     calls that publish a claude.ai artifact, which artifacts.md forbids (a plain count, no rate)

Rates are regex estimates: they show a change, not a truth. Read some cases before drawing a verdict
(--cases SIGNAL prints them). Transcripts are read only through extract-session-text.py; no network, no model.

  count-quality-signals.py                       the last 7 days, as a table
  count-quality-signals.py --json                one JSON object, for jobs/rule-failure-survey
  count-quality-signals.py --weeks 4             the last 4 windows of 7 days, newest last
  count-quality-signals.py --project my-repo --since 2026-12-25T00:30    from a cut on (UTC), one repo
  count-quality-signals.py --cases corrections   the prompts behind one signal
"""
import argparse
import datetime as dt
import json
import pathlib
import re
import statistics
import subprocess
import sys

READER = pathlib.Path(__file__).resolve().parent / "extract-session-text.py"
RATES = ("refusals", "tool_blocks", "interrupts", "unclear", "corrections", "nudges", "unasked")
MACHINE = re.compile(r"^\s*(<task-notification|<agent-message|<cross-session-message|<system-reminder|Another Claude session sent"
                     r"|<local-command-stdout|\[Image|\[SYSTEM|Base directory for this skill|This session is being continued|\[Request interrupted)")
UNCLEAR = re.compile(r"^\s*;?(loco|(say it )?simpler|what|huh|wdym)\s*[?!.]*\s*($|\n)|<command-name>/?say-it-simpler|\bi (dont|don't|do not) (get|understand)\b"
                     r"|\bwhat does (this|that) (even )?mean", re.I)
CORRECTION = re.compile(r"\bi (already )?(said|told you|asked you|asked for)\b|\bdid(n't|nt) i\b|\bwhy (did|are|would|were) you\b|\bwhy (do|does) (you|this agent)\b"
                        r"|\bstop (doing|asking)\b|\bthat is not what\b|\bnot what i\b|\byou (ignored|forgot|keep)\b", re.I)
NUDGE = re.compile(r"^\s*(continue|proceed|go on|keep going|carry on)\b|\bwhy (have you|did you) stop|\bwhy are you idle", re.I)
UNASKED = re.compile(r"<command-name>/?ask-open-decisions|ask ?user ?question|ask me (the|these|those) question|ask me the open|use the (ask|question) tool|ask them to me|wall of text", re.I)
PUBLISH = re.compile(r"mcp__claude-artifacts__(publish_version|publish_files|edit_version|create_from_type)|^CALL Artifact$")


def typed(row):
    text = row.get("text") or ""
    return row.get("label") in ("USER", "USER(queued)") and not row.get("meta") and row.get("origin") in (None, "human") \
        and bool(text.strip()) and not MACHINE.match(text)


def signals(row):
    """The names of the signals one transcript row shows."""
    text, label = row.get("text") or "", row.get("label") or ""
    if label == "META" and text.startswith("Stop hook feedback"):
        return ["refusals"]
    if label.startswith("CALL"):
        return ["publishes"] if PUBLISH.search(label) else []
    if label.startswith(("RESULT", "TOOL-RESULT")):
        return ["tool_blocks"] if re.match(r"\s*PreToolUse:\S+ hook error", text) and not re.search(r"BLOCKED once:\s+this\s+is\s+the\s+first\s+action", text) else []
    if label.startswith("USER") and text.startswith("[Request interrupted"):
        return ["interrupts"]
    if not typed(row):
        return []
    head = text[:600]
    return [name for name, pattern in (("unclear", UNCLEAR), ("corrections", CORRECTION), ("nudges", NUDGE), ("unasked", UNASKED)) if pattern.search(head)]


def count(rows):
    out = {"prompts": 0, "publishes": 0, "lengths": [], **{name: 0 for name in RATES}}
    last = {}  # session -> words in its latest reply
    for row in rows:
        if row.get("label") == "ASSISTANT":
            last[row.get("session")] = len(row["text"].split())
        elif typed(row):
            out["prompts"] += 1
            if row.get("session") in last:
                out["lengths"].append(last.pop(row["session"]))
        for name in signals(row):
            out[name] += 1
    return out


def rates(counts):
    n = counts["prompts"]
    return {"prompts": n, "publishes": counts["publishes"], "reply_words": round(statistics.median(counts["lengths"])) if counts["lengths"] else None, **{name: round(100 * counts[name] / n, 1) if n else None for name in RATES}}


def read(since, project):
    args = [sys.executable, str(READER), "--all", "--json", "--max-chars", "4000", "--kinds", "user,assistant,calls,tools", "--since", since.strftime("%Y-%m-%dT%H:%M")]
    args += ["--days", str((dt.datetime.now(dt.timezone.utc) - since).days + 1)] + (["--project", project] if project else [])
    run = subprocess.run(args, capture_output=True, text=True)
    if run.returncode:
        sys.exit(f"count-quality-signals: the transcript reader failed: {run.stderr.strip()[-300:]}")
    rows = (json.loads(line) for line in run.stdout.splitlines() if line.startswith("{"))
    return [r for r in rows if not r.get("sidechain")]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", help="only project folders whose name contains this")
    ap.add_argument("--weeks", type=int, default=1, help="how many windows of 7 days, ending now")
    ap.add_argument("--since", help="one window from this UTC time to now, in place of 7 days")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--cases", choices=(*RATES, "publishes"), help="print the rows behind one signal")
    a = ap.parse_args()
    now = dt.datetime.now(dt.timezone.utc)
    if a.since:
        edges = [dt.datetime.fromisoformat(a.since.rstrip("Z")).replace(tzinfo=dt.timezone.utc), now]
    else:
        edges = [now - dt.timedelta(days=7 * k) for k in range(a.weeks, -1, -1)]
    rows = read(edges[0], a.project)
    if a.cases:
        for r in rows:
            if a.cases in signals(r):
                print(r["time"][:16], r["session"][:8], re.sub(r"\s+", " ", r["text"])[:220], sep="\t")
        return
    stamp = [e.strftime("%Y-%m-%dT%H:%M") for e in edges]
    windows = [{"from": lo[:16], "to": hi[:16], **rates(count(r for r in rows if lo <= r["time"][:16] < hi))} for lo, hi in zip(stamp, stamp[1:])]
    if a.json:
        print(json.dumps(windows[-1] if len(windows) == 1 else windows))
        return
    cols = ("from", "to", "prompts", *RATES, "publishes", "reply_words")
    print("per 100 typed prompts (prompts and publishes are counts, reply_words a median); times are UTC")
    print("  ".join(c.rjust(16 if c in ("from", "to") else 11) for c in cols))
    for w in windows:
        print("  ".join(str(w[c]).rjust(16 if c in ("from", "to") else 11) for c in cols))


if __name__ == "__main__":
    main()
