#!/usr/bin/env python3
"""Run collect-session-facts.py against built transcripts and temporary repositories, with a stubbed shell lister."""

import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "collect-session-facts.py"
WRAPPER = SCRIPT.with_name("session-pending-work.sh")
GIT = shutil.which("git")


def stamp(seconds=None):
    when = datetime.datetime.fromtimestamp(seconds or time.time(), datetime.timezone.utc)
    return when.strftime("%Y-%m-%dT%H:%M:%S.000Z")


class Transcript:
    """Rows of one built session, written out before each run."""

    def __init__(self, path, cwd):
        self.path, self.cwd, self.rows, self.n = path, cwd, [], 0

    def row(self, kind, content, at=None, **extra):
        self.rows.append({"type": kind, "isSidechain": False, "timestamp": stamp(at), "cwd": str(self.cwd),
                          "sessionId": "s1", **extra, "message": {"role": kind, "content": content}})

    def prompt(self, text):
        self.row("user", [{"type": "text", "text": text}], origin={"kind": "human"})

    def say(self, text):
        self.row("assistant", [{"type": "text", "text": text}])

    def call(self, tool, inp, result=None, error=False, at=None, done=None):
        self.n += 1
        uid = f"toolu_{self.n}"
        self.row("assistant", [{"type": "tool_use", "id": uid, "name": tool, "input": inp}], at=at)
        if result is not None:
            block = {"type": "tool_result", "tool_use_id": uid, "content": result}
            if error:
                block["is_error"] = True
            self.row("user", [block], at=done or at)
        return uid

    def spawn(self, agent, at=None, **inp):
        return self.call("Agent", {"description": "read things", "prompt": "do it", **inp},
                         f"Async agent launched successfully.\nagentId: {agent} (internal ID)", at=at)

    def notify(self, agent, uid):
        self.row("user", f"<task-notification>\n<task-id>{agent}</task-id>\n<tool-use-id>{uid}</tool-use-id>\n"
                         "<status>completed</status>\n</task-notification>", origin={"kind": "task-notification"})

    def ask(self, header, labels, answer=None, rejected=False, result=None, multi=False):
        question = f"{header}: which?"
        inp = {"questions": [{"question": question, "header": header, "multiSelect": multi,
                              "options": [{"label": x} for x in labels]}]}
        error = False
        if rejected:
            result, error = "The user doesn't want to proceed with this tool use. The tool use was rejected.", True
        elif answer is not None:
            result = f'Your questions have been answered: "{question}"="{answer}". You can now continue with these answers in mind.'
        elif result is not None:
            error = True
        self.call("AskUserQuestion", inp, result, error=error)

    def write(self):
        self.path.write_text("".join(json.dumps(r) + "\n" for r in self.rows))
        return self.path


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(os.path.realpath(tempfile.mkdtemp()))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.t = Transcript(self.tmp / "s1.jsonl", self.tmp)
        self.env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_SESSION_ID" and not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null", GIT_AUTHOR_NAME="t",
                        GIT_AUTHOR_EMAIL="t@example.com", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com")
        self.lister("exit 0")
        # the built session's process: running, and older than every row a test stamps "now"
        self.records((self.process(), time.time() - 5))
        self.t.prompt("start")  # the session begins here: a transcript with no row at all is not checked

    def process(self):
        """A process of this test's own, started now: a session's process for a record to name."""
        running = subprocess.Popen(["sleep", "60"])
        self.addCleanup(running.wait)
        self.addCleanup(running.kill)
        return running.pid

    def records(self, *records):
        """The session records of a temporary config dir: (pid, startedAt in seconds or None) each, or raw text."""
        cfg = self.tmp / "cfg"
        (cfg / "projects").mkdir(parents=True, exist_ok=True)
        shutil.rmtree(cfg / "sessions", ignore_errors=True)
        (cfg / "sessions").mkdir()
        self.env.update(CLAUDE_CONFIG_DIR=str(cfg), HOME=str(self.tmp))
        for n, record in enumerate(records):
            if not isinstance(record, str):
                pid, started = record
                record = json.dumps({"pid": pid, "sessionId": "s1",
                                     **({} if started is None else {"startedAt": int(started * 1000)})})
            (cfg / "sessions" / f"{n}.json").write_text(record)

    def lister(self, body):
        path = self.tmp / "lister"
        path.write_text(f"#!/bin/zsh\n{body}\n")
        path.chmod(0o755)
        self.env["SESSION_SHELLS_LISTER"] = str(path)

    def run_script(self, *args, transcript=True, write=True, cwd=None):
        if write:
            self.t.write()
        extra = ["--transcript", str(self.t.path)] if transcript else []
        done = subprocess.run([sys.executable, str(SCRIPT), *extra, *args], env=self.env, capture_output=True, text=True,
                              timeout=30, cwd=cwd)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def facts(self, *args):
        return json.loads(self.run_script("--json", *args))

    def section(self, out, header):
        lines = out.split("\n")
        start = next((n for n, x in enumerate(lines) if x.startswith(header)), None)
        if start is None:
            return ""
        end = start + 1
        while end < len(lines) and lines[end].startswith("  "):
            end += 1
        return "\n".join(lines[start:end])

    # --- git helpers ------------------------------------------------------------------------

    def git(self, repo, *args, at=None):
        env = dict(self.env)
        if at:
            env.update(GIT_AUTHOR_DATE=f"@{int(at)} +0000", GIT_COMMITTER_DATE=f"@{int(at)} +0000")
        return subprocess.run([GIT, "-C", str(repo), *args], env=env, check=True, capture_output=True,
                              text=True).stdout.strip()

    def repo(self, name="shop", remote=True):
        repo = self.tmp / name
        self.git(self.tmp, "init", "-q", "-b", "main", str(repo))
        (repo / "cart.js").write_text("a\n")
        self.git(repo, "add", ".")
        self.git(repo, "commit", "-qm", "start the shop", at=time.time() - 9000)
        if remote:
            bare = self.tmp / f"{name}.git"
            self.git(self.tmp, "init", "-q", "--bare", str(bare))
            self.git(repo, "remote", "add", "origin", str(bare))
            self.git(repo, "push", "-qu", "origin", "main")
        return repo

    def edit(self, path, text="b\n"):
        path.write_text(text)
        self.t.call("Edit", {"file_path": str(path), "old_string": "a", "new_string": "b"}, "ok")

    def commit(self, repo, subject, quiet=True, mine=True):
        (repo / f"{subject.replace(' ', '-')}.txt").write_text(subject)
        self.git(repo, "add", ".")
        self.git(repo, "commit", "-qm", subject)
        short = self.git(repo, "rev-parse", "--short", "HEAD")
        if mine:
            self.t.call("Bash", {"command": f'git -C {repo} commit {"-q " if quiet else ""}-m "{subject}"'},
                        "" if quiet else f"[main {short}] {subject}\n 1 file changed")
        return short


