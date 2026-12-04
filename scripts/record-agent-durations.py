#!/usr/bin/env python3
"""Record how long agent work takes, forecast it before it ends, and score the forecasts.

Reads Claude Code transcripts through transcript_items (sub-agent transcripts, and the main
transcript of every session that has sub-agents), the gate records and design files of repos
named in a local adapter file, and the Mac's sleep and wake log. Nothing here is read by a
session, a hook or a rule: the only reader is the page this script rebuilds.

  record-agent-durations.py run [--days N] [--no-page]   read what changed, forecast, rebuild the page
  record-agent-durations.py self-test                    prove the ledger on made-up transcripts
  record-agent-durations.py adapter show                 print the adapter file as JSON ({"repos": {}} when there is none)
  record-agent-durations.py adapter set REPO             write one repo's entry from a JSON object on stdin, after checking it
  record-agent-durations.py adapter remove REPO          drop one repo's entry

State, under ${XDG_STATE_HOME:-~/.local/state}/agents-shared/agent-durations/:
  items.json       one row per activation of a sub-agent: its brief or a later message to it, up to its hand-back
  sessions.json    per session: when its own transcript was active, and each question to the user with its answer time
  gates.json       one row per gate record of an adapter repo, passed or (from its "failed" folder) not
  power.jsonl      the Mac's Sleep and Wake lines, copied each run (the system keeps about a week)
  forecasts.jsonl  append-only: one forecast per item and per unit, written when it is first seen
  files.json       the size of each transcript when it was last read
  agent-durations.html  the page
  view.json        what the page's first three sections say, as data: the CC Sessions app's Durations window reads it

Adapter file, ${XDG_CONFIG_HOME:-~/.config}/agents-shared/agent-durations.json (optional; see
jobs/record-agent-durations/agent-durations.example.json):
  {"repos": {"<repo root>": {"unit_pattern": "<regex, group 1 is the unit>",
                             "design_glob": "<path under the root, {unit} is the number>",
                             "gate_records": "<folder of gate record .json files>",
                             "done_file": "<file under the root that lists finished units>",
                             "done_pattern": "<regex matched per line of it, group 1 is a finished unit>",
                             "regimes": {"<name>": "<units worked the same way, as 1-33,47>"}}}}
A unit named by done_pattern is closed at once; without one it is closed after two quiet days. A unit is
forecast only from earlier units of its own regime (units in no regime form one together).

A forecast written while its item is still open is "live". One written for an item that was
already closed when first seen is "replay": it uses only items that started earlier, and is
scored apart. An item is closed when a later activation of the same sub-agent exists, or when
its last entry is the sub-agent's reply or hand-back and the transcript has been unchanged for 20 minutes.
A message that reaches a sub-agent after it handed back starts a new activation; one that arrives
while it works does not.
A sub-agent that is merely quiet (waiting on a test run or a lock) stays open; one whose transcript
has not changed for a day with no hand-back is closed as abandoned and stays in the ledger.
"""

import argparse
import datetime as dt
import glob
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from claude_dirs import config_dirs  # noqa: E402
from transcript_items import items  # noqa: E402

GAP_MIN = 15          # a longer silence between two entries is not working time
QUIET_SEC = 1200      # a transcript unchanged this long, ending on a reply, is a closed activation
ABANDONED_SEC = 86400 # a transcript unchanged this long with no hand-back was abandoned
UNIT_QUIET_H = 48     # a unit with no activation started this recently, all closed, is closed
ITEM_BASIS = 5        # earlier items needed before an item is forecast
UNIT_BASIS = 3        # earlier units needed before a unit is forecast
UNIT_MIN_AGENTS = 2   # activations a unit needs before it is a basis or is scored
KINDS = [
    ("second opinion", r"^vet|blind review|critique|second opinion"),
    ("trace", r"\btrace"),
    ("review", r"^review|fix.check|^check |audit"),
    ("fix", r"\bfix"),
    ("design", r"^(design|amend|rewrite|reconcile)"),
    ("build", r"build|^continue|^finish|pieces? \d|implement"),
]
ALL_GROUPS = {"user", "assistant", "agents", "calls", "tools"}
MESSAGE = "The coordinator sent a message"   # how a message to a sub-agent opens in its own transcript


def parse_time(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def iso(t):
    return t.astimezone(dt.timezone.utc).isoformat(timespec="seconds")


def minutes(a, b):
    return (b - a).total_seconds() / 60


def intervals(times):
    """Stretches of activity: consecutive entries at most GAP_MIN apart, as [start, end] pairs."""
    out = []
    for t in sorted(times):
        if out and minutes(out[-1][1], t) <= GAP_MIN:
            out[-1][1] = t
        else:
            out.append([t, t])
    return out


def median(xs):
    xs = sorted(xs)
    return xs[len(xs) // 2]


def quantile(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))]


def load(path, default):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, json.JSONDecodeError):
        return default


def save(path, value):
    path = Path(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=0))
    tmp.replace(path)


def kind_of(label):
    low = label.lower()
    for kind, pattern in KINDS:
        if re.search(pattern, low):
            return kind
    return "other"


def repo_of(cwd, adapter):
    """The repo an item belongs to: the adapter root its cwd is under, else its cwd without a worktree suffix."""
    root = cwd.split("/.claude/worktrees/")[0]
    for known in adapter.get("repos", {}):
        if root == known or root.startswith(known.rstrip("/") + "/"):
            return known
    return root


def unit_of(label, repo, adapter):
    pattern = adapter.get("repos", {}).get(repo, {}).get("unit_pattern")
    m = re.search(pattern, label, re.I) if pattern else None
    return m.group(1) if m else None


def handed_back(rows):
    """True when the last entry that is not injected text is the sub-agent's reply or its hand-back call."""
    for it in reversed(rows):
        if it["group"] == "user":
            continue
        return it["group"] == "assistant" or "SubagentHandback" in it["label"]
    return False


