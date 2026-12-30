#!/usr/bin/env python3
# DESC: Run orchestrated-run.py against temporary repos, stubbed session facts and made-up transcripts
"""Every case uses its own temporary config, guard, marker and state folders, so nothing of this
machine's sessions or runs is read or written. Cases that need the progress page are skipped, and
said to be, where project-lifecycle is not installed."""

import datetime
import glob
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(ROOT, "claude", "skills", "orchestrate-a-run", "orchestrated-run.py")
ME = "aaaaaaaa-0000-4000-8000-000000000001"
EARLIER = "bbbbbbbb-0000-4000-8000-000000000002"
SECTION = "# A project\n\n## Orchestrated runs\n\nTasks: TASKS.md.\n"
BARE_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"
LIFECYCLE = shutil.which("project-lifecycle")
needs_page = unittest.skipUnless(LIFECYCLE, "project-lifecycle is not installed")


def load():
    spec = importlib.util.spec_from_file_location("orchestrated_run", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def stamp(offset=0):
    when = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=offset)
    return when.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def tag(command="orchestrate-a-run", args=""):
    return (f"<command-message>{command}</command-message>\n<command-name>/{command}</command-name>\n"
            f"<command-args>{args}</command-args>")


class Case(unittest.TestCase):
    section = SECTION

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="orchestrated-run-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for name in ("repo", "cfg/projects/-p", "cfg/sessions", "guard", "markers", "state"):
            os.makedirs(self.at(name))
        self.repo = self.at("repo")
        self.git("init", "-q")
        if self.section:
            self.put("repo/CLAUDE.md", self.section)
        self.put("repo/TASKS.md", "- one\n- two\n")
        self.git("add", ".")
        self.git("commit", "-qm", "init")
        self.put("facts-stub", "#!/bin/sh\ncat \"$FACTS_FILE\"\n", mode=0o755)
        self.facts()
        self.env = {
            **os.environ,
            "CLAUDE_CONFIG_DIR": self.at("cfg"), "SUBAGENT_GUARD_DIR": self.at("guard"),
            "RUN_MARKERS_DIR": self.at("markers"), "XDG_STATE_HOME": self.at("state"),
            "ORCHESTRATE_FACTS": self.at("facts-stub"), "FACTS_FILE": self.at("facts.json"),
            "RUN_POWER_CHECK": "/usr/bin/true", "CLAUDE_CODE_SESSION_ID": ME,
            "CLAUDE_SUBAGENT_GUARD_BYPASS": "",
        }

    # --- helpers ---

    def at(self, *parts):
        return os.path.join(self.tmp, *parts)

    def put(self, name, text, mode=None):
        path = self.at(name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        if mode:
            os.chmod(path, mode)
        return path

    def get(self, name):
        with open(self.at(name), encoding="utf-8") as handle:
            return handle.read()

    def git(self, *args):
        return subprocess.run(["git", "-C", self.repo, "-c", "user.name=t", "-c", "user.email=t@example.com",
                               *args], capture_output=True, text=True, check=True).stdout

    def facts(self, agents=(), running=(), not_checked=(), lost=()):
        self.put("facts.json", json.dumps({"agents": list(agents), "running": list(running),
                                           "not_checked": list(not_checked), "lost": list(lost)}))

    def said(self, content, offset=-60, session=ME, meta=False):
        row = {"type": "user", "uuid": f"u{offset}", "timestamp": stamp(offset), "sessionId": session,
               "cwd": self.repo, "message": {"role": "user", "content": content}}
        if meta:
            row["isMeta"] = True
        with open(self.at("cfg/projects/-p", f"{session}.jsonl"), "a", encoding="utf-8") as handle:
            handle.write(json.dumps(row) + "\n")

    def run_it(self, *args, env=None, root=None):
        return subprocess.run([sys.executable, SCRIPT, args[0], "--root", root or self.repo, *args[1:]],
                              capture_output=True, text=True, env={**self.env, **(env or {})})

    def ok(self, *args, **kwargs):
        done = self.run_it(*args, **kwargs)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done.stdout

    def set_up(self, *extra, **kwargs):
        if not os.path.exists(self.at("cfg/projects/-p", f"{ME}.jsonl")):
            self.said(tag())
        return self.ok("setup", "--title", "Ship the reader", "--item", "one=build the CSV reader",
                       "--item", "two=write the export page", *extra, **kwargs)

    def tick(self, **kwargs):
        return self.ok("tick", **kwargs).rstrip("\n")

    def tree(self):
        """Every file under the temporary folder, outside git's own, with its content."""
        out = {}
        for folder, dirs, files in os.walk(self.tmp):
            dirs[:] = [d for d in dirs if d != ".git"]
            for name in files:
                path = os.path.join(folder, name)
                with open(path, "rb") as handle:
                    out[path] = handle.read()
        if os.path.exists(self.at("repo/.git/info/exclude")):
            with open(self.at("repo/.git/info/exclude"), "rb") as handle:
                out["exclude"] = handle.read()
        return out

    def agent(self, ident="a1", what="review the parser", since=-840, quiet=None):
        """An unreported agent; quiet seconds since its transcript was last written, when given."""
        if quiet is not None:
            path = self.put(f"cfg/projects/-p/{ME}/subagents/agent-{ident}.jsonl", "{}\n")
            os.utime(path, (time.time() - quiet, time.time() - quiet))
        return {"kind": "agent", "id": ident, "what": what, "since": stamp(since)}

    def shell(self, command="npm test", elapsed="3m", pid="4711", kind="shell", listen=()):
        return {"kind": kind, "pid": pid, "elapsed": elapsed, "command": command, "listen": list(listen),
                "children": [], "from": None}


class Portable(unittest.TestCase):
    @unittest.skipUnless(os.path.exists("/usr/bin/python3"), "no /usr/bin/python3")
    def test_both_scripts_compile_with_the_system_python(self):
        for script in (SCRIPT, os.path.join(ROOT, "scripts", "collect-session-facts.py")):
            done = subprocess.run(["/usr/bin/python3", "-c",
                                   "import sys; compile(open(sys.argv[1]).read(), sys.argv[1], 'exec')", script],
                                  capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)


class Setup(Case):
    @needs_page
    def test_clean_repo_gets_every_piece_of_state(self):
        out = self.set_up()
        for name in ("session-log.md", "complaints.md", "run.json", "run-active", "decisions",
                     "briefs/parts/common.md", "briefs/parts/build.md", "live-progress/ship-the-reader.html",
                     "live-progress/ship-the-reader.progress.json"):
            self.assertTrue(os.path.exists(self.at("repo/.private", name)), name)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertFalse(os.path.exists(self.at("repo/ws")))
        self.assertEqual(self.get("repo/.private/run-active").splitlines()[0], f"session={ME}")
        items = json.loads(self.get("repo/.private/live-progress/ship-the-reader.progress.json"))["items"]
        self.assertEqual([i["label"] for i in items], ["build the CSV reader", "write the export page"])
        brief = self.get("repo/.private/briefs/parts/common.md")
        self.assertIn(f"{self.repo}/CLAUDE.md", brief)
        self.assertNotIn("<project>", brief)
        self.assertNotIn("<state", brief)
        self.assertNotIn("```", brief)
        self.assertIn("serve: project-lifecycle progress-serve --until-finished", out)
        self.assertIn('"7,32,57 * * * *"', out)
        self.assertIn("Load no skill.", out)
        self.assertIn(f"tick --root {self.repo}", out)
        self.assertIn("filled in each brief, never in this file: <role> <task>", out)
        for item in items:
            self.assertEqual((item["stall_after"], item["stale_after"]), (7200, 7200), item)

    @needs_page
    def test_twice_changes_nothing(self):
        self.set_up("--worktree", "feature/reader")
        before = self.tree()
        out = self.set_up("--worktree", "feature/reader")
        self.assertEqual(self.tree(), before)
        self.assertNotRegex(out, r"(?m)^made")
        self.assertRegex(out, r"(?m)^kept   worktree: ")

    def test_no_section_needs_the_user(self):
        os.remove(self.at("repo/CLAUDE.md"))
        self.said(tag())
        before = self.tree()
        done = self.run_it("setup", "--title", "Ship it")
        self.assertEqual(done.returncode, 3)
        self.assertIn("NEEDS  section", done.stdout)
        self.assertNotIn("NEEDS  guard", done.stdout)
        self.assertEqual(self.tree(), before)

    def test_both_needs_are_told_at_once_and_nothing_is_written(self):
        os.remove(self.at("repo/CLAUDE.md"))
        self.said("run the tasks")
        before = self.tree()
        done = self.run_it("setup", "--title", "Ship it")
        self.assertEqual(done.returncode, 3)
        self.assertIn("NEEDS  section", done.stdout)
        self.assertIn("NEEDS  guard", done.stdout)
        self.assertEqual(self.tree(), before)

    def test_a_section_kept_in_a_rules_file_counts(self):
        os.remove(self.at("repo/CLAUDE.md"))
        self.put("repo/.claude/rules/runs.md", "# Orchestrated runs\n\nTasks: TASKS.md.\n")
        out = self.set_up(env={"PATH": BARE_PATH})
        self.assertIn(".claude/rules/runs.md", out)

    def test_without_project_lifecycle_progress_is_a_list(self):
        out = self.set_up(env={"PATH": BARE_PATH})
        self.assertIn("project-lifecycle is not installed", out)
        self.assertIn("- [ ] one: build the CSV reader", self.get("repo/.private/progress.md"))
        self.assertNotIn("serve:", out)
        status = self.ok("status", env={"PATH": BARE_PATH})
        self.assertIn("Next: build the CSV reader", status)
        self.assertIn("Done: 0 of 2 tasks.", status)

    def test_a_new_run_needs_a_title(self):
        self.said(tag())
        before = self.tree()
        done = self.run_it("setup")
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertEqual(self.tree(), before)

    def test_another_live_sessions_marker_is_never_taken(self):
        self.said(tag())
        marker = self.put("repo/.private/run-active", f"session={EARLIER}\n2026-12-29\n")
        self.put("cfg/sessions/1.json", json.dumps({"pid": os.getpid(), "sessionId": EARLIER}))
        for extra in ((), ("--resume",)):
            done = self.run_it("setup", "--title", "Ship it", *extra)
            self.assertEqual(done.returncode, 3)
            self.assertIn(EARLIER, done.stdout)
        with open(marker, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), f"session={EARLIER}\n2026-12-29\n")

    def test_a_dead_sessions_marker_is_rewritten(self):
        self.put("repo/.private/run-active", f"session={EARLIER}\n2026-12-29\n")
        out = self.set_up("--resume", env={"PATH": BARE_PATH})
        self.assertIn(f"(was session {EARLIER})", out)
        self.assertEqual(self.get("repo/.private/run-active").splitlines()[0], f"session={ME}")

    def test_brief_slots_filled_once_are_told_from_those_filled_per_brief(self):
        out = self.set_up(env={"PATH": BARE_PATH})
        line = next(x for x in out.splitlines() if "common.md" in x)
        once, _, each = line.partition("filled in each brief, never in this file: ")
        for slot in ("<role>", "<task>", "<id>", "<piece>"):
            self.assertIn(slot, each)
            self.assertNotIn(slot, once)
        self.assertIn("fill once, before the first brief: ", once)
        self.assertIn("<standards>", once)
        build = next(x for x in out.splitlines() if "build.md" in x)
        once, _, each = build.partition("filled in each brief, never in this file: ")
        self.assertIn("<paths>", each)
        self.assertIn("<the project's gate command>", once)

    def old_project_marker(self):
        """A marker as the earlier text wrote it: no session= line, the session is the file's name."""
        run_dir = self.at("record/projects/demo/runs/r1")
        os.makedirs(run_dir)
        return run_dir, self.put("markers/" + EARLIER, f"project=demo\nrun={run_dir}\n")

    def test_a_live_holders_old_project_marker_is_never_taken(self):
        _, marker = self.old_project_marker()
        self.put("cfg/sessions/1.json", json.dumps({"pid": os.getpid(), "sessionId": EARLIER}))
        self.said(tag(args="resume demo"))
        done = self.run_it("setup", "--project", "demo", "--resume", "--title", "Demo", env={"PATH": BARE_PATH})
        self.assertEqual(done.returncode, 3, done.stdout + done.stderr)
        self.assertIn(EARLIER, done.stdout)
        self.assertTrue(os.path.exists(marker))
        self.assertFalse(os.path.exists(self.at("markers", ME)))

    def test_a_dead_holders_old_project_marker_carries_its_approval(self):
        run_dir, marker = self.old_project_marker()
        self.put(f"guard/sessions/{EARLIER}.asked", "")
        self.said("resume the demo run")
        out = self.ok("setup", "--project", "demo", "--resume", "--title", "Demo", env={"PATH": BARE_PATH})
        self.assertIn(f"approved in {EARLIER}", out)
        self.assertIn(f"run={run_dir}", self.get(f"markers/{ME}"))
        self.assertFalse(os.path.exists(marker))

    def dead_run(self):
        self.set_up(env={"PATH": BARE_PATH})
        self.put("repo/.private/run-active", f"session={EARLIER}\n2026-12-20\n")

    def test_a_new_title_over_a_dead_sessions_run_asks(self):
        self.dead_run()
        before = self.tree()
        done = self.run_it("setup", "--title", "Brand new run", "--item", "n1=new task", env={"PATH": BARE_PATH})
        self.assertEqual(done.returncode, 3, done.stdout + done.stderr)
        self.assertIn('NEEDS  run: ', done.stdout)
        self.assertIn('"Ship the reader"', done.stdout)
        self.assertIn("--resume", done.stdout)
        self.assertIn("close", done.stdout)
        self.assertEqual(self.tree(), before)
        self.ok("setup", "--resume", env={"PATH": BARE_PATH})

    def test_resume_lists_worktrees_and_agents_that_did_not_report(self):
        self.set_up("--worktree", "feature/reader", env={"PATH": BARE_PATH})
        self.facts(lost=[self.agent("a1", "build the reader", -7200)], agents=[self.agent("a2", "review it", quiet=5)],
                   running=[self.shell()])
        out = self.ok("setup", "--resume", env={"PATH": BARE_PATH})
        self.assertRegex(out, r'(?m)^lost   agent "build the reader"')
        self.assertRegex(out, r'(?m)^found  agent "review it"')
        self.assertRegex(out, r"(?m)^found  command 4711")
        self.assertRegex(out, r"(?m)^found  worktree: .*feature-reader-worktree")

    def test_resume_in_a_new_session_lists_the_dead_ones_agents_as_lost(self):
        self.dead_run()
        self.facts(agents=[self.agent("a1", "build the reader", -7200)])
        out = self.ok("setup", "--resume", "--approve-spawns", "session", env={"PATH": BARE_PATH})
        self.assertRegex(out, r'(?m)^lost   agent "build the reader"')

    def test_the_sections_limits_are_read(self):
        self.put("repo/CLAUDE.md", SECTION + "\n**Machine limits:** A command is stuck after `30` minutes, a "
                                             "silent agent after `10`.\n\n## Other\n")
        self.set_up(env={"PATH": BARE_PATH})
        limits = json.loads(self.get("repo/.private/run.json"))["limits"]
        self.assertEqual(limits, {"command_minutes": 30, "agent_silence_minutes": 10})

    def test_a_folder_without_git_is_set_up(self):
        shutil.rmtree(self.at("repo/.git"))
        out = self.set_up(env={"PATH": BARE_PATH})
        self.assertIn("not a git repository", out)

    def test_a_project_run_keeps_its_own_marker(self):
        run_dir = self.at("record/projects/demo/runs/r1")
        out = self.set_up("--project", "demo", "--run-dir", run_dir, env={"PATH": BARE_PATH})
        marker = self.get(f"markers/{ME}")
        self.assertIn("project=demo", marker)
        self.assertIn(f"run={run_dir}", marker)
        self.assertTrue(os.path.exists(os.path.join(run_dir, "session-log.md")))
        self.assertFalse(os.path.exists(self.at("repo/.private/run-active")))
        self.assertTrue(os.path.exists(self.at("repo/.private/briefs/parts/common.md")))
        self.assertIn(f"{run_dir}/session-log.md", out)
        self.assertTrue(self.tick().startswith("stalled:"))
        # A later session takes the run folder from the old marker and removes it.
        later = "cccccccc-0000-4000-8000-000000000003"
        self.said(tag(args="resume demo"), session=later)
        self.ok("setup", "--project", "demo", "--resume", "--session", later, env={"PATH": BARE_PATH})
        self.assertIn(f"run={run_dir}", self.get(f"markers/{later}"))
        self.assertFalse(os.path.exists(self.at("markers", ME)))


    def test_a_project_runs_marker_keeps_its_lines_after_a_close(self):
        run_dir = self.at("record/projects/demo/runs/r1")
        self.set_up("--project", "demo", "--run-dir", run_dir, env={"PATH": BARE_PATH})
        self.ok("close", env={"PATH": BARE_PATH})
        self.ok("setup", "--resume", env={"PATH": BARE_PATH})
        marker = self.get(f"markers/{ME}")
        self.assertIn("project=demo", marker)
        self.assertIn(f"run={run_dir}", marker)
        self.assertNotIn("closed=", marker)

    def test_another_run_of_the_project_is_left_alone(self):
        other = self.put("markers/" + EARLIER, f"session={EARLIER}\n2026-12-29\nproject=demo\nrun=/elsewhere/r0\n")
        self.put("cfg/sessions/1.json", json.dumps({"pid": os.getpid(), "sessionId": EARLIER}))
        self.set_up("--project", "demo", "--run-dir", self.at("record/r1"), env={"PATH": BARE_PATH})
        self.assertTrue(os.path.exists(other))