class GitTests(Case):
    def test_own_and_stranger_dirty_files(self):
        repo = self.repo()
        self.edit(repo / "cart.js")
        (repo / "notes.txt").write_text("someone else")
        git = self.facts()["git"]
        self.assertEqual((git[0]["uncommitted"], git[0]["other"]), (["cart.js"], 1))
        out = self.run_script()
        self.assertIn("uncommitted, yours: cart.js\n", out)
        self.assertIn("1 other changed file, not written with Edit or Write here, maybe another session's: notes.txt",
                      out)
        self.assertIn("close check: not clear (git, changes that may be yours)", out)

    def test_dirt_from_before_the_session_is_clear(self):
        repo = self.repo()
        (repo / "notes.txt").write_text("someone else")
        (repo / "old").mkdir()
        (repo / "old" / "draft.txt").write_text("someone else")
        for path in (repo / "notes.txt", repo / "old" / "draft.txt", repo / "old"):
            os.utime(path, (time.time() - 9000,) * 2)
        # no call can set a file's inode time back, so the session of this test begins after the files were made
        self.t.rows[0]["timestamp"] = stamp(time.time() + 10)
        self.t.call("Bash", {"command": f"cd {repo} && ls"}, "cart.js", at=time.time() + 10)
        out = self.run_script()
        self.assertNotIn("notes.txt", out)
        self.assertIn("close check: clear", out)

    def test_an_older_file_moved_or_marked_runnable_here_is_to_be_judged(self):
        """git mv, chmod and cp -p leave the modification time as it was."""
        repo = self.repo()
        for name in ("old.txt", "tool.sh"):
            (repo / name).write_text(name)
        self.git(repo, "add", ".")
        self.git(repo, "commit", "-qm", "two more", at=time.time() - 9000)
        self.git(repo, "push", "-q")
        for name in ("old.txt", "tool.sh", "cart.js"):
            os.utime(repo / name, (time.time() - 9000,) * 2)
        self.t.call("Bash", {"command": f"cd {repo} && git mv old.txt new.txt && chmod +x tool.sh && cp -p cart.js b.js"}, "")
        self.git(repo, "mv", "old.txt", "new.txt")
        (repo / "tool.sh").chmod(0o755)
        shutil.copy2(repo / "cart.js", repo / "b.js")
        self.git(repo, "add", "b.js")
        out = self.run_script()
        self.assertIn("maybe another session's: b.js, new.txt, tool.sh", out)
        self.assertIn("close check: not clear (changes that may be yours)", out)

    def test_a_repository_an_agent_brief_or_report_names_is_checked(self):
        brief, sent, told, returned = (self.repo(x) for x in ("brief", "sent", "told", "returned"))
        for repo in (brief, sent, told, returned):
            (repo / f"{repo.name}-new.txt").write_text("x")
        uid = self.t.spawn("a1", prompt=f"Change {brief}/cart.js, then report.")
        self.t.notify("a1", uid)
        self.t.call("SendMessage", {"to": "a1", "message": f"also look in `{sent}`"}, '{"success":true}')
        self.t.row("user", f'<agent-message from="a1">\nI wrote a file in {told}.\n</agent-message>',
                   origin={"kind": "peer"})
        self.t.call("Agent", {"description": "look", "prompt": "look", "run_in_background": False},
                    f"Done. See {returned}/cart.js:3")
        out = self.run_script()
        for name in ("brief", "sent", "told", "returned"):
            self.assertIn(f"maybe another session's: {name}-new.txt", out)

    def test_agents_that_ran_are_said_and_leave_the_check_clear(self):
        line = "agents ran; folders their briefs do not name are not checked"
        self.assertNotIn(line, self.run_script())
        self.t.call("Agent", {"description": "d", "prompt": "p"},
                                        "PreToolUse:Agent hook error: BLOCKED", error=True)
        self.assertNotIn(line, self.run_script())
        self.t.notify("a1", self.t.spawn("a1"))
        out = self.run_script()
        self.assertIn(line + "\nclose check: clear", out)

    def test_a_row_judged_another_sessions_is_said_not_to_stop_the_verdict(self):
        repo = self.repo()
        self.t.call("Bash", {"command": f"cd {repo} && ls"}, "cart.js")
        (repo / "gen.txt").write_text("x")
        self.assertIn("not listed, not committed, not pushed, and it does not stop the verdict", self.run_script())

    def test_a_file_written_through_bash_is_to_be_judged(self):
        repo = self.repo()
        self.t.call("Bash", {"command": f"cd {repo} && print x > gen.txt"}, "")
        (repo / "gen.txt").write_text("x")
        (repo / "cart.js").unlink()
        out = self.run_script()
        self.assertIn("maybe another session's: cart.js, gen.txt", out)
        self.assertIn("yours only if this conversation shows", out)
        self.assertIn("close check: not clear (changes that may be yours)", out)

    def test_unpushed_commit_no_git_call_made_is_to_be_judged(self):
        """A subagent's, a wrapper script's or a `-m "$VAR"` commit: nothing in the transcript names it."""
        for label, command in (("no commit call", "cd {} && ./release.zsh"),
                               ("message in a variable", 'git -C {} commit -q -m "$MSG"')):
            repo = self.repo(label.replace(" ", "-"))
            self.t.call("Bash", {"command": command.format(repo)}, "", at=time.time() - 60, done=time.time() - 50)
            short = self.commit(repo, "make the release", mine=False)
            out = self.run_script()
            self.assertIn(f"maybe another session's: {short} make the release", out, label)
            self.assertNotIn("of yours not pushed", out, label)
            self.assertIn("close check: not clear (changes that may be yours)", out, label)
            self.git(repo, "push", "-q")
            self.assertIn("close check: clear", self.run_script(), label)

    def test_an_empty_transcript_is_not_checked(self):
        self.t.rows = []
        out = self.run_script()
        self.assertIn("not checked: transcript (", out)
        self.assertIn("close check: not clear (not everything was checked)", out)

    def test_file_written_in_a_new_folder(self):
        repo = self.repo()
        (repo / "docs").mkdir()
        self.edit(repo / "docs" / "plan.md")
        self.assertEqual(self.facts()["git"][0]["uncommitted"], ["docs/plan.md"])

    def test_edited_then_reverted_is_not_listed(self):
        repo = self.repo()
        self.edit(repo / "cart.js")
        (repo / "cart.js").write_text("a\n")
        out = self.run_script()
        self.assertNotIn("cart.js", out)
        self.assertIn("close check: clear", out)

    def test_refused_edit_is_not_yours(self):
        repo = self.repo()
        self.t.call("Edit", {"file_path": str(repo / "cart.js")}, "PreToolUse:Edit hook error: no", error=True)
        self.t.call("Bash", {"command": f"cd {repo} && git status"}, " M cart.js")
        (repo / "cart.js").write_text("someone else\n")
        git = self.facts()["git"][0]
        self.assertEqual((git["uncommitted"], git["other"]), ([], 1))

    def test_quiet_commit_not_pushed_and_stranger_commit(self):
        repo = self.repo()
        mine = self.commit(repo, "add the discount")
        theirs = self.commit(repo, "another session commit", mine=False)
        out = self.run_script()
        self.assertIn(f"1 commit of yours not pushed: {mine}\n", out)
        self.assertIn(f"maybe another session's: {theirs} another session commit", out)
        self.assertIn("close check: not clear (git, changes that may be yours)", out)
        self.git(repo, "push", "-q")
        self.assertIn("close check: clear", self.run_script())

    def test_commit_hash_printed_by_the_result(self):
        repo = self.repo()
        short = self.commit(repo, "add the discount", quiet=False)
        self.assertEqual(self.facts()["git"][0]["unpushed"], [short])

    def test_no_upstream(self):
        repo = self.repo()
        self.git(repo, "switch", "-qc", "feature")
        short = self.commit(repo, "add the discount")
        self.assertIn(f"1 commit of yours not pushed: {short} (no upstream)", self.run_script())

    def test_branch_with_no_upstream_already_on_the_remote(self):
        repo = self.repo()
        self.git(repo, "switch", "-qc", "feature")
        self.commit(repo, "add the discount")
        self.git(repo, "push", "-q", "origin", "feature:main")
        self.assertIn("close check: clear", self.run_script())

    def test_no_remote_has_nothing_to_push(self):
        repo = self.repo(remote=False)
        self.commit(repo, "add the discount")
        self.assertIn("close check: clear", self.run_script())

    def test_detached_worktree(self):
        repo = self.repo()
        tree = self.tmp / "tree"
        self.git(repo, "worktree", "add", "-q", "--detach", str(tree))
        short = self.commit(tree, "try the sliding window")
        self.edit(tree / "cart.js")
        git = {g["repo"]: g for g in self.facts()["git"]}
        self.assertEqual(git[str(tree)]["branch"], "detached")
        self.assertEqual(git[str(tree)]["unpushed"], [short])
        self.assertEqual(git[str(tree)]["uncommitted"], ["cart.js"])
        self.assertNotIn(str(repo), git)

    def test_a_scratchpad_repository_is_skipped_and_said_so(self):
        (self.tmp / "claude-1" / "s" / "scratchpad").mkdir(parents=True)
        repo = self.repo("claude-1/s/scratchpad/trial")
        self.edit(repo / "cart.js")
        out = self.run_script()
        self.assertIn(f"skipped, under a session scratchpad: {repo}\n", out)
        self.assertNotIn("uncommitted", out)
        self.assertIn("close check: clear", out)
        self.assertEqual(self.facts()["skipped"], [str(repo)])

    def test_slow_git_is_not_checked(self):
        repo, slow = self.repo(), self.repo("big")
        self.edit(repo / "cart.js")
        self.t.call("Bash", {"command": f"git -C {slow} log"}, "x")
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir()
        (bin_dir / "git").write_text(f'#!/bin/zsh\n[[ "$*" == *"-C {slow} "* ]] && sleep 20\nexec {GIT} "$@"\n')
        (bin_dir / "git").chmod(0o755)
        self.env["PATH"] = f"{bin_dir}:{self.env['PATH']}"
        start = time.monotonic()
        out = self.run_script()
        self.assertLess(time.monotonic() - start, 6)
        self.assertIn(f"not checked: {slow} (git took over 1.5 s)", out)
        self.assertIn("uncommitted, yours: cart.js", out)
        self.assertIn("close check: not clear (git, not everything was checked)", out)


