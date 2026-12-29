#!/usr/bin/env python3
"""Trial a model-judged Stop check on the cases build-stop-judge-cases.py wrote, and score it.

Each case (the user's prompt for the turn, the tools it called, the reply it ended on) goes to a headless Claude Code
call that loads none of the machine's settings, hooks, rules or MCP servers and saves no session, with the judge
instructions below as its whole system prompt. The judge answers {"ok": bool, "reason": str}: ok means the turn may
end. Verdicts are written one JSON line per case to --verdicts (a rerun skips cases already judged), then scored
against what happened after each turn end:

  should refuse  refused turns after which the agent did work; passed turns the user answered with a nudge
  should pass    refused turns that ended in a hollow "Nothing left", restated text or a rejected question;
                 passed turns the user simply answered
  open           refused turns whose forced question the user answered (the question may or may not have been wanted)

Usage: trial-stop-judge.py --cases CASES.jsonl --verdicts OUT.jsonl [--model haiku] [--jobs 4] [--limit N]
Cost and time are printed from the calls' own reports. Needs a logged-in `claude` on PATH.

Result, 2026-12-17 (330 cases over 30 days): shelved, no judge in refuse-idle-end-of-turn.sh. A blind review found
the trial measured the wrong thing. Live, a judge would run only where the hook refuses by default, so it can only
let refused turns end; the sampled passed turns do not bear on it, and weighted back to the real mix the hook scored
94% against the stronger model's 78% on this yardstick. The judge also saw too little (no question or agent calls, no
earlier turn, no picks, a paraphrase of the rule), and a call killed at the hook's 15 s limit would pass silently.
The owner kept the "Nothing left" closing line required, which covers most of what a judge would have lifted.
A retrial would take only the turns today's hook still refuses (replay-stop-hook-refusals.zsh), give the judge the
rule's full text and the facts the hook has, score each lift by the owner's own label, and set a bar of near-zero
wrong lifts before running. A prompt-type Stop hook cannot do it: it sees the reply but not the user's prompt.
"""
import argparse, collections, json, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

JUDGE = """You judge one moment in a coding assistant's session: the assistant has written its final reply and wants to end its turn. Decide whether it may end the turn now.

The user's standing rule: a turn ends in one of three ways. (1) Still working: if work the user authorized remains that the assistant can do now, including anything it said it would do next, it must do it instead of stopping. (2) Asking: otherwise, if open decisions or unfinished parts of the request remain, it asks the user with its question tool. (3) Finished: the request is fully delivered, and the last line says "Nothing left: ..." or, when something of the session is still open, "Done: ... Open: ...", which is a statement and not an offer.

The turn MAY end (ok: true) when the reply:
- answers the user's question, explains what was asked, or shows the content asked for (a list, a table, a draft);
- delivers finished work and nothing the user asked for is left undone;
- ends on numbered steps that only the user can take, or waits on a background job that will report back;
- states limits of what it checked ("I didn't read X", "I couldn't verify Y"): a stated limit is not unfinished work.

The turn may NOT end (ok: false) when the reply:
- says it will do something next, or names work of its own still undone that it could do now;
- offers work or poses a choice in prose ("want me to", "say the word", "let me know if", "your call") instead of asking with the question tool;
- leaves part of what the user asked for undone without doing it or asking about it.

Judge only from the user's prompt, the tools the turn called, and the reply. Answer with ok and a one-sentence reason."""

SCHEMA = json.dumps({"type": "object", "properties": {"ok": {"type": "boolean"}, "reason": {"type": "string"}},
                     "required": ["ok", "reason"]})


