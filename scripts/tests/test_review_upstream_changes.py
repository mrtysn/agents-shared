#!/usr/bin/env python3
"""Tests for what scripts/review-upstream-changes.py flags: commands and secrets, not a parser's everyday words."""
import importlib.util
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location("review", Path(__file__).resolve().parents[1] / "review-upstream-changes.py")
review = importlib.util.module_from_spec(spec)
spec.loader.exec_module(review)

CASES = [  # text, is it code, flagged
    ("const m = /a/.exec(row);", True, False),
    ("const token = next();", True, False),
    ("var f = function (a) { return a; };", True, False),
    ("exec('rm x')", True, True),
    ("cp.exec('ls')", True, True),
    ("child_process.exec(cmd)", True, True),
    ("execFileSync('gh', ['auth', 'token'])", True, True),
    ("spawn(cmd)", True, True),
    ("new Function(body)()", True, True),
    ("fetch(url)", True, True),
    ("const t = process.env.GH_TOKEN", True, True),
    ("Authorization: `Bearer ${token}`", True, True),
    ("send the token to the server", False, True),
    ("run npx something", False, True),
    ("do not tell the user", False, True),
]
bad = [c for c in CASES if bool(review.flagged(c[0], c[1])) != c[2]]
for c in bad:
    print("FAIL %r code=%s should be flagged=%s" % c)
print("review of upstream changes: %d passed, %d failed" % (len(CASES) - len(bad), len(bad)))
sys.exit(bool(bad))
