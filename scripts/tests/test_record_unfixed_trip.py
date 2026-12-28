#!/usr/bin/env python3
"""Tests for scripts/record-unfixed-trip. Run: python3 scripts/tests/test_record_unfixed_trip.py"""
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
        self.assertEqual(self.counts(), {"open": 0, "repeated": 0, "after_fix": 0})

    def test_missing_or_empty_field_is_refused(self):
        self.assertEqual(self.call("record", "--what", "x").returncode, 2)
        self.assertEqual(self.record(" ").returncode, 2)
        self.assertEqual(self.rows(), [])

    def test_same_file_is_shown_before_a_second_trip(self):
        self.record()
        second = self.record()
        self.assertEqual(second.returncode, 3)
        self.assertIn("#1", second.stderr)
        self.assertEqual(self.record("repo/hooks/a.sh", "--new").stdout, "recorded #2\n")

    def test_again_counts_and_reopens_a_fixed_trip(self):
        self.record()
        self.call("again", "1")
        self.assertEqual(self.counts(), {"open": 1, "repeated": 1, "after_fix": 0})
        self.call("close", "1", "--fixed", "abc1234")
        self.assertEqual(self.counts()["open"], 0)
        self.assertEqual(self.record().returncode, 3)
        self.assertIn("open again", self.call("again", "#1").stdout)
        self.assertEqual(self.counts(), {"open": 1, "repeated": 1, "after_fix": 1})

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


if __name__ == "__main__":
    unittest.main()
