#!/usr/bin/env python3
# DESC: Set up, watch and close one orchestrated run: setup, tick, status, wait, close
"""usage: orchestrated-run.py setup  --root DIR [--title T] [--item ID=TASK]... [--worktree BRANCH] [--resume]
                                     [--approve-spawns session|all] [--project SLUG --run-dir DIR]
       orchestrated-run.py tick   --root DIR              the heartbeat's one command
       orchestrated-run.py status --root DIR
       orchestrated-run.py wait   --root DIR "QUESTION" [--address URL] | --clear
       orchestrated-run.py close  --root DIR

Every command takes --session ID (default: $CLAUDE_CODE_SESSION_ID). The state folder is <root>/.private/,
or for a project run the folder the session's marker names. Exit 0 done, 1 failed, 2 wrong use, 3 needs the user.

Environment, for tests: CLAUDE_CONFIG_DIR, SUBAGENT_GUARD_DIR, RUN_MARKERS_DIR, XDG_STATE_HOME,
ORCHESTRATE_FACTS (a command in place of scripts/collect-session-facts.py), RUN_POWER_CHECK (one in place of
check-run-power.zsh).
"""

import argparse
import datetime
import fcntl
import glob
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time

SELF = os.path.abspath(__file__)  # through the ~/.claude link: what the heartbeat prompt names
SKILL_DIR = os.path.dirname(SELF)
SCRIPTS = os.path.normpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "..", "scripts"))
sys.path.insert(0, SCRIPTS)
from claude_dirs import config_dirs  # noqa: E402
from transcript_items import is_typed_prompt, items  # noqa: E402

CRON = "7,32,57 * * * *"
LIMITS = {"command_minutes": 45, "agent_silence_minutes": 20}
TICK_LIMIT = 390
STALL_SECONDS = 7200  # a progress item shows stalled or stale only after this: longer than the longest gate
SERVERS = re.compile(r"\b(progress-serve|decision-wait)\b")
SECTION = re.compile(r"^#{1,6}[ \t]+Orchestrated runs[ \t]*$", re.M)
SECTION_FILES = ("CLAUDE.md", ".claude/CLAUDE.md", ".claude/rules/*.md")
COMMAND_NAME = re.compile(r"<command-name>(.*?)</command-name>", re.S)
OPENS_WITH_IT = re.compile(r"/orchestrate-a-run(?![\w/-])")
COMPLAINTS = ("# Complaints\n\n| Date | Task | What happened | Reproduce | Cost | Count | State |\n"
              "|---|---|---|---|---|---|---|\n")
FILLED = ("<project>", "<state folder>", "<state>", "<page>")
# Slots of a brief part that differ from one brief to the next: they stay in the file.
PER_BRIEF = {
    "common.md": ("<role>", "<task>", "<id>", "<piece>", "<headings>", "<path>", "<n>", "<what is in so far>"),
    "build.md": ("<worktree path>", "<branch>", "<the paths you commit>", "<paths>"),
}
# A log entry's last status that lets the run close.
# verified and parked are a build run's own final words (build-runs.md)
SETTLED = re.compile(r"(done|verified|parked|dropped|waiting on (the )?(owner|user|you))\b", re.I)


class Stop(Exception):
    def __init__(self, code, text):
        super().__init__(text)
        self.code = code


# --- files -------------------------------------------------------------------------------------

def read(path, default=""):
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except OSError:
        return default


def read_json(path):
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def write(path, text):
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=folder, prefix=".writing-")
    with os.fdopen(handle, "w", encoding="utf-8") as out:
        out.write(text)
    os.chmod(temporary, 0o644)
    os.replace(temporary, path)


def write_json(path, data):
    write(path, json.dumps(data, indent=1, ensure_ascii=False) + "\n")


def run_tool(argv, what, timeout=60):
    try:
        done = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Stop(1, f"{what} did not run: {error}")
    if done.returncode != 0:
        raise Stop(1, f"{what} failed ({done.returncode}): {(done.stderr or done.stdout).strip()}")
    return done.stdout


def git(root, *args):
    return subprocess.run(["git", "-C", root, *args], capture_output=True, text=True)


def one_line(text, limit):
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:max(limit - 3, 0)].rstrip() + "..."


def plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def minutes(seconds):
    n = int(seconds // 60)
    return f"{n} min" if n < 600 else f"{n // 60} h"


def now_stamp():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def epoch(stamp):
    try:
        return datetime.datetime.fromisoformat(str(stamp).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


# --- where things are --------------------------------------------------------------------------

def config_dir():
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")


def guard_dir():
    return os.environ.get("SUBAGENT_GUARD_DIR") or os.path.join(config_dir(), "subagent-guard")


def markers_dir():
    return os.environ.get("RUN_MARKERS_DIR") or os.path.expanduser("~/.claude/run-markers")


def read_marker(path):
    """{session, date, project, run, closed} of a run marker, {} when there is none."""
    if not os.path.isfile(path):
        return {}
    out = {"session": "", "date": ""}
    for n, line in enumerate(read(path).splitlines()):
        key, found, value = line.strip().partition("=")
        if found:
            out[key] = value.strip()
        elif n and not out["date"]:
            out["date"] = line.strip()
    if not out["session"] and os.path.dirname(path) == markers_dir():
        out["session"] = os.path.basename(path)  # an earlier text wrote no session= line: the file's name is the id
    return out


def marker_text(marker):
    lines = [f"session={marker['session']}", marker["date"]]
    lines += [f"{k}={marker[k]}" for k in ("project", "run", "closed") if marker.get(k)]
    return "\n".join(lines) + "\n"


class Run:
    """The state of the run this root and session name."""

    def __init__(self, root, session, project=None, run_dir=None):
        self.root, self.session = root, session
        own = os.path.join(markers_dir(), session)
        found = read_marker(own)
        if run_dir or found.get("run"):
            self.state = os.path.abspath(run_dir or found["run"])
            self.marker_path = own
        else:
            self.state = os.path.join(root, ".private")
            self.marker_path = os.path.join(self.state, "run-active")
        self.project = project or found.get("project")
        self.shared = os.path.join(root, ".private")  # brief parts and the push hold

    def path(self, *parts):
        return os.path.join(self.state, *parts)

    @property
    def marker(self):
        return read_marker(self.marker_path)

    @property
    def info(self):
        return read_json(self.path("run.json")) or {}

    def page(self):
        """The progress page: run.json's, else (a run set up by hand) the newest one in live-progress/.
        None while run.json's page was never made (no project-lifecycle)."""
        named = self.info.get("page")
        if named:
            return self.path(named) if os.path.exists(self.path(named)) else None
        found = [p for p in glob.glob(os.path.join(glob.escape(self.path("live-progress")), "*.html"))
                 if os.path.isfile(data_path(p))]
        return max(found, key=lambda p: os.path.getmtime(data_path(p))) if found else None


def data_path(page):
    return os.path.splitext(page)[0] + ".progress.json"


def find_transcript(session):
    for folders in ([config_dir()], None):
        for folder in folders or config_dirs():
            found = glob.glob(os.path.join(glob.escape(folder), "projects", "*", f"{session}.jsonl"))
            if found:
                return max(found, key=os.path.getmtime)
    return None


def session_is_live(session):
    """True when a session record names this id and its process runs."""
    for folder in dict.fromkeys([config_dir(), *config_dirs()]):
        for record in glob.glob(os.path.join(glob.escape(folder), "sessions", "*.json")):
            data = read_json(record) or {}
            if data.get("sessionId") != session:
                continue
            try:
                os.kill(int(data["pid"]), 0)
            except PermissionError:
                return True
            except (KeyError, ValueError, TypeError, OSError):
                continue
            return True
    return False


# --- what the user typed -----------------------------------------------------------------------

def typed_prompts(transcript):
    """The prompts the user typed, commands included, oldest first."""
    for row in items(transcript, want={"user"}):
        command = (row["label"] in ("USER", "USER(queued)") and not row["sidechain"] and not row["meta"]
                   and row["text"].lstrip().startswith(("<command-name>", "<command-message>")))
        if command or (is_typed_prompt(row) and row["origin"] in (None, "human")):
            yield row


def instructs(text):
    """True when this typed prompt is the command itself (its tag) or opens with it. Every other mention
    is left to the user to approve."""
    text = text.lstrip()
    if text.startswith(("<command-name>", "<command-message>")):
        name = COMMAND_NAME.search(text)
        return bool(name) and name[1].strip() == "/orchestrate-a-run"
    return bool(OPENS_WITH_IT.match(text))


def typed_the_command(transcript):
    """True when the latest prompt the user typed is the command or opens with it."""
    if not transcript:
        return False
    last = None
    for row in typed_prompts(transcript):
        last = row["text"]
    return last is not None and instructs(last)


# --- setup -------------------------------------------------------------------------------------

def section_text(root):
    """The project's "Orchestrated runs" section and the file holding it, or (None, None)."""
    for pattern in SECTION_FILES:
        for path in sorted(glob.glob(os.path.join(glob.escape(root), pattern))):
            text = read(path)
            found = SECTION.search(text)
            if found:
                level = len(found[0]) - len(found[0].lstrip("#"))
                rest = text[found.end():]
                after = re.compile(rf"^#{{1,{level}}}[ \t]", re.M).search(rest)
                return rest[:after.start() if after else len(rest)], path
    return None, None


def section_limits(section):
    """The limits the section's "Machine limits" line sets, over the defaults."""
    out = dict(LIMITS)
    for key, pattern in (("command_minutes", r"stuck\s+after\s+`?<?(\d+)>?`?\s+min"),
                         ("agent_silence_minutes", r"silent\s+agent\s+after\s+`?<?(\d+)")):
        found = re.search(pattern, section)
        if found:
            out[key] = int(found[1])
    return out


def guard_step(run, approve, resume, old_session):
    """(mark to create or None, line to print). None, None when only the user can settle it."""
    asked = os.path.join(guard_dir(), "sessions", f"{run.session}.asked")
    everywhere = os.path.join(guard_dir(), "bypass-all-sessions")
    if os.environ.get("CLAUDE_SUBAGENT_GUARD_BYPASS") == "1":
        return None, "kept   guard: CLAUDE_SUBAGENT_GUARD_BYPASS=1"
    if os.path.exists(everywhere):
        return None, "kept   guard: bypassed for every session on this machine"
    if os.path.exists(asked):
        return None, "kept   guard: this session is already approved"
    if approve == "all":
        return everywhere, "made   guard: every session on this machine is approved, as picked"
    if approve == "session":
        return asked, "made   guard: this session's spawns are approved, as picked"
    if typed_the_command(find_transcript(run.session)):
        return asked, "made   guard: this session's spawns are approved, you typed /orchestrate-a-run"
    if resume and old_session and old_session != run.session \
            and os.path.exists(os.path.join(guard_dir(), "sessions", f"{old_session}.asked")):
        return asked, f"made   guard: this session's spawns are approved, this run was approved in {old_session}"
    return None, None


def ignore_step(root):
    if git(root, "rev-parse", "--is-inside-work-tree").stdout.strip() != "true":
        return "kept   ignored: not a git repository, nothing to do"
    if git(root, "check-ignore", "-q", ".private/").returncode == 0:
        return "kept   ignored: git ignores .private/"
    exclude = os.path.normpath(os.path.join(root, git(root, "rev-parse", "--git-path", "info/exclude").stdout.strip()))
    before = read(exclude)
    write(exclude, before + ("" if not before or before.endswith("\n") else "\n") + ".private/\n")
    if git(root, "check-ignore", "-q", ".private/").returncode != 0:
        raise Stop(1, f"git still does not ignore .private/ after the line in {exclude}: a tracked file or a "
                      "negated rule keeps it in")
    return f"made   ignored: added .private/ to {exclude}"


def fenced(path):
    found = re.search(r"^```markdown\n(.*?)^```", read(path), re.M | re.S)
    if not found:
        raise Stop(1, f"{path} holds no ```markdown block to copy")
    return found[1]


def brief_step(run, page):
    values = {"<project>": run.root, "<state folder>": run.state, "<state>": run.state,
              "<page>": os.path.splitext(os.path.basename(page))[0]}
    lines = []
    for name, source in (("common.md", "brief-common.md"), ("build.md", "brief-build.md")):
        target = os.path.join(run.shared, "briefs", "parts", name)
        word = "kept"
        if not os.path.exists(target):
            text = fenced(os.path.join(SKILL_DIR, source))
            text = text.replace("<state>/push-hold", os.path.join(run.shared, "push-hold"))
            for slot in FILLED:
                text = text.replace(slot, values[slot])
            write(target, text)
            word = "made"
        open_slots = list(dict.fromkeys(re.findall(r"<[^<>\n`]{1,60}>", read(target))))
        groups = (("fill once, before the first brief", [x for x in open_slots if x not in PER_BRIEF[name]]),
                  ("filled in each brief, never in this file", [x for x in open_slots if x in PER_BRIEF[name]]))
        told = "; ".join(f"{label}: {' '.join(slots)}" for label, slots in groups if slots)
        lines.append(f"{word}   briefs: {target}" + (f"  ({told})" if told else ""))
    return lines


def worktree_step(root, branch):
    base = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    path = os.path.join(base, os.path.basename(root), f"{branch.replace('/', '-')}-worktree")
    listed = git(root, "worktree", "list", "--porcelain").stdout
    if f"worktree {os.path.realpath(path)}\n" in listed:
        return f"kept   worktree: {path}"
    exists = git(root, "rev-parse", "--verify", "-q", f"refs/heads/{branch}").returncode == 0
    done = git(root, "worktree", "add", path, branch) if exists else \
        git(root, "worktree", "add", "-b", branch, path, "HEAD")
    if done.returncode != 0:
        raise Stop(1, f"worktree: {done.stderr.strip()}")
    return f"made   worktree: {path} on {branch}"


def parse_items(given):
    out = []
    for entry in given:
        ident, found, task = entry.partition("=")
        if not found or not ident.strip() or not task.strip():
            raise Stop(2, f"--item takes ID=TASK, not {entry!r}")
        out.append((ident.strip(), task.strip()))
    return out


def unset_finished(path):
    """progress-write has no way to unset finished, so it is taken out under the file's own lock."""
    folder, name = os.path.split(path)
    if not os.path.exists(path):
        return False
    with open(os.path.join(folder, f".{name}.lock"), "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = read_json(path)
        if not data or not data.get("finished"):
            return False
        data["finished"] = False
        write_json(path, data)
        return True


def page_step(run, info, wanted, reopened):
    """Lines to print, and the serve command (None without project-lifecycle)."""
    lifecycle = shutil.which("project-lifecycle")
    if not lifecycle:
        plain = run.path("progress.md")
        text = read(plain) or f"# {info['title']}\n\n"
        added = [(i, t) for i, t in wanted if not re.search(rf"^- \[.\] {re.escape(i)}:", text, re.M)]
        word = "made" if added or not os.path.exists(plain) else "kept"
        if word == "made":
            write(plain, text + "".join(f"- [ ] {i}: {t}\n" for i, t in added))
        return [f"{word}   page: project-lifecycle is not installed, so progress is {plain}, one line per task; "
                f"pending questions go in {run.path('decisions', 'pending.md')}"], None
    page = run.path(info["page"])
    lines = []
    if os.path.exists(page):
        lines.append(f"kept   page: {page}")
    else:
        os.makedirs(os.path.dirname(page), exist_ok=True)
        run_tool([lifecycle, "page-new", "--mode", "progress", "--inline", "--title", info["title"],
                  "--repo", run.root, "--session", run.session, "--out", page], "page-new")
        lines.append(f"made   page: {page}")
    data = data_path(page)
    if reopened and unset_finished(data):
        lines.append("made   page: reopened, no longer marked finished")
    present = {item.get("id") for item in (read_json(data) or {}).get("items", [])}
    added = []
    for ident, task in wanted:
        if ident in present:
            continue
        # A stage is recorded only with a total; the steps set later raise it.
        stage = ["--total", "1", "--stage", "after the close"] if reopened else []
        run_tool([lifecycle, "progress-write", data, "--item", ident, "--label", task, "--unit", "steps",
                  "--state", "waiting", "--stall-after", str(STALL_SECONDS), "--stale-after", str(STALL_SECONDS),
                  *stage], "progress-write")
        added.append(ident)
    if added:
        lines.append(f"made   page: {plural(len(added), 'item')}: {', '.join(added)}")
    return lines, f"project-lifecycle progress-serve --until-finished {shlex.quote(page)}"


def heartbeat_prompt(run):
    command = f"python3 {shlex.quote(SELF)}"
    root = shlex.quote(run.root)
    return f"""Heartbeat of the orchestrated run in {run.root}. Load no skill. Run only:
  {command} tick --root {root}
Then act on the first word it prints:
- moving: end the turn with that line as it is, nothing more.
- waiting: where a task does not need the answer, or can go on with the recommended one, load the orchestrate-a-run skill and start it; otherwise end the turn with that line as it is, nothing more.
- stuck: look first at what the named agent or command is doing. Stop it only if it makes no progress, then tell its agent why, and log it. A server is left running.
- unchecked: the script could not see what runs. Stop nothing. If every agent and command you started has ended, treat it as stalled; otherwise end the turn with that line.
- stalled: load the orchestrate-a-run skill, run its resume, and continue from the last entry of {run.path('session-log.md')}.
- closed: remove this job with CronDelete.
A line starting "power:" goes out as a PushNotification. Ask no question: a question goes on the run's form.
Asked how the run stands or why it is idle, run `{command} status --root {root}` and answer from it."""


def old_marker(project, session):
    """(path, marker) of another session's marker for this project, the newest."""
    paths = glob.glob(os.path.join(glob.escape(markers_dir()), "*"))
    for path in sorted(paths, key=os.path.getmtime, reverse=True):
        marker = read_marker(path)
        if marker.get("project") == project and os.path.basename(path) != session:
            return path, marker
    return None, {}


def worktrees(root):
    return [line.split()[0] for line in git(root, "worktree", "list").stdout.splitlines()[1:]]


def left_behind(run, holder):
    """What a resumed run finds: agents that did not report, commands still running, worktrees."""
    lost, found, unchecked = {}, [], []
    sessions = [run.session]
    if holder and holder != run.session and not session_is_live(holder):
        sessions.append(holder)
    for session in sessions:
        work = Work(session)
        gone = work.lost
        if session == run.session:
            unchecked += work.not_checked
            found += [f"found  agent \"{one_line(a['what'], 80)}\", still running" for a in work.agents]
            found += [f"found  agent \"{one_line(a['what'], 80)}\", may still run" for a in work.unsure]
        else:  # its process is gone, so everything it had not heard from is lost
            unchecked += [why for why in work.not_checked if not why.startswith("agents (")]
            gone = gone + work.agents + work.unsure
        lost.update((a["id"], a) for a in gone)
        found += [f"found  command {c['pid']}, {minutes(c['age'])}: {one_line(c['command'], 80)}"
                  for c in work.commands]
    out = [f"lost   agent \"{one_line(a['what'], 80)}\", started {minutes(a['age'])} ago, never reported: brief it "
           "again" for a in lost.values()]
    out += list(dict.fromkeys(found))
    out += [f"found  worktree: {path}" for path in worktrees(run.root)]
    if unchecked:
        out.append(f"not checked: {', '.join(dict.fromkeys(unchecked))}")
    return out


def setup(args):
    wanted = parse_items(args.item or [])
    if args.run_dir and not args.project:
        raise Stop(2, "--run-dir goes with --project")
    old_path, old, run_dir = None, {}, args.run_dir
    if args.project:
        old_path, old = old_marker(args.project, args.session)
        if not run_dir and not read_marker(os.path.join(markers_dir(), args.session)).get("run"):
            run_dir = old.get("run") if args.resume else None
            if not run_dir:
                raise Stop(2, f"--project {args.project}: give --run-dir (no earlier marker to take it from)")
    run = Run(args.root, args.session, args.project, run_dir)
    marker = run.marker
    if args.project and old.get("run") != run.state:  # another run of the same project: not this one
        old_path, old = None, {}
    if not args.project and marker.get("session") != args.session:
        old = marker

    # Everything only the user can settle is found before anything is written.
    needs = []
    holder = old.get("session")
    if holder and not old.get("closed") and session_is_live(holder):
        needs.append(f"NEEDS  marker: the run in {run.state} belongs to session {holder}, which is running now. "
                     "Its marker is never taken: close that run there, or end that session.")
    elif holder and holder != args.session and not old.get("closed") and not args.resume:
        known = run.info.get("title")
        if not known or args.title not in (None, known):
            named = f' "{known}"' if known else ""
            needs.append(f"NEEDS  run: {run.state} holds the unfinished run{named} of session {holder}, "
                         "which is gone. Go on with it (setup --resume), or end it first "
                         "(setup --resume, then close).")
    section, section_file = section_text(run.root)
    if section is None:
        needs.append(f'NEEDS  section: no "Orchestrated runs" section in {run.root} (CLAUDE.md or .claude/)')
    mark, guard_line = guard_step(run, args.approve_spawns, args.resume, holder)
    if guard_line is None:
        needs.append("NEEDS  guard: the spawn guard would stop an unattended run, and nothing here approves it")
    if needs:
        print("\n".join(needs))
        print(f"Nothing was written. Read {os.path.join(SKILL_DIR, 'setup.md')}, settle it, run setup again.")
        return 3

    closed = marker.get("closed") or old.get("closed")
    info = run.info
    fresh = not info or (bool(closed) and not args.resume)
    title = args.title or (None if fresh else info.get("title"))
    adopted = run.page() if args.resume and not info else None
    if adopted and not title:
        title = os.path.splitext(os.path.basename(adopted))[0].replace("-", " ")
    if not title:
        raise Stop(2, "setup needs --title, two to four words, for a new run")

    print(f"kept   section: {section_file}")
    if mark:
        write(mark, "")
    print(guard_line)
    print(ignore_step(run.root))

    before = dict(info)
    if fresh:
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "run"
        page = os.path.join("live-progress", f"{slug}.html")
        if adopted:
            page = os.path.relpath(adopted, run.state)
        elif os.path.exists(run.path(page)) and (info or closed):
            page = os.path.join("live-progress", f"{slug}-{time.strftime('%Y-%m-%d-%H%M%S')}.html")
        info = {"title": title, "page": page, "limits": dict(LIMITS), "waits": []}
    info["limits"] = section_limits(section)
    for folder in ("decisions", "live-progress"):
        os.makedirs(run.path(folder), exist_ok=True)
    made = []
    if not os.path.exists(run.path("session-log.md")):
        write(run.path("session-log.md"), f"# Session log: {title}\n")
        made.append("session-log.md")
    if not os.path.exists(run.path("complaints.md")):
        write(run.path("complaints.md"), COMPLAINTS)
        made.append("complaints.md")
    if info != before:
        write_json(run.path("run.json"), info)
        made.append("run.json")
    print(f"{'made' if made else 'kept'}   state: {run.state}" + (f"  ({', '.join(made)})" if made else ""))

    for line in brief_step(run, info["page"]):
        print(line)
    if args.worktree:
        print(worktree_step(run.root, args.worktree))
    lines, serve = page_step(run, info, wanted, bool(closed) and not fresh)
    print("\n".join(lines))
    if args.resume:
        for line in left_behind(run, holder):
            print(line)

    new = {"session": args.session, "date": datetime.date.today().isoformat()}
    if run.marker_path != os.path.join(run.state, "run-active"):  # a project run's marker names its folder
        new.update(project=run.project, run=run.state)
    current = run.marker
    if current.get("session") == args.session and not current.get("closed"):
        print(f"kept   marker: {run.marker_path}")
    else:
        was = holder if holder and holder != args.session else None
        write(run.marker_path, marker_text(new))
        print(f"made   marker: {run.marker_path}" + (f"  (was session {was})" if was else ""))
    if old_path and not session_is_live(old["session"]) and os.path.exists(old_path):
        os.remove(old_path)
        print(f"made   marker: removed the earlier session's {old_path}")

    if serve:
        print(f"\nserve: {serve}\n  (a background command; skip it when this run's server already runs)")
    print(f'\nheartbeat: a recurring cron job, "{CRON}". CronList first, never two; renew it before it expires. '
          f'Its prompt:\n'
          f"{heartbeat_prompt(run)}")
    print("\nnext: " + ("start the server, " if serve else "") + "create the heartbeat, give the user the page's "
          "address once, fill the brief's once-only slots, then begin the first task.")
    return 0


# --- facts -------------------------------------------------------------------------------------

def elapsed_seconds(text):
    """The collector's 38m, 2h05m, 1d03h or 45s, in seconds."""
    found = re.fullmatch(r"(?:(\d+)d)?(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?", str(text))
    if not text or not found:
        return 0
    d, h, m, s = (int(x or 0) for x in found.groups())
    return d * 86400 + h * 3600 + m * 60 + s


class Work:
    """What this session has running: agents, commands, open forms, and what could not be read."""

    def __init__(self, session):
        transcript = self.transcript = find_transcript(session)
        stub = os.environ.get("ORCHESTRATE_FACTS")
        argv = [stub] if stub else [sys.executable, os.path.join(SCRIPTS, "collect-session-facts.py")]
        argv += ["--only", "running,agents", "--json", "--session", session]
        argv += ["--transcript", transcript] if transcript else []
        self.agents, self.lost, self.unsure, self.commands = [], [], [], []
        self.forms, self.pages, self.not_checked = [], [], []
        try:
            done = subprocess.run(argv, capture_output=True, text=True, timeout=30)
            facts = json.loads(done.stdout)
            self.not_checked = [str(why) for why in facts.get("not_checked", [])]
            if done.returncode != 0:
                self.not_checked.append(f"running and agents (the facts script exited {done.returncode})")
        except (OSError, subprocess.TimeoutExpired, ValueError) as error:
            self.not_checked = [f"running and agents ({type(error).__name__} from the facts script)"]
            return
        for part in ("running", "agents"):
            if part not in facts and not any(part in why for why in self.not_checked):
                self.not_checked.append(part)
        now = time.time()
        for block in facts.get("running", []):
            if block.get("kind") == "inherited":
                continue
            server = SERVERS.search(block.get("command", ""))
            if server:
                address = next((f"http://{a}/" for a in block.get("listen", [])), "")
                if server[1] == "decision-wait":
                    self.forms.append(address)
                elif address:
                    self.pages.append((block["command"], address))
                continue
            self.commands.append({"pid": block.get("pid"), "kind": block.get("kind"),
                                  "command": block.get("command", ""), "server": bool(block.get("listen")),
                                  "age": elapsed_seconds(block.get("elapsed"))})
        folder = os.path.join(transcript[:-6], "subagents") if transcript else None
        # lost: launched before the session's present process started, so it can never report
        # unsure: nothing says whether it is lost, so it counts as neither
        latest = {a["id"]: (a, self.lost) for a in facts.get("lost", [])}
        latest.update((a["id"], (a, self.unsure)) for a in facts.get("unsure", []))
        latest.update((a["id"], (a, self.agents)) for a in facts.get("agents", []))
        for ident, (agent, into) in latest.items():
            started = epoch(agent.get("since")) or now
            wrote = None
            what = agent.get("what")
            if folder and agent.get("kind") == "agent":
                base = os.path.join(folder, f"agent-{ident}")
                if os.path.exists(base + ".jsonl"):
                    wrote = os.path.getmtime(base + ".jsonl")
                what = (read_json(base + ".meta.json") or {}).get("description") or what
            into.append({"id": ident, "kind": agent.get("kind"), "what": what or ident, "age": max(now - started, 0),
                         "quiet": max(now - max(wrote, started), 0) if wrote else None})

    def counts(self):
        agents = sum(a["kind"] != "workflow" for a in self.agents)
        flows = len(self.agents) - agents
        return ", ".join(plural(n, w) for n, w in
                         ((agents, "agent"), (flows, "workflow"), (len(self.commands), "command")) if n)


# --- waiting on the user -----------------------------------------------------------------------

def form_questions(run):
    """[(question, recommended)] from decisions/pending.json, the spec of the open questions."""
    spec = read_json(run.path("decisions", "pending.json")) or {}
    out = []
    for question in spec.get("questions") or []:
        if not isinstance(question, dict):
            continue
        parts = question.get("parts") or ([question] if question.get("options") else [])
        for part in parts:
            title = part.get("prompt") or question.get("heading") or "a question"
            decides = part.get("decides")
            if decides and not str(title).rstrip().endswith("?"):
                title = f"{title}: {decides}"
            picked = [str(o.get("label")) for o in part.get("options") or [] if o.get("recommended")]
            out.append((str(title), ", ".join(picked)))
    return out


def live_waits(run, work):
    """run.json's waits that nothing newer has ended: an answers file, or a prompt the user typed."""
    waits = run.info.get("waits") or []
    if not waits:
        return []
    newer = [os.path.getmtime(p) for p in glob.glob(os.path.join(glob.escape(run.path("decisions")),
                                                                  "*.answers.json"))]
    if work.transcript:
        prompts = [epoch(row["time"]) for row in typed_prompts(work.transcript)]
        newer += [t for t in prompts if t]
    ended = max(newer, default=0)
    return [w for w in waits if (w.get("at") or 0) > ended]


def waiting(run, work):
    """[(question, recommended, address)] of what waits on the user, read from facts."""
    out = []
    if work.forms:
        address = work.forms[0]
        out += [(q, r, address) for q, r in form_questions(run)] or \
            [("an open decision form", "", a) for a in work.forms]
    out += [(w["question"], "", w.get("address") or "") for w in live_waits(run, work)]
    return out


# --- tick --------------------------------------------------------------------------------------

def last_entry(run):
    found = re.findall(r"^###\s+(.+?)\s*$", read(run.path("session-log.md")), re.M)
    return found[-1] if found else "none"


def not_started(run):
    """The tail naming the first task nothing has started, or "": it may not need the open answer."""
    ahead = tasks_ahead(progress_rows(run))
    if not ahead:
        return ""
    more = f", {len(ahead) - 1} more" if len(ahead) > 1 else ""
    return f" (not started: {one_line(ahead[0].get('label') or ahead[0].get('id'), 40)}{more})"


def waiting_line(asked, after=""):
    """Every question by itself, shortened alike so the line, its addresses and what comes after fit."""
    addresses = " ".join(dict.fromkeys(a for _, _, a in asked if a))
    room = TICK_LIMIT - len("waiting: ") - len(addresses) - len(after) - 1
    share = max(room // len(asked) - 3, 20)
    texts = []
    for question, recommended, _ in asked:
        tail = f" (recommended: {one_line(recommended, 40)})" if recommended and share > 45 else ""
        texts.append(one_line(question, share - len(tail)) + tail)
    body = " | ".join(texts)
    if len(body) > room:
        more = f" (+ more of {len(asked)}: see the form)"
        body = one_line(body, max(room - len(more), 20)) + more
    return f"waiting: {body} {addresses}".rstrip() + after


def tick_line(run):
    marker = run.marker
    if not marker:
        return "closed: no run marker for this session here"
    if marker.get("closed"):
        return f"closed: {marker['closed']}"
    if marker.get("session") not in ("", run.session):
        return f"closed: the marker names session {marker['session']}, not this one"
    work = Work(run.session)
    limits = {**LIMITS, **(run.info.get("limits") or {})}
    unchecked = f"; not checked: {', '.join(work.not_checked)}" if work.not_checked else ""
    # A command that listens on a port is a server: it makes no progress to judge it by.
    working = [c for c in work.commands if not c["server"]]
    stuck = [(c["age"], f"command {c['pid']}, {minutes(c['age'])}: {one_line(c['command'], 120)}")
             for c in working
             if c["kind"] != "monitor" and c["age"] >= limits["command_minutes"] * 60]
    if not working:
        stuck += [(a["quiet"], f"agent \"{one_line(a['what'], 80)}\" has written nothing for {minutes(a['quiet'])}")
                  for a in work.agents
                  if a["quiet"] is not None and a["quiet"] >= limits["agent_silence_minutes"] * 60]
    if stuck:
        stuck.sort(reverse=True)
        more = f" (+{len(stuck) - 1} more stuck)" if len(stuck) > 1 else ""
        advice = ". Look first; stop it only if it makes no progress."
        return one_line(f"stuck: {stuck[0][1]}{more}", TICK_LIMIT - len(advice)) + advice + unchecked
    if work.agents or working:
        longest = max([(a["age"], f"\"{one_line(a['what'], 60)}\"") for a in work.agents]
                      + [(c["age"], f"command {one_line(c['command'], 60)}") for c in working])
        return f"moving: {work.counts()}. Longest: {longest[1]}, {minutes(longest[0])}{unchecked}"
    asked = waiting(run, work)
    if asked:
        return waiting_line(asked, not_started(run)) + unchecked
    if work.not_checked:
        return f"unchecked: nothing is known to run or wait{unchecked}"
    idle = "only a server runs" if work.commands else "nothing runs"
    return one_line(f"stalled: {idle} and nothing waits on you. Last log entry: {last_entry(run)}", TICK_LIMIT)


def power_line(run):
    check = os.environ.get("RUN_POWER_CHECK") or os.path.join(SKILL_DIR, "check-run-power.zsh")
    if not os.path.isdir(run.state):
        return ""
    try:
        done = subprocess.run([check, run.state], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired) as error:
        return f"not checked: power ({type(error).__name__})"
    return f"power: {one_line(done.stdout, 150)}" if done.stdout.strip() else ""


def tick(args):
    run = Run(args.root, args.session)
    print(tick_line(run))
    if run.marker and not run.marker.get("closed"):
        line = power_line(run)
        if line:
            print(line)
    return 0


# --- status ------------------------------------------------------------------------------------

def amount(value, unit):
    if unit == "seconds":
        return f"{value:.0f} s"
    if unit != "bytes":
        return f"{value:.0f} {unit}"
    for name, size in (("GB", 1e9), ("MB", 1e6), ("KB", 1e3)):
        if value >= size:
            return f"{value / size:.1f} {name}"
    return f"{value:.0f} B"


def measured(run, rows):
    """A time left for each item counted in a measured unit, from this sample and the first one kept."""
    info = run.info
    samples, out, changed = dict(info.get("samples") or {}), [], False
    for item in rows:
        unit, total = item.get("unit") or "bytes", item.get("total")
        done, at = item.get("done"), item.get("updated")
        if unit == "steps" or not total or done is None or not at or done >= total:
            continue
        name = item.get("label") or item["id"]
        line = f"  {name}: {amount(done, unit)} of {amount(total, unit)}"
        first = samples.get(item["id"])
        if not first or first[0] > done:
            samples[item["id"]], changed = [done, at], True
            out.append(f"{line}, no rate yet (one sample)")
            continue
        grown, window = done - first[0], at - first[1]
        if window > 0 and grown > 0:
            rate = grown / window
            line += (f", about {minutes((total - done) / rate)} left (measured {amount(rate, unit)}/s "
                     f"over {minutes(window)})")
        else:
            line += ", no rate yet (it has not grown since the first sample)"
        out.append(line)
    if changed and info:
        write_json(run.path("run.json"), {**info, "samples": samples})
    return out


def progress_rows(run):
    page = run.page()
    if page:
        return (read_json(data_path(page)) or {}).get("items", [])
    out = []
    for done, ident, task in re.findall(r"^- \[(.)\] ([^:]+): (.+)$", read(run.path("progress.md")), re.M):
        out.append({"id": ident, "label": task, "state": "done" if done != " " else "waiting"})
    return out


def is_done(item):
    return item.get("state") == "done" or bool(item.get("total")) and (item.get("done") or 0) >= item["total"]


def tasks_ahead(rows):
    """The tasks nothing has started."""
    return [r for r in rows if r.get("kind") != "gauge" and not is_done(r) and r.get("state") in (None, "waiting")]


def page_address(run, work):
    """The line that says where the progress page is: its server's address, else the file."""
    frozen = run.info.get("frozen")
    if run.marker.get("closed") and frozen:
        return f"Progress page: {run.path(frozen)} (frozen at the close)"
    page = run.page()
    if not page:
        plain = run.path("progress.md")
        return f"Progress: {plain}" if os.path.exists(plain) else None
    for command, address in work.pages:
        if os.path.basename(page) in command:
            return f"Progress page: {address}"
    return f"Progress page: {page} (no server of this session)"


def status(args):
    run = Run(args.root, args.session)
    marker = run.marker
    if not marker and not os.path.isdir(run.state):
        raise Stop(1, f"no run here: {run.state} does not exist")
    out = []
    if marker.get("closed"):
        out.append(f"Closed {marker['closed']}.")
    elif marker.get("session") not in (None, "", run.session):
        out.append(f"The marker names session {marker['session']}, not this one.")
    elif not marker:
        out.append("No run marker: what runs below is this session's, not necessarily a run's.")
    work = Work(run.session)
    asked = waiting(run, work)
    if asked:
        shared = {a for _, _, a in asked}
        one = shared.pop() if len(shared) == 1 else ""
        out.append(f"Waiting on you ({len(asked)})" + (f", {one}" if one else ""))
        for n, (question, recommended, address) in enumerate(asked, 1):
            tail = f" Recommended: {recommended}" if recommended else ""
            tail += f"  {address}" if address and not one else ""
            out.append(f"  {n}. {' '.join(question.split())}{tail}")
    if work.agents or work.commands:
        out.append("Running now")
        for a in sorted(work.agents, key=lambda a: -a["age"]):
            wrote = f", last wrote {minutes(a['quiet'])} ago" if a["quiet"] is not None else ""
            out.append(f"  \"{one_line(a['what'], 80)}\", {minutes(a['age'])}{wrote}")
        for c in sorted(work.commands, key=lambda c: -c["age"]):
            out.append(f"  command: {one_line(c['command'], 80)}, {minutes(c['age'])}")
    rows = [r for r in progress_rows(run) if r.get("kind") != "gauge"]
    ahead = tasks_ahead(rows)
    if ahead and not marker.get("closed"):
        out.append(f"Next: {ahead[0].get('label') or ahead[0].get('id')}")
    if rows:
        tasks = f"{sum(map(is_done, rows))} of {len(rows)} tasks"
        stepped = [r for r in rows if r.get("unit") == "steps" and r.get("total")]
        timed = measured(run, rows)
        if stepped:
            done = sum(min(r.get("done") or 0, r["total"]) for r in stepped)
            total = sum(r["total"] for r in stepped)
            unsized = sum(not r.get("total") for r in rows)
            out.append(f"Done: {done:.0f} of {total:.0f} steps ({tasks}"
                       + (f", {unsized} not yet cut into steps" if unsized else "") + ")."
                       + ("" if timed else " No measured rate for steps, so no time."))
        else:
            out.append(f"Done: {tasks}." + ("" if timed else " No measured rate, so no time."))
        out += timed
    address = page_address(run, work)
    if address:
        out.append(address)
    if work.not_checked:
        out.append(f"not checked: {', '.join(work.not_checked)}")
    print("\n".join(out) if out else "Nothing runs, nothing waits on you, and no task is listed.")
    return 0


# --- wait, close -------------------------------------------------------------------------------

def wait(args):
    run = Run(args.root, args.session)
    info = run.info
    if not info:
        raise Stop(1, f"no run set up in {run.state}: run setup first")
    if args.clear:
        info["waits"] = []
        write_json(run.path("run.json"), info)
        print("cleared every wait")
        return 0
    if not (args.question or "").strip():
        raise Stop(2, "wait takes the question itself, or --clear")
    question = " ".join(args.question.split())
    waits = [w for w in info.get("waits") or [] if w.get("question") != question]
    info["waits"] = waits + [{"question": question, "address": args.address or "", "at": time.time()}]
    write_json(run.path("run.json"), info)
    print(f"waiting on the user: {question}" + (f" {args.address}" if args.address else ""))
    return 0


def open_log_entries(run):
    """Entry headings `### <date> · <task> · <status>` whose task's latest status is not a final one."""
    latest = {}
    for heading in re.findall(r"^###\s+(.+?)\s*$", read(run.path("session-log.md")), re.M):
        parts = [p.strip() for p in heading.split("·")]
        if len(parts) >= 3:
            latest[" · ".join(parts[1:-1])] = (parts[-1], heading)
    return [heading for last, heading in latest.values() if not SETTLED.match(last)]


def open_complaints(run):
    out = []
    for line in read(run.path("complaints.md")).splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not line.startswith("|") or len(cells) < 3 or cells[0].lower() == "date" or set(cells[0]) <= {"-", ":"}:
            continue
        if not cells[-1] or cells[-1].lower().startswith("open"):
            out.append(cells[2])
    return out


def close(args):
    run = Run(args.root, args.session)
    marker = run.marker
    if not marker:
        raise Stop(1, f"no run marker at {run.marker_path}: nothing to close")
    if marker.get("session") not in ("", args.session):
        raise Stop(1, f"the marker names session {marker['session']}, not this one: run setup --resume first")
    work = Work(args.session)
    if work.not_checked:
        raise Stop(1, f"not closed, could not check what still runs: {', '.join(work.not_checked)}")
    left = [f"  agent \"{one_line(a['what'], 80)}\", {minutes(a['age'])}" for a in work.agents]
    left += [f"  command {c['pid']}, {minutes(c['age'])}: {one_line(c['command'], 80)}" for c in work.commands]
    left += [f"  log entry with no final status (done, verified, parked, dropped, waiting on the user): {heading}" for heading in open_log_entries(run)]
    if left:
        print("not closed. Still open:")
        print("\n".join(left))
        return 3
    info = run.info
    page = run.page()
    lifecycle = shutil.which("project-lifecycle")
    frozen = None
    if page and lifecycle:
        data = data_path(page)
        rows = (read_json(data) or {}).get("items", [])
        if rows:
            run_tool([lifecycle, "progress-write", data, "--item", rows[0]["id"], "--finished"], "progress-write")
            name = f"{datetime.date.today().isoformat()}-{os.path.splitext(os.path.basename(page))[0]}-frozen.html"
            frozen = run.path(info.get("frozen") or os.path.join("live-progress", name))
            run_tool([lifecycle, "progress-freeze", page, "--out", frozen], "progress-freeze")
            if info:
                write_json(run.path("run.json"), {**info, "frozen": os.path.relpath(frozen, run.state),
                                                  "waits": []})
    write(run.marker_path, marker_text({**marker, "closed": now_stamp()}))
    print(f"closed: {run.marker_path}")
    print(f"frozen page: {frozen}" if frozen else
          "frozen page: none (no progress page with items, or no project-lifecycle)")
    complaints = open_complaints(run)
    print(f"open complaints: {len(complaints)}" + "".join(f"\n  {one_line(c, 120)}" for c in complaints))
    trees = worktrees(run.root)
    if trees:
        print("worktrees left:" + "".join(f"\n  {t}" for t in trees))
    pending = form_questions(run)
    address = next((a for a in work.forms if a), "")
    if pending:
        print(f"pending questions: {len(pending)} in {run.path('decisions', 'pending.json')}"
              + (f", the form is open at {address}" if address else ", open the form"))
    elif work.forms:
        print(f"a decision form is still open {address}".rstrip())
    print("remove the heartbeat (CronDelete).")
    return 0


# --- command line ------------------------------------------------------------------------------

def parser():
    ap = argparse.ArgumentParser(prog="orchestrated-run.py", allow_abbrev=False,
                                 description="Set up, watch and close one orchestrated run.")
    verbs = ap.add_subparsers(dest="verb", required=True, metavar="VERB")
    helps = {"setup": "make or repair the run's state", "tick": "the heartbeat's one line",
             "status": "waiting on you, running, next, done", "wait": "record or clear a wait on the user",
             "close": "freeze the page and mark the run closed"}
    for name, text in helps.items():
        verb = verbs.add_parser(name, help=text, allow_abbrev=False)
        verb.add_argument("--root", required=True, help="the project's root folder")
        verb.add_argument("--session", default=os.environ.get("CLAUDE_CODE_SESSION_ID"))
        if name == "setup":
            verb.add_argument("--title")
            verb.add_argument("--item", action="append", metavar="ID=TASK")
            verb.add_argument("--worktree", metavar="BRANCH")
            verb.add_argument("--resume", action="store_true")
            verb.add_argument("--approve-spawns", choices=("session", "all"))
            verb.add_argument("--project", metavar="SLUG")
            verb.add_argument("--run-dir", metavar="DIR")
        if name == "wait":
            verb.add_argument("question", nargs="?")
            verb.add_argument("--address", metavar="URL")
            verb.add_argument("--clear", action="store_true")
    return ap


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if not args.session:
            raise Stop(2, "no session id: give --session ID")
        if not os.path.isdir(args.root):
            raise Stop(2, f"--root {args.root} is not a folder")
        args.root = os.path.realpath(args.root)
        return {"setup": setup, "tick": tick, "status": status, "wait": wait, "close": close}[args.verb](args)
    except Stop as stop:
        print(f"{args.verb}: {stop}", file=sys.stderr)
        return stop.code
    except OSError as error:
        print(f"{args.verb}: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