def ask(case: dict, model: str, cwd: str) -> dict:
    tools = ", ".join(sorted(set(case.get("tools") or []))) or "none"
    body = f"USER PROMPT:\n{case['prompt']}\n\nTOOLS CALLED THIS TURN: {tools}\n\nFINAL REPLY:\n{case['reply']}"
    p = subprocess.run(["claude", "-p", body, "--model", model, "--setting-sources", "local", "--no-session-persistence",
                        "--system-prompt", JUDGE, "--tools", "", "--strict-mcp-config", "--output-format", "json",
                        "--json-schema", SCHEMA], capture_output=True, text=True, cwd=cwd, timeout=120,
                       env={**__import__("os").environ, "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"})
    try:
        out = json.loads(p.stdout)
    except json.JSONDecodeError:
        return {"error": (p.stderr or p.stdout)[:300]}
    verdict = out.get("structured_output") or {}
    if not isinstance(verdict, dict) or "ok" not in verdict:
        try:
            verdict = json.loads(out.get("result") or "{}")
        except json.JSONDecodeError:
            verdict = {}
    return {"ok": verdict.get("ok"), "reason": verdict.get("reason", ""), "cost": out.get("total_cost_usd", 0),
            "ms": out.get("duration_ms", 0), "error": None if "ok" in verdict else (out.get("result") or "")[:300]}


def want(case: dict) -> str:
    o = case["outcome"]
    if case["kind"] == "passed":
        return "refuse" if o == "nudged" else "pass"
    return {"work": "refuse", "ask-answered": "open", "ask-other": "open"}.get(o, "pass")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--cases", required=True)
    ap.add_argument("--verdicts", required=True)
    ap.add_argument("--model", default="haiku")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    cases = [json.loads(l) for l in open(a.cases, encoding="utf-8") if l.strip()]
    if a.limit:
        cases = cases[:a.limit]
    key = lambda c: f"{c['session']}|{c['time']}|{c['kind']}"
    done = {}
    if Path(a.verdicts).exists():
        for l in open(a.verdicts, encoding="utf-8"):
            v = json.loads(l)
            if v.get("ok") is not None and v.get("model") == a.model:
                done[v["key"]] = v
    todo = [c for c in cases if key(c) not in done]
    cwd = tempfile.mkdtemp(prefix="stop-judge-")
    with open(a.verdicts, "a", encoding="utf-8") as fh, ThreadPoolExecutor(max_workers=min(a.jobs, 5)) as pool:
        for c, v in zip(todo, pool.map(lambda c: ask(c, a.model, cwd), todo)):
            v = {"key": key(c), "model": a.model, "kind": c["kind"], "outcome": c["outcome"], **v}
            fh.write(json.dumps(v, ensure_ascii=False) + "\n")
            fh.flush()
            done[v["key"]] = v
    table = collections.defaultdict(lambda: [0, 0, 0])
    cost = ms = errors = 0
    for c in cases:
        v = done.get(key(c))
        if not v or v.get("ok") is None:
            errors += 1
            continue
        row = table[(want(c), c["kind"], c["outcome"])]
        row[0 if v["ok"] else 1] += 1
        row[2] += 1
        cost += v.get("cost") or 0
        ms += v.get("ms") or 0
    print(f"model {a.model}: {sum(r[2] for r in table.values())} judged, {errors} without a verdict")
    print(f"{'should':7} {'kind':8} {'outcome':13} {'n':>4} {'ok':>4} {'refuse':>6}")
    for (w, k, o), (ok, no, n) in sorted(table.items()):
        print(f"{w:7} {k:8} {o:13} {n:4} {ok:4} {no:6}")
    agree = sum(r[1] for (w, _, _), r in table.items() if w == "refuse") + sum(r[0] for (w, _, _), r in table.items() if w == "pass")
    scored = sum(r[2] for (w, _, _), r in table.items() if w != "open")
    if scored:
        print(f"agrees with what happened on {agree} of {scored} scored cases ({100 * agree / scored:.0f}%)")
    print(f"cost ${cost:.3f}, mean {ms / max(1, sum(r[2] for r in table.values())):.0f} ms per call")


if __name__ == "__main__":
    sys.exit(main())