def read_subagent(path, meta, session, adapter, now, mtime):
    """The activations of one sub-agent transcript, as item rows."""
    rows = [it for it in items(path, want=ALL_GROUPS) if it["time"]]
    if not rows:
        return []
    agent = os.path.basename(path)[len("agent-"):-len(".jsonl")]
    starts = [0] + [i for i in range(1, len(rows)) if rows[i]["text"].startswith(MESSAGE) and handed_back(rows[:i])]
    out = []
    for n, first in enumerate(starts):
        last = starts[n + 1] if n + 1 < len(starts) else len(rows)
        part = rows[first:last]
        spans = intervals(parse_time(it["time"]) for it in part)
        if n == 0:
            label = meta.get("description") or part[0]["text"].strip().split("\n")[0][:80]
        else:
            label = (part[0]["text"].split("\n", 1) + [""])[1].strip().split("\n")[0][:80]
        cwd = next((it["cwd"] for it in part if it["cwd"]), "")
        repo = repo_of(cwd, adapter)
        later = n + 1 < len(starts)
        done = later or (handed_back(part) and now - mtime > QUIET_SEC)
        abandoned = not done and now - mtime > ABANDONED_SEC
        closed = done or abandoned
        out.append({
            "id": f"{agent}:{n}", "agent": agent, "session": session, "repo": repo, "label": label,
            "kind": kind_of(label), "unit": unit_of(label, repo, adapter), "model": meta.get("model", ""),
            "start": iso(spans[0][0]), "end": iso(spans[-1][1]),
            "working_min": round(sum(minutes(a, b) for a, b in spans), 1),
            "quiet_min": round(minutes(spans[0][0], spans[-1][1]) - sum(minutes(a, b) for a, b in spans), 1),
            "spans": [[iso(a), iso(b)] for a, b in spans], "closed": closed,
            "outcome": "abandoned" if abandoned else "handed back" if done else "open",
        })
    return out


def read_session(path):
    """When a session's own transcript was active, and each question to the user with the time of its answer."""
    times, questions, open_ask, cwd = [], [], None, ""
    for it in items(path, want=ALL_GROUPS):
        if not it["time"]:
            continue
        t = parse_time(it["time"])
        times.append(t)
        cwd = cwd or it["cwd"]
        if it["label"] == "ASK":
            open_ask = t
        elif it["label"] == "RESULT AskUserQuestion" and open_ask:
            questions.append([iso(open_ask), iso(t)])
            open_ask = None
    if open_ask:
        questions.append([iso(open_ask), None])
    return {"cwd": cwd, "spans": [[iso(a), iso(b)] for a, b in intervals(times)], "questions": questions}


def read_gates(adapter, gates):
    for repo, conf in adapter.get("repos", {}).items():
        folder = conf.get("gate_records")
        if not folder:
            continue
        folder = folder if os.path.isabs(folder) else os.path.join(repo, folder)
        # A gate that also records runs that did not pass keeps them in a "failed" folder beside the passes.
        for path in glob.glob(os.path.join(folder, "*.json")) + glob.glob(os.path.join(folder, "failed", "*.json")):
            key = f"{repo}:{os.path.relpath(path, folder)}"
            if key in gates:
                continue
            record = load(path, None)
            if not isinstance(record, dict) or "time" not in record:
                continue
            checks = record.get("checks", [])
            gates[key] = {"repo": repo, "end": record["time"], "passed": record.get("passed", True),
                          "seconds": sum(c.get("seconds", 0) for c in checks),
                          "waited": sum(c.get("waitedSeconds", 0) for c in checks)}


def read_power(path, pmset_text):
    """Append the Sleep and Wake lines not yet kept. Returns every kept line as (time, event)."""
    kept = []
    if os.path.exists(path):
        kept = [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]
    seen = {(r["time"], r["event"]) for r in kept}
    new = []
    for line in pmset_text.splitlines():
        m = re.match(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) ([+-]\d{4}) (Sleep|Wake) ", line)
        if not m:
            continue
        t = iso(dt.datetime.strptime(m.group(1) + m.group(2), "%Y-%m-%d %H:%M:%S%z"))
        if (t, m.group(3)) not in seen:
            seen.add((t, m.group(3)))
            new.append({"time": t, "event": m.group(3)})
    if new:
        with open(path, "a") as fh:
            for r in new:
                fh.write(json.dumps(r) + "\n")
    return sorted(kept + new, key=lambda r: r["time"])


def asleep_spans(power):
    out, since = [], None
    for r in power:
        if r["event"] == "Sleep":
            since = since or parse_time(r["time"])
        elif since:
            out.append((since, parse_time(r["time"])))
            since = None
    return out


def design_lines(repo, conf, unit, before):
    """Lines of a unit's design file as committed before a time; the working file when git has none."""
    pattern = conf.get("design_glob")
    if not pattern:
        return 0
    try:
        number = int(unit)
    except ValueError:
        return 0
    found = glob.glob(os.path.join(repo, pattern.format(unit=number)))
    if not found:
        return 0
    rel = os.path.relpath(found[0], repo)
    sha = subprocess.run(["git", "-C", repo, "log", "-1", "--format=%H", "--before=" + before, "--", rel],
                         capture_output=True, text=True).stdout.strip()
    if sha:
        return subprocess.run(["git", "-C", repo, "show", f"{sha}:{rel}"], capture_output=True, text=True).stdout.count("\n")
    return Path(found[0]).read_text(errors="replace").count("\n")


def unit_number(unit):
    try:
        return int(unit)
    except (TypeError, ValueError):
        return None


def regime_of(unit, conf):
    """The name of the regime whose ranges ("1-33,47") hold the unit; "" when none does."""
    number = unit_number(unit)
    for name, ranges in (conf.get("regimes") or {}).items():
        for part in str(ranges).split(","):
            low, _, high = part.strip().partition("-")
            if number is not None and low.isdigit() and int(low) <= number <= int(high if high.isdigit() else low):
                return name
    return ""


def done_units(repo, conf):
    """The units a repo's own file says are finished, as numbers."""
    if not (conf.get("done_file") and conf.get("done_pattern")):
        return set()
    try:
        text = Path(os.path.join(repo, conf["done_file"])).read_text(errors="replace")
    except OSError:
        return set()
    return {unit_number(m.group(1)) for line in text.splitlines() for m in [re.search(conf["done_pattern"], line)] if m} - {None}


def parse_regimes(value):
    """Regimes as the adapter keeps them, from that object or from "name=1-33,47; other=34-44"."""
    if isinstance(value, dict):
        return {str(k).strip(): str(v).strip() for k, v in value.items()}
    out = {}
    for part in str(value or "").split(";"):
        if part.strip():
            name, _, ranges = part.partition("=")
            out[name.strip()] = ranges.strip()
    return out


ADAPTER_KEYS = ("unit_pattern", "design_glob", "gate_records", "done_file", "done_pattern", "regimes")


