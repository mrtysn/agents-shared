#!/usr/bin/env python3
"""Tests for transcript_items.py and extract-session-text.py against fake transcripts in a temp dir.

Nothing in ~/.claude is read.   Run: python3 scripts/tests/test_transcript_items.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS))
import claude_dirs  # noqa: E402
import transcript_items as ti  # noqa: E402

EXTRACT = SCRIPTS / "extract-session-text.py"


def user(ts, text, **extra):
    return {"type": "user", "timestamp": ts, "message": {"content": text}, **extra}


def assistant(ts, blocks, **extra):
    return {"type": "assistant", "timestamp": ts, "message": {"content": blocks}, **extra}


def text(s):
    return {"type": "text", "text": s}


def call(id_, name, **inp):
    return {"type": "tool_use", "id": id_, "name": name, "input": inp}


def result(id_, s):
    return {"type": "tool_result", "tool_use_id": id_, "content": s}


SESSION = [
    user("2026-10-01T10:00:00Z", "scour my chats"),
    assistant("2026-10-01T10:00:05Z", [text("starting"), call("t1", "Bash", command="ls ~/.claude/projects")]),
    {"type": "user", "timestamp": "2026-10-01T10:00:06Z", "message": {"content": [result("t1", "a\nb")]}},
    assistant("2026-10-01T10:00:09Z", [call("t2", "AskUserQuestion", questions=[{"question": "which?"}])]),
    {"type": "user", "timestamp": "2026-10-01T10:00:10Z", "message": {"content": [result("t2", "A")]}},
    user("2026-10-01T10:01:00Z", "<cross-session-message from=x>hi</cross-session-message>"),
    user("2026-10-01T10:02:00Z", "continue"),
    assistant("2026-10-01T10:02:05Z", [text("sub-agent step")], isSidechain=True),
    assistant("2026-10-01T10:03:00Z", [text("API Error: connection lost")], isApiErrorMessage=True),
    {"type": "queue-operation", "operation": "enqueue", "timestamp": "2026-10-01T10:04:00Z", "content": "later"},
    {"type": "system", "subtype": "away_summary", "timestamp": "2026-10-01T10:05:00Z", "content": "recap"},
]


def write_session(root, project, sid, entries):
    d = Path(root) / "projects" / project
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{sid}.jsonl"
    p.write_text("".join(json.dumps(e) + "\n" for e in entries) + "not json\n", encoding="utf-8")
    return p


class ItemsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = write_session(self.tmp.name, "-p", "s1", SESSION)

    def tearDown(self):
        self.tmp.cleanup()

    def test_groups_and_labels_in_order(self):
        got = [(i["group"], i["label"]) for i in ti.items(str(self.path), "p")]
        self.assertEqual(got[:6], [
            ("user", "USER"), ("assistant", "ASSISTANT"), ("calls", "CALL Bash"),
            ("tools", "TOOL-RESULT Bash"), ("agents", "ASK"), ("agents", "RESULT AskUserQuestion")])
        self.assertIn(("user", "USER(queued)"), got)
        self.assertIn(("user", "RECAP"), got)

    def test_assistant_rows_carry_message_id_and_usage(self):
        entry = assistant("2026-10-01T10:00:00Z", [text("hi")])
        entry["message"].update({"id": "msg_1", "model": "m-x", "usage": {"input_tokens": 3, "output_tokens": 5}})
        path = write_session(self.tmp.name, "-u", "s3", [user("2026-10-01T09:59:00Z", "yo"), entry])
        row = next(i for i in ti.items(str(path)) if i["group"] == "assistant")
        self.assertEqual((row["message_id"], row["model"], row["usage"]["output_tokens"]), ("msg_1", "m-x", 5))

    def test_queued_rows_say_whether_claude_code_delivered_them(self):
        def op(operation, content=None):
            e = {"type": "queue-operation", "operation": operation, "timestamp": "2026-10-01T10:00:00Z"}
            if content is not None:
                e["content"] = content
            return e
        plain = write_session(self.tmp.name, "-q", "s2", [
            op("enqueue", "why is it empty?"), op("remove", "why is it empty?"),   # folded into the turn
            op("enqueue", "and the title?"),                                        # still waiting
        ])
        rows = [(i["text"], i["delivered"]) for i in ti.items(str(plain)) if i["label"] == "USER(queued)"]
        self.assertEqual(rows, [("why is it empty?", True), ("and the title?", False)])
        slash = write_session(self.tmp.name, "-q", "s3", [
            op("enqueue", "/fix-it"), op("enqueue", "/other"), op("dequeue"),     # the first command ran
        ])
        rows = [(i["text"], i["delivered"]) for i in ti.items(str(slash)) if i["label"] == "USER(queued)"]
        self.assertEqual(rows, [("/fix-it", True), ("/other", False)])
        self.assertEqual([e["state"] for e in ti.replay_queue(str(slash))], ["dequeued", "queued"])
        self.assertEqual([c["content"] for c in ti.pending_queued_commands(str(slash))], ["/other"])

    def test_a_queued_row_with_no_text_in_the_queue_records_takes_its_text_from_the_record_that_holds_it(self):
        def op(operation, content=None):
            e = {"type": "queue-operation", "operation": operation, "timestamp": "2026-10-01T10:00:00Z"}
            if content is not None:
                e["content"] = content
            return e
        # An enqueue with no text, folded in by a remove that carries it (a cross-session message).
        folded = write_session(self.tmp.name, "-q", "s5", [op("enqueue"), op("remove", "from a peer")])
        # An enqueue with no text, dequeued at once; the text is the next user entry (a subagent hand-back).
        handed = write_session(self.tmp.name, "-q", "s6", [
            op("enqueue"), op("dequeue"),
            user("2026-10-01T10:00:01Z", "Another Claude session sent a message:\nreport", isMeta=True),
        ])
        for path, want in ((folded, "from a peer"), (handed, "Another Claude session sent a message:\nreport")):
            rows = [(i["text"], i["delivered"]) for i in ti.items(str(path)) if i["label"] == "USER(queued)"]
            self.assertEqual(rows, [(want, True)])
        # Bookkeeping entries between the dequeue and the user entry; the row takes that entry's marking.
        books = write_session(self.tmp.name, "-q", "s7", [
            op("enqueue"), op("dequeue"), {"type": "last-prompt"}, {"type": "mode"},
            user("2026-10-01T10:00:01Z", "report", isMeta=True, origin={"kind": "peer"}),
        ])
        row = next(i for i in ti.items(str(books)) if i["label"] == "USER(queued)")
        self.assertEqual((row["text"], row["meta"], row["origin"]), ("report", True, "peer"))

    def test_a_lost_queue_record_does_not_keep_a_command_that_ran_queued(self):
        def op(operation, content=None):
            e = {"type": "queue-operation", "operation": operation, "timestamp": "2026-10-01T10:00:00Z"}
            if content is not None:
                e["content"] = content
            return e
        ran = {"type": "user", "timestamp": "2026-10-01T10:00:05Z", "message": {
            "role": "user", "content": "<command-message>fix-it</command-message>\n<command-name>/fix-it</command-name>"}}
        lost = write_session(self.tmp.name, "-q", "s4", [
            op("enqueue", "<task-notification>done</task-notification>"),   # never removed or dequeued
            op("enqueue", "/fix-it"), op("dequeue"),                          # pops the lost one, not /fix-it
            ran,
        ])
        self.assertEqual(ti.pending_queued_commands(str(lost)), [])
        still = write_session(self.tmp.name, "-q", "s5", [
            op("enqueue", "<task-notification>done</task-notification>"), op("enqueue", "/fix-it"), op("dequeue"),
        ])
        self.assertEqual([c["content"] for c in ti.pending_queued_commands(str(still))], ["/fix-it"])
        early = write_session(self.tmp.name, "-q", "s6", [ran, op("enqueue", "/fix-it")])
        self.assertEqual([c["content"] for c in ti.pending_queued_commands(str(early))], ["/fix-it"])

    def test_call_carries_input_and_text_is_its_command(self):
        c = next(i for i in ti.items(str(self.path)) if i["group"] == "calls")
        self.assertEqual(c["text"], "ls ~/.claude/projects")
        self.assertEqual(c["tool"], "Bash")
        self.assertEqual(c["input"], {"command": "ls ~/.claude/projects"})
        r = next(i for i in ti.items(str(self.path)) if i["group"] == "tools")
        self.assertEqual((r["tool"], r["tool_use_id"], r["text"]), ("Bash", "t1", "a\nb"))

    def test_want_limits_groups(self):
        got = {i["group"] for i in ti.items(str(self.path), want={"assistant"})}
        self.assertEqual(got, {"assistant"})

    def test_attachments_are_opt_in_and_carry_loaded_rules_and_hook_context(self):
        entries = [
            {"type": "attachment", "timestamp": "2026-10-14T10:00:00Z", "attachment": {
                "type": "nested_memory", "path": "/r/rules/shell-scripts.md",
                "content": {"content": "Use zsh.", "globs": ["**/*.sh"], "path": "/r/rules/shell-scripts.md"}}},
            {"type": "attachment", "timestamp": "2026-10-14T10:00:01Z", "attachment": {
                "type": "hook_additional_context", "hookName": "PreToolUse:Bash", "hookEvent": "PreToolUse",
                "toolUseID": "t9", "content": ["A standing rule applies.", "Second line."]}},
            {"type": "attachment", "timestamp": "2026-10-14T10:00:02Z", "attachment": {"type": "hook_success"}},
            user("2026-10-14T10:00:03Z", "hello"),
        ]
        path = write_session(self.tmp.name, "-p", "s2", entries)
        self.assertEqual({i["group"] for i in ti.items(str(path))}, {"user"})
        rows = list(ti.items(str(path), want={"attachments"}))
        self.assertEqual([(r["label"], r["text"]) for r in rows], [
            ("RULE-LOADED shell-scripts.md", "Use zsh."),
            ("HOOK-CONTEXT PreToolUse:Bash", "A standing rule applies.\nSecond line.")])
        self.assertEqual((rows[0]["path"], rows[0]["globs"]), ("/r/rules/shell-scripts.md", ["**/*.sh"]))
        self.assertEqual((rows[1]["hook"], rows[1]["hook_event"], rows[1]["tool_use_id"]),
                         ("PreToolUse:Bash", "PreToolUse", "t9"))

    def test_stop_hook_times_are_opt_in_and_slowest_first(self):
        entries = [
            user("2026-12-28T10:00:00Z", "hello"),
            {"type": "system", "subtype": "stop_hook_summary", "timestamp": "2026-12-28T10:00:01Z", "hookErrors": ["boom"],
             "preventedContinuation": True, "hookInfos": [
                 {"command": "$D/hooks/untimed.zsh"},
                 {"command": "[ -x \"$D/hooks/fast.sh\" ] && exec \"$D/hooks/fast.sh\"; exit 0", "durationMs": 5},
                 {"command": "/usr/bin/slow --flag", "durationMs": 300}]},
            {"type": "system", "subtype": "turn_duration", "timestamp": "2026-12-28T10:00:02Z"},
        ]
        path = write_session(self.tmp.name, "-p", "s3", entries)
        self.assertEqual({i["group"] for i in ti.items(str(path))}, {"user"})
        rows = list(ti.items(str(path), want={"hooks"}))
        self.assertEqual([(r["label"], r["text"]) for r in rows],
                         [("STOP-HOOKS", "300 ms  slow\n5 ms  fast.sh\nno time  untimed.zsh\nerror: boom")])
        self.assertEqual((rows[0]["prevented"], rows[0]["hooks"][0]), (True, {"name": "slow", "ms": 300}))
        out = subprocess.run([sys.executable, str(EXTRACT), str(path), "--kinds", "hooks"], capture_output=True, text=True)
        self.assertIn("300 ms  slow", out.stdout)

    def test_thinking_is_opt_in_and_only_blocks_with_words(self):
        path = Path(self.tmp.name) / "think.jsonl"
        path.write_text("\n".join(json.dumps(x) for x in [
            user("2026-11-15T06:00:00Z", "why?"),
            assistant("2026-11-15T06:00:01Z", [{"type": "thinking", "thinking": ""}]),
            assistant("2026-11-15T06:00:02Z", [{"type": "thinking", "thinking": "Two causes are visible.",
                                                "signature": "CAQS8xMKEQgTGAI4AUIJbmFycmF0aW9uEgxhRS89"}]),
            assistant("2026-11-15T06:00:03Z", [{"type": "thinking", "thinking": "Weighing the two branches.",
                                                "signature": "CAQSzAkKEAgTGAI4AUIIdGhpbmtpbmcSDJ7Uli9e"}]),
            assistant("2026-11-15T06:00:04Z", [{"type": "thinking", "thinking": "No signature here."}]),
            assistant("2026-11-15T06:00:05Z", [text("Done.")]),
        ]) + "\n")
        rows = list(ti.items(str(path), want={"assistant", "thinking"}))
        self.assertEqual([(r["group"], r["label"], r["text"]) for r in rows],
                         [("thinking", "NARRATION", "Two causes are visible."),
                          ("thinking", "THINKING", "Weighing the two branches."),
                          ("thinking", "THINKING", "No signature here."), ("assistant", "ASSISTANT", "Done.")])
        self.assertEqual(ti.thinking_label("not base64 !!"), "THINKING")
        self.assertEqual([r["group"] for r in ti.items(str(path))],
                         ["user", "empty", "empty", "empty", "empty", "assistant"])
        out = subprocess.run([sys.executable, str(EXTRACT), str(path), "--kinds", "thinking", "--json"],
                             capture_output=True, text=True, check=True).stdout
        self.assertEqual([json.loads(x)["label"] for x in out.splitlines() if x.startswith("{")],
                         ["NARRATION", "THINKING", "THINKING"])

    def test_flags_survive_for_callers_own_predicates(self):
        rows = list(ti.items(str(self.path)))
        self.assertTrue(any(r["sidechain"] for r in rows))
        self.assertTrue(any(r["api_error"] for r in rows))

    def test_next_user_skips_injected_messages_and_sidechains(self):
        rows = ti.add_next_user(list(ti.items(str(self.path))))
        first = next(r for r in rows if r["label"] == "ASSISTANT")
        self.assertEqual(first["next_user"], "continue")
        last = rows[-1]
        self.assertIsNone(last["next_user"])
        self.assertFalse(ti.is_typed_prompt(next(r for r in rows if r["text"].startswith("<cross-session"))))

    def test_entry_facts_and_empty_markers(self):
        entries = [
            user("2026-10-01T10:00:00Z", "plain string"),
            {"type": "user", "timestamp": "2026-10-01T10:00:01Z", "message": {"content": [{"type": "text", "text": "in a list"}]}},
            assistant("2026-10-01T10:00:02Z", [{"type": "thinking", "thinking": "hmm"}]),
            {"type": "user", "timestamp": "2026-10-01T10:00:03Z", "message": {"content": [{"type": "image", "source": {}}]}},
        ]
        path = write_session(self.tmp.name, "-p", "s2", entries)
        rows = list(ti.items(str(path)))
        self.assertEqual([(r["group"], r["entry_type"], r["content_kind"]) for r in rows], [
            ("user", "user", "str"), ("user", "user", "list"), ("empty", "assistant", "list"), ("empty", "user", "list")])
        self.assertEqual([r["group"] for r in ti.items(str(path), want={"user"})], ["user", "user"])
        self.assertEqual(rows[2]["text"], "")

    def test_clip_input_cuts_nested_strings(self):
        out = ti.clip_input({"a": "x" * 10, "b": ["y" * 3, {"c": "z" * 10}]}, 5)
        self.assertEqual(out["a"], "xxxxx...[5 more]")
        self.assertEqual(out["b"][0], "yyy")
        self.assertEqual(out["b"][1]["c"], "zzzzz...[5 more]")


class ConfigDirsTest(unittest.TestCase):
    def test_a_sandbox_that_refuses_ps_and_pgrep_leaves_the_dirs_on_disk(self):
        with tempfile.TemporaryDirectory() as home:
            os.makedirs(os.path.join(home, ".claude", "projects"))
            env = {"HOME": home}
            with mock.patch.dict(os.environ, env, clear=True), \
                    mock.patch.object(claude_dirs.subprocess, "run", side_effect=PermissionError("ps")):
                self.assertEqual(claude_dirs.config_dirs(), [os.path.join(home, ".claude")])
                self.assertEqual(claude_dirs.live_resume_uuids(), set())
                self.assertEqual(claude_dirs.live_claude_cwds(), set())


class TranscriptsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        write_session(self.tmp.name, "-Users-x-dev-alpha", "aaaa1111", SESSION)
        write_session(self.tmp.name, "-Users-x-dev-beta", "bbbb2222", SESSION[:2] + [user("2026-10-01T11:00:00Z", "archify please")])
        sub = Path(self.tmp.name) / "projects" / "-Users-x-dev-alpha" / "aaaa1111" / "subagents"
        sub.mkdir(parents=True)
        (sub / "agent-1.jsonl").write_text(json.dumps(assistant("2026-10-01T10:00:00Z", [text("in sub")], isSidechain=True)) + "\n")

    def tearDown(self):
        self.tmp.cleanup()

    def found(self, **kw):
        return [(proj, sid) for _, proj, sid in ti.transcripts(config_dir_list=[self.tmp.name], **kw)]

    def test_all_sessions_and_project_filter(self):
        self.assertEqual(len(self.found()), 2)
        self.assertEqual([s for _, s in self.found(project="beta")], ["bbbb2222"])

    def test_mention_filter_reads_whole_file(self):
        self.assertEqual([s for _, s in self.found(mention="archify")], ["bbbb2222"])

    def test_exclude_by_prefix_and_subagents_opt_in(self):
        self.assertEqual([s for _, s in self.found(exclude=("aaaa",))], ["bbbb2222"])
        self.assertEqual(len(self.found(subagents=True)), 3)


class ResolveTest(unittest.TestCase):
    """A session argument is a path, a full id, or a unique prefix of an id (the 8-character form the row headers print)."""
    FULL_A = "feedface-1111-4111-8111-111111111111"
    FULL_B = "feedbeef-2222-4222-8222-222222222222"
    FULL_C = "c0ffee00-3333-4333-8333-333333333333"

    def setUp(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("extract_resolve_under_test", EXTRACT)
        self.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.mod)
        self.tmp = tempfile.TemporaryDirectory()
        self.pa = write_session(self.tmp.name, "-proj-one", self.FULL_A, SESSION)
        self.pb = write_session(self.tmp.name, "-proj-two", self.FULL_B, SESSION)
        self.pc = write_session(self.tmp.name, "-proj-two", self.FULL_C, SESSION)

    def tearDown(self):
        self.tmp.cleanup()

    def resolve(self, arg):
        return self.mod.resolve(arg, config_dir_list=[self.tmp.name])

    def cli(self, arg):
        env = {**os.environ, "CLAUDE_CONFIG_DIR": self.tmp.name}
        return subprocess.run([sys.executable, str(EXTRACT), arg, "--kinds", "user", "--json"],
                              capture_output=True, text=True, env=env)

    def test_unique_prefix_resolves_to_the_transcript(self):
        self.assertEqual(self.resolve("c0ffee00"), self.pc)
        self.assertEqual(self.resolve("c0ff"), self.pc)
        self.assertEqual(self.resolve("feedf"), self.pa)
        self.assertEqual(self.resolve("c0ffee00-3333"), self.pc)
        out = self.cli("c0ffee00")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertTrue(out.stdout.strip())

    def test_ambiguous_prefix_fails_and_lists_every_match_with_project_and_date(self):
        out = self.cli("feed")
        self.assertNotEqual(out.returncode, 0)
        self.assertEqual(out.stdout, "")
        for sid, project in ((self.FULL_A, "-proj-one"), (self.FULL_B, "-proj-two")):
            self.assertIn(sid, out.stderr)
            self.assertIn(project, out.stderr)
        self.assertNotIn(self.FULL_C, out.stderr)
        self.assertRegex(out.stderr, r"modified \d{4}-\d{2}-\d{2}")
        self.assertIn("matches 2 sessions", out.stderr)

    def test_no_match_fails_saying_where_it_looked_and_what_to_give(self):
        for arg in ("9abc1234", "abc", "not-a-session"):
            with self.assertRaises(SystemExit) as cm:
                self.resolve(arg)
            msg = str(cm.exception)
            self.assertIn(f"no transcript for '{arg}'", msg)
            self.assertIn(f"{self.tmp.name}/projects/*/", msg)
            self.assertIn("full session id", msg)
            self.assertIn("longer id prefix", msg)

    def test_full_id_and_path_behave_as_before(self):
        self.assertEqual(self.resolve(self.FULL_B), self.pb)
        self.assertEqual(self.resolve(str(self.pa)), self.pa.resolve())
        out = self.cli(self.FULL_A)
        self.assertEqual(out.returncode, 0, out.stderr)

    def test_the_same_id_in_two_project_folders_is_not_ambiguous(self):
        write_session(self.tmp.name, "-proj-three", self.FULL_C, SESSION)
        self.assertEqual(self.resolve("c0ffee00").stem, self.FULL_C)

    def test_a_prefix_with_glob_characters_never_expands(self):
        for arg in ("*", "[a-f]eed"):
            with self.assertRaises(SystemExit):
                self.resolve(arg)

    def test_long_ambiguous_list_is_capped_with_a_count(self):
        for i in range(25):
            write_session(self.tmp.name, "-many", f"dead{i:04d}-0000-4000-8000-000000000000", SESSION)
        with self.assertRaises(SystemExit) as cm:
            self.resolve("dead")
        self.assertIn("matches 25 sessions", str(cm.exception))
        self.assertIn("and 5 more", str(cm.exception))


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = write_session(self.tmp.name, "-p", "s1", SESSION)

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(EXTRACT), str(self.path), *args], capture_output=True, text=True)

    def test_default_text_output_unchanged_shape(self):
        out = self.run_cli().stdout
        self.assertIn("===== [1] USER 10:00:00 =====\nscour my chats", out)
        self.assertNotIn("ls ~/.claude/projects", out)  # calls are off by default
        self.assertNotIn("sub-agent step", out)

    def test_calls_kind_and_json_rows_with_next_user(self):
        out = self.run_cli("--kinds", "assistant,calls", "--json", "--next-user").stdout
        rows = [json.loads(line) for line in out.splitlines()]
        self.assertEqual([r["group"] for r in rows[:2]], ["assistant", "calls"])
        self.assertEqual(rows[0]["next_user"], "continue")

    def test_max_chars_cuts_tool_text_and_input_not_prose(self):
        out = self.run_cli("--kinds", "assistant,calls", "--json", "--max-chars", "5").stdout
        rows = [json.loads(line) for line in out.splitlines()]
        call_row = next(r for r in rows if r["group"] == "calls")
        self.assertTrue(call_row["text"].startswith("ls ~/") and "more]" in call_row["text"])
        self.assertIn("more]", call_row["input"]["command"])
        self.assertEqual(rows[0]["text"], "starting")

    def test_subagents_flag_includes_sidechain_rows(self):
        out = self.run_cli("--kinds", "assistant", "--json", "--subagents").stdout
        self.assertTrue(any(json.loads(line)["sidechain"] for line in out.splitlines()))

    def test_window_reports_count_and_earliest_entry(self):
        import contextlib
        import importlib.util
        import io
        spec = importlib.util.spec_from_file_location("extract_under_test", EXTRACT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        second = write_session(self.tmp.name, "-q", "s2", [user("2026-09-20T08:00:00Z", "older")])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            mod.print_window([(self.path, "p", "s1"), (second, "q", "s2")])
        self.assertTrue(buf.getvalue().startswith("2 sessions; earliest entry 2026-09-20T08:00:00Z;"))

    def test_since_last_user_is_the_turn_since_a_typed_prompt_or_a_question_answer(self):
        turn = [
            user("2026-10-02T10:00:00Z", "go"),
            assistant("2026-10-02T10:00:01Z", [text("table here"), call("q1", "AskUserQuestion", questions=[{"question": "which?"}])]),
            {"type": "user", "timestamp": "2026-10-02T10:00:02Z", "message": {"content": [result("q1", "list me them in a table")]}},
            assistant("2026-10-02T10:00:03Z", [{"type": "thinking", "thinking": "table"}, call("q2", "AskUserQuestion", questions=[{"question": "ok, see above?"}])]),
        ]
        path = write_session(self.tmp.name, "-q", "s3", turn)
        out = subprocess.run([sys.executable, str(EXTRACT), str(path), "--kinds", "assistant", "--since-last-user", "--json"],
                             capture_output=True, text=True).stdout
        self.assertEqual(out, "")  # the text came before the answer, so this turn has none
        out = subprocess.run([sys.executable, str(EXTRACT), str(path), "--kinds", "assistant,agents", "--since-last-user", "--json"],
                             capture_output=True, text=True).stdout
        self.assertEqual([json.loads(r)["label"] for r in out.splitlines()], ["ASK"])
        out = subprocess.run([sys.executable, str(EXTRACT), str(self.path), "--kinds", "assistant", "--since-last-user", "--json"],
                             capture_output=True, text=True).stdout
        self.assertEqual(out, "")  # a queued prompt is the last user message there, nothing follows it

    def test_a_hook_refused_question_is_not_a_reply_boundary(self):
        turn = [
            user("2026-10-02T10:00:00Z", "go"),
            assistant("2026-10-02T10:00:01Z", [text("the path is /tmp/report.html")]),
            assistant("2026-10-02T10:00:02Z", [call("q1", "AskUserQuestion", questions=[{"question": "open /tmp/report.html?"}])]),
            {"type": "user", "timestamp": "2026-10-02T10:00:03Z",
             "message": {"content": [result("q1", "PreToolUse:AskUserQuestion hook error: BLOCKED: never sent")]}},
            assistant("2026-10-02T10:00:04Z", [call("q2", "AskUserQuestion", questions=[{"question": "open /tmp/report.html?"}])]),
        ]
        path = write_session(self.tmp.name, "-r", "s4", turn)
        out = subprocess.run([sys.executable, str(EXTRACT), str(path), "--kinds", "assistant", "--since-last-user", "--json"],
                             capture_output=True, text=True).stdout
        self.assertEqual([json.loads(r)["text"] for r in out.splitlines()], ["the path is /tmp/report.html"])

    def test_questions_and_answers_are_agents_rows_not_calls_or_tools(self):
        out = self.run_cli("--kinds", "agents", "--json").stdout
        rows = [json.loads(line) for line in out.splitlines()]
        self.assertEqual([r["label"] for r in rows], ["ASK", "RESULT AskUserQuestion"])
        self.assertIn("which?", rows[0]["text"])
        self.assertEqual(rows[1]["text"], "A")

    def test_a_pipe_closed_early_ends_quietly(self):
        long = write_session(self.tmp.name, "-p", "long", [
            user(f"2026-10-01T10:{i // 60:02d}:{i % 60:02d}Z", "x" * 1000) for i in range(600)])
        for extra in ([], ["--json"]):
            p = subprocess.Popen([sys.executable, str(EXTRACT), str(long), *extra],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            p.stdout.read(10)
            p.stdout.close()
            err = p.stderr.read().decode()
            p.stderr.close()
            self.assertEqual(p.wait(), 0, err)
            self.assertNotIn("Traceback", err)
            self.assertNotIn("BrokenPipeError", err)

    def test_argument_errors(self):
        self.assertNotEqual(self.run_cli("--next-user").returncode, 0)
        bare = subprocess.run([sys.executable, str(EXTRACT)], capture_output=True, text=True)
        self.assertNotEqual(bare.returncode, 0)
        self.assertIn("give a session, or --all", bare.stderr)


class ToolRowsTest(unittest.TestCase):
    """AskUserQuestion rows: uncut with --max-chars 0, named in --help, and selectable with --tool."""

    LONG = "Base directory for this skill " + "q" * 5000  # a phrase text output shortens in a skill's body

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

        def reply(ts, id_, body):
            return {"type": "user", "timestamp": ts, "message": {"content": [result(id_, body)]}}
        self.path = write_session(self.tmp.name, "-p", "s1", [
            user("2026-10-01T10:00:00Z", "go"),
            assistant("2026-10-01T10:00:01Z", [call("a1", "AskUserQuestion", questions=[{"question": self.LONG}])]),
            reply("2026-10-01T10:00:02Z", "a1", "yes"),
            assistant("2026-10-01T10:00:03Z", [call("b1", "Bash", command="ls")]),
            reply("2026-10-01T10:00:04Z", "b1", 'the other tools are "Read" and "AskUserQuestion"'),
            assistant("2026-10-01T10:00:05Z", [call("r1", "Read", file_path="/x"), call("g1", "Agent", prompt=self.LONG)]),
            reply("2026-10-01T10:00:06Z", "r1", "body"),
            assistant("2026-10-01T10:00:07Z", [call("m1", "SendMessage", message=self.LONG)]),
            user("2026-10-01T10:00:08Z", "thanks"),
        ])

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(EXTRACT), str(self.path), *args], capture_output=True, text=True)

    def rows(self, *args):
        out = self.run_cli(*args, "--json")
        self.assertEqual(out.returncode, 0, out.stderr)
        return [json.loads(line) for line in out.stdout.splitlines()]

    def test_max_chars_zero_cuts_no_agents_row(self):
        for row in self.rows("--kinds", "agents", "--max-chars", "0"):
            if row["label"] in ("ASK", "AGENT-SPAWN", "SENDMSG"):
                self.assertIn(self.LONG, row["text"], row["label"])
        self.assertIn(self.LONG, self.run_cli("--kinds", "agents").stdout)  # text output cuts nothing by default
        cut = {r["label"]: len(r["text"]) for r in self.rows("--kinds", "agents")}  # --json default is as before
        self.assertEqual((cut["ASK"], cut["SENDMSG"]), (4000, 3000))

    def test_help_says_which_kinds_hold_which_rows(self):
        shown = " ".join(self.run_cli("--help").stdout.split())
        self.assertIn("AskUserQuestion", shown)
        self.assertIn("only in agents", shown)

    def test_tool_keeps_only_the_named_tools_calls_and_results(self):
        got = [(r["label"], r["group"]) for r in self.rows("--tool", "AskUserQuestion")]
        self.assertEqual(got, [("ASK", "agents"), ("RESULT AskUserQuestion", "agents")])
        got = [r["label"] for r in self.rows("--tool", "Read", "--tool", "Bash")]
        self.assertEqual(got, ["CALL Bash", "TOOL-RESULT Bash", "CALL Read", "TOOL-RESULT Read"])
        self.assertIn("CALL Bash", self.run_cli("--tool", "Bash").stdout)  # text output too

    def test_tool_with_next_user_still_sees_the_typed_prompts(self):
        rows = self.rows("--tool", "Bash", "--next-user")
        self.assertEqual([r["next_user"] for r in rows], ["thanks", "thanks"])

    def test_tool_with_all(self):
        out = subprocess.run([sys.executable, str(EXTRACT), "--all", "--tool", "Bash", "--json"],
                             capture_output=True, text=True,
                             # no PATH: no pgrep, so a running claude's config dir is never read
                             env={**os.environ, "HOME": self.tmp.name, "CLAUDE_CONFIG_DIR": self.tmp.name, "PATH": ""})
        rows = [json.loads(line) for line in out.stdout.splitlines()]
        mine = [r["label"] for r in rows if r["session"] == "s1"]
        self.assertEqual(mine, ["CALL Bash", "TOOL-RESULT Bash"], out.stderr)

    def test_tool_does_not_parse_lines_that_cannot_hold_it(self):
        with mock.patch.object(ti.json, "loads", side_effect=json.loads) as loads:
            got = [i["label"] for i in ti.items(str(self.path), tools={"Read"})]
        self.assertEqual(got, ["CALL Read", "TOOL-RESULT Read"])
        self.assertEqual(loads.call_count, 2)  # the call and its result; a name quoted inside a string is escaped

    def test_tool_refuses_kinds_and_a_comma_list(self):
        self.assertIn("drop --kinds", self.run_cli("--tool", "Bash", "--kinds", "calls").stderr)
        self.assertIn("repeat the flag", self.run_cli("--tool", "Bash,Read").stderr)

    def test_json_inputs_are_uncut_unless_a_limit_is_given(self):
        ask = self.rows("--tool", "AskUserQuestion")[0]
        self.assertEqual(ask["input"]["questions"][0]["question"], self.LONG)
        ask = self.rows("--tool", "AskUserQuestion", "--max-chars", "100")[0]
        self.assertIn("more]", ask["input"]["questions"][0]["question"])


class SkillRunsAndRefusalsTest(unittest.TestCase):
    REFUSED = ('PreToolUse:Bash hook error: [f="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/paths.local.sh"; '
               'exec "$AGENTS_SHARED_DIR/hooks/show-rule-at-action.sh"; exit 0]: BLOCKED once: read hooks/other.sh')

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

        def reply(second, id_, body, error=False):
            return {"type": "user", "timestamp": f"2026-10-01T10:00:{second}Z",
                    "message": {"content": [{**result(id_, body), "is_error": error}]}}

        def command(second, name):
            return user(f"2026-10-01T10:00:{second}Z", f"<command-message>{name}</command-message>\n<command-name>/{name}</command-name>")
        self.path = write_session(self.tmp.name, "-p", "s1", [
            user("2026-10-01T10:00:00Z", "before"),
            command("01", "recap"),
            assistant("2026-10-01T10:00:02Z", [text("first run"), call("s1", "Skill", skill="recap")]),
            reply("03", "s1", "loaded"),
            user("2026-10-01T10:00:04Z", "Stop hook feedback:\nname what is open", isMeta=True),
            assistant("2026-10-01T10:00:05Z", [call("q1", "AskUserQuestion", questions=[{"question": "which?"}])]),
            reply("06", "q1", "A"),
            command("07", "compact"),
            assistant("2026-10-01T10:00:08Z", [text("still the first run")]),
            user("2026-10-01T10:00:09Z", "another thing"),
            assistant("2026-10-01T10:00:10Z", [text("between"), call("b1", "Bash", command="x")]),
            reply("11", "b1", self.REFUSED, error=True),
            assistant("2026-10-01T10:00:12Z", [call("b2", "Bash", command="cat log")]),
            reply("13", "b2", self.REFUSED),  # printed by a command that worked: no refusal
            assistant("2026-10-01T10:00:14Z", [call("s2", "Skill", skill="personal:recap")]),
            assistant("2026-10-01T10:00:15Z", [text("second run")]),
            command("16", "other"),
            assistant("2026-10-01T10:00:17Z", [text("after")]),
        ])

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(EXTRACT), str(self.path), *args], capture_output=True, text=True)

    def rows(self, *args):
        out = self.run_cli(*args, "--json")
        self.assertEqual(out.returncode, 0, out.stderr)
        return [json.loads(line) for line in out.stdout.splitlines()]

    def test_a_skill_run_ends_at_the_next_thing_the_user_types(self):
        self.assertEqual([(r["run"], r["text"]) for r in self.rows("--skill", "recap", "--kinds", "assistant")],
                         [(1, "first run"), (1, "still the first run"), (2, "second run")])
        self.assertEqual({r["run"] for r in self.rows("--skill", "/recap")}, {1, 2})
        self.assertIn("ASSISTANT 10:00:15 run 2 =====", self.run_cli("--skill", "recap").stdout)
        self.assertEqual(self.rows("--skill", "missing"), [])

    def test_a_skill_run_can_be_narrowed_to_a_tool(self):
        self.assertEqual([(r["run"], r["label"]) for r in self.rows("--skill", "recap", "--tool", "AskUserQuestion")],
                         [(1, "ASK"), (1, "RESULT AskUserQuestion")])

    def test_refusals_are_refused_calls_and_ends_of_turn_with_the_hook(self):
        self.assertEqual([(r["label"], r["hook"], r.get("tool_use_id")) for r in self.rows("--refusals")],
                         [("META", "Stop", None), ("TOOL-RESULT Bash", "show-rule-at-action.sh", "b1")])
        self.assertIn("refused by show-rule-at-action.sh", self.run_cli("--refusals").stdout)
        self.assertEqual(len(self.rows("--refusals", "--skill", "recap")), 1)
        self.assertIn("drop --kinds", self.run_cli("--refusals", "--kinds", "user").stderr)

    def test_a_refusal_that_carries_only_a_reason_is_named_from_its_first_words(self):
        sys.path.insert(0, str(EXTRACT.parent))
        import transcript_items

        def hook(text):
            return transcript_items.refusing_hook({"group": "tools", "error": True, "meta": False,
                                                   "text": "PreToolUse:Bash hook error: " + text})
        self.assertEqual(hook("guard-x refused this call:\n- run hooks/tests/y.sh"), "guard-x")
        self.assertEqual(hook("Not as a question: run hooks/tests/y.sh"), "?")


if __name__ == "__main__":
    unittest.main()
