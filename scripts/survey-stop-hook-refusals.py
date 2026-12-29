#!/usr/bin/env python3
# DESC: Survey what the idle-end Stop hook did: outcomes of every refusal, and typed nudges before and after it existed
"""Survey hooks/refuse-idle-end-of-turn.sh from the chat logs.

Prints, over the last N days of transcripts (read only through extract-session-text.py):
  1. every "Stop hook feedback" refusal, what the agent did next (asked, worked, wrote a bare "Nothing left",
     ended with text only), how a forced question ended (answered or rejected), and the split by whether the
     turn made any tool call;
  2. typed nudges ("continue", "why did you stop", ...) and typed /ask-open-decisions per active day before and
     after the hook was added (the date of the hook's first commit, or --hook-date).

Counts are regex estimates. Read about eight episodes in context (extract-session-text.py --around) before
drawing a verdict. Usage: survey-stop-hook-refusals.py [--days 40] [--hook-date YYYY-MM-DD] [--exclude-session ID]
"""
import argparse, collections, json, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
READER = ROOT / "scripts" / "extract-session-text.py"
HOOK = "hooks/refuse-idle-end-of-turn.sh"
QUESTION = re.compile(r"\?|^\s*(why|what|how|where|when|who|which|is|are|do|does|did|can|could|would|should|will)\b", re.I)
NUDGE = re.compile(r"(?i)^\s*(continue|lets continue|let's continue|okay lets continue|ok lets continue|proceed|keep going|go on|next unit|why did you stop|why have you stopped|why you stopped|why stop|why are you stopping|what now)\W*$|why (did|have) you (stop|stopped)|you stopped|dont stop|don't stop")
REJECTED = re.compile(r"(?i)doesn.t want to proceed|tool use was rejected")
CLOSING_LINE = re.compile(r"Nothing left|(?mi:^[\s*_>#-]*done[*_]*:(?:.*|.*\n\s*)\bopen(?: items)?[*_]*:)")
READ_TOOLS = {"Read", "Grep", "Glob", "WebFetch", "WebSearch", "ToolSearch", "Skill", "ListAgents", "TaskOutput", "LSP"}
MCP_WRITE = re.compile(r"(?i)create|update|save|send|delete|trash|reply|forward|merge|submit|upload|share|move|run_model|exec")
READ_COMMAND = re.compile(r"(?i)^(ls|cat|head|tail|wc|grep|rg|find|stat|readlink|file|pwd|echo|printf|which|command|pgrep|ps|date|du|df|jq|sort|uniq|cut|awk|diff|"
                          r"sed\s+-n|git\s+(-C\s+\S+\s+)?(status|log|diff|show|branch|remote|rev-parse|config\s+--(get|show|list|file)|ls-files|blame|describe|worktree\s+list)|"
                          r"gh\s+(api|repo\s+view|pr\s+(view|list|diff|checks)|run\s+(view|list)))\b")


def reads_only(calls: list[dict]) -> bool:
    """True when no call in the turn changed anything, by name and by the head of each Bash command: an estimate."""
    for c in calls:
        tool = c.get("tool") or (c.get("label") or "")[5:].strip()
        if tool in READ_TOOLS:
            continue
        if tool.startswith("mcp__"):
            if MCP_WRITE.search(tool.split("__")[-1]):
                return False
            continue
        if tool == "Bash":
            cmd = str((c.get("input") or {}).get("command") or c.get("text") or "")
            if (c.get("input") or {}).get("run_in_background"):
                return False
            parts = [x.strip() for x in re.split(r"&&|\|\||;|\n|\|", cmd) if x.strip()]
            if not parts or re.search(r">\s*[^&\s]|\brm\b|\bmv\b|\bgit\s+(-C\s+\S+\s+)?(add|commit|push|pull|fetch|checkout|reset|rebase|merge)\b", cmd):
                return False
            if all(READ_COMMAND.search(re.sub(r"^(cd\s+\S+|[A-Z_]+=\S+)\s*", "", x)) or x.startswith("cd ") or re.match(r"^[A-Z_]+=\S*$", x) for x in parts):
                continue
            return False
        return False
    return True


def rows_of(args: list[str]) -> list[dict]:
    p = subprocess.run([sys.executable, str(READER), *args, "--json"], capture_output=True, text=True)
    rows = []
    for line in p.stdout.splitlines():
        if not line.startswith("{"):
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not row.get("sidechain"):
            rows.append(row)
    return rows


def human(r: dict) -> bool:
    t = r.get("text") or ""
    return r.get("group") == "user" and r.get("origin") == "human" and not r.get("meta") and not t.startswith("[Request interrupted")