def adapter_entry(repo, given):
    """One repo's adapter entry from what a form sent, empty fields dropped, and what is wrong with it."""
    problems = []
    conf = {k: str(given[k]).strip() for k in ADAPTER_KEYS[:-1] if str(given.get(k) or "").strip()}
    regimes = parse_regimes(given.get("regimes"))
    if regimes:
        conf["regimes"] = regimes
    unknown = sorted(set(given) - set(ADAPTER_KEYS))
    if unknown:
        problems.append("unknown fields: " + ", ".join(unknown))
    if not os.path.isabs(repo) or not os.path.isdir(repo):
        problems.append(f"{repo} is not a folder; give the repo's root as a full path")
    if not conf.get("unit_pattern"):
        problems.append("unit pattern is empty: without it no sub-agent is given a unit")
    for key in ("unit_pattern", "done_pattern"):
        if conf.get(key):
            try:
                if re.compile(conf[key]).groups < 1:
                    problems.append(f"{key.replace('_', ' ')} has no group: put the unit number in ( )")
            except re.error as error:
                problems.append(f"{key.replace('_', ' ')} is not a regular expression: {error}")
    if conf.get("design_glob"):
        try:
            conf["design_glob"].format(unit=1)
        except (KeyError, IndexError, ValueError) as error:
            problems.append(f"design glob cannot take a unit number ({error}); write the number as {{unit}} or {{unit:02d}}")
        else:
            if "{unit" not in conf["design_glob"]:
                problems.append("design glob names no unit; write the number as {unit} or {unit:02d}")
    if bool(conf.get("done_file")) != bool(conf.get("done_pattern")):
        problems.append("done file and done pattern go together: give both or neither")
    for name, ranges in regimes.items():
        if not name or not re.fullmatch(r"\d+(-\d+)?(\s*,\s*\d+(-\d+)?)*", ranges):
            problems.append(f"regime {name or '(no name)'}: write its units as 1-33,47")
    return conf, problems


def forecast_is_live(forecast, unit):
    """Written while work on the unit remained: a later activation of it started after the forecast."""
    return parse_time(forecast["written"]) < parse_time(unit["last_start"])


def units_of(item_rows, now, adapter=None):
    """Units as the sum of their activations: key -> row."""
    repos = (adapter or {}).get("repos", {})
    done = {repo: done_units(repo, conf) for repo, conf in repos.items()}
    units = {}
    for it in item_rows:
        if not it["unit"]:
            continue
        u = units.setdefault(f"{it['repo']}#{it['unit']}", {
            "repo": it["repo"], "unit": it["unit"], "start": it["start"], "last_start": it["start"],
            "working_min": 0.0, "agents": 0, "closed": True, "running": False})
        u["start"] = min(u["start"], it["start"])
        u["last_start"] = max(u["last_start"], it["start"])
        u["working_min"] += it["working_min"]
        u["agents"] += 1
        u["closed"] = u["closed"] and it["closed"]
        u["running"] = u["running"] or not it["closed"]
    for u in units.values():
        quiet = (now - parse_time(u["last_start"]).timestamp()) > UNIT_QUIET_H * 3600
        u["closed"] = u["closed"] and (quiet or unit_number(u["unit"]) in done.get(u["repo"], ()))
        u["regime"] = regime_of(u["unit"], repos.get(u["repo"], {}))
    return units


def forecast_item(it, item_rows):
    """The control forecast: the median of earlier closed items of the same repo and kind, widening when too few."""
    earlier = [x for x in item_rows if x["closed"] and x["end"] < it["start"]]
    for basis, pool in (("repo and kind", [x for x in earlier if x["repo"] == it["repo"] and x["kind"] == it["kind"]]),
                        ("kind", [x for x in earlier if x["kind"] == it["kind"]]),
                        ("all items", earlier)):
        if len(pool) >= ITEM_BASIS:
            values = [x["working_min"] for x in pool]
            return {"basis": basis, "n": len(pool), "minutes": round(median(values), 1), "bound80": round(quantile(values, 0.8), 1)}
    return {"basis": None, "n": len(earlier), "minutes": None, "bound80": None}


def forecast_unit(unit, units, lines):
    """A unit's working time from its design's length: lines times the minutes per line of earlier closed units
    of its regime. A unit with one activation was planned and never built, so it is no basis."""
    earlier = [u for u in units.values() if u["repo"] == unit["repo"] and u["closed"] and u.get("lines")
               and u["agents"] >= UNIT_MIN_AGENTS and u.get("regime", "") == unit.get("regime", "")
               and u["last_start"] < unit["start"]]
    if not lines or len(earlier) < UNIT_BASIS:
        return {"basis": None, "n": len(earlier), "minutes": None, "bound80": None, "lines": lines}
    earlier.sort(key=lambda u: u["start"])
    rate = median([u["working_min"] / u["lines"] for u in earlier])
    # The bound comes from how far each earlier unit landed from the forecast it would itself have been
    # given by the units before it. Ratios against today's rate are too flattering: the rate was fitted
    # to the same units.
    ratios = []
    for i in range(UNIT_BASIS, len(earlier)):
        past = median([u["working_min"] / u["lines"] for u in earlier[:i]])
        ratios.append(earlier[i]["working_min"] / (past * earlier[i]["lines"]))
    if len(ratios) < UNIT_BASIS:
        ratios = [max(u["working_min"] / (rate * u["lines"]) for u in earlier)]
    # A unit still open past the forecast it would have been given has already missed by at least that much.
    for u in units.values():
        if (u["repo"] == unit["repo"] and not u["closed"] and u.get("lines") and u["agents"] >= UNIT_MIN_AGENTS
                and u.get("regime", "") == unit.get("regime", "") and u["start"] < unit["start"]):
            before = [e["working_min"] / e["lines"] for e in earlier if e["last_start"] < u["start"]]
            if len(before) >= UNIT_BASIS and u["working_min"] > median(before) * u["lines"]:
                ratios.append(u["working_min"] / (median(before) * u["lines"]))
    return {"basis": "design lines", "n": len(earlier), "lines": lines, "minutes": round(rate * lines, 1),
            "bound80": round(rate * lines * quantile(ratios, 0.8), 1),
            "agents": round(median([u["agents"] / u["lines"] for u in earlier]) * lines, 2)}


