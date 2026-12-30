#!/usr/bin/env python3
"""Tests for scripts/record-unfixed-trip. Run: python3 scripts/tests/test_record_unfixed_trip.py"""
import datetime
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "record-unfixed-trip"


class RecordUnfixedTrip(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.file = Path(self.folder.name) / "state" / "trips.jsonl"
        self.env = dict(os.environ, UNFIXED_TRIPS_FILE=str(self.file), CLAUDE_CODE_SESSION_ID="session-1")

    def call(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *args], env=self.env, capture_output=True, text=True)

    def record(self, fix_in="repo/hooks/a.sh", *extra):
        return self.call("record", "--what", "the hook refused a valid call", "--reproduce", "run a.sh",
                         "--cost", "2 refused calls", "--fix-in", fix_in, *extra)

    def rows(self, *args):
        return json.loads(self.call("list", "--json", *args).stdout)

    def counts(self):
        return json.loads(self.call("counts").stdout)

    def test_record_and_list(self):
        self.assertEqual(self.record().stdout, "recorded #1\n")
        row = self.rows()[0]
        self.assertEqual((row["what"], row["count"], row["session"]), ("the hook refused a valid call", 1, "session-1"))
        self.assertIn("fix in:     repo/hooks/a.sh", self.call("list").stdout)
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)

    def test_empty_list(self):
        self.assertEqual(self.call("list").stdout, "no open trips\n")
        self.assertEqual(self.counts(), {"open": 0, "repeated": 0, "after_fix": 0, "maybe": 0})

    def test_missing_or_empty_field_is_refused(self):
        self.assertEqual(self.call("record", "--what", "x").returncode, 2)
        self.assertEqual(self.record(" ").returncode, 2)
        self.assertEqual(self.rows(), [])

    def test_same_file_is_shown_before_a_second_trip(self):
        self.record()
        second = self.record()
        self.assertEqual(second.returncode, 3)
        self.assertIn("#1", second.stderr)
        self.assertIn("then `close <id> --fixed", second.stderr)
        self.assertEqual(self.record("repo/hooks/a.sh", "--new").stdout, "recorded #2\n")

    def test_again_counts_and_reopens_a_fixed_trip(self):
        self.record()
        self.call("again", "1")
        self.assertEqual(self.counts(), {"open": 1, "repeated": 1, "after_fix": 0, "maybe": 0})
        self.call("close", "1", "--fixed", "abc1234")
        self.assertEqual(self.counts()["open"], 0)
        self.assertEqual(self.record().returncode, 3)
        self.assertIn("open again", self.call("again", "#1").stdout)
        self.assertEqual(self.counts(), {"open": 1, "repeated": 1, "after_fix": 1, "maybe": 0})

    def test_worst_first(self):
        self.record("repo/a")
        self.record("repo/b")
        self.call("again", "2")
        self.assertEqual([r["id"] for r in self.rows()], ["2", "1"])

    def test_close_needs_a_reason_and_an_open_trip(self):
        self.record()
        self.assertEqual(self.call("close", "1").returncode, 2)
        self.assertEqual(self.call("close", "1", "--dropped", " ").returncode, 2)
        self.assertEqual(self.call("close", "9", "--dropped", "x").returncode, 2)
        self.assertEqual(self.call("close", "1", "--dropped", "one-off").returncode, 0)
        self.assertEqual(self.call("close", "1", "--fixed", "abc").returncode, 2)
        self.assertEqual(self.rows(), [])
        self.assertEqual(len(self.rows("--all")), 1)

    def test_sessions_recording_at_once_lose_nothing(self):
        calls = [subprocess.Popen([sys.executable, str(SCRIPT), "record", "--what", "w", "--reproduce", "r", "--cost", "c",
                                   "--fix-in", "repo/%d" % n], env=self.env, stdout=subprocess.DEVNULL) for n in range(12)]
        for call in calls:
            self.assertEqual(call.wait(), 0)
        self.assertEqual(sorted(int(r["id"]) for r in self.rows()), list(range(1, 13)))

    def test_a_damaged_line_is_named_and_nothing_is_written(self):
        self.record()
        with self.file.open("a") as handle:
            handle.write("not json\n")
        before = self.file.read_text()
        result = self.record("repo/b")
        self.assertEqual(result.returncode, 1)
        self.assertIn("line 2", result.stderr)
        self.assertEqual(self.file.read_text(), before)


WATCH = ("--fixed", "abc1234", "--watch-for", r"port .*config", "--watch-for", r"why ask me",
         "--sample", "Why ask me, it is in the file")
LATER = "why ask me, the port is in the config"