class QuestionTests(Case):
    def test_states(self):
        self.t.ask("Retries", ["Three tries", "None"], answer="Three tries")
        self.t.ask("Tax rounding", ["Up", "Down"], rejected=True)
        self.t.ask("Cache time", ["An hour", "A day"], answer="what does stale mean here")
        self.t.ask("Refused", ["a", "b"], result="PreToolUse:AskUserQuestion hook error: not now")
        self.t.ask("Invalid", ["a", "b"], result="<tool_use_error>InputValidationError: no previews</tool_use_error>")
        out = self.run_script()
        asked = self.section(out, "questions with no pick:")
        self.assertIn('"Tax rounding"  cancelled', asked)
        self.assertIn('"Cache time"  typed: "what does stale mean here"', asked)
        for absent in ("Retries", "Refused", "Invalid"):
            self.assertNotIn(absent, asked)
        self.assertIn('"Retries"  -> Three tries', self.section(out, "picked since the last list:"))

    def test_typed_then_asked_again(self):
        self.t.ask("Cache time", ["An hour", "A day"], answer="explain")
        self.t.ask("Cache time", ["An hour", "A day"], answer="An hour (Recommended)")
        self.t.ask("Cache time", ["An hour", "A day"], answer="An hour")
        self.assertIn("questions", [x for line in self.run_script().split("\n") if line.startswith("none: ")
                                    for x in line[6:].split(", ")])

    def test_two_questions_in_one_call_with_multiselect(self):
        inp = {"questions": [
            {"question": 'Which "names"?', "header": "Names", "multiSelect": True,
             "options": [{"label": "Cart"}, {"label": "Order"}, {"label": "Stop here"}]},
            {"question": "When?", "header": "When", "options": [{"label": "Now"}, {"label": "Leave it"}]}]}
        self.t.call("AskUserQuestion", inp, 'The user answered: "Which "names"?"="Cart, Order", "When?"="Leave it". '
                                            "Read the answers carefully.")
        out = self.run_script()
        picked = self.section(out, "picked since the last list:")
        self.assertIn('"Names"  -> Cart, Order', picked)
        self.assertNotIn("Leave it", picked)

    def test_open_items_on_their_own_line(self):
        self.t.say("**Done:** the rename.\n\n**Open items:** the API key; the paging plan.")
        listed = self.section(self.run_script(), "last list, ")
        self.assertIn("  1. the API key\n  2. the paging plan", listed)

    def test_list_replaced_by_a_newer_open_line(self):
        self.t.ask("Early", ["a", "b"], answer="a")
        self.t.say("**Outstanding: 2**\n\n1. `Not started` Rename the cart module\n    - next\n2. `Blocked    ` The key")
        out = self.run_script()
        self.assertIn("  1. Not started  Rename the cart module", self.section(out, "last list, "))
        self.assertNotIn("Early", self.section(out, "picked since the last list:"))
        self.t.say("Done: the rename. Open: the API key; the paging plan. Safe to close, written down in TODO.md.")
        self.t.ask("Late", ["a", "b"], answer="b")
        out = self.run_script()
        listed = self.section(out, "last list, ")
        self.assertIn("  1. the API key\n  2. the paging plan", listed)
        self.assertNotIn("Rename", listed)
        self.assertNotIn("Safe", listed)
        self.assertIn('"Late"  -> b', out)


