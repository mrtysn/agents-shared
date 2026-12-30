#!/usr/bin/env python3
# DESC: Print what one Claude Code session still has open: processes, agents, wakeups, git, questions, its last list
"""usage: collect-session-facts.py [--session ID] [--transcript PATH] [--changed] [--only SECTIONS]
                                [--json] [--exact-for-close] [--pending-lines]

Prints the facts of one session as plain text and exits 0. A part that failed or took too long is a
`not checked:` line, never left out. Exit 2 on bad arguments. No network, no model call.

  --session ID       defaults to $CLAUDE_CODE_SESSION_ID
  --transcript PATH  defaults to the session's transcript under the Claude config dirs
  --changed          print only the sections that differ from this script's earlier output in the same
                     transcript (everything when there is none, or after a compaction)
  --only SECTIONS    comma-separated: running, agents, wakeups, git, questions, picks, list, notes, PRs
  --json             the same facts as JSON
  --exact-for-close  JSON with only uncommitted, unpushed and running (and not_checked when something was)
  --pending-lines    one line per pending agent, workflow or shell and nothing when none is pending, for
                     session-pending-work.sh; takes no default from the environment

Sections: live background shells (list-session-background-shells.sh; SESSION_SHELLS_LISTER replaces it),
agents and workflows not reported (one launched before the session's present process started is lost, not
running: its own list, `lost` in the JSON; where nothing says when that process started, they are `unsure`
and `agents` is not checked), wakeups and cron jobs armed, per repository the session touched what is
uncommitted or not pushed (yours: files written with Edit, Write or NotebookEdit, and commits its own git
commands made; maybe yours: any other file changed, or commit not pushed and made, since the session began,
which a subagent, a script or a shell command of this session may have made, as may another session; the
repositories looked at include those an agent's brief or report names),
questions with no pick, picks since the last list, the last list of open items, notes and pull requests
written. `close check: clear` when nothing of this session runs, waits, is armed, is uncommitted or
unpushed, nothing may be, and nothing was left unchecked.
"""

import argparse
import datetime
import functools
import glob
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from claude_dirs import config_dirs  # noqa: E402
from transcript_items import items  # noqa: E402

SECTIONS = ("running", "agents", "wakeups", "git", "questions", "picks", "list", "notes", "prs")
NAMES = {"prs": "PRs"}
HEADERS = {"running": "running:", "agents": "agents:", "wakeups": "wakeups:", "git": "git:",
           "questions": "questions with no pick:", "picks": "picked since the last list:"}
TRANSCRIPT_SECTIONS = ("agents", "wakeups", "git", "questions", "picks", "list", "notes", "prs")
CLOSE_SECTIONS = ("running", "agents", "wakeups", "git")
GIT_LIMIT_S = 1.5
LISTER_LIMIT_S = 5
NOT_A_PICK = re.compile(r"^(stop here|leave it)\b", re.I)
LIST_ITEM = re.compile(r"^\s*(\d+)[.)]\s+[`*]*(Blocked|Yours|Uncommitted|Partial\??|Running|Not started)\b[\s`*:]*(.*)$")
OPEN_LINE = re.compile(r"^[\s*_>#-]*done[*_]*:.*?\bopen(?: items)?[*_]*:\s*(.+)$", re.I)
# "Done: ..." with "Open: ..." under it, read as the one closing line it is
TWO_LINES = re.compile(r"(?im)^([\s*_>#-]*done[*_]*:.*)\n\s*(?=[*_>#-]*[ \t]*open(?: items)?[*_]*:)")
COMMIT_CALL = re.compile(r"\bgit\b[^\n;&|]*?\s(commit|cherry-pick|revert)\b")
COMMIT_HASH = re.compile(r"^\[[^\]\n]*?\b([0-9a-f]{7,40})\] ", re.M)
NO_SUBJECT = re.compile(r"\bcommit\b[^\n;&|]*?\s(?:-F\b|--file\b|--no-edit\b|--reuse-message\b)")
PR_CALL = re.compile(r"\bgh\s+pr\s+(create|edit|ready|merge|comment|review|close|reopen)\b")
PR_URL = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/pull/\d+")
# an absolute or home path in prose; not the path part of a URL, a relative path or $VAR/...
PATH_IN_TEXT = re.compile(r"(?<![\w.~$:/}-])~?/(?:[\w.@%+-]+/)*[\w.@%+-]+")
AGENTS_RAN = "agents ran; folders their briefs do not name are not checked"
DIR_IN_COMMAND = re.compile(
    r"""(?:\bgit\s+(?:--[\w-]+\s+)*-C\s+|(?:^|[;&|(]|\n)\s*cd\s+)("[^"\n]*"|'[^'\n]*'|[^\s;&|()<>]+)""")
SCRATCH = re.compile(r"/claude-\d+/.*/scratchpad(/|$)")
TEMP = ("/tmp/", "/private/tmp/", "/var/folders/", "/private/var/folders/")
ELAPSED = re.compile(r"(?<= )\d+(?:d\d+h|h\d+m|[smhd])(?=  )")


def one_line(text, limit):
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit - 3] + "..."


def epoch(stamp):
    try:
        return datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()
    except (ValueError, AttributeError, TypeError):
        return None


def clock(stamp):
    """A transcript time as local HH:MM, with the date when it is not today."""
    seconds = epoch(stamp) if isinstance(stamp, str) else stamp
    if seconds is None:
        return "?"
    then = datetime.datetime.fromtimestamp(seconds)
    return then.strftime("%H:%M" if then.date() == datetime.date.today() else "%b %d %H:%M")