def refusal(r: dict) -> bool:
    return r.get("group") == "user" and bool(r.get("meta")) and (r.get("text") or "").startswith("Stop hook feedback")


def episodes(rows: list[dict]) -> list[dict]:
    out = []
    for i, r in enumerate(rows):
        if not refusal(r):
            continue
        k = i - 1
        while k >= 0 and not human(rows[k]):
            k -= 1
        calls = [x for x in rows[k + 1:i] if (x.get("label") or "").startswith("CALL")]
        ncalls = len(calls)
        after = []
        for x in rows[i + 1:]:
            if human(x) or refusal(x):
                break
            after.append(x)
        labels = [x.get("label") or "" for x in after]
        if "ASK" in labels:
            res = next((y.get("text") or "" for y in after[labels.index("ASK") + 1:] if (y.get("label") or "").startswith("RESULT")), "")
            first = "ask-rejected" if REJECTED.search(res) else ("ask-answered" if "been answered" in res[:60] or res.startswith("The user answered") else "ask-other")
        elif any(l.startswith("CALL") for l in labels):
            first = "work"
        elif CLOSING_LINE.search("\n".join(x.get("text") or "" for x in after if x.get("label") == "ASSISTANT")):
            first = "nothing-left"
        else:
            first = "text-only"
        kind = "idle" if "ending the turn idle" in r["text"] else ("prose-offer" if "offering work" in r["text"] else "other")
        prompt = (rows[k].get("text") or "") if k >= 0 else ""
        args = re.search(r"<command-args>([\s\S]*?)</command-args>", prompt)
        name = re.search(r"<command-name>([\s\S]*?)</command-name>", prompt)
        prompt = ((name.group(1) + " ") if name else "") + (args.group(1) if args else ("" if name else prompt))
        out.append({"time": r["time"], "session": r.get("session", ""), "kind": kind, "first": first, "tool_calls_in_turn": ncalls,
                    "reads_only": reads_only(calls), "prompt": re.sub(r"\s+", " ", prompt).strip()[:200],
                    "opened_by_question": bool(prompt and not prompt.startswith("/") and QUESTION.search(prompt[:300]))})
    return out


def shingles(text: str, n: int = 6) -> set:
    w = re.findall(r"\w+", text.lower())
    return {" ".join(w[i:i + n]) for i in range(max(0, len(w) - n + 1))}


def reasons(text: str) -> list[str]:
    """The opening words of each hook's reason in one feedback row: Claude Code joins several refusals into one row."""
    body = text.split("\n", 1)[1] if "\n" in text else ""
    parts = [p.strip() for p in re.split(r"\n\s*\n|\n(?=\[)", body) if p.strip()]
    return [re.sub(r"\s+", " ", re.sub(r"^\[[^\]]*\]:?\s*", "", p))[:70] for p in parts] or [body[:70]]