def score(rows):
    """Typical miss factor and how often the 80% bound held, over (actual, forecast, bound) triples."""
    rows = [r for r in rows if r[0] > 0 and r[1]]
    if not rows:
        return None
    errors = [abs(math.log(a / f)) for a, f, _ in rows]
    return {"n": len(rows), "miss": round(math.exp(median(errors)), 2),
            "held": round(100 * sum(1 for a, _, b in rows if a <= b) / len(rows))}


def total_range(open_units, history):
    """Working minutes left for several open units together, with a range from how runs of that many
    earlier units landed against the sum of their forecasts. open_units and history are (worked, forecast,
    bound) triples, history in the order the units started. A unit past its bound gets no number: it is
    counted in `past_bound` and left out of the sum."""
    inside = [u for u in open_units if u[1] and u[0] <= (u[2] or u[1])]
    result = {"units": len(inside), "past_bound": sum(1 for u in open_units if u[1]) - len(inside),
              "runs": 0, "low_min": None, "mid_min": None, "high_min": None}
    k = len(inside)
    if not k:
        return result
    ratios = [sum(w for w, _, _ in history[i:i + k]) / sum(f for _, f, _ in history[i:i + k])
              for i in range(len(history) - k + 1)]
    result["runs"] = len(ratios)
    if len(ratios) < UNIT_BASIS:
        return result
    forecast, worked = sum(f for _, f, _ in inside), sum(w for w, _, _ in inside)
    for name, q in (("low_min", 0.1), ("mid_min", 0.5), ("high_min", 0.9)):
        result[name] = round(max(0.0, forecast * quantile(ratios, q) - worked), 1)
    return result


def clocks(session, sess, item_rows, gates, asleep):
    """Each minute of a session, given to the first clock that fits: working, gate, question open, silent."""
    spans = [(parse_time(a), parse_time(b)) for a, b in sess["spans"]]
    for it in item_rows:
        if it["session"] == session:
            spans += [(parse_time(a), parse_time(b)) for a, b in it["spans"]]
    if not spans:
        return None
    t0, t1 = min(a for a, _ in spans), max(b for _, b in spans)
    n = int(minutes(t0, t1)) + 1
    state = [0] * n   # 0 silent, 1 question, 2 gate, 3 working

    def paint(a, b, value):
        for m in range(max(0, int(minutes(t0, a))), min(n, int(minutes(t0, b)) + 1)):
            state[m] = max(state[m], value)

    repo_roots = {it["repo"] for it in item_rows if it["session"] == session}
    for a, b in ((parse_time(q[0]), parse_time(q[1]) if q[1] else t1) for q in sess["questions"]):
        paint(a, b, 1)
    for g in gates.values():
        if g["repo"] in repo_roots:
            end = parse_time(g["end"])
            paint(end - dt.timedelta(seconds=g["seconds"] + g["waited"]), end, 2)
    for a, b in spans:
        paint(a, b, 3)
    asleep_min = 0
    for a, b in asleep:
        for m in range(max(0, int(minutes(t0, a))), min(n, int(minutes(t0, b)) + 1)):
            asleep_min += state[m] == 0
    stretches, run = [], 0
    for value in state + [3]:
        if value == 0:
            run += 1
        else:
            if run > 30:
                stretches.append(run)
            run = 0
    return {"start": iso(t0), "end": iso(t1), "wall_h": n / 60, "working_h": state.count(3) / 60,
            "gate_h": state.count(2) / 60, "question_h": state.count(1) / 60, "silent_h": state.count(0) / 60,
            "asleep_h": asleep_min / 60, "long_silences_h": sorted((round(x / 60, 1) for x in stretches), reverse=True)}


def run(state_dir, adapter, config_dir_list, days, now, pmset_text, page=True):
    state = Path(state_dir)
    state.mkdir(parents=True, exist_ok=True)
    item_rows = load(state / "items.json", {})
    sessions = load(state / "sessions.json", {})
    gates = load(state / "gates.json", {})
    sizes = load(state / "files.json", {})
    known_forecasts = set()
    if (state / "forecasts.jsonl").exists():
        known_forecasts = {json.loads(line)["target"] for line in (state / "forecasts.jsonl").read_text().splitlines() if line.strip()}
    cutoff = now - days * 86400
    changed_sessions, read = set(), 0
    for cfg in config_dir_list:
        for path in sorted(glob.glob(f"{cfg}/projects/*/*/subagents/agent-*.jsonl")):
            stat = os.stat(path)
            session_dir = os.path.dirname(os.path.dirname(path))
            agent = os.path.basename(path)[len("agent-"):-len(".jsonl")]
            last = f"{agent}:"
            still_open = any(k.startswith(last) and not v["closed"] for k, v in item_rows.items())
            if stat.st_mtime < cutoff or (sizes.get(path) == stat.st_size and not still_open):
                continue
            meta = load(path[:-len(".jsonl")] + ".meta.json", {})
            session = os.path.basename(session_dir)
            for row in read_subagent(path, meta, session, adapter, now, stat.st_mtime):
                row["first_seen"] = item_rows.get(row["id"], {}).get("first_seen", iso(dt.datetime.fromtimestamp(now, dt.timezone.utc)))
                row["seen_open"] = item_rows.get(row["id"], {}).get("seen_open", not row["closed"])
                item_rows[row["id"]] = row
            sizes[path] = stat.st_size
            changed_sessions.add(session_dir)
            read += 1
    for session_dir in sorted(changed_sessions):
        main = session_dir + ".jsonl"
        if os.path.exists(main):
            sessions[os.path.basename(session_dir)] = read_session(main)
    read_gates(adapter, gates)
    power = read_power(state / "power.jsonl", pmset_text)

    ordered = sorted(item_rows.values(), key=lambda r: r["start"])
    new_forecasts = []
    for it in ordered:
        if "item:" + it["id"] in known_forecasts:
            continue
        new_forecasts.append({"target": "item:" + it["id"], "written": iso(dt.datetime.fromtimestamp(now, dt.timezone.utc)),
                              "replay": not it["seen_open"], **forecast_item(it, ordered)})
    units = units_of(ordered, now, adapter)
    lines_seen = load(state / "units.json", {})
    for key, unit in sorted(units.items(), key=lambda kv: kv[1]["start"]):
        if key not in lines_seen:
            lines_seen[key] = design_lines(unit["repo"], adapter.get("repos", {}).get(unit["repo"], {}), unit["unit"], unit["start"])
        unit["lines"] = lines_seen[key]
    for key, unit in sorted(units.items(), key=lambda kv: kv[1]["start"]):
        if "unit:" + key in known_forecasts:
            continue
        new_forecasts.append({"target": "unit:" + key, "written": iso(dt.datetime.fromtimestamp(now, dt.timezone.utc)),
                              "replay": unit["closed"], **forecast_unit(unit, units, unit["lines"])})
    if new_forecasts:
        with open(state / "forecasts.jsonl", "a") as fh:
            for row in new_forecasts:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    save(state / "items.json", item_rows)
    save(state / "sessions.json", sessions)
    save(state / "gates.json", gates)
    save(state / "files.json", sizes)
    save(state / "units.json", lines_seen)
    summary = f"read {read} sub-agent transcripts, {len(changed_sessions)} sessions; {len(item_rows)} items, {len(new_forecasts)} new forecasts"
    if page:
        summary += "; " + build_page(state, item_rows, units, sessions, gates, power, adapter, now)
    return summary