def process_table():
    """{pid: (parent pid, start time, command)} of every process, {} where ps cannot run."""
    try:
        out = subprocess.run(["ps", "-axo", "pid=,ppid=,etime=,command="], capture_output=True, text=True,
                             timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return {}
    now, table = time.time(), {}
    for line in out.splitlines():
        parts = line.split(None, 3)
        age = re.match(r"(?:(\d+)-)?(?:(\d+):)?(\d+):(\d+)$", parts[2]) if len(parts) == 4 else None
        if age and parts[0].isdigit() and parts[1].isdigit():
            days, hours, minutes, seconds = (int(x or 0) for x in age.groups())
            table[int(parts[0])] = (int(parts[1]), now - (days * 86400 + hours * 3600 + minutes * 60 + seconds),
                                    parts[3])
    return table


def recorded_starts(session_id, table):
    """The start times in this session's records that still name the process that wrote them."""
    found = []
    for folder in config_dirs():
        for record in glob.glob(os.path.join(glob.escape(folder), "sessions", "*.json")):
            try:
                with open(record, encoding="utf-8") as handle:
                    data = json.load(handle)
                if data["sessionId"] != session_id:
                    continue
                pid, started = int(data["pid"]), float(data["startedAt"]) / 1000
                os.kill(pid, 0)
            except PermissionError:
                pass
            except (OSError, ValueError, KeyError, TypeError):
                continue
            # a pid taken again by another process: that one started long after the record was written
            if pid not in table or table[pid][1] <= started + 60:
                found.append(started)
    return found


def process_started(session_id):
    """When the running process of this session started, or None. Agents and workflows live inside that
    process, so one launched earlier is gone. From the session record (with several, the earliest), else,
    for the session this script runs in, from the claude process above it."""
    table = process_table()
    found = recorded_starts(session_id, table)
    if found:
        return min(found)
    pid = os.getppid() if session_id == os.environ.get("CLAUDE_CODE_SESSION_ID") else 0
    for _ in range(len(table)):
        if pid not in table:
            break
        parent, started, command = table[pid]
        program = command.split()[0]
        if program == "claude" or program.endswith("/claude") or "/claude/versions/" in program:
            return started
        pid = parent
    return None


def split_lost(launched, started):
    """(running, lost): lost was launched before `started` and nothing of the same id runs since."""
    running = [a for a in launched if (epoch(a["since"]) or started) >= started]
    alive = {a["id"] for a in running}
    return running, [a for a in launched if a not in running and a["id"] not in alive]


def refused(result):
    """True for a call that never ran: a hook or the user refused it, or its input was invalid."""
    return result is not None and result.get("error", False)


# The notice of an agent that ended its turn while its own background work runs: it has not reported.
STILL_WAITING = re.compile(r"<task-notification>(?:(?!</task-notification>).)*?"
                           r"is waiting on its own background work</summary>.*?</task-notification>", re.S)


class Session:
    """One transcript's rows, indexed once."""

    def __init__(self, path):
        want = {"user", "assistant", "agents", "calls", "tools"}
        self.rows = [r for r in items(path, want=want) if not r["sidechain"]]
        self.results, self.result_rows = {}, {}
        for i, r in enumerate(self.rows):
            if r["label"].startswith(("RESULT ", "TOOL-RESULT ")) and r.get("tool_use_id"):
                self.results[r["tool_use_id"]], self.result_rows[r["tool_use_id"]] = r, i

    def began(self):
        """When the session's first row was written, or None."""
        return min(filter(None, (epoch(r["time"]) for r in self.rows)), default=None)

    def calls(self, *tools):
        for i, r in enumerate(self.rows):
            if r["group"] == "calls" and r["tool"] in tools:
                yield i, r

    def bash(self):
        for i, r in self.calls("Bash"):
            yield i, r, str((r.get("input") or {}).get("command") or "")

    # --- agents and workflows ---------------------------------------------------------------

    def pending(self):
        reported = {}
        for i, r in enumerate(self.rows):
            if r["group"] != "user":
                continue
            text = STILL_WAITING.sub("", r["text"])
            for rx in (r'<agent-message from="([^"]+)"', r"<task-id>([^<]+)</task-id>",
                       r"<tool-use-id>([^<]+)</tool-use-id>"):
                for found in re.findall(rx, text):
                    reported[found] = i
        launches = []
        for i, r in enumerate(self.rows):
            label, text, uid = r["label"], r["text"], r.get("tool_use_id")
            if label == "AGENT-SPAWN" and (r.get("input") or {}).get("run_in_background") is not False:
                result = self.results.get(uid)
                ids = re.findall(r"agentId: ([A-Za-z0-9]+)", result["text"]) if result else []
                if ids:  # no receipt: refused, so nothing was launched
                    launches.append((i, "agent", ids[0], [uid, *ids], r["input"].get("description"), r["time"]))
            elif label == "RESULT SendMessage" and "resumedAgentId" in text:
                ids = re.findall(r'"resumedAgentId":\s*"([^"]+)"', text)
                launches.append((i, "agent", ids[0] if ids else "resumed", [uid, *ids], "resumed", r["time"]))
            elif label == "TOOL-RESULT Workflow" and "Task ID: " in text:
                ids = re.findall(r"Task ID: ([A-Za-z0-9_-]+)", text)
                if ids:
                    launches.append((i, "workflow", ids[0], ids, None, r["time"]))
        return [{"kind": kind, "id": name, "what": what, "since": since}
                for i, kind, name, keys, what, since in launches
                if not any(reported.get(k, -1) > i for k in keys if k)]

    # --- wakeups and cron -------------------------------------------------------------------

    def wakeups(self):
        stopped = max((i for i, r in self.calls("ScheduleWakeup") if (r.get("input") or {}).get("stop")), default=-1)
        deleted = {str((r.get("input") or {}).get("id")) for _, r in self.calls("CronDelete")
                   if not refused(self.results.get(r["tool_use_id"]))}
        armed = []
        for i, r in self.calls("ScheduleWakeup", "CronCreate"):
            inp, result = r.get("input") or {}, self.results.get(r["tool_use_id"])
            if refused(result) or inp.get("stop"):
                continue
            prompt = str(inp.get("prompt") or "")
            fired = bool(prompt) and any(x["label"] == "META" and x["text"].startswith(prompt[:60])
                                         for x in self.rows[i + 1:])
            why = one_line(inp.get("reason") or prompt, 70)
            if r["tool"] == "ScheduleWakeup":
                start = epoch(r["time"])
                try:
                    delay = min(max(float(inp.get("delaySeconds") or 0), 60), 3600)
                except (TypeError, ValueError):
                    delay = 3600
                due = start + delay if start else None
                if i < stopped or fired or (due and time.time() > due + 120):
                    continue
                armed.append({"kind": "wakeup", "id": None, "due": clock(due), "what": why})
            else:
                found = re.search(r"(?:job|task) ([0-9a-f]{6,})", result["text"] if result else "")
                job = found.group(1) if found else None
                if job in deleted or (inp.get("recurring") is False and fired):
                    continue
                armed.append({"kind": "cron", "id": job, "due": inp.get("cron"), "what": why})
        return armed

    # --- questions, picks, the last list ----------------------------------------------------

    def asked(self):
        """One entry per question that reached the user."""
        out = []
        for i, r in enumerate(self.rows):
            if r["label"] != "ASK":
                continue
            result = self.results.get(r["tool_use_id"])
            text = result["text"] if result else ""
            rejected = "doesn't want to" in text[:120]
            unrecorded = result is None or text.startswith("[Tool call interrupted")
            if not rejected and not unrecorded and (
                    refused(result) or re.match(r"\s*(<tool_use_error>|PreToolUse:\w+ hook error)", text)):
                continue
            questions = [q for q in (r.get("input") or {}).get("questions") or [] if isinstance(q, dict)]
            answers = answers_in(text, [str(q.get("question")) for q in questions])
            for q in questions:
                labels = [str(o.get("label")) for o in q.get("options") or [] if isinstance(o, dict)]
                entry = {"header": str(q.get("header") or one_line(q.get("question"), 30)), "time": r["time"],
                         "row": i, "answered_row": self.result_rows.get(r["tool_use_id"], i), "picked": []}
                answer = answers.get(str(q.get("question")))
                if rejected:
                    entry["state"] = "cancelled"
                elif answer is None:
                    entry["state"] = "no answer recorded"
                else:
                    if q.get("multiSelect"):
                        entry["picked"] = [x for x in labels if f", {x}, " in f", {answer}, "]
                    else:
                        entry["picked"] = [x for x in labels if answer == x or answer.startswith(x + '" ')]
                    entry["state"] = "picked" if entry["picked"] else f'typed: "{one_line(answer, 70)}"'
                out.append(entry)
        return out

    def last_list(self):
        found = None
        for i, r in enumerate(self.rows):
            if r["label"] != "ASSISTANT":
                continue
            numbered, open_items = [], []
            for line in TWO_LINES.sub(r"\1 ", r["text"]).split("\n"):
                m = LIST_ITEM.match(line)
                if m:
                    numbered.append(f"{m[1]}. {m[2]:<11}  {one_line(m[3].replace('`', ''), 100)}")
                m = OPEN_LINE.match(line)
                if m:
                    rest = re.split(r"\s*\b(?:not )?safe to close\b", m[1], flags=re.I)[0]
                    parts = [x.strip(" .*_`") for x in rest.split(";")]
                    open_items = [f"{n}. {one_line(x, 100)}" for n, x in enumerate(filter(None, parts), 1)]
            if open_items or numbered:
                found = {"row": i, "time": r["time"], "items": open_items or numbered}
        return found

    # --- files and repositories -------------------------------------------------------------

    def written(self):
        out = {}
        for _, r in self.calls("Edit", "Write", "NotebookEdit"):
            inp = r.get("input") or {}
            path = inp.get("file_path") or inp.get("notebook_path")
            if path and not refused(self.results.get(r["tool_use_id"])):
                out[os.path.realpath(path)] = path
        return out

    def pull_requests(self):
        out = []
        for _, r, command in self.bash():
            result = self.results.get(r["tool_use_id"])
            if PR_CALL.search(command) and result and not refused(result):
                out += PR_URL.findall(result["text"]) or PR_URL.findall(command)
        return list(dict.fromkeys(out))

    def commit_calls(self):
        out = []
        for _, r, command in self.bash():
            m = COMMIT_CALL.search(command)
            result = self.results.get(r["tool_use_id"])
            if not m or result is None:
                continue
            start, end = epoch(r["time"]), epoch(result["time"])
            if start is not None and end is not None:
                out.append({"command": command, "verb": m[1], "start": start - 2, "end": end + 2,
                            "hashes": COMMIT_HASH.findall(result["text"])})
        return out

    def agents_ran(self):
        return any(r["label"] == "AGENT-SPAWN" and not refused(self.results.get(r["tool_use_id"]))
                   or r["label"] == "TOOL-RESULT Workflow" and "Task ID: " in r["text"] for r in self.rows)

    def agent_texts(self):
        """What agents were told and what they answered: what they changed is in no tool call of this transcript."""
        for r in self.rows:
            inp = r.get("input") or {}
            if r["label"] == "AGENT-SPAWN":
                yield str(inp.get("prompt") or "")
            elif r["label"] == "SENDMSG":
                yield str(inp.get("message") or "")
            elif r["label"] == "RESULT Agent" or (r["group"] == "user" and r["text"].lstrip().startswith(
                    ("<agent-message", "<task-notification>"))):
                yield r["text"]

    def repositories(self):
        dirs = {os.path.dirname(p) for p in self.written()}
        dirs.update(r["cwd"] for r in self.rows if r["cwd"])
        for _, r, command in self.bash():
            for raw in DIR_IN_COMMAND.findall(command):
                path = raw[1:-1] if raw[0] in "\"'" else raw
                path = os.path.expanduser(path.replace("$HOME", "~").replace("${HOME}", "~"))
                if "$" in path or "*" in path or path == "-":
                    continue
                dirs.add(os.path.join(r["cwd"] or "/", path))
        for text in self.agent_texts():
            dirs.update(os.path.expanduser(x.rstrip(".")) for x in PATH_IN_TEXT.findall(text))
        roots, self.skipped = set(), set()
        for d in dirs:
            path = Path(os.path.realpath(d))
            for p in (path, *path.parents):
                if (p / ".git").exists():
                    (self.skipped if SCRATCH.search(str(p)) else roots).add(str(p))
                    break
        return sorted(roots)

    def earlier_outputs(self):
        """This script's earlier outputs that the model still holds: those after the last compaction."""
        compacted = max((i for i, r in enumerate(self.rows) if r["label"] == "COMPACT-SUMMARY"), default=-1)
        out = []
        for i, r, command in self.bash():
            result = self.results.get(r["tool_use_id"])
            if i > compacted and "collect-session-facts" in command and result:
                text = result["text"].lstrip()
                if text.startswith("session facts "):
                    out.append(text)
        return out


def answers_in(text, questions):
    """{question: answer} from the result text of an AskUserQuestion call."""
    marks = sorted((text.find(f'"{q}"="'), q) for q in questions if f'"{q}"="' in text)
    ends = [text.rfind(x) for x in ('". You can now', '". Read the answers')]
    end = max(ends) if max(ends) >= 0 else text.rfind('"')
    out = {}
    for n, (at, q) in enumerate(marks):
        start = at + len(q) + 4
        if n + 1 < len(marks):
            out[q] = text[start:marks[n + 1][0]].rstrip(", ").removesuffix('"')
        else:
            out[q] = text[start:end]
    return out


# --- git ------------------------------------------------------------------------------------

def git_all(jobs):
    """Run the git commands side by side under one time limit. jobs is {key: (root, args)};
    returns {key: (stdout, None) | (None, why)}."""
    running = {}
    for key, (root, args) in jobs.items():
        out, err = tempfile.TemporaryFile(), tempfile.TemporaryFile()
        try:
            proc = subprocess.Popen(["git", "--no-optional-locks", "-C", root, *args],
                                    stdout=out, stderr=err, start_new_session=True)
        except OSError as e:
            proc = e
        running[key] = (proc, out, err)
    deadline = time.monotonic() + GIT_LIMIT_S
    done = {}
    for key, (proc, out, err) in running.items():
        if isinstance(proc, OSError):
            done[key] = (None, f"git did not start: {proc}")
        else:
            try:
                code = proc.wait(timeout=max(0.01, deadline - time.monotonic()))
                out.seek(0)
                err.seek(0)
                if code == 0:
                    done[key] = (out.read().decode("utf-8", "replace"), None)
                else:
                    done[key] = (None, "git failed: " + one_line(err.read().decode("utf-8", "replace"), 100))
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
                done[key] = (None, f"git took over {GIT_LIMIT_S} s")
        out.close()
        err.close()
    return done


def is_own(commit, calls):
    full, authored, committed, subject = commit
    for c in calls:
        if any(full.startswith(h) for h in c["hashes"]):
            return True
        # git commit -q prints no hash: the commit made while the call ran, with the call's own subject.
        if c["start"] <= authored <= c["end"] or c["start"] <= committed <= c["end"]:
            if c["verb"] != "commit" or subject in c["command"] or NO_SUBJECT.search(c["command"]):
                return True
    return False


def touched(path):
    """When the file's content or inode last changed: a rename, chmod or cp -p leaves the modification time."""
    st = os.lstat(path)
    return max(st.st_mtime, st.st_ctime)


def changed_since(path, start, limit=200):
    """True when the file (for a folder, anything in it) changed at or after `start`, or that cannot be told."""
    try:
        if start is None or touched(path) >= start:
            return True
        if os.path.islink(path) or not os.path.isdir(path):
            return False
        seen = 0
        for top, dirs, files in os.walk(path):
            for name in dirs + files:
                seen += 1
                if seen > limit or touched(os.path.join(top, name)) >= start:
                    return True
        return False
    except OSError:  # deleted, or unreadable
        return True


def git_facts(session, not_checked):
    written, calls = session.written(), session.commit_calls()
    roots = session.repositories()
    began = session.began()
    start = None if began is None else began - 2
    jobs = {}
    ahead = ["HEAD", "--not", "--remotes"]
    for root in roots:
        jobs[root, "status"] = (root, ["status", "--porcelain=v1", "-z", "--branch"])
        jobs[root, "log"] = (root, ["log", "--branches", "-n", "300", "--format=%H%x09%at%x09%ct%x09%s", *ahead])
        jobs[root, "head"] = (root, ["rev-list", "-n", "300", *ahead])
        jobs[root, "remote"] = (root, ["remote"])
    done = git_all(jobs)
    repos, commits = [], {}
    for root in roots:
        status, why = done[root, "status"]
        if why:
            not_checked.append(("git", f"{root} ({why})"))
            continue
        records = status.split("\0")
        head = records[0].removeprefix("## ")
        branch = "detached" if head.startswith("HEAD (no branch)") else head.removeprefix("No commits yet on ")
        repo = {"repo": root, "branch": branch.split("...")[0].split(" [")[0], "upstream": "..." in head,
                "uncommitted": [], "other": 0, "other_files": [], "unpushed": [], "maybe": []}
        rest = iter(records[1:])
        for record in rest:
            if not record:
                continue
            state, rel = record[:2], record[3:]
            if "R" in state or "C" in state:
                next(rest, None)
            full = os.path.join(root, rel.rstrip("/"))
            if rel.endswith("/"):
                mine = [p[len(root) + 1:] for p in written if p.startswith(full + "/")]
            else:
                mine = [rel] if full in written else []
            repo["uncommitted"] += mine
            if not mine and changed_since(full, start):
                repo["other_files"].append(rel)
        repo["other"] = len(repo["other_files"])
        repos.append(repo)
        failed = [done[root, k][1] for k in ("log", "head", "remote") if done[root, k][1]]
        if failed and not head.startswith("No commits yet"):
            not_checked.append(("git", f"{root}, commits not pushed ({failed[0]})"))
        elif not failed and done[root, "remote"][0].strip():
            found = []
            for line in done[root, "log"][0].splitlines():
                full, authored, committed, subject = line.split("\t", 3)
                found.append((full, int(authored), int(committed), subject))
            commits[root] = (found, set(done[root, "head"][0].split()))
    listed = set()
    for own in (True, False):  # all of its own first, so none is also listed as maybe its own
        for on_head in (True, False):  # a commit seen from two worktrees goes to the one that has it checked out
            for repo in repos:
                found, head_commits = commits.get(repo["repo"], ([], set()))
                for commit in found:
                    full, _, committed, subject = commit
                    if full in listed or (on_head and full not in head_commits):
                        continue
                    if own and is_own(commit, calls):
                        repo["unpushed"].append(full[:7])
                    elif not own and (start is None or committed >= start):
                        repo["maybe"].append([full[:7], subject])
                    else:
                        continue
                    listed.add(full)
    return [r for r in repos if r["uncommitted"] or r["other"] or r["unpushed"] or r["maybe"]]


# --- running processes ------------------------------------------------------------------------

def start_lister(session_id):
    lister = os.environ.get("SESSION_SHELLS_LISTER") or str(HERE / "list-session-background-shells.sh")
    if not session_id:
        return "no session id"
    out = tempfile.TemporaryFile()
    try:
        return subprocess.Popen([lister, "--session", session_id, "--full"], stdout=out,
                                stderr=subprocess.DEVNULL, start_new_session=True), out
    except OSError as e:
        return f"the shell lister did not start: {e.strerror}"


def finish_lister(started, not_checked):
    if isinstance(started, str):
        not_checked.append(("running", f"running ({started})"))
        return []
    proc, out = started
    try:
        code = proc.wait(timeout=LISTER_LIMIT_S)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()
        not_checked.append(("running", f"running (the shell lister took over {LISTER_LIMIT_S} s)"))
        return []
    out.seek(0)
    text = out.read().decode("utf-8", "replace")
    if code != 0:
        not_checked.append(("running", f"running (the shell lister exited {code})"))
    return parse_blocks(text)


# A Claude Code session opens local ports for its own sandbox: that makes no server of the command that runs it.
CLAUDE_SESSION = re.compile(r"(?:\S*/)?claude(?:\s|$)")


def parse_blocks(text):
    """The lister's blocks: a header line per process tree, its children and notes indented."""
    row = re.compile(r"^(?:(orphan|monitor|inherited) )?(\d+)\s+(\S+)\s+(.*?)(?:\s{2}LISTEN (.*))?$")
    blocks = []
    for line in text.splitlines():
        if line.startswith("    "):
            if not blocks:
                continue
            child, note = row.match(line.strip()), re.search(r"started by session (\S+)", line)
            if note:
                blocks[-1]["from"] = note[1]
            elif child:
                blocks[-1]["children"].append(child[2])
                if not CLAUDE_SESSION.match(child[4]):
                    blocks[-1]["listen"] += (child[5] or "").split()
                blocks[-1]["commands"].append(child[4])
            continue
        m = row.match(line)
        if m:
            blocks.append({"kind": m[1] or "shell", "pid": m[2], "elapsed": short_elapsed(m[3]), "command": m[4],
                           "listen": (m[5] or "").split(), "children": [], "commands": [m[4]], "from": None})
        elif line.strip():
            blocks.append({"kind": "shell", "pid": "?", "elapsed": "?", "command": line.strip(), "listen": [],
                           "children": [], "commands": [line.strip()], "from": None})
    return blocks


def short_elapsed(etime):
    """ps etime [[dd-]hh:]mm:ss as 38m, 2h05m, 1d03h."""
    m = re.match(r"(?:(\d+)-)?(?:(\d+):)?(\d+):(\d+)$", etime)
    if not m:
        return etime
    days, hours, minutes, seconds = (int(x or 0) for x in m.groups())
    if days:
        return f"{days}d{hours:02d}h"
    if hours:
        return f"{hours}h{minutes:02d}m"
    return f"{minutes}m" if minutes else f"{seconds}s"


# --- rendering ------------------------------------------------------------------------------

def running_lines(blocks):
    lines = []
    for b in blocks:
        kids = b["children"]
        pids = " ".join([b["pid"], *kids])
        with_kids = f" ({'child' if len(kids) == 1 else 'children'} {', '.join(kids)})" if kids else ""
        listen = f"  LISTEN {' '.join(dict.fromkeys(b['listen']))}" if b["listen"] else ""
        kind = "inherited shell" if b["kind"] == "inherited" else b["kind"]
        lines.append(f"  {kind} {b['pid']}{with_kids} {b['elapsed']}  {one_line(b['command'], 80)}{listen}")
        form = next((m for c in b["commands"] for m in [re.search(r"decision-wait\s+(\S+?)\.html\b", c)] if m), None)
        stop = f"kill {pids}, then run this again." + (" Children outlive the shell, so name every pid." if kids else "")
        ports = list(dict.fromkeys(x.rsplit(":", 1)[-1] for x in b["listen"]))
        if ports:  # "gone" from the list is not enough: a child that redirected its output is not listed
            checks = " and ".join(f"`lsof -nP -iTCP:{p} -sTCP:LISTEN`" for p in ports)
            stop += f" Still alive after 2 s: kill -KILL. Then {checks} must print nothing: a process or port that survives is a blocker."
        if b["kind"] == "inherited":
            hint = f"started by session {b['from']} before this one was forked from it: leave it running."
        elif form:
            hint = f"decision form server: the user's answers go to {form[1]}.answers.json. Do not stop it while the form is theirs."
        elif b["kind"] == "monitor":
            hint = f"stop: TaskStop by its task id; with no id in the conversation, {stop}"
        elif b["kind"] == "orphan":
            hint = f"its shell is gone. stop: {stop}"
        else:
            hint = f"stop: {stop}"
        lines.append("    " + hint)
    return lines


def render_bodies(facts):
    """{section: its printed lines}; an empty list is a section with nothing in it."""
    out = {}
    if "running" in facts:
        out["running"] = running_lines(facts["running"])
    if "agents" in facts:
        out["agents"] = [f"  {a['kind']} {a['id']}" + (f"  ({one_line(a['what'], 60)})" if a["what"] else "")
                         + f"  since {clock(a['since'])}" for a in facts["agents"]]
        if out["agents"]:
            out["agents"].append("    not reported: wait for the notice, or TaskStop it if its result is not needed.")
        out["agents"] += [f"  {a['kind']} {a['id']}" + (f"  ({one_line(a['what'], 60)})" if a["what"] else "")
                          + f"  since {clock(a['since'])}  lost when the session restarted: start it again if its"
                          " result is needed." for a in facts.get("lost", [])]
        out["agents"] += [f"  {a['kind']} {a['id']}" + (f"  ({one_line(a['what'], 60)})" if a["what"] else "")
                          + f"  since {clock(a['since'])}  not checked whether it still runs."
                          for a in facts.get("unsure", [])]
    if "wakeups" in facts:
        out["wakeups"] = [f"  {w['kind']}" + (f" {w['id']}" if w["id"] else "") + f"  {w['due']}  {w['what']}"
                          for w in facts["wakeups"]]
        kinds = {w["kind"] for w in facts["wakeups"]}
        if "wakeup" in kinds:
            out["wakeups"].append("    cancel a wakeup: ScheduleWakeup with stop: true.")
        if "cron" in kinds:
            out["wakeups"].append("    cancel a cron job: CronDelete with its id (CronList shows what is still armed).")
    if "git" in facts:
        out["git"] = []
        for r in facts["git"]:
            parts = []
            if r["uncommitted"]:
                shown, more = r["uncommitted"][:10], len(r["uncommitted"]) - 10
                parts.append("uncommitted, yours: " + ", ".join(shown) + (f" (+{more} more)" if more > 0 else ""))
            if r["unpushed"]:
                n = len(r["unpushed"])
                parts.append(f"{n} commit{'s' if n > 1 else ''} of yours not pushed: {', '.join(r['unpushed'])}"
                             + ("" if r["upstream"] else " (no upstream)"))
            out["git"].append(f"  {r['repo']}  {r['branch']}" + (f"  {' | '.join(parts)}" if parts else ""))
            if r["other"]:
                n, shown = r["other"], r["other_files"][:10]
                out["git"].append(f"    {n} other changed file{'s' if n > 1 else ''}, not written with Edit or Write here,"
                                  " maybe another session's: " + ", ".join(shown)
                                  + (f" (+{n - 10} more)" if n > 10 else ""))
            if r["maybe"]:
                n = len(r["maybe"])
                out["git"].append(f"    {n} commit{'s' if n > 1 else ''} not pushed, made since this session began by no"
                                  " git call seen here, maybe another session's: "
                                  + "; ".join(f"{h} {one_line(subject, 50)}" for h, subject in r["maybe"][:10])
                                  + (f" (+{n - 10} more)" if n > 10 else ""))
        if any(r["other"] or r["maybe"] for r in facts["git"]):
            out["git"].append("    \"maybe another session's\": yours only if this conversation shows that you, a subagent or"
                              " a script of yours made it. Else it is left alone: not listed, not committed, not pushed, and it"
                              " does not stop the verdict.")
    if "questions" in facts:
        older = len(facts["questions"]) - 10
        out["questions"] = [f"  {clock(q['time'])} \"{q['header']}\"  {q['state']}" for q in facts["questions"][-10:]]
        if older > 0:
            out["questions"].insert(0, f"  {older} older not shown (--only questions --json has them)")
    if "picks" in facts:
        out["picks"] = [f"  {clock(q['time'])} \"{q['header']}\"  -> " + one_line(
            ", ".join(re.sub(r"\s*\(Recommended\)", "", x) for x in q["picked"]), 100) for q in facts["picks"]]
    for name in ("list", "notes", "prs"):
        if name not in facts:
            continue
        value = facts[name]
        if name == "list":
            out[name] = [f"last list, {clock(value['time'])}:", *("  " + x for x in value["items"][:15])] if value else []
        else:
            label = "notes written: " if name == "notes" else "PRs: "
            shown, more = value[-8:], len(value) - 8
            out[name] = [label + ", ".join(shown) + (f" (+{more} more)" if more > 0 else "")] if value else []
    return {k: ([HEADERS[k], *v] if v and k in HEADERS else v) for k, v in out.items()}


def earlier_state(outputs):
    """{section: lines} as the earlier outputs left it, and the last one's time."""
    state, when = {}, None
    by_header = {v: k for k, v in HEADERS.items()}
    by_name = {NAMES.get(s, s): s for s in SECTIONS}
    for text in outputs:
        head = re.match(r"session facts (.*?) \(", text)
        when = head[1] if head else when
        current = None
        for line in text.split("\n")[1:]:
            if line.startswith("  ") and current:
                state[current].append(line)
                continue
            current = None
            if line in by_header or line.startswith("last list, "):
                current = by_header.get(line, "list")
                state[current] = [line]
            elif line.startswith("notes written: "):
                state["notes"] = [line]
            elif line.startswith("PRs: "):
                state["prs"] = [line]
            elif line.startswith("none: "):
                state.update({by_name[x]: [] for x in line[6:].split(", ") if x in by_name})
            elif line.startswith("close check:"):
                break
    return state, when


def close_check(facts, not_checked):
    """The sections that keep the session from being safe to close."""
    because = []
    if any(b["kind"] != "inherited" for b in facts.get("running", [])):
        because.append("running")
    because += [s for s in ("agents", "wakeups") if facts.get(s)]
    if any(r["uncommitted"] or r["unpushed"] for r in facts.get("git", [])):
        because.append("git")
    if any(r["other"] or r["maybe"] for r in facts.get("git", [])):
        because.append("changes that may be yours")
    if not_checked:
        because.append("not everything was checked")
    return because


def public(block):
    """A running block without the command lines only the hints read."""
    return {k: v for k, v in block.items() if k != "commands"}


def find_transcript(session_id):
    """The working folder's own project (or a parent's: the shell may have moved down) is opened by name first:
    a sandbox can refuse to list the projects folder and still open a file in it."""
    folders = dict.fromkeys([*config_dirs(), os.path.expanduser("~/.claude")])
    here = Path.cwd()
    for folder in (here, *here.parents):
        slug = re.sub(r"[^A-Za-z0-9]", "-", str(folder))
        found = [p for cfg in folders for p in [f"{cfg}/projects/{slug}/{session_id}.jsonl"] if os.path.isfile(p)]
        if found:
            break
    else:
        found = [p for cfg in folders for p in glob.glob(f"{cfg}/projects/*/{session_id}.jsonl")]
    return max(found, key=os.path.getmtime) if found else None


def main():
    started = time.monotonic()
    ap = argparse.ArgumentParser(usage=__doc__.split("\n\n")[0].removeprefix("usage: "), add_help=False,
                                 allow_abbrev=False)
    ap.add_argument("-h", "--help", action="store_true")
    ap.add_argument("--session")
    ap.add_argument("--transcript")
    ap.add_argument("--changed", action="store_true")
    ap.add_argument("--only")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--exact-for-close", action="store_true")
    ap.add_argument("--pending-lines", action="store_true")
    a = ap.parse_args()
    if a.help:
        print(__doc__.strip())
        return 0

    wanted = list(SECTIONS)
    if a.only:
        wanted = [x.strip().lower() for x in a.only.split(",") if x.strip()]
        unknown = [x for x in wanted if x not in SECTIONS]
        if unknown or not wanted:
            ap.error(f"--only takes {', '.join(NAMES.get(s, s) for s in SECTIONS)}")
    if a.exact_for_close:
        wanted = ["running", "git"]

    session_id, transcript = a.session, a.transcript
    if not a.pending_lines:
        if not session_id and transcript:
            session_id = Path(transcript).stem
        session_id = session_id or os.environ.get("CLAUDE_CODE_SESSION_ID")
    if not session_id and not transcript:
        # nothing to check, and a silent exit 0 would read as "nothing pending"
        ap.error("give --session ID or --transcript PATH")

    not_checked, facts = [], {}
    lister = start_lister(session_id) if "running" in wanted and (session_id or not a.pending_lines) else None

    session, why = None, None
    needed = [s for s in wanted if s in TRANSCRIPT_SECTIONS]
    if needed or a.changed:
        path = transcript or find_transcript(session_id)
        if not path:
            why = f"no transcript of session {session_id} found"
        else:
            try:
                session = Session(path)
                if not session.rows:
                    session, why = None, f"{path} holds no transcript entries"
            except Exception as e:  # any shape the reader cannot take
                why = f"{path}: {type(e).__name__}"
    if needed and session is None:
        not_checked.append(("transcript", f"transcript ({why}), so not: {', '.join(NAMES.get(s, s) for s in needed)}"))

    if session:
        collect = {
            "agents": session.pending,
            "wakeups": session.wakeups,
            "git": lambda: git_facts(session, not_checked),
            "notes": lambda: [p for p in session.written().values()
                              if p.endswith(".md") and not p.startswith(TEMP) and os.path.exists(p)],
            "prs": session.pull_requests,
            "list": functools.cache(session.last_list),
        }
        asked = functools.cache(session.asked)
        if {"questions", "picks"} & set(wanted):
            def questions():
                return [q for n, q in enumerate(asked()) if q["state"] != "picked"
                        and not any(x["header"] == q["header"] and x["row"] > q["row"] for x in asked()[n + 1:])]

            def picks():
                since = (collect["list"]() or {}).get("row", -1)
                out = [{**q, "picked": [x for x in q["picked"] if not NOT_A_PICK.match(x)]}
                       for q in asked() if q["answered_row"] > since]
                return [q for q in out if q["picked"]][-8:]

            collect.update(questions=questions, picks=picks)
        for name in needed:
            try:
                facts[name] = collect[name]()
            except Exception as e:
                not_checked.append((name, f"{NAMES.get(name, name)} ({type(e).__name__}: {e})"))
        if getattr(session, "skipped", None):
            facts["skipped"] = sorted(session.skipped)
        if facts.get("agents"):
            born = process_started(session_id or Path(path).stem)
            if born is None:
                facts["unsure"], facts["agents"] = facts["agents"], []
                not_checked.append(("agents", "agents (nothing says when this session's process started, so "
                                              f"{len(facts['unsure'])} unreported may be lost)"))
            else:
                facts["agents"], lost = split_lost(facts["agents"], born)
                if lost:
                    facts["lost"] = lost
    if lister is not None:
        facts["running"] = finish_lister(lister, not_checked)

    if a.pending_lines:
        for x in facts.get("agents", []) + facts.get("unsure", []):  # who blocks on this errs toward blocking
            print(f"{x['kind']} {x['id']} has not reported")
        if facts.get("running"):
            print("shell of this session is still running")
        for _, text in not_checked:
            print("not checked: " + text, file=sys.stderr)
        return 0
    if a.exact_for_close:
        out = {"uncommitted": [{"repo": r["repo"], "files": r["uncommitted"]} for r in facts.get("git", [])
                               if r["uncommitted"]],
               "unpushed": [{"repo": r["repo"], "commits": r["unpushed"]} for r in facts.get("git", [])
                            if r["unpushed"]],
               "running": [public(b) for b in facts.get("running", []) if b["kind"] != "inherited"]}
        if not_checked:
            out["not_checked"] = [text for _, text in not_checked]
        print(json.dumps(out, ensure_ascii=False))
        return 0
    because = close_check(facts, not_checked)
    whole = all(s in wanted for s in CLOSE_SECTIONS)
    if a.json:
        out = {**facts, "not_checked": [text for _, text in not_checked]}
        if "running" in out:
            out["running"] = [public(b) for b in out["running"]]
        if whole:
            out["close_check"] = {"clear": not because, "because": because}
        print(json.dumps(out, ensure_ascii=False))
        return 0

    bodies = render_bodies(facts)
    unchanged, since = [], None
    if a.changed and session:
        state, since = earlier_state(session.earlier_outputs())
        same = lambda lines: [ELAPSED.sub("", x) for x in lines]
        unchanged = [s for s in SECTIONS if s in bodies and s in state and same(bodies[s]) == same(state[s])]
    lines = [f"session facts {clock(time.time())} ({time.monotonic() - started:.1f} s)"]
    if unchanged:
        lines.append(f"unchanged since {since}: {', '.join(NAMES.get(s, s) for s in unchanged)}")
    empty = []
    for s in SECTIONS:
        if s in bodies and s not in unchanged:
            if bodies[s]:
                lines += bodies[s]
            else:
                empty.append(NAMES.get(s, s))
    if empty:
        lines.append("none: " + ", ".join(empty))
    if facts.get("skipped"):
        lines.append("skipped, under a session scratchpad: " + ", ".join(facts["skipped"]))
    lines += ["not checked: " + text for _, text in not_checked]
    if "git" in facts and session.agents_ran():
        lines.append(AGENTS_RAN)
    if whole:
        lines.append("close check: " + (f"not clear ({', '.join(because)})" if because else "clear"))
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