class BackgroundTests(Case):
    def test_agent_pending_then_reported_twice(self):
        uid = self.t.spawn("a1")
        self.assertIn("agent a1", self.section(self.run_script(), "agents:"))
        self.t.row("user", '<agent-message from="a1">\n[Subagent hand-back] done')
        self.t.notify("a1", uid)
        self.t.spawn("a2")
        out = self.section(self.run_script(), "agents:")
        self.assertNotIn("a1", out)
        self.assertIn("a2", out)

    def test_an_agent_waiting_on_its_own_background_work_has_not_reported(self):
        uid = self.t.spawn("a1")
        done = self.t.spawn("a2")
        self.t.row("user", f"<task-notification>\n<task-id>a1</task-id>\n<tool-use-id>{uid}</tool-use-id>\n"
                           "<status>completed</status>\n<summary>Agent \"read things\" is waiting on its own "
                           "background work</summary>\n</task-notification>\n"
                           f"<task-notification>\n<task-id>a2</task-id>\n<tool-use-id>{done}</tool-use-id>\n"
                           "<status>completed</status>\n</task-notification>", origin={"kind": "task-notification"})
        out = self.section(self.run_script(), "agents:")
        self.assertIn("agent a1", out)
        self.assertNotIn("a2", out)
        self.t.notify("a1", uid)
        self.assertNotIn("agent a1", self.run_script())

    def agent_ids(self, *args):
        facts = self.facts("--session", "s1", *args)
        return {key: [a["id"] for a in facts.get(key, [])] for key in ("agents", "lost", "unsure")}, facts

    def test_an_agent_from_before_the_process_started_is_lost_not_running(self):
        self.t.spawn("a1", at=time.time() - 3600)
        self.t.spawn("a2", at=time.time() + 30)
        self.records((self.process(), time.time()))
        ids, facts = self.agent_ids()
        self.assertEqual(ids, {"agents": ["a2"], "lost": ["a1"], "unsure": []})
        self.assertEqual(facts["not_checked"], [], "a normal live run is fully checked")
        self.assertIn("lost when the session restarted", self.section(self.run_script("--session", "s1"), "agents:"))

    def test_with_no_usable_record_an_agent_is_not_checked(self):
        self.t.spawn("a1", at=time.time() - 3600)
        gone = 2 ** 22 + 1
        stale = (self.process(), time.time() - 86400)  # its pid now names a process started long after the record
        for label, records in (("no record", ()), ("unreadable", ("{",)), ("no startedAt", ((os.getpid(), None),)),
                               ("dead pid", ((gone, time.time()),)), ("pid reused", (stale,))):
            self.records(*records)
            ids, facts = self.agent_ids()
            self.assertEqual(ids, {"agents": [], "lost": [], "unsure": ["a1"]}, label)
            self.assertTrue(any(why.startswith("agents (") for why in facts["not_checked"]), label)
        out = self.run_script("--session", "s1")
        self.assertIn("agent a1", self.section(out, "agents:"))
        self.assertIn("close check: not clear (not everything was checked)", out)
        wrapper = subprocess.run([str(WRAPPER), "--session", "s1", "--transcript", str(self.t.path)], env=self.env,
                                 capture_output=True, text=True, timeout=30)
        self.assertEqual((wrapper.returncode, wrapper.stdout), (0, "agent a1 has not reported\n"),
                         "the hook stays careful")

    def test_a_stale_record_does_not_win_over_the_live_one(self):
        self.t.spawn("a1", at=time.time() - 3600)
        self.records((self.process(), time.time() - 86400), (self.process(), time.time()))
        self.assertEqual(self.agent_ids()[0], {"agents": [], "lost": ["a1"], "unsure": []})

    def test_the_claude_process_above_stands_in_for_a_missing_record(self):
        """No record, but the script runs under the session's own process: an agent launched in its life runs."""
        self.records()
        os.symlink("/bin/sh", self.tmp / "claude")
        self.env["CLAUDE_CODE_SESSION_ID"] = "s1"
        self.t.spawn("a1", at=time.time() - 3600)
        self.t.spawn("a2", at=time.time() + 30)
        self.t.write()
        done = subprocess.run([str(self.tmp / "claude"), "-c", '"$0" "$@"; exit $?', sys.executable, str(SCRIPT),
                               "--transcript", str(self.t.path), "--session", "s1", "--json"],
                              env=self.env, capture_output=True, text=True, timeout=30)
        facts = json.loads(done.stdout)
        self.assertEqual([a["id"] for a in facts["agents"]], ["a2"], done.stdout)
        self.assertEqual([a["id"] for a in facts["lost"]], ["a1"])
        self.assertEqual(facts["not_checked"], [])

    def test_refused_and_foreground_spawns_are_not_pending(self):
        self.t.call("Agent", {"description": "x", "prompt": "y"}, "PreToolUse:Agent hook error: name a model",
                    error=True)
        self.t.spawn("a3", run_in_background=False)
        self.assertEqual(self.facts()["agents"], [])

    def test_workflow(self):
        self.t.call("Workflow", {"name": "x"}, "Workflow started. Task ID: wf1")
        self.assertIn("workflow wf1", self.run_script())

    def test_wakeups_and_cron(self):
        old = time.time() - 4000
        self.t.call("ScheduleWakeup", {"delaySeconds": 600, "prompt": "check the build", "reason": "build"},
                    "Next wakeup scheduled", at=old)
        self.assertEqual(self.facts()["wakeups"], [], "a wakeup whose time passed")
        self.t.call("ScheduleWakeup", {"delaySeconds": 600, "prompt": "check again", "reason": "second"}, "ok")
        self.assertEqual([w["what"] for w in self.facts()["wakeups"]], ["second"])
        self.t.row("user", "check again", isMeta=True)
        self.assertEqual(self.facts()["wakeups"], [], "a wakeup that fired")
        self.t.call("CronCreate", {"cron": "*/25 * * * *", "prompt": "heartbeat"}, "Scheduled recurring job 35db1276 (x).")
        out = self.run_script()
        self.assertIn("cron 35db1276  */25 * * * *  heartbeat", out)
        self.assertIn("close check: not clear (wakeups)", out)
        self.t.call("CronDelete", {"id": "35db1276"}, "Cancelled")
        self.assertEqual(self.facts()["wakeups"], [])
        self.t.call("ScheduleWakeup", {"delaySeconds": 600, "prompt": "p", "reason": "third"}, "ok")
        self.t.call("ScheduleWakeup", {"stop": True}, "Loop stopped")
        self.assertEqual(self.facts()["wakeups"], [])

    def test_running_blocks_and_their_hints(self):
        self.lister("""print -r -- "4711  38:12  python3 -m http.server 8737"
print -r -- "    4712  38:11  Python -m http.server 8737  LISTEN 127.0.0.1:8737"
print -r -- "monitor 4800  01:02:03  tail -f build.log"
print -r -- "orphan 4900  2-03:00:00  sleep 600"
print -r -- "5000  00:30  project-lifecycle decision-wait /x/form.html --json  LISTEN 127.0.0.1:5"
print -r -- "inherited 5100  10:00  sleep 900"
print -r -- "    started by session abc-123 before this one was forked from it; leave it running if that session is still open\"""")
        out = self.run_script()
        self.assertIn("shell 4711 (child 4712) 38m  python3 -m http.server 8737  LISTEN 127.0.0.1:8737", out)
        self.assertIn("stop: kill 4711 4712, then run this again. Children outlive the shell", out)
        guard = ("Still alive after 2 s: kill -KILL. Then `lsof -nP -iTCP:{} -sTCP:LISTEN` must print nothing: a process"
                 " or port that survives is a blocker.")
        lines = out.split("\n")
        self.assertIn(guard.format(8737), lines[lines.index(next(x for x in lines if "shell 4711" in x)) + 1])
        self.assertNotIn("kill -KILL", lines[lines.index(next(x for x in lines if "orphan 4900" in x)) + 1])
        self.assertIn("monitor 4800 1h02m", out)
        self.assertIn("stop: TaskStop by its task id", out)
        self.assertIn("orphan 4900 2d03h", out)
        self.assertIn("answers go to /x/form.answers.json", out)
        self.assertIn("started by session abc-123 before this one was forked from it: leave it running.", out)
        self.assertIn("close check: not clear (running)", out)

    def test_inherited_shell_alone_is_clear(self):
        self.lister('print -r -- "inherited 5100  10:00  sleep 900"')
        self.assertIn("close check: clear", self.run_script())

    def test_failing_lister_is_not_checked(self):
        self.lister("exit 3")
        out = self.run_script()
        self.assertIn("not checked: running (the shell lister exited 3)", out)
        self.assertIn("close check: not clear (not everything was checked)", out)

    def test_notes_and_pull_requests(self):
        """A note in a temporary folder is not listed. TEMP is replaced, since a checkout may itself be under /tmp."""
        kept, scratch = self.tmp / "work" / "plan.md", self.tmp / "temp" / "draft.md"
        for note in (kept, scratch):
            note.parent.mkdir()
            note.write_text("x")
            self.t.call("Write", {"file_path": str(note)}, "ok")
        self.t.call("Bash", {"command": "gh pr create --fill"}, "https://github.com/o/r/pull/7")
        self.t.call("Bash", {"command": "gh pr view 9"}, "https://github.com/o/r/pull/9")
        load = ("import importlib.util, sys; spec = importlib.util.spec_from_file_location('facts', sys.argv[1]); "
                "m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); m.TEMP = (sys.argv[2],); "
                "sys.argv[1:3] = []; sys.exit(m.main())")
        done = subprocess.run([sys.executable, "-c", load, str(SCRIPT), f"{scratch.parent}/", "--transcript",
                               str(self.t.write()), "--json"], env=self.env, capture_output=True, text=True, timeout=30)
        facts = json.loads(done.stdout)
        self.assertEqual(facts["prs"], ["https://github.com/o/r/pull/7"])
        self.assertEqual(facts["notes"], [str(kept)])


