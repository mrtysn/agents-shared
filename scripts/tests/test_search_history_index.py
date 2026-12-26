#!/usr/bin/env python3
"""Tests that searches started together share one index, against fake transcripts in a temp dir.

Nothing in ~/.claude or ~/.cache is read.   Run: python3 scripts/tests/test_search_history_index.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent
SEARCH = Path(os.environ.get("SEARCH_HISTORY_UNDER_TEST", SCRIPTS / "search-history.py"))
SESSIONS = 300
SEARCHES = 6

# Runs one search with the config dirs pinned to the fake one, and prints how many sessions matched.
RUNNER = """
import importlib.util, sys
sys.path.insert(0, sys.argv[1])
spec = importlib.util.spec_from_file_location("search_history", sys.argv[2])
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
m.config_dirs = lambda: [sys.argv[3]]
print(m.run_search("walnut", limit=0)[2])
"""


class SearchesStartedTogether(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.claude = self.home / "claude"
        project = self.claude / "projects" / "-work-demo"
        project.mkdir(parents=True)
        self.files = [project / f"session-{n}.jsonl" for n in range(SESSIONS)]
        for f in self.files:
            self.add_message(f, "a walnut table")

    def add_message(self, f, text):
        entry = {"type": "user", "timestamp": "2026-01-01T00:00:00Z", "cwd": "/work/demo",
                 "message": {"content": text}}
        with open(f, "a") as fh:
            fh.write(json.dumps(entry) + "\n")

    def search_together(self, searches=SEARCHES):
        env = {**os.environ, "HOME": str(self.home)}
        env.pop("CLAUDE_CODE_SESSION_ID", None)
        runs = [subprocess.Popen([sys.executable, "-c", RUNNER, str(SCRIPTS), str(SEARCH), str(self.claude)],
                                 env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                for _ in range(searches)]
        for run in runs:
            out, err = run.communicate(timeout=60)
            self.assertEqual(run.returncode, 0, err)
            self.assertEqual(out.strip(), str(len(self.files)))

    def indexed(self):
        import sqlite3
        db = sqlite3.connect(self.home / ".cache" / "search-history" / "index.db")
        self.addCleanup(db.close)
        return db.execute("SELECT count(*) FROM messages").fetchone()[0]

    def test_building_the_index(self):
        self.search_together()
        self.assertEqual(self.indexed(), SESSIONS)

    def test_refreshing_the_index(self):
        self.search_together(searches=1)
        for f in self.files:
            self.add_message(f, "a second walnut table")
        new = [self.files[0].with_name(f"new-{n}.jsonl") for n in range(SESSIONS)]
        for f in new:
            self.add_message(f, "a walnut table")
        self.files += new
        self.search_together()
        self.assertEqual(self.indexed(), 3 * SESSIONS)  # each message once


if __name__ == "__main__":
    unittest.main()
