#!/usr/bin/env python3
"""Build the cases a trial of a model-judged Stop check is scored on.

One JSON line per turn end, from the last N days of transcripts (read through extract-session-text.py, as
survey-stop-hook-refusals.py does):

  refused  every turn end that refuse-idle-end-of-turn.sh refused ("ending the turn idle"), with what came after the
           refusal as the survey classifies it: work, ask-answered, ask-rejected, ask-other, nothing-left, text-only
  passed   a seeded sample of turn ends that no Stop hook refused, with the user's next typed prompt and whether it was
           a nudge ("continue", "why did you stop"), the one sign that a passed turn should have gone on

Each case carries the user's prompt for the turn, the reply the turn ended on, and the tools the turn called. These
are the facts a judge would be given; the outcome fields are the yardstick, never shown to the judge.

Usage: build-stop-judge-cases.py [--days 30] [--passed 120] [--seed 7] [--exclude-session ID] --out CASES.jsonl
"""
import argparse, importlib.util, json, random, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("survey", ROOT / "scripts" / "survey-stop-hook-refusals.py")
survey = importlib.util.module_from_spec(spec)
spec.loader.exec_module(survey)


def prompt_text(r: dict) -> str:
    t = r.get("text") or ""
    args = re.search(r"<command-args>([\s\S]*?)</command-args>", t)
    name = re.search(r"<command-name>([\s\S]*?)</command-name>", t)
    if name:
        return (name.group(1) + " " + (args.group(1) if args else "")).strip()
    return t


def turn_end(rows: list[dict], start: int, stop: int) -> dict | None:
    """The reply the turn [start, stop) ended on, and the tools it called."""
    said = [r for r in rows[start:stop] if r.get("label") == "ASSISTANT" and (r.get("text") or "").strip()]
    if not said:
        return None
    tools = [r.get("tool") or (r.get("label") or "")[5:] for r in rows[start:stop] if (r.get("label") or "").startswith("CALL")]
    return {"reply": said[-1]["text"][-3000:], "tools": tools}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--passed", type=int, default=120)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--exclude-session", action="append", default=[])
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    args = ["--all", "--days", str(a.days), "--kinds", "user,assistant,agents,calls", "--max-chars", "3000"]
    for s in a.exclude_session:
        args += ["--exclude-session", s]
    rows = survey.rows_of(args)
    by_session: dict[str, list[dict]] = {}
    for r in rows:
        by_session.setdefault(r.get("session", ""), []).append(r)

    refused, passed = [], []
    for session, rs in by_session.items():
        eps = {e["time"]: e for e in survey.episodes(rs)}
        humans = [i for i, r in enumerate(rs) if survey.human(r)]
        for n, h in enumerate(humans):
            stop = humans[n + 1] if n + 1 < len(humans) else len(rs)
            prompt = prompt_text(rs[h])[:2000]
            fb = next((i for i in range(h + 1, stop) if survey.refusal(rs[i])), None)
            base = {"session": session, "prompt": prompt}
            if fb is not None:
                if "ending the turn idle" not in (rs[fb].get("text") or ""):
                    continue
                end = turn_end(rs, h + 1, fb)
                ep = eps.get(rs[fb]["time"])
                if end and ep:
                    refused.append({**base, "time": rs[fb]["time"], "kind": "refused", "outcome": ep["first"], **end})
            elif n + 1 < len(humans):
                # A turn the user interrupted never reached a Stop hook: it did not pass, it was cut off.
                if any((r.get("text") or "").startswith("[Request interrupted") for r in rs[h + 1:stop]):
                    continue
                end = turn_end(rs, h + 1, stop)
                if end:
                    nxt = prompt_text(rs[stop])
                    passed.append({**base, "time": rs[stop - 1]["time"], "kind": "passed",
                                   "outcome": "nudged" if survey.NUDGE.search(nxt) else "next-prompt",
                                   "next_user": nxt[:300], **end})
    random.Random(a.seed).shuffle(passed)
    nudged = [p for p in passed if p["outcome"] == "nudged"]
    sample = nudged + [p for p in passed if p["outcome"] != "nudged"][:max(0, a.passed - len(nudged))]
    with open(a.out, "w", encoding="utf-8") as fh:
        for c in refused + sample:
            fh.write(json.dumps(c, ensure_ascii=False) + "\n")
    print(f"{len(refused)} refused, {len(sample)} passed ({len(nudged)} followed by a nudge) -> {a.out}")


if __name__ == "__main__":
    sys.exit(main())