class Guard(Case):
    def mark(self, session=ME):
        return self.at("guard/sessions", f"{session}.asked")

    def attempt(self, *extra, env=None):
        return self.run_it("setup", "--title", "Ship it", *extra, env={"PATH": BARE_PATH, **(env or {})})

    def test_the_typed_command_approves(self):
        self.said(tag(args="the open units"))
        done = self.attempt()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("you typed /orchestrate-a-run", done.stdout)
        self.assertTrue(os.path.exists(self.mark()))

    def test_a_message_that_opens_with_the_command_approves(self):
        self.said("/orchestrate-a-run work through TASKS.md")
        self.assertEqual(self.attempt().returncode, 0)
        self.assertTrue(os.path.exists(self.mark()))

    def test_every_other_mention_asks(self):
        for n, text in enumerate(("Please do not start this with /orchestrate-a-run",
                                  "Does it work with /orchestrate-a-run?",
                                  "Work through TASKS.md. Be thorough. /orchestrate-a-run")):
            self.said(text, offset=-50 + n)
            done = self.attempt()
            self.assertEqual(done.returncode, 3, text + done.stdout)
            self.assertIn("NEEDS  guard", done.stdout)
        self.assertFalse(os.path.exists(self.mark()))

    def test_a_question_naming_the_command_does_not(self):
        self.said("Why did /orchestrate-a-run stop?")
        done = self.attempt()
        self.assertEqual(done.returncode, 3, done.stdout)
        self.assertIn("NEEDS  guard", done.stdout)
        self.assertFalse(os.path.exists(self.mark()))

    def test_only_the_latest_typed_prompt_is_read(self):
        self.said(tag(), offset=-600)
        self.said("leave the run for now", offset=-60)
        self.said("Heartbeat: /orchestrate-a-run", offset=-30, meta=True)
        self.assertEqual(self.attempt().returncode, 3)

    def test_an_earlier_sessions_approval_of_this_run_counts_on_resume_only(self):
        self.said("resume it")
        self.put("repo/.private/run-active", f"session={EARLIER}\n2026-12-29\n")
        self.put(f"guard/sessions/{EARLIER}.asked", "")
        self.assertEqual(self.attempt().returncode, 3)
        done = self.attempt("--resume")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertTrue(os.path.exists(self.mark()))

    def test_the_picked_option_makes_its_mark(self):
        self.said("run the tasks")
        self.assertEqual(self.attempt("--approve-spawns", "session").returncode, 0)
        self.assertTrue(os.path.exists(self.mark()))
        os.remove(self.mark())
        self.assertEqual(self.attempt("--approve-spawns", "all").returncode, 0)
        self.assertTrue(os.path.exists(self.at("guard/bypass-all-sessions")))
        self.assertFalse(os.path.exists(self.mark()))

    def test_a_bypassed_guard_needs_no_mark(self):
        self.said("run the tasks")
        done = self.attempt(env={"CLAUDE_SUBAGENT_GUARD_BYPASS": "1"})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertFalse(os.path.exists(self.mark()))

    def test_which_messages_are_an_instruction(self):
        instructs = load().instructs
        for text in (tag(), tag(args="resume"), "/orchestrate-a-run resume", "  /orchestrate-a-run\nthe units",
                     "<command-name>/orchestrate-a-run</command-name>"):
            self.assertTrue(instructs(text), text)
        for text in ("Please do not start this with /orchestrate-a-run", "Does it work with /orchestrate-a-run?",
                     "read the plan, then /orchestrate-a-run", "What is left. /orchestrate-a-run",
                     "two tasks:\n/orchestrate-a-run", "Why did /orchestrate-a-run stop?",
                     "the /orchestrate-a-run skill is long", "/orchestrate-a-run-old", "/orchestrate-a-run/SKILL.md",
                     "see `/orchestrate-a-run`", tag("handoff", "/orchestrate-a-run the units"),
                     tag("handoff", "pasted: <command-name>/orchestrate-a-run</command-name>")):
            self.assertFalse(instructs(text), text)


