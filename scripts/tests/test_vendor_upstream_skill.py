#!/usr/bin/env python3
"""Tests for scripts/vendor-upstream-skill.py against a local upstream repo (VENDOR_GIT_BASE)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "vendor-upstream-skill.py"

GROUPS = """{
  "defaults": {
    "art": false,
    "zeta": false
  },
  "splits": {
    "art": ["zeta"]
  }
}
"""


def git(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


class VendorTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        self.root = t / "root"
        (self.root / "claude" / "skills" / "art" / "skills").mkdir(parents=True)
        (self.root / "claude" / "skill-groups.json").write_text(GROUPS)
        git("init", "-q", cwd=self.root)
        git("config", "user.name", "Test Author", cwd=self.root)
        self.base = t / "base"
        up = self.base / "owner" / "repo.git"
        for name in ("one", "two"):
            d = up / "skills" / name
            d.mkdir(parents=True)
            (d / "SKILL.md").write_text("---\nname: %s\ndescription: x\n---\n" % name)
        git("init", "-q", cwd=up)
        git("config", "uploadpack.allowFilter", "true", cwd=up)
        git("add", ".", cwd=up)
        git("-c", "user.name=u", "-c", "user.email=u@example.com", "commit", "-qm", "init", cwd=up)

    def tearDown(self):
        self.tmp.cleanup()

    def run_tool(self, *args):
        env = dict(os.environ, VENDOR_GIT_BASE=str(self.base))
        return subprocess.run([sys.executable, str(TOOL), *args, "--root", str(self.root), "--delay", "0"],
                              capture_output=True, text=True, env=env)

    def test_unknown_group_fails_and_names_the_flag(self):
        r = self.run_tool("owner/repo", "skills/one/SKILL.md", "--group", "pony")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("no such group: pony", r.stdout)
        self.assertIn("--new-group pony", r.stdout)
        self.assertFalse((self.root / "claude" / "skills" / "pony").exists())

    def test_new_group_creates_plugin_and_off_default(self):
        r = self.run_tool("owner/repo", "skills/one/SKILL.md", "--new-group", "pony", "--description", "Pony skills.")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        g = self.root / "claude" / "skills" / "pony"
        manifest = json.loads((g / ".claude-plugin" / "plugin.json").read_text())
        self.assertEqual((manifest["name"], manifest["description"]), ("pony", "Pony skills."))
        self.assertEqual(manifest["author"], {"name": "Test Author"})
        self.assertTrue((g / "skills" / "one" / "SKILL.md").exists())
        self.assertTrue((g / "skills" / "one" / ".upstream" / "SKILL.md").exists())
        text = (self.root / "claude" / "skill-groups.json").read_text()
        data = json.loads(text)
        self.assertEqual(list(data["defaults"]), ["art", "pony", "zeta"])
        self.assertIs(data["defaults"]["pony"], False)
        self.assertIn('"art": ["zeta"]', text, "the splits block keeps its hand-kept layout")

    def test_new_group_with_plan_takes_several_skills(self):
        plan = Path(self.tmp.name) / "plan.json"
        plan.write_text(json.dumps([{"repo": "owner/repo", "path": "skills/%s/SKILL.md" % n, "dest": "pony"}
                                    for n in ("one", "two")]))
        r = self.run_tool("--plan", str(plan), "--new-group", "pony", "--description", "Pony skills.")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        skills = self.root / "claude" / "skills" / "pony" / "skills"
        self.assertEqual(sorted(p.name for p in skills.iterdir()), ["one", "two"])

    def test_new_group_refuses_existing_name_and_missing_description(self):
        r = self.run_tool("owner/repo", "skills/one/SKILL.md", "--new-group", "art", "--description", "x")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("already exists", r.stderr)
        r = self.run_tool("owner/repo", "skills/one/SKILL.md", "--new-group", "pony")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("needs --description", r.stderr)

    def test_dry_run_creates_nothing(self):
        r = self.run_tool("owner/repo", "skills/one/SKILL.md", "--new-group", "pony", "--description", "x", "--dry-run")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse((self.root / "claude" / "skills" / "pony").exists())
        self.assertNotIn("pony", (self.root / "claude" / "skill-groups.json").read_text())

    def test_failed_skill_leaves_no_empty_group(self):
        r = self.run_tool("owner/repo", "skills/missing/SKILL.md", "--new-group", "pony", "--description", "x")
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse((self.root / "claude" / "skills" / "pony").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