class ModeTests(Case):
    def output(self, *args):
        """Run, then record the call and its output in the transcript, as the Bash tool would."""
        out = self.run_script(*args)
        self.t.call("Bash", {"command": f'"$AGENTS_SHARED/scripts/collect-session-facts.py" {" ".join(args)}'}, out)
        return out

    def test_changed_with_nothing_git_and_everything(self):
        repo = self.repo()
        self.t.ask("Cache time", ["An hour", "A day"], answer="explain")
        self.lister('print -r -- "4711  00:10  sleep 600"')
        first = self.output("--changed")
        self.assertNotIn("unchanged since", first)
        self.assertIn('"Cache time"', first)
        self.lister('print -r -- "4711  59:00  sleep 600"')
        same = self.output("--changed")
        self.assertIn("unchanged since", same)
        for name in ("running", "git", "questions"):
            self.assertIn(name, same.split("\n")[1])
        self.assertNotIn("sleep 600", same)
        self.assertNotIn("Cache time", same)
        self.assertIn("close check: not clear (running)", same)
        self.edit(repo / "cart.js")
        git = self.output("--changed")
        self.assertIn("uncommitted, yours: cart.js", git)
        self.assertNotIn("Cache time", git)
        again = self.output("--changed")
        self.assertNotIn("cart.js", again)
        self.lister("exit 0")
        self.git(repo, "checkout", "-q", "--", "cart.js")
        self.t.ask("Cache time", ["An hour", "A day"], answer="An hour")
        all_changed = self.output("--changed")
        self.assertIn("none: running, ", all_changed)
        self.assertIn("git", all_changed.split("none: ")[1].split("\n")[0])
        self.assertIn('"Cache time"  -> An hour', all_changed)

    def test_changed_prints_all_after_a_compaction(self):
        self.t.ask("Cache time", ["An hour", "A day"], answer="explain")
        self.output()
        self.t.row("user", "This session is being continued from a previous conversation.", isCompactSummary=True)
        out = self.output("--changed")
        self.assertNotIn("unchanged since", out)
        self.assertIn('"Cache time"', out)

    def test_only(self):
        out = self.run_script("--only", "agents,PRs")
        self.assertEqual(out.split("\n")[1:], ["none: agents, PRs", ""])

    def test_exact_for_close(self):
        repo = self.repo()
        self.edit(repo / "cart.js")
        self.lister('print -r -- "4711  00:10  sleep 600"')
        out = json.loads(self.run_script("--exact-for-close"))
        self.assertEqual(sorted(out), ["running", "uncommitted", "unpushed"])
        self.assertEqual(out["uncommitted"], [{"repo": str(repo), "files": ["cart.js"]}])
        self.assertEqual(out["running"][0]["pid"], "4711")

    def test_unreadable_transcript(self):
        self.t.path.write_bytes(b"\xff\xfe\x00garbage")
        out = self.run_script(write=False)
        self.assertIn("not checked: transcript (", out)
        self.assertIn("agents, wakeups, git", out)
        self.assertIn("close check: not clear (not everything was checked)", out)
        self.assertNotIn("none: agents", out)

    def test_bad_arguments(self):
        for args in (["--only", "nope"], ["--what"], []):
            done = subprocess.run([sys.executable, str(SCRIPT), *args], env=self.env, capture_output=True, text=True)
            self.assertEqual(done.returncode, 2, args)

    def test_session_from_the_environment(self):
        (self.tmp / "cfg" / "projects" / "p").mkdir(parents=True)
        self.t.path = self.tmp / "cfg" / "projects" / "p" / "s9.jsonl"
        self.t.spawn("a9")
        self.env.update(CLAUDE_CODE_SESSION_ID="s9", CLAUDE_CONFIG_DIR=str(self.tmp / "cfg"), HOME=str(self.tmp))
        self.assertIn("agent a9", self.run_script(transcript=False))

    def test_the_working_folder_names_the_transcript_where_listing_finds_nothing(self):
        """A sandbox can refuse to list ~/.claude/projects and still open a file in it."""
        work = self.tmp / "my.work" / "sub"
        work.mkdir(parents=True)
        projects = self.tmp / "cfg" / "projects"
        folder = projects / re.sub(r"[^A-Za-z0-9]", "-", str(work.parent))
        folder.mkdir(parents=True)
        self.t.path = folder / "s9.jsonl"
        self.t.spawn("a9")
        self.t.write()
        self.env.update(CLAUDE_CODE_SESSION_ID="s9", CLAUDE_CONFIG_DIR=str(self.tmp / "cfg"), HOME=str(self.tmp))
        projects.chmod(0o311)
        self.addCleanup(projects.chmod, 0o755)
        self.assertIn("agent a9", self.run_script(transcript=False, write=False, cwd=work))

    def test_pending_work_wrapper(self):
        self.t.spawn("a1")
        self.lister('print -r -- "4711  00:10  sleep 600"')

        def wrapper(*args):
            done = subprocess.run([str(WRAPPER), *args], env=self.env, capture_output=True, text=True, timeout=30)
            return done.returncode, done.stdout

        args = ("--session", "s1", "--transcript", str(self.t.write()))
        self.assertEqual(wrapper(*args), (0, "agent a1 has not reported\nshell of this session is still running\n"))
        self.lister("exit 0")
        self.assertEqual(wrapper("--session", "s1", "--transcript", str(self.tmp / "gone.jsonl")), (0, ""))
        self.assertEqual(wrapper()[0], 2)

    def test_742_spawns_under_two_seconds(self):
        for n in range(742):
            uid = self.t.spawn(f"a{n}")
            self.t.notify(f"a{n}", uid)
        self.t.write()
        start = time.monotonic()
        out = self.run_script(write=False)
        self.assertLess(time.monotonic() - start, 2)
        self.assertIn("close check: clear", out)


if __name__ == "__main__":
    unittest.main()
