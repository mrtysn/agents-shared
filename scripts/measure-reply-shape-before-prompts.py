#!/usr/bin/env python3
# DESC: Compare the shape of assistant replies by what the user typed next (an ask to simplify, a go-ahead, anything else)
"""Pair each typed prompt with the assistant reply just before it, label the prompt
(an ask for a simpler or higher-level answer, a go-ahead, or other), and print the
median shape of the replies in each group, overall and by reply length.

It reads transcripts only through extract-session-text.py, beside this script.

  measure-reply-shape-before-prompts.py --days 40
  measure-reply-shape-before-prompts.py --days 60 --ask '(?i)say it simpler' --dump OUT_DIR

--dump writes pairs.json (every ask and go pair, reply cut to 900 chars) and
followups.json (what came right after each ask) for reading the cases themselves.
"""
import argparse
import collections
import json
import re
import statistics as st
import subprocess
import sys
from pathlib import Path

DEFAULT_ASK = (r"(?i)(say (it|this) simpler|sa it simpler|higher[- ]level|high[- ]level|abstraction|"
               r"more plainly|talk plainly|i don.?t get|\bloco\b|^simpler\b|what do you mean|what are you saying)")
DEFAULT_GO = (r"(?i)^\s*(ok(ay)?\b|yes\b|yep\b|yeah\b|go\b|go ahead|do it|lets do|let's do|sounds good|"
              r"perfect|great|nice|cool|proceed|build it|ship it|sure\b)")
NOISE = re.compile(r"(?i)^(<pasted|<task-notification|\[Request interrupted|Reply with exactly|<command-|<system-reminder>)")

IDENTIFIERS = [
    re.compile(r"#\d{3,}"),                                  # PR or issue numbers
    re.compile(r"\b[0-9a-f]{7,12}\b"),                       # commit hashes
    re.compile(r"\b[\w.-]+/[\w./-]+\.\w+"),                  # paths
    re.compile(r"\b[A-Z]{2,8}-\d+\b"),                       # ticket ids
    re.compile(r"`[^`\n]+`"),                                # code spans
    re.compile(r"@[\w-]+"),                                  # handles
]
BUCKETS = [(0, 150), (150, 300), (300, 500), (500, None)]


def shape(text):
    lines = [l for l in text.splitlines() if l.strip()]
    words = len(text.split())
    ids = sum(len(rx.findall(text)) for rx in IDENTIFIERS)
    return {
        "words": words,
        "lines": len(lines),
        "ids": ids,
        "bullets": sum(1 for l in lines if re.match(r"\s*([-*]|\d+\.)\s", l)),
        "first_words": len(lines[0].split()) if lines else 0,
    }


def read_rows(days):
    reader = Path(__file__).resolve().parent / "extract-session-text.py"
    out = subprocess.run(
        [sys.executable, str(reader), "--all", "--days", str(days), "--json", "--next-user",
         "--kinds", "user,assistant", "--max-chars", "0"],
        check=True, capture_output=True, text=True).stdout
    return [json.loads(l) for l in out.splitlines() if l.strip()]


def pair(rows, ask, go):
    pairs, last = [], {}
    for r in rows:
        s = r["session"]
        if r.get("group") == "assistant" and (r.get("text") or "").strip():
            last[s] = r
        elif r.get("label") in ("USER", "USER(queued)"):
            p = (r.get("text") or "").strip()
            if not p or NOISE.match(p):
                continue
            a = last.pop(s, None)
            if a:
                kind = "ask" if ask.search(p[:300]) else ("go" if go.match(p) else "other")
                pairs.append({"session": s, "time": r["time"], "prompt": p[:200], "kind": kind,
                              "reply": a["text"], "f": shape(a["text"])})
    return pairs


def medians(label, fs):
    if not fs:
        print(f"{label:28} none")
        return
    keys = ["words", "lines", "ids", "bullets", "first_words"]
    print(f"{label:28} n={len(fs):5} " + " ".join(f"{k}={st.median(f[k] for f in fs):.1f}" for k in keys))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--days", type=int, default=40, help="transcripts from the last N days (default 40)")
    ap.add_argument("--ask", default=DEFAULT_ASK, help="regex for an ask to simplify, on the prompt's first 300 chars")
    ap.add_argument("--go", default=DEFAULT_GO, help="regex for a go-ahead, matched at the prompt's start")
    ap.add_argument("--dump", help="folder to write pairs.json and followups.json into")
    args = ap.parse_args()

    pairs = pair(read_rows(args.days), re.compile(args.ask), re.compile(args.go))

    print("== median reply shape by what the user typed next")
    for k in ("ask", "go", "other"):
        medians(f"before '{k}'", [p["f"] for p in pairs if p["kind"] == k])

    print("\n== share of replies followed by an ask or a go, by reply length")
    for lo, hi in BUCKETS:
        b = [p["kind"] for p in pairs if p["f"]["words"] >= lo and (hi is None or p["f"]["words"] < hi)]
        if b:
            name = f"{lo}+" if hi is None else f"{lo}-{hi}"
            print(f"{name:>8} words: n={len(b):5}  ask {b.count('ask') / len(b):5.1%}  go {b.count('go') / len(b):5.1%}")

    by_session = collections.defaultdict(list)
    for p in pairs:
        by_session[p["session"]].append(p)
    followups = []
    for ps in by_session.values():
        for i in range(len(ps) - 1):
            if ps[i]["kind"] == "ask":
                n = ps[i + 1]
                followups.append({"kind": n["kind"], "f": n["f"], "reply": n["reply"][:900],
                                  "ask": ps[i]["prompt"], "next": n["prompt"], "time": n["time"],
                                  "session": n["session"]})
    print("\n== after an ask, the next prompt was:", dict(collections.Counter(f["kind"] for f in followups)))
    for k in ("ask", "go", "other"):
        medians(f"rewrite, then '{k}'", [f["f"] for f in followups if f["kind"] == k])

    if args.dump:
        d = Path(args.dump)
        d.mkdir(parents=True, exist_ok=True)
        (d / "followups.json").write_text(json.dumps(followups, indent=1))
        keep = [{**p, "reply": p["reply"][:900]} for p in pairs if p["kind"] in ("ask", "go")]
        (d / "pairs.json").write_text(json.dumps(keep, indent=1))
        print(f"\nwrote {d / 'pairs.json'} and {d / 'followups.json'}")


if __name__ == "__main__":
    main()