def unit_name(unit, adapter):
    """A unit as the reader knows it: its number and the words of its design file's name."""
    pattern = adapter.get("repos", {}).get(unit["repo"], {}).get("design_glob")
    try:
        found = glob.glob(os.path.join(unit["repo"], pattern.format(unit=int(unit["unit"])))) if pattern else []
    except ValueError:
        found = []
    words = re.sub(r"^\d+-", "", os.path.basename(found[0]).rsplit(".", 1)[0]).replace("-", " ") if found else ""
    return f"{unit['unit']} {words}".strip()[:44]


def hours(minutes_value):
    return f"{minutes_value / 60:.1f} h"


def build_page(state, item_rows, units, sessions, gates, power, adapter, now):
    forecasts = [json.loads(line) for line in (state / "forecasts.jsonl").read_text().splitlines() if line.strip()] \
        if (state / "forecasts.jsonl").exists() else []
    by_target = {f["target"]: f for f in forecasts}
    ordered = sorted(units.items(), key=lambda kv: kv[1]["last_start"], reverse=True)
    # In progress: not closed yet. Running, listed first: a sub-agent of the unit has not handed back. The rest
    # are between sub-agents, and the ledger cannot tell a pause from the end until the unit has stayed quiet.
    open_units = [(k, u) for k, u in ordered if u["running"]] + [(k, u) for k, u in ordered if not u["running"] and not u["closed"]]
    running = [(k, u) for k, u in open_units if u["running"]]
    closed_units = [(k, u) for k, u in ordered if u["closed"]]

    def scored(prefix, lookup, replay):
        rows = []
        for f in forecasts:
            target = lookup.get(f["target"][len(prefix):]) if f["target"].startswith(prefix) else None
            if not (target and f.get("minutes")):
                continue
            # An open unit counts once it is past its forecast: its miss is at least what it shows now.
            if not target["closed"] and not (prefix == "unit:" and target["working_min"] > f["minutes"]):
                continue
            if prefix == "unit:":
                if target["agents"] < UNIT_MIN_AGENTS or forecast_is_live(f, target) == replay:
                    continue
            elif f["replay"] != replay:
                continue
            rows.append((target["working_min"], f["minutes"], f["bound80"]))
        return score(rows)

    def open_row(key, unit):
        f = by_target.get("unit:" + key, {})
        mark = " · running" if unit["running"] else ""
        if not f.get("minutes"):
            return f"| {unit_name(unit, adapter)}{mark} | no basis | {hours(unit['working_min'])} | |"
        left = f["minutes"] - unit["working_min"]
        state_words = f"{hours(left)} left" if left >= 0 else f"**over by {hours(-left)}**"
        return f"| {unit_name(unit, adapter)}{mark} | {hours(f['minutes'])} | {hours(unit['working_min'])} | {state_words} |"

    def closed_row(key, unit):
        f = by_target.get("unit:" + key, {})
        if not (f.get("minutes") and f.get("agents")):
            return f"| {unit_name(unit, adapter)} | no basis | {hours(unit['working_min'])} | | |"
        count = unit["agents"] / f["agents"]
        each = (unit["working_min"] / unit["agents"]) / (f["minutes"] / f["agents"])
        why = f"{count:.1f}× the sub-agents" if abs(math.log(count)) > abs(math.log(each)) else f"each ran {each:.1f}× as long"
        return (f"| {unit_name(unit, adapter)} | {hours(f['minutes'])} | {hours(unit['working_min'])} | "
                f"×{unit['working_min'] / f['minutes']:.2f} | {why} |")

    asleep = asleep_spans(power)
    session_rows = []
    for session, sess in sessions.items():
        c = clocks(session, sess, list(item_rows.values()), gates, asleep)
        if c and c["wall_h"] >= 1:
            session_rows.append((c["end"], f"| {(os.path.basename(sess['cwd']) or '?')[:20]} {session[:4]} | {c['wall_h']:.0f} | "
                                 f"{c['working_h']:.0f} | {c['gate_h']:.0f} | {c['question_h']:.0f} | {c['silent_h']:.0f} |"))
    session_rows = [row for _, row in sorted(session_rows, reverse=True)]

    live_unit, replay_unit = scored("unit:", units, False), scored("unit:", units, True)
    over = [(u["working_min"] - by_target["unit:" + k]["minutes"], k, u) for k, u in running
            if by_target.get("unit:" + k, {}).get("minutes") and u["working_min"] > by_target["unit:" + k]["minutes"]]
    read_at = dt.datetime.fromtimestamp(now).strftime("%b %-d, %H:%M")

    def view_row(key, unit):
        f = by_target.get("unit:" + key, {})
        return {"name": unit_name(unit, adapter), "repo": os.path.basename(unit["repo"]), "running": unit["running"],
                "forecast_min": f.get("minutes"), "bound_min": f.get("bound80"), "worked_min": round(unit["working_min"], 1),
                "agents": unit["agents"]}

    def triple(key, unit):
        f = by_target.get("unit:" + key, {})
        return (unit["working_min"], f.get("minutes"), f.get("bound80"))

    history = [triple(k, u) for k, u in sorted(units.items(), key=lambda kv: kv[1]["start"])
               if u["agents"] >= UNIT_MIN_AGENTS and by_target.get("unit:" + k, {}).get("minutes")
               and (u["closed"] or u["working_min"] > by_target["unit:" + k]["minutes"])]
    total = total_range([triple(k, u) for k, u in open_units], history)

    by_session = {}
    for it in item_rows.values():
        if it["unit"] and not it["closed"]:
            by_session.setdefault(it["session"], set()).add(f"{it['repo']}#{it['unit']}")
    over_keys = {k for _, k, _ in over}
    save(state / "view.json", {
        "read_at": now, "activations": len(item_rows),
        "open": [view_row(k, u) for k, u in open_units], "closed": [view_row(k, u) for k, u in closed_units[:30]],
        "sessions": {s: {"running": len(keys), "over": len(keys & over_keys)} for s, keys in sorted(by_session.items())},
        "live": live_unit, "replay": replay_unit, "total": total})
    md = ["# Agent durations", "", "## Now", ""]
    if over:
        worst = max(over)
        md.append(f"**Look at unit {unit_name(worst[2], adapter)}: it is {hours(worst[0])} over its forecast and still running.** "
                  f"{len(over)} of {len(running)} running units are over.")
    elif running:
        md.append(f"**All {len(running)} running units are inside their forecast.** Nothing needs a look.")
    else:
        md.append("**No unit is running.**")
    if total["mid_min"] is not None:
        md += ["", f"Left for the {total['units']} open units inside their bound, together: about {hours(total['mid_min'])}, "
                   f"between {hours(total['low_min'])} and {hours(total['high_min'])}, from how {total['runs']} earlier runs of "
                   f"{total['units']} units landed against their forecasts."
                   + (f" Past their bound, with no number: {total['past_bound']}." if total["past_bound"] else "")]
    md += ["", f"- Last read: {read_at}. {len(item_rows)} sub-agent activations in the ledger.",
           f"- Units forecast while work on them remained, since scored: {live_unit['n'] if live_unit else 0}"
           + (f", typical miss ×{live_unit['miss']}." if live_unit else ". The first score appears when such a unit closes."),
           f"- Units forecast after their work had ended (replay): {replay_unit['n'] if replay_unit else 0}"
           + (f", typical miss ×{replay_unit['miss']}, bound held {replay_unit['held']}%." if replay_unit else "."), ""]

    md += ["## Units in progress", "",
           "Working hours, forecast from the design's length. Running units first, then those between sub-agents: "
           "the ledger cannot tell a pause from the end until the repo lists the unit as finished or it has been quiet for two days.", "",
           "| Unit | Forecast | So far | Left |", "|---|---|---|---|"]
    md += [open_row(k, u) for k, u in open_units[:5]] or ["| none | | | |"]
    if len(open_units) > 5:
        md += ["", f"{len(open_units) - 5} more are in the full list at the end."]

    md += ["", "## Last closed units", "", "Finished by the repo's own list, or quiet for two days: how far each landed from its forecast, and the larger reason.", "",
           "| Unit | Forecast | Actual | Miss | Why |", "|---|---|---|---|---|"]
    md += [closed_row(k, u) for k, u in closed_units[:5]] or ["| none | | | | |"]

    md += ["", "## Where the hours went", "",
           "The five sessions with sub-agents that were active last. Hours: some transcript active, a gate running, "
           "a question open to you, and silent.", "",
           "| Session | Wall | Working | Gate | Question | Silent |", "|---|---|---|---|---|---|"]
    md += session_rows[:5] or ["| none | | | | | |"]

    control = scored("item:", item_rows, True)
    md += ["", "## What it cannot see", "",
           "- Time a prompt was held for a permission answer. It sits inside silent.",
           "- Whether a silent stretch was you away or a stall, beyond what the Mac's sleep log explains.",
           "- Gate runs that failed, in a repo whose gate records passes only.", "",
           "## Full lists", "",
           f"Control, for comparison: forecasting one sub-agent activation from earlier ones of its kind misses by "
           f"×{control['miss'] if control else '?'} over {control['n'] if control else 0} activations. "
           "The unit forecast has to stay below that to be worth keeping.", "",
           "### Every unit in progress", "", "| Unit | Forecast | So far | Left |", "|---|---|---|---|"]
    md += [open_row(k, u) for k, u in open_units] or ["| none | | | |"]
    md += ["", "### Every closed unit", "", "| Unit | Forecast | Actual | Miss | Why |", "|---|---|---|---|---|"]
    md += [closed_row(k, u) for k, u in closed_units] or ["| none | | | | |"]
    md += ["", "### Every session", "", "| Session | Wall | Working | Gate | Question | Silent |", "|---|---|---|---|---|---|"]
    md += session_rows[:40] or ["| none | | | | | |"]
    md.append("")
    (state / "agent-durations.md").write_text("\n".join(md))
    tool = shutil.which("project-lifecycle")
    if not tool:
        return "page not rebuilt: project-lifecycle is not on PATH"
    done = subprocess.run([tool, "page-new", "--from-markdown", str(state / "agent-durations.md"), "--mode", "report",
                           "--inline", "--replace", "--out", str(state / "agent-durations.html")], capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"record-agent-durations: page-new failed: {done.stderr.strip() or done.stdout.strip()}")
    return f"page {state / 'agent-durations.html'}"