class Tick(Case):
    def setUp(self):
        super().setUp()
        self.set_up(env={"PATH": BARE_PATH})

    def form(self, *questions):
        spec = {"questions": [{"id": f"q{n}", "heading": heading, "options": [
            {"id": "a", "label": "Yes", "recommended": True}, {"id": "b", "label": "No"}]}
            for n, heading in enumerate(questions)]}
        self.put("repo/.private/decisions/pending.json", json.dumps(spec))
        return self.shell("project-lifecycle decision-wait /x/form.html", listen=["127.0.0.1:51234"])

    def test_moving_counts_work_and_names_the_longest(self):
        self.facts(agents=[self.agent("a1", "review the parser", -840, quiet=5),
                           self.agent("a2", "build the reader", -60, quiet=5)],
                   running=[self.shell(),
                            self.shell("project-lifecycle progress-serve --until-finished /x.html", "2h05m", "9")])
        self.assertEqual(self.tick(), 'moving: 2 agents, 1 command. Longest: "review the parser", 14 min')

    def test_the_agents_own_description_is_used(self):
        self.put(f"cfg/projects/-p/{ME}/subagents/agent-a1.meta.json", json.dumps({"description": "the real one"}))
        self.facts(agents=[self.agent("a1", "resumed", quiet=5)])
        self.assertIn('"the real one"', self.tick())

    def test_waiting_names_every_question_and_the_address(self):
        self.facts(running=[self.form("Keep the old import format?", "Which store holds it?")])
        self.assertEqual(self.tick(), "waiting: Keep the old import format? (recommended: Yes) | "
                                      "Which store holds it? (recommended: Yes) http://127.0.0.1:51234/ "
                                      "(not started: build the CSV reader, 1 more)")

    def test_waiting_names_no_task_when_every_one_is_done(self):
        self.put("repo/.private/progress.md", "- [x] one: build the CSV reader\n")
        self.facts(running=[self.form("Keep it?")])
        self.assertEqual(self.tick(), "waiting: Keep it? (recommended: Yes) http://127.0.0.1:51234/")

    def test_the_prompt_says_what_each_word_asks(self):
        prompt = self.set_up(env={"PATH": BARE_PATH})
        lines = {x.split(":")[0]: x for x in prompt.splitlines() if x.startswith("- ")}
        self.assertIn("does not need the answer, or can go on with the recommended one", lines["- waiting"])
        self.assertIn("start it", lines["- waiting"])
        self.assertIn("look first", lines["- stuck"])
        self.assertIn("only if it makes no progress", lines["- stuck"])
        self.assertIn("- unchecked", lines)
        status = f"status --root {self.repo}"
        self.assertIn(status, prompt.split("how the run stands")[1])

    def test_moving_wins_over_waiting(self):
        self.facts(agents=[self.agent(quiet=5)], running=[self.form("Keep it?")])
        self.assertTrue(self.tick().startswith("moving: 1 agent. "))

    def test_an_old_command_is_stuck(self):
        self.facts(agents=[self.agent(quiet=5)], running=[self.shell("npm test", "52m")])
        self.assertEqual(self.tick(), "stuck: command 4711, 52 min: npm test. Look first; stop it only if it "
                                      "makes no progress.")

    def test_a_silent_agent_is_stuck_only_with_no_command_running(self):
        silent = self.agent(quiet=25 * 60, since=-3600)
        self.facts(agents=[silent])
        self.assertEqual(self.tick(), 'stuck: agent "review the parser" has written nothing for 25 min. Look first; '
                                      "stop it only if it makes no progress.")
        self.facts(agents=[silent], running=[self.shell()])
        self.assertTrue(self.tick().startswith("moving:"))

    def test_a_form_server_and_the_page_server_are_never_stuck(self):
        self.facts(running=[self.form("Keep it?") | {"elapsed": "1d03h"},
                            self.shell("project-lifecycle progress-serve /x.html", "1d03h")])
        self.assertTrue(self.tick().startswith("waiting: Keep it?"))

    def test_stalled_names_the_last_log_entry(self):
        self.put("repo/.private/session-log.md", "# Log\n\n### 2026-12-29 · one · done\n\n"
                                                 "### 2026-12-29 · two · running\n")
        self.assertEqual(self.tick(), "stalled: nothing runs and nothing waits on you. Last log entry: "
                                      "2026-12-29 · two · running")

    def launched(self, session=ME):
        """An agent in the session's transcript, launched three hours ago and never reported."""
        rows = [{"type": "assistant", "uuid": "a", "timestamp": stamp(-10800), "sessionId": session, "cwd": self.repo,
                 "message": {"role": "assistant", "content": [{"type": "tool_use", "id": "toolu_a1", "name": "Agent",
                             "input": {"description": "build the reader", "prompt": "do it"}}]}},
                {"type": "user", "uuid": "b", "timestamp": stamp(-10799), "sessionId": session, "cwd": self.repo,
                 "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "toolu_a1",
                             "content": "Async agent launched successfully.\nagentId: a1 (internal ID)"}]}}]
        with open(self.at("cfg/projects/-p", f"{session}.jsonl"), "a", encoding="utf-8") as handle:
            handle.write("".join(json.dumps(row) + "\n" for row in rows))
        lister = self.put("lister", "#!/bin/sh\nexit 0\n", mode=0o755)
        return {"ORCHESTRATE_FACTS": "", "SESSION_SHELLS_LISTER": lister, "HOME": self.tmp,
                "CLAUDE_CODE_SESSION_ID": ""}

    def test_an_agent_from_before_the_process_started_is_not_moving(self):
        env = self.launched()
        running = subprocess.Popen(["sleep", "60"])
        self.addCleanup(running.wait)
        self.addCleanup(running.kill)
        self.put("cfg/sessions/1.json", json.dumps({"pid": running.pid, "sessionId": ME,
                                                   "startedAt": int(time.time() * 1000)}))
        line = self.ok("tick", "--session", ME, env=env).rstrip("\n")
        self.assertTrue(line.startswith("stalled:"), line)
        out = self.ok("setup", "--resume", "--session", ME, env={**env, "PATH": BARE_PATH})
        self.assertRegex(out, r'(?m)^lost   agent "build the reader"')

    def test_an_agent_with_no_session_record_is_unchecked(self):
        env = self.launched()
        line = self.ok("tick", "--session", ME, env=env).rstrip("\n")
        self.assertTrue(line.startswith("unchecked:"), line)
        self.assertIn("not checked: agents", line)
        out = self.ok("setup", "--resume", "--session", ME, env={**env, "PATH": BARE_PATH})
        self.assertRegex(out, r'(?m)^found  agent "build the reader", may still run')

    def test_a_dead_sessions_unreported_agents_are_lost_without_a_record(self):
        env = self.launched(EARLIER)
        self.put("repo/.private/run-active", f"session={EARLIER}\n2026-12-20\n")
        out = self.ok("setup", "--resume", "--session", ME, "--approve-spawns", "session",
                      env={**env, "PATH": BARE_PATH})
        self.assertRegex(out, r'(?m)^lost   agent "build the reader"')
        self.assertNotIn("not checked", out)

    def test_an_idle_server_is_not_stuck_and_not_the_runs_work(self):
        server = self.shell("npm run dev", "50m", listen=["127.0.0.1:5173"])
        self.facts(running=[server])
        line = self.tick()
        self.assertTrue(line.startswith("stalled: only a server runs"), line)
        self.facts(running=[server], agents=[self.agent(quiet=5)])
        self.assertTrue(self.tick().startswith("moving: 1 agent, 1 command"), self.tick())
        self.facts(running=[server], agents=[self.agent(quiet=25 * 60, since=-3600)])
        self.assertTrue(self.tick().startswith('stuck: agent "review the parser"'), self.tick())
        self.assertIn("A server is left running.", self.set_up(env={"PATH": BARE_PATH}))

    def real_lister(self, command, listening="", child="node server.js"):
        """The real facts script and shell lister over a made-up process table: one shell of this session."""
        shell = f"/bin/zsh -c source /x/shell-snapshots/s.sh && eval '{command}' < /dev/null"
        self.put("ps.txt", "100 1 02:00:00 /usr/local/bin/claude\n"
                           f"200 100 01:00:00 {shell}\n201 200 01:00:00 {child}\n")
        self.put("bin/ps", f"#!/bin/sh\ncat {self.at('ps.txt')}\n", mode=0o755)
        self.put("bin/lsof", "#!/bin/sh\ncase \"$*\" in\n"
                             f"  *-iTCP*) printf '{listening}' ;;\n"
                             f"  *'-d 1 -Fpn'*) printf 'p200\\nn/tmp/claude-501/p/{ME}/tasks/b1.output\\n' ;;\n"
                             "esac\n", mode=0o755)
        return {"PATH": self.at("bin") + ":" + BARE_PATH, "ZDOTDIR": self.tmp, "ORCHESTRATE_FACTS": ""}

    def test_a_long_page_server_command_is_still_the_page_server(self):
        command = f"cd {self.repo}/{'a-long-folder-name/' * 6} && project-lifecycle progress-serve /x/page.html"
        line = self.tick(env=self.real_lister(command))
        self.assertTrue(line.startswith("stalled: nothing runs"), line)

    def test_a_listening_port_found_in_the_process_tree_is_a_server(self):
        line = self.tick(env=self.real_lister("npm run dev", "p201\\nn127.0.0.1:5173\\n"))
        self.assertTrue(line.startswith("stalled: only a server runs"), line)
        line = self.tick(env=self.real_lister("./harness.py run", "p201\\nn127.0.0.1:49373\\n", "claude -p"))
        self.assertTrue(line.startswith("stuck: command 200, 60 min: ./harness.py run"), line)
        line = self.tick(env=self.real_lister("npm test"))
        self.assertTrue(line.startswith("stuck: command 200, 60 min: npm test"), line)

    def test_closed_and_unmarked(self):
        self.ok("close", env={"PATH": BARE_PATH})
        self.facts(agents=[self.agent(quiet=5)])
        self.assertRegex(self.tick(), r"^closed: 20\d\d-")
        os.remove(self.at("repo/.private/run-active"))
        self.assertTrue(self.tick().startswith("closed: no run marker"))

    def test_unreadable_facts_are_never_a_stall(self):
        self.put("facts.json", "not json")
        line = self.tick()
        self.assertTrue(line.startswith("unchecked:"), line)
        self.assertIn("not checked: running and agents", line)
        self.facts(not_checked=["running (the shell lister exited 1)"])
        line = self.tick()
        self.assertTrue(line.startswith("unchecked:"), line)
        self.assertIn("not checked: running (the shell lister exited 1)", line)

    def test_a_facts_script_that_fails_is_not_believed(self):
        failing = self.put("fails", '#!/bin/sh\necho \'{"agents": [], "running": []}\'\nexit 1\n', mode=0o755)
        line = self.tick(env={"ORCHESTRATE_FACTS": failing})
        self.assertTrue(line.startswith("unchecked:"), line)
        self.assertIn("the facts script exited 1", line)

    def test_the_real_facts_script_reports_a_part_it_could_not_check(self):
        lister = self.put("lister", "#!/bin/sh\nexit 1\n", mode=0o755)
        self.said("run the units")
        line = self.tick(env={"ORCHESTRATE_FACTS": "", "SESSION_SHELLS_LISTER": lister})
        self.assertIn("not checked: running (the shell lister exited 1)", line)
        self.assertNotIn("stalled", line)

    def test_the_line_stays_short_and_keeps_the_address(self):
        self.facts(running=[self.form(*[f"Question number {n} about a long matter " * 4 for n in range(7)])])
        line = self.tick()
        self.assertLessEqual(len(line), 400)
        self.assertIn("http://127.0.0.1:51234/ (not started: ", line)
        for n in range(7):
            self.assertIn(f"Question number {n}", line)

    def test_under_400_characters_among_1000_unrelated_processes(self):
        rows = "".join(f"{n} 1 01:00:00 /usr/libexec/unrelated-daemon-{n} --with a long argument list\n"
                       for n in range(100, 1100))
        self.put("ps.txt", rows)
        self.put("bin/ps", f"#!/bin/sh\ncat {self.at('ps.txt')}\n", mode=0o755)
        self.put("bin/lsof", "#!/bin/sh\nexit 1\n", mode=0o755)
        env = {"PATH": self.at("bin") + ":" + BARE_PATH, "ZDOTDIR": self.tmp, "ORCHESTRATE_FACTS": ""}
        line = self.tick(env=env)
        self.assertTrue(line.startswith("stalled:"), line)
        self.assertLess(len(line), 400)

    def test_a_wait_ends_with_a_typed_prompt(self):
        self.ok("wait", "Plug in the drive? options: now, later; recommended: now", "--address",
                "http://127.0.0.1:5/")
        self.said("Heartbeat of the orchestrated run", offset=30, meta=True)
        self.assertEqual(self.tick(), "waiting: Plug in the drive? options: now, later; recommended: now "
                                      "http://127.0.0.1:5/ (not started: build the CSV reader, 1 more)")
        self.said("done, it is plugged in", offset=60)
        self.assertTrue(self.tick().startswith("stalled:"))

    def test_a_wait_ends_with_an_answers_file_or_clear(self):
        self.ok("wait", "Plug in the drive?")
        self.assertTrue(self.tick().startswith("waiting:"))
        path = self.put("repo/.private/decisions/form.answers.json", "{}")
        os.utime(path, (time.time() + 60, time.time() + 60))
        self.assertTrue(self.tick().startswith("stalled:"))
        os.remove(path)
        self.ok("wait", "--clear")
        self.assertTrue(self.tick().startswith("stalled:"))

    def test_the_power_warning_is_a_second_line(self):
        check = self.put("power", "#!/bin/sh\necho 'Mac on battery at 12%: the run stops if it sleeps'\n",
                         mode=0o755)
        self.assertEqual(self.tick(env={"RUN_POWER_CHECK": check}).splitlines()[1],
                         "power: Mac on battery at 12%: the run stops if it sleeps")