def repeats(rows: list[dict]) -> list[dict]:
    """Every refusal, with the share of the agent's text after it that it had already written earlier in the turn."""
    out = []
    for i, r in enumerate(rows):
        if not refusal(r):
            continue
        k = i - 1
        while k >= 0 and not human(rows[k]):
            k -= 1
        before = " ".join(x.get("text") or "" for x in rows[k + 1:i] if x.get("label") == "ASSISTANT")
        after_rows = []
        for x in rows[i + 1:]:
            if human(x) or refusal(x):
                break
            after_rows.append(x)
        after = " ".join(x.get("text") or "" for x in after_rows if x.get("label") == "ASSISTANT")
        a, b = shingles(after), shingles(before)
        share = len(a & b) / len(a) if a else 0.0
        out.append({"time": r["time"], "session": r.get("session", ""), "reasons": reasons(r.get("text") or ""),
                    "repeat": share, "after_words": len(re.findall(r"\w+", after))})
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--days", type=int, default=40)
    ap.add_argument("--hook-date", help="first day the hook existed (default: date of the hook's first commit)")
    ap.add_argument("--exclude-session", default="", help="a session to leave out, normally this one")
    ap.add_argument("--episodes", action="store_true",
                    help="also print one line per idle refusal on a turn with tool calls: time, session, calls, reads only, question, what came next, prompt")
    ap.add_argument("--repeats", action="store_true",
                    help="only survey repetition: per hook reason, how many refusals were followed by the agent "
                         "re-sending half or more of what it had already written in that turn; one line per such episode")
    a = ap.parse_args()
    if a.repeats:
        base = ["--all", "--days", str(a.days)] + (["--exclude-session", a.exclude_session] if a.exclude_session else [])
        win = subprocess.run([sys.executable, str(READER), "--all", "--days", str(a.days), "--window"], capture_output=True, text=True).stdout.strip()
        hits = rows_of(base + ["--kinds", "user", "--max-chars", "200", "--grep", "Stop hook feedback"])
        sessions = sorted({r["session"] for r in hits if refusal(r)})
        eps = []
        for s in sessions:
            eps += repeats(rows_of([s, "--kinds", "user,assistant,calls", "--max-chars", "4000"]))
        rep = [e for e in eps if e["repeat"] >= 0.5 and e["after_words"] >= 25]
        print(f"window: {win}\n{len(eps)} refusals in {len(sessions)} sessions; {len(rep)} followed by a repeat "
              f"(half or more of the agent's later text already written in the turn, 25+ words)\n")
        allc = collections.Counter(x for e in eps for x in e["reasons"])
        repc = collections.Counter(x for e in rep for x in e["reasons"])
        print("repeats / refusals, by reason opening:")
        for x, n in repc.most_common():
            print(f"  {n:4d} / {allc[x]:4d}  {x}")
        print()
        for e in sorted(rep, key=lambda e: e["time"]):
            print("\t".join([e["time"][:16], e["session"], f"{e['repeat']:.2f}", " | ".join(x[:40] for x in e["reasons"])]))
        return
    hook_date = a.hook_date or subprocess.run(
        ["git", "-C", str(ROOT), "log", "--diff-filter=A", "--format=%ad", "--date=short", "--", HOOK],
        capture_output=True, text=True).stdout.split()[-1]
    base = ["--all", "--days", str(a.days)] + (["--exclude-session", a.exclude_session] if a.exclude_session else [])
    win = subprocess.run([sys.executable, str(READER), "--all", "--days", str(a.days), "--window"], capture_output=True, text=True).stdout.strip()
    print(f"window: {win}\nhook added: {hook_date}\n")

    hits = rows_of(base + ["--kinds", "user", "--max-chars", "200", "--grep", "Stop hook feedback"])
    sessions = sorted({r["session"] for r in hits if refusal(r)})
    eps = []
    for s in sessions:
        eps += episodes(rows_of([s, "--kinds", "user,assistant,agents,calls", "--max-chars", "600"]))
    print(f"{len(eps)} refusals in {len(sessions)} sessions")
    for k, v in collections.Counter((e["kind"], e["first"]) for e in eps).most_common():
        print(f"  {v:4d}  {k[0]:11s} -> {k[1]}")
    print("\nidle-end refusals by whether the turn made a tool call:")
    for tier, test in (("no tool call", lambda e: e["tool_calls_in_turn"] == 0), ("tool calls", lambda e: e["tool_calls_in_turn"] > 0)):
        sel = [e for e in eps if e["kind"] == "idle" and test(e)]
        print(f"  {tier}: {len(sel)}  {dict(collections.Counter(e['first'] for e in sel))}")
    print("\nidle-end refusals on turns with tool calls, by the prompt's shape and the calls (reads only is an estimate):")
    withcalls = [e for e in eps if e["kind"] == "idle" and e["tool_calls_in_turn"] > 0]
    for q in (True, False):
        for ro in (True, False):
            sel = [e for e in withcalls if e["opened_by_question"] == q and e["reads_only"] == ro]
            print(f"  {'question' if q else 'not a question'}, {'reads only' if ro else 'did work'}: {len(sel)}  {dict(collections.Counter(e['first'] for e in sel))}")
    if a.episodes:
        print()
        for e in sorted(withcalls, key=lambda e: e["time"]):
            print("\t".join([e["time"][:16], e["session"][:8], str(e["tool_calls_in_turn"]), "reads" if e["reads_only"] else "work",
                             "question" if e["opened_by_question"] else "other", e["first"], e["prompt"][:150]]))

    prompts = [r for r in rows_of(base + ["--kinds", "user", "--max-chars", "300"]) if human(r)]
    per_day = collections.defaultdict(lambda: [0, 0, 0])
    for r in prompts:
        d = per_day[r["time"][:10]]
        d[0] += 1
        d[1] += bool(NUDGE.search((r.get("text") or "")[:200]))
        d[2] += "ask-open-decisions" in (r.get("text") or "")
    print("\ntyped nudges and /ask-open-decisions per active day (days with 20+ prompts):")
    for name, keep in (("before", lambda d: d < hook_date), ("after", lambda d: d >= hook_date)):
        days = [d for d in per_day if keep(d) and per_day[d][0] >= 20]
        if days:
            n, ao = sum(per_day[d][1] for d in days), sum(per_day[d][2] for d in days)
            print(f"  {name}: {len(days)} days, nudges {n} ({n / len(days):.1f}/day), /ask-open-decisions {ao} ({ao / len(days):.1f}/day)")


if __name__ == "__main__":
    main()