class Watch(unittest.TestCase):
    """The later check of a fix, against made-up transcripts."""

    call, record, rows, counts = (RecordUnfixedTrip.call, RecordUnfixedTrip.record, RecordUnfixedTrip.rows,
                                  RecordUnfixedTrip.counts)

    def setUp(self):
        RecordUnfixedTrip.setUp(self)
        home = Path(self.folder.name) / "home"
        self.transcripts = home / "cfg" / "projects" / "demo"
        self.transcripts.mkdir(parents=True)
        # no running claude is looked up, so no live config folder is read
        tools = home / "bin"
        tools.mkdir()
        (tools / "pgrep").write_text("#!/bin/sh\nexit 1\n")
        (tools / "pgrep").chmod(0o755)
        self.env.update(HOME=str(home), CLAUDE_CONFIG_DIR=str(home / "cfg"),
                        PATH="%s:%s" % (tools, self.env["PATH"]))

    def stamp(self, seconds=0, days=0):
        now = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=seconds, days=days)
        return now.strftime("%Y-%m-%dT%H:%M:%S.000Z")

    def prompt(self, session, text, seconds=60):
        with (self.transcripts / (session + ".jsonl")).open("a") as handle:
            handle.write(json.dumps({"type": "user", "sessionId": session, "timestamp": self.stamp(seconds),
                                     "message": {"role": "user", "content": text}}) + "\n")

    def recheck(self):
        result = self.call("recheck", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        return [m["session"] for m in json.loads(result.stdout)]

    def test_record_with_fixed_is_closed(self):
        self.assertEqual(self.record("repo/a", "--fixed", "abc1234").stdout, "recorded #1, closed as fixed\n")
        self.assertEqual(self.rows(), [])
        row = self.rows("--all")[0]
        self.assertEqual((row["state"], row["closed_by"], row["watch"]), ("fixed", "abc1234", []))

    def test_a_watch_that_cannot_work_writes_nothing(self):
        for extra, said in (
            (("--watch-for", "port", "--sample", "port"), "needs --fixed"),
            (("--fixed", "abc", "--watch-for", "port"), "needs --sample"),
            (("--fixed", "abc", "--sample", "port"), "both or neither"),
            (("--fixed", "abc", "--watch-for", "port", "--sample", "the database"), "no --watch-for pattern matches"),
            (("--fixed", "abc", "--watch-for", "x*", "--sample", "x"), "empty string"),
            (("--fixed", "abc", "--watch-for", "(", "--sample", "x"), "not a regular expression"),
            (("--fixed", " "), "needs its commit"),
        ):
            result = self.record("repo/a", *extra)
            self.assertEqual(result.returncode, 2, extra)
            self.assertIn(said, result.stderr, extra)
        self.assertEqual(self.rows("--all"), [])

    def test_close_takes_a_watch_and_dropped_does_not(self):
        self.record()
        self.assertEqual(self.call("close", "1", "--dropped", "x", "--watch-for", "p", "--sample", "p").returncode, 2)
        self.assertEqual(self.call("close", "1", *WATCH).returncode, 0)
        self.assertEqual(self.rows("--all")[0]["watch"], ["port .*config", "why ask me"])

    def test_recheck_finds_only_a_later_prompt_from_another_session(self):
        self.prompt("session-0", LATER, seconds=-3600)
        self.assertEqual(self.record("repo/a", *WATCH).stdout, "recorded #1, closed as fixed, watched for 45 days\n")
        self.prompt("session-1", LATER)
        self.prompt("session-2", "what colour is it")
        self.prompt("session-3", LATER)
        self.assertEqual(self.recheck(), ["session-3"])
        self.assertEqual(self.recheck(), [])
        self.assertEqual(self.counts(), {"open": 0, "repeated": 0, "after_fix": 0, "maybe": 1})
        stored = self.file.read_text()
        self.assertNotIn("the port is in the config", stored)
        self.assertNotIn("it is in the file", stored)

    def test_list_puts_a_maybe_first(self):
        self.record("repo/open")
        self.record("repo/a", *WATCH)
        self.prompt("session-3", LATER)
        self.recheck()
        self.assertEqual([r["id"] for r in self.rows()], ["2", "1"])
        self.assertEqual([r["id"] for r in self.rows("--all")], ["2", "1"])
        self.assertRegex(self.call("list").stdout, r"maybe back: 1 prompt since the fix, session-3 \S+ UTC\n")

    def test_again_confirms_and_the_next_fix_is_watched_from_then(self):
        self.record("repo/a", *WATCH)
        self.prompt("session-3", LATER)
        self.recheck()
        self.assertIn("open again", self.call("again", "1").stdout)
        self.assertEqual(self.counts(), {"open": 1, "repeated": 1, "after_fix": 1, "maybe": 0})
        self.assertEqual(self.recheck(), [])
        self.assertEqual(self.call("close", "1", "--fixed", "def5678").returncode, 0)
        self.assertEqual(self.rows("--all")[0]["watch"], ["port .*config", "why ask me"])
        self.assertEqual(self.recheck(), [])
        self.prompt("session-4", LATER, seconds=120)
        self.assertEqual(self.recheck(), ["session-4"])

    def test_not_it_clears_and_the_same_prompt_stays_cleared(self):
        self.record("repo/a", *WATCH)
        self.assertEqual(self.call("not-it", "1").returncode, 2)
        self.prompt("session-3", LATER)
        self.recheck()
        self.assertEqual(self.call("not-it", "1").returncode, 0)
        self.assertEqual(self.counts()["maybe"], 0)
        self.assertEqual(self.recheck(), [])

    def test_a_fix_older_than_the_window_is_not_watched(self):
        self.file.parent.mkdir(parents=True)
        then = self.stamp(days=-46)
        self.file.write_text("".join(json.dumps(event) + "\n" for event in (
            {"event": "record", "id": "1", "what": "w", "reproduce": "r", "cost": "c", "fix_in": "f", "at": then},
            {"event": "close", "id": "1", "state": "fixed", "reason": "abc", "watch": ["why ask me"], "at": then})))
        self.prompt("session-3", LATER)
        self.assertEqual(self.recheck(), [])

    def test_an_old_event_file_still_reads(self):
        self.file.parent.mkdir(parents=True)
        then = self.stamp(days=-1)
        self.file.write_text("".join(json.dumps(event) + "\n" for event in (
            {"event": "record", "id": "1", "what": "w", "reproduce": "r", "cost": "c", "fix_in": "f", "looked": None,
             "session": "s", "at": then},
            {"event": "close", "id": "1", "state": "fixed", "reason": "abc", "at": then})))
        self.assertEqual(self.counts(), {"open": 0, "repeated": 0, "after_fix": 0, "maybe": 0})
        self.assertEqual(self.call("recheck").stdout, "recheck: 0 watched fixes, 0 new prompts to judge\n")


if __name__ == "__main__":
    unittest.main()