class Status(Case):
    def test_waiting_running_next_done_in_that_order(self):
        self.set_up(env={"PATH": BARE_PATH})
        os.remove(self.at("repo/.private/progress.md"))
        items = [{"id": "one", "label": "build the CSV reader", "unit": "steps", "total": 5, "done": 5,
                  "state": "done"},
                 {"id": "two", "label": "write the export page", "unit": "steps", "total": 7, "done": 2,
                  "state": "running"},
                 {"id": "three", "label": "write the docs", "unit": "steps", "total": 2, "state": "waiting"}]
        self.put("repo/.private/live-progress/ship-the-reader.progress.json", json.dumps({"items": items}))
        self.put("repo/.private/live-progress/ship-the-reader.html", "<p></p>")
        self.put("repo/.private/decisions/pending.json", json.dumps({"questions": [
            {"id": "q", "heading": "Keep the old import format?",
             "options": [{"id": "a", "label": "Yes, for one release", "recommended": True}]}]}))
        self.facts(agents=[self.agent(what="build the CSV reader", since=-720, quiet=60)],
                   running=[self.shell("project-lifecycle decision-wait /x/f.html", listen=["127.0.0.1:51234"]),
                            self.shell()])
        self.assertEqual(self.ok("status"), "\n".join([
            "Waiting on you (1), http://127.0.0.1:51234/",
            "  1. Keep the old import format? Recommended: Yes, for one release",
            "Running now",
            '  "build the CSV reader", 12 min, last wrote 1 min ago',
            "  command: npm test, 3 min",
            "Next: write the docs",
            "Done: 7 of 14 steps (1 of 3 tasks). No measured rate for steps, so no time.",
            f"Progress page: {self.repo}/.private/live-progress/ship-the-reader.html (no server of this session)",
        ]) + "\n")

    def test_status_gives_the_pages_address(self):
        self.set_up(env={"PATH": BARE_PATH})
        self.put("repo/.private/live-progress/ship-the-reader.html", "<p></p>")
        self.put("repo/.private/live-progress/ship-the-reader.progress.json", json.dumps({"items": []}))
        page = f"{self.repo}/.private/live-progress/ship-the-reader.html"
        command = f"project-lifecycle progress-serve --until-finished {page}"
        other = self.shell("project-lifecycle progress-serve /elsewhere/copy.html", pid="8",
                           listen=["127.0.0.1:40000"])
        self.facts(running=[other, self.shell(command, listen=["127.0.0.1:40001"])])
        self.assertIn("Progress page: http://127.0.0.1:40001/", self.ok("status"))

    def test_a_time_appears_only_from_two_samples(self):
        self.set_up(env={"PATH": BARE_PATH})
        self.put("repo/.private/live-progress/ship-the-reader.html", "<p></p>")
        item = {"id": "copy", "label": "copy the archive", "unit": "bytes", "total": 4e9, "done": 1e9,
                "updated": 1000.0, "state": "running"}
        data = "repo/.private/live-progress/ship-the-reader.progress.json"
        self.put(data, json.dumps({"items": [item]}))
        first = self.ok("status")
        self.assertIn("no rate yet (one sample)", first)
        self.assertNotIn("left", first)
        self.put(data, json.dumps({"items": [item | {"done": 2e9, "updated": 1400.0}]}))
        self.assertIn("2.0 GB of 4.0 GB, about 13 min left (measured 2.5 MB/s over 6 min)", self.ok("status"))


