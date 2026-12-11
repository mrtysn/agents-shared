#!/usr/bin/env python3
"""Every hook test runner (hooks/tests/run-*.sh) is named in project-lifecycle.json's test list.

A runner that exists but is not listed is never run by `project-lifecycle test`: ten were found
that way on 2026-12-10, one of them failing. Run: python3 scripts/tests/test_hook_tests_listed.py
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
commands = " ".join(" ".join(step["run"]) for step in json.loads((ROOT / "project-lifecycle.json").read_text())["test"])
missing = []
for runner in sorted((ROOT / "hooks" / "tests").glob("run-*.sh")):
    name = runner.name[len("run-"):-len(".sh")]
    # Listed by path, or by name in the step that loops over names ("for t in a b c; do ... run-$t.sh").
    if runner.name not in commands and not re.search(r"(?<![\w-])" + re.escape(name) + r"(?![\w-])", commands):
        missing.append(runner.name)
if missing:
    print("hook test runners not in project-lifecycle.json's test list:\n  " + "\n  ".join(missing))
    sys.exit(1)
print("every hook test runner is in the suite")