def self_test():
    def entry(kind, time, content, sidechain=True):
        return json.dumps({"type": kind, "timestamp": time, "cwd": "/made-up/repo", "isSidechain": sidechain,
                           "message": {"content": content}})

    def text(words):
        return [{"type": "text", "text": words}]

    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "cfg/projects/-made-up-repo"
        sub = project / "S1/subagents"
        sub.mkdir(parents=True)
        # Sub-agents a1..a6 each work 10, 20, .. 60 minutes; a1 is later sent a second message.
        for n in range(1, 7):
            lines = [entry("user", f"2026-01-01T0{n}:00:00Z", f"Build unit {n}")]
            lines += [entry("assistant", f"2026-01-01T0{n}:{m:02d}:00Z", text("step")) for m in range(10, n * 10, 10)]
            lines.append(entry("assistant", f"2026-01-01T0{n}:{n * 10 - 1:02d}:00Z", text("done")))
            if n == 1:
                lines += [entry("user", "2026-01-01T09:00:00Z", MESSAGE + " while you were working:\nFix unit 1 review findings"),
                          entry("assistant", "2026-01-01T09:05:00Z", text("fixed"))]
            (sub / f"agent-a{n}.jsonl").write_text("\n".join(lines) + "\n")
            (sub / f"agent-a{n}.meta.json").write_text(json.dumps({"description": f"Build unit {n}", "model": "m"}))
        # a7 is still open: its last entry is a tool call with no result.
        (sub / "agent-a7.jsonl").write_text("\n".join([
            entry("user", "2026-01-01T10:00:00Z", "Build unit 7"),
            entry("assistant", "2026-01-01T10:05:00Z", [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "make test"}}]),
            entry("user", "2026-01-01T10:06:00Z", MESSAGE + " while you were working:\nAlso run the linter"),
        ]) + "\n")
        (sub / "agent-a7.meta.json").write_text(json.dumps({"description": "Build unit 7"}))
        (project / "S1.jsonl").write_text("\n".join([
            entry("user", "2026-01-01T00:55:00Z", "run the units", sidechain=False),
            entry("assistant", "2026-01-01T12:00:00Z", [{"type": "tool_use", "id": "q1", "name": "AskUserQuestion", "input": {"questions": []}}], sidechain=False),
            entry("user", "2026-01-01T13:30:00Z", [{"type": "tool_result", "tool_use_id": "q1", "content": "ok"}], sidechain=False),
        ]) + "\n")
        gate_folder = Path(tmp) / "gates"
        (gate_folder / "failed").mkdir(parents=True)
        (gate_folder / "t1.json").write_text(json.dumps({"time": "2026-01-01T03:00:00Z", "checks": [{"seconds": 60, "waitedSeconds": 30}]}))
        (gate_folder / "failed/t2-x.json").write_text(json.dumps({"time": "2026-01-01T04:00:00Z", "passed": False, "checks": [{"seconds": 45}]}))
        adapter = {"repos": {"/made-up/repo": {"unit_pattern": r"unit (\d+)", "gate_records": str(gate_folder)}}}
        state = Path(tmp) / "state"
        now = parse_time("2026-01-02T00:00:00Z").timestamp()
        for path in glob.glob(str(sub / "*.jsonl")):
            os.utime(path, (now - 7200, now - 7200))
        pmset = "2026-01-01 11:00:00 +0000 Sleep   \tEntering Sleep\n2026-01-01 11:30:00 +0000 Wake   \tWake\nnoise\n"
        run(state, adapter, [str(Path(tmp) / "cfg")], 30, now, pmset, page=False)
        rows = load(state / "items.json", {})
        forecasts = [json.loads(line) for line in (state / "forecasts.jsonl").read_text().splitlines()]
        sess = load(state / "sessions.json", {})["S1"]
        checks = [
            ("eight activations from seven transcripts", len(rows) == 8),
            ("a second message is its own activation", rows["a1:1"]["label"] == "Fix unit 1 review findings" and rows["a1:1"]["kind"] == "fix"),
            ("working minutes are the active span", rows["a3:0"]["working_min"] == 29.0),
            ("a gap over 15 minutes is not working time", rows["a1:0"]["working_min"] == 9.0),
            ("an activation ending on a reply and unchanged is closed", rows["a6:0"]["closed"]),
            ("an activation ending on a tool call stays open", not rows["a7:0"]["closed"]),
            ("a message that arrives mid-work starts no activation", "a7:1" not in rows),
            ("the unit comes from the adapter pattern", rows["a4:0"]["unit"] == "4" and rows["a4:0"]["repo"] == "/made-up/repo"),
            ("a closed item first seen closed gets a replay forecast", next(f for f in forecasts if f["target"] == "item:a6:0")["replay"]),
            ("an open item gets a live forecast", not next(f for f in forecasts if f["target"] == "item:a7:0")["replay"]),
            ("a forecast uses only earlier items", next(f for f in forecasts if f["target"] == "item:a6:0")["minutes"] == 29.0),
            ("too few earlier items gives no number", next(f for f in forecasts if f["target"] == "item:a3:0")["minutes"] is None),
            ("the question and its answer time are kept", sess["questions"] == [["2026-01-01T12:00:00+00:00", "2026-01-01T13:30:00+00:00"]]),
            ("the sleep and wake lines are kept once", len((state / "power.jsonl").read_text().splitlines()) == 2),
        ]
        before = (state / "forecasts.jsonl").read_text()
        run(state, adapter, [str(Path(tmp) / "cfg")], 30, now, pmset, page=False)
        gate_rows = load(state / "gates.json", {})
        checks.append(("a passed gate run is kept with its seconds and lock wait", gate_rows["/made-up/repo:t1.json"]["seconds"] == 60
                       and gate_rows["/made-up/repo:t1.json"]["waited"] == 30 and gate_rows["/made-up/repo:t1.json"]["passed"]))
        checks.append(("a gate run that did not pass is kept too, marked", gate_rows["/made-up/repo:failed/t2-x.json"]["passed"] is False))
        checks.append(("a second run writes no forecast twice", (state / "forecasts.jsonl").read_text() == before))
        checks.append(("a second run keeps the sleep log as it was", len((state / "power.jsonl").read_text().splitlines()) == 2))
        run(state, adapter, [str(Path(tmp) / "cfg")], 30, now + 2 * 86400, pmset, page=False)
        late = load(state / "items.json", {})
        checks.append(("a day with no hand-back closes an activation as abandoned", late["a7:0"]["closed"] and late["a7:0"]["outcome"] == "abandoned"))
        checks.append(("a handed-back activation says so", late["a6:0"]["outcome"] == "handed back"))
        c = clocks("S1", sess, list(load(state / "items.json", {}).values()), {}, asleep_spans(read_power(state / "power.jsonl", "")))
        checks.append(("the open question is its own clock", 1.4 < c["question_h"] < 1.6))
        checks.append(("silence the sleep log covers is counted", 0.4 < c["asleep_h"] < 0.6))
    def made_up_unit(n, minutes_per_line):
        return {"repo": "/r", "closed": True, "lines": 100, "agents": 2, "working_min": 100 * minutes_per_line,
                "start": f"2026-01-{n:02d}T00:00:00+00:00", "last_start": f"2026-01-{n:02d}T00:00:00+00:00"}

    rising = {str(n): made_up_unit(n, 0.2 * n) for n in range(1, 9)}
    new = {"repo": "/r", "start": "2026-02-01T00:00:00+00:00"}
    f = forecast_unit(new, rising, 100)
    in_sample = max(u["working_min"] for u in rising.values() if u["working_min"] <= f["minutes"] * 1.5)
    checks.append(("a unit is forecast from lines times the earlier rate", f["minutes"] == 100.0))
    checks.append(("its bound reflects how far earlier forecasts missed", f["bound80"] > in_sample))
    planned = dict(rising, **{"9": dict(made_up_unit(9, 0.01), agents=1)})
    checks.append(("a unit with one activation is no basis for the rate", forecast_unit(new, planned, 100)["minutes"] == f["minutes"]))
    split = {k: dict(u, regime="old" if int(k) <= 4 else "new") for k, u in rising.items()}
    checks.append(("a unit is forecast from its own regime only", forecast_unit(dict(new, regime="old"), split, 100)["minutes"] == 60.0))
    checks.append(("regime ranges are read as 1-33,47", [regime_of(u, {"regimes": {"a": "1-33,47", "b": "34-44"}}) for u in ("7", "47", "40", "45")] == ["a", "a", "b", ""]))
    with tempfile.TemporaryDirectory() as repo:
        (Path(repo) / "progress.md").write_text("| 3 | three | Verified |\n| 4 | four | Building |\n")
        conf = {"done_file": "progress.md", "done_pattern": r"^\| *(\d+) .*\| Verified \|$"}
        rows = [{"unit": n, "repo": repo, "start": "2026-01-01T00:00:00+00:00", "working_min": 5.0, "closed": True} for n in ("3", "3", "4")]
        fresh = units_of(rows, parse_time("2026-01-01T01:00:00+00:00").timestamp(), {"repos": {repo: conf}})
        checks.append(("a unit its repo lists as finished is closed without the quiet wait", fresh[repo + "#3"]["closed"] and not fresh[repo + "#4"]["closed"]))
    seven = dict(list(rising.items())[:7])
    calm = forecast_unit(new, seven, 100)
    stuck = forecast_unit(new, dict(seven, **{"9": dict(made_up_unit(9, 9.0), closed=False)}), 100)
    checks.append(("a unit still open past its forecast widens the bound of later ones",
                   stuck["bound80"] > calm["bound80"] and stuck["minutes"] == calm["minutes"]))
    inside = forecast_unit(new, dict(seven, **{"9": dict(made_up_unit(9, 0.1), closed=False)}), 100)
    checks.append(("an open unit inside its forecast changes no bound", inside["bound80"] == calm["bound80"]))
    past = [(100.0, 100.0, 150.0)] * 4 + [(400.0, 100.0, 150.0)] + [(100.0, 100.0, 150.0)] * 4
    together = total_range([(10.0, 100.0, 150.0), (20.0, 100.0, 150.0), (900.0, 100.0, 150.0)], past)
    checks.append(("a total leaves out a unit past its bound and counts it", together["units"] == 2 and together["past_bound"] == 1))
    checks.append(("a total's range comes from runs of that many earlier units",
                   together["runs"] == 8 and together["low_min"] == 170.0 and together["high_min"] == 470.0))
    checks.append(("too few earlier runs give a total no number", total_range([(10.0, 100.0, 150.0)], past[:2])["mid_min"] is None))
    late = {"written": "2026-01-02T00:00:00+00:00"}
    checks.append(("a forecast is live only when a later activation followed it",
                   forecast_is_live(late, {"last_start": "2026-01-03T00:00:00+00:00"}) and not forecast_is_live(late, {"last_start": "2026-01-01T00:00:00+00:00"})))
    checks.append(("too few earlier units gives no unit forecast", forecast_unit(new, dict(list(rising.items())[:2]), 100)["minutes"] is None))
    with tempfile.TemporaryDirectory() as repo:
        good = {"unit_pattern": r"units? (\d+)", "design_glob": "design/{unit:02d}-*.md", "regimes": "a=1-33,47; b=34-44", "gate_records": " "}
        conf, problems = adapter_entry(repo, good)
        checks.append(("an adapter entry from a form keeps its regimes and drops empty fields",
                       not problems and conf["regimes"] == {"a": "1-33,47", "b": "34-44"} and "gate_records" not in conf))
        bad = {"unit_pattern": r"units? \d+", "design_glob": "design/*.md", "done_file": "p.md", "regimes": "a=1-x"}
        checks.append(("an adapter entry with four mistakes is refused for each", len(adapter_entry(repo, bad)[1]) == 4))
        checks.append(("an adapter entry for a missing folder is refused", len(adapter_entry(repo + "/none", good)[1]) == 1))
    failed = [name for name, ok in checks if not ok]
    for name, ok in checks:
        print(("ok    " if ok else "FAIL  ") + name)
    return 1 if failed else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="verb", required=True)
    r = sub.add_parser("run")
    r.add_argument("--days", type=int, default=30, help="read transcripts changed in the last N days (default 30)")
    r.add_argument("--no-page", action="store_true")
    sub.add_parser("self-test")
    ad = sub.add_parser("adapter").add_subparsers(dest="action", required=True)
    ad.add_parser("show")
    ad.add_parser("set").add_argument("repo")
    ad.add_parser("remove").add_argument("repo")
    a = ap.parse_args()
    if a.verb == "self-test":
        sys.exit(self_test())
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "agents-shared/agent-durations"
    adapter_path = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "agents-shared/agent-durations.json"
    if adapter_path.exists() and not isinstance(load(adapter_path, None), dict):
        raise SystemExit(f"record-agent-durations: {adapter_path} is not a JSON object; fix or remove it")
    adapter = load(adapter_path, {})
    if a.verb == "adapter":
        repos = adapter.setdefault("repos", {})
        if a.action == "show":
            print(json.dumps(adapter, ensure_ascii=False, indent=2))
            return
        repo = a.repo.rstrip("/") or "/"
        if a.action == "remove":
            if repo not in repos:
                raise SystemExit(f"record-agent-durations: {repo} is not in the adapter file")
            del repos[repo]
        else:
            try:
                given = json.loads(sys.stdin.read())
            except json.JSONDecodeError as error:
                raise SystemExit(f"record-agent-durations: the entry on stdin is not JSON: {error}")
            conf, problems = adapter_entry(repo, given if isinstance(given, dict) else {})
            if problems:
                raise SystemExit("record-agent-durations: " + "; ".join(problems))
            repos[repo] = conf
        adapter_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = adapter_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(adapter, ensure_ascii=False, indent=2) + "\n")
        tmp.replace(adapter_path)
        return
    pmset = subprocess.run(["pmset", "-g", "log"], capture_output=True, text=True).stdout if shutil.which("pmset") else ""
    print("record-agent-durations: " + run(state, adapter, config_dirs(), a.days, dt.datetime.now().timestamp(), pmset, page=not a.no_page))


if __name__ == "__main__":
    main()