class Close(Case):
    def test_refused_while_an_agent_or_command_runs(self):
        self.set_up(env={"PATH": BARE_PATH})
        marker = self.get("repo/.private/run-active")
        self.facts(agents=[self.agent(quiet=5)], running=[self.shell()])
        done = self.run_it("close", env={"PATH": BARE_PATH})
        self.assertEqual(done.returncode, 3)
        self.assertIn('agent "review the parser"', done.stdout)
        self.assertIn("command 4711", done.stdout)
        self.facts(not_checked=["running (lister failed)"])
        self.assertEqual(self.run_it("close", env={"PATH": BARE_PATH}).returncode, 1)
        self.assertEqual(self.get("repo/.private/run-active"), marker)

    def test_refused_while_a_log_entry_is_running(self):
        self.set_up(env={"PATH": BARE_PATH})
        self.put("repo/.private/session-log.md", "### 2026-12-29 · one · running\n")
        done = self.run_it("close", env={"PATH": BARE_PATH})
        self.assertEqual(done.returncode, 3)
        self.assertIn("2026-12-29 · one · running", done.stdout)
        with open(self.at("repo/.private/session-log.md"), "a", encoding="utf-8") as handle:
            handle.write("### 2026-12-30 · one · done\n")
        self.ok("close", env={"PATH": BARE_PATH})

    def test_refused_while_an_entry_has_any_unfinished_status(self):
        self.set_up(env={"PATH": BARE_PATH})
        self.put("repo/.private/session-log.md", "### 2026-12-29 · one · build\n### 2026-12-29 · two · in progress\n"
                                                 "### 2026-12-29 · three · waiting for the build\n")
        done = self.run_it("close", env={"PATH": BARE_PATH})
        self.assertEqual(done.returncode, 3, done.stdout)
        for heading in ("one · build", "two · in progress", "three · waiting for the build"):
            self.assertIn(heading, done.stdout)
        with open(self.at("repo/.private/session-log.md"), "a", encoding="utf-8") as handle:
            handle.write("### 2026-12-30 · one · done, two commits\n### 2026-12-30 · two · dropped\n"
                         "### 2026-12-30 · three · waiting on the user\n"
                         "### 2026-12-30 · four · verified\n### 2026-12-30 · five · parked, no trigger met\n")
        self.ok("close", env={"PATH": BARE_PATH})

    def test_the_marker_is_kept_and_marked(self):
        self.set_up(env={"PATH": BARE_PATH})
        with open(self.at("repo/.private/complaints.md"), "a", encoding="utf-8") as handle:
            handle.write("| 2026-12-29 | one | slow gate | run it | 2 reruns | 1 | open |\n"
                         "| 2026-12-29 | one | fixed thing | run it | 1 rerun | 1 | fixed: abc1234 |\n")
        self.facts(running=[self.shell("project-lifecycle progress-serve /x.html")])
        out = self.ok("close", env={"PATH": BARE_PATH})
        marker = self.get("repo/.private/run-active")
        self.assertEqual(marker.splitlines()[0], f"session={ME}")
        self.assertIn("closed=", marker)
        self.assertIn("open complaints: 1\n  slow gate", out)
        self.assertIn("remove the heartbeat", out)

    @needs_page
    def test_reopened_after_the_close_and_frozen_over_the_same_file(self):
        self.set_up()
        first = self.ok("close")
        frozen = glob.glob(self.at("repo/.private/live-progress/*-frozen.html"))
        self.assertEqual(len(frozen), 1, first)
        self.assertIn(f"frozen page: {frozen[0]}", first)
        data = "repo/.private/live-progress/ship-the-reader.progress.json"
        self.assertTrue(json.loads(self.get(data))["finished"])

        out = self.ok("setup", "--resume", "--item", "three=fix what came back")
        self.assertIn("reopened", out)
        progress = json.loads(self.get(data))
        self.assertFalse(progress["finished"])
        self.assertEqual([i["id"] for i in progress["items"]], ["one", "two", "three"])
        self.assertIn("after the close", [s.get("label") for s in progress["scope"]])
        self.assertNotIn("closed=", self.get("repo/.private/run-active"))
        self.ok("close")
        self.assertEqual(glob.glob(self.at("repo/.private/live-progress/*-frozen.html")), frozen)
        with open(frozen[0], encoding="utf-8") as handle:
            self.assertIn("fix what came back", handle.read())

    @needs_page
    def test_a_new_run_after_a_closed_one_gets_its_own_page(self):
        self.set_up()
        self.ok("close")
        self.ok("setup", "--title", "Ship the reader", "--item", "next=another thing")
        info = json.loads(self.get("repo/.private/run.json"))
        self.assertNotEqual(info["page"], "live-progress/ship-the-reader.html")
        items = json.loads(self.get("repo/.private/" + info["page"][:-5] + ".progress.json"))["items"]
        self.assertEqual([i["id"] for i in items], ["next"])


if __name__ == "__main__":
    unittest.main()
