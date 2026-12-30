#!/usr/bin/env python3
"""Tests for scripts/sync-external-skills.sh and merge-skill-file.py against a local upstream (SYNC_GIT_BASE)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com", GIT_COMMITTER_NAME="t",
           GIT_COMMITTER_EMAIL="t@example.com", GIT_CONFIG_GLOBAL="/dev/null", SYNC_FETCH_DELAY="0")
BASE_MD = "---\nname: one\ndescription: old words\n---\n\n# One\n\nline a\nline b\nline c\nline d\nline e\n"
FLAG = "disable-model-invocation: true\n"
NOTE = "<!-- LOCAL: disable-model-invocation added above. The router\ncarries the trigger. -->\n"


class SyncTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        t = Path(tmp.name)
        self.root = t / "root"
        (self.root / "scripts").mkdir(parents=True)
        for f in ("sync-external-skills.sh", "merge-skill-file.py"):
            shutil.copy(SCRIPTS / f, self.root / "scripts")
        self.up = t / "base" / "o" / "r.git"
        self.up.mkdir(parents=True)
        self.env = dict(ENV, SYNC_GIT_BASE="file://%s" % (t / "base"))
        self.git("init", "-q")
        self.git("config", "uploadpack.allowFilter", "true")
        self.git("config", "uploadpack.allowAnySHA1InWant", "true")
        self.upstream({"skills/one/SKILL.md": BASE_MD, "skills/one/ref.md": "r1\nr2\nr3\n",
                       "skills/one/pic.bin": b"\0\1\2"})
        self.dir = self.root / "claude/skills/grp/skills/one"
        self.vendor(self.dir, "skills/one", ["SKILL.md", "ref.md", "pic.bin"])

    def git(self, *a):
        return subprocess.run(["git", *a], cwd=self.up, check=True, capture_output=True, text=True, env=ENV).stdout.strip()

    def upstream(self, files, gone=()):
        for p, text in files.items():
            f = self.up / p
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(text if isinstance(text, bytes) else text.encode())
        for p in gone:
            (self.up / p).unlink()
        self.git("add", "-A")
        self.git("commit", "-qm", "x")
        return self.git("rev-parse", "HEAD")

    def vendor(self, d, updir, files, **extra):
        for f in files:
            for out in (d / f, d / ".upstream" / f):
                out.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(self.up / updir / f, out)
        src = {"repo": "o/r", "path": (updir + "/SKILL.md").lstrip("./"), "files": files,
               "commit": self.git("rev-parse", "HEAD"), "updated": "2026-01-01", **extra}
        (d / "source.json").write_text(json.dumps(src))

    def sync(self, *a):
        r = subprocess.run(["bash", "scripts/sync-external-skills.sh", *a], cwd=self.root, env=self.env,
                           capture_output=True, text=True)
        self.out = r.stdout + r.stderr
        return r.returncode

    def src(self):
        return json.loads((self.dir / "source.json").read_text())

    def read(self, f="SKILL.md"):
        return (self.dir / f).read_text()

    def flag_locally(self):
        md = self.read().replace("---\n\n# One", FLAG + "---\n" + NOTE + "\n# One")
        (self.dir / "SKILL.md").write_text(md)

    def test_slash_only_flag_survives_a_reworded_description(self):
        self.flag_locally()
        new = BASE_MD.replace("old words", "new words,\n  on two lines").replace("line e", "line E")
        sha = self.upstream({"skills/one/SKILL.md": new})
        self.sync()
        self.assertIn("Updated:    1", self.out)
        self.assertEqual(self.read(), new.replace("---\n\n# One", FLAG + "---\n" + NOTE + "\n# One"))
        self.assertIn("+" + FLAG, self.read("override.patch"))
        self.assertEqual(self.read(".upstream/SKILL.md"), new)
        self.assertEqual(self.src()["commit"], sha)

    def test_flag_is_not_doubled_when_upstream_adds_it(self):
        self.flag_locally()
        self.upstream({"skills/one/SKILL.md": BASE_MD.replace("old words\n", "w\n" + FLAG)})
        self.sync()
        self.assertEqual(self.read().count(FLAG), 1)

    def test_local_edit_replayed_and_conflict_finished_without_network(self):
        (self.dir / "SKILL.md").write_text(BASE_MD.replace("line c", "line c, ours"))
        (self.dir / "ref.md").write_text("r1\nr2\nr3\nours\n")
        sha = self.upstream({"skills/one/SKILL.md": BASE_MD.replace("line c", "line c, theirs"),
                             "skills/one/ref.md": "R1\nr2\nr3\n"})
        self.sync()
        self.assertIn("Conflicts:  1", self.out)
        self.assertIn("<<<<<<< local", self.read())
        self.assertEqual(self.read("ref.md"), "R1\nr2\nr3\nours\n")
        self.assertNotEqual(self.src()["commit"], sha)
        self.assertNotEqual(self.sync("--finish"), 0)
        self.assertIn("conflict markers remain in: SKILL.md", self.out)
        self.sync()
        self.assertIn("an earlier conflict is unfinished", self.out)
        (self.dir / "SKILL.md").write_text(BASE_MD.replace("line c", "line c, both"))
        shutil.rmtree(self.up)
        self.assertEqual(self.sync("--finish", "one"), 0, self.out)
        self.assertEqual(self.src()["commit"], sha)
        self.assertIn("+line c, both", self.read("override.patch"))
        self.assertIn("line c, theirs", self.read(".upstream/SKILL.md"))
        self.assertFalse((self.dir / ".sync-pending").exists())

    def test_file_list_follows_upstream(self):
        self.upstream({"skills/one/new.sh": "#!/bin/sh\n", "skills/one/lib/a.test.mjs": "t", "skills/one/test_x.py": "t"},
                      gone=["skills/one/ref.md"])
        self.sync()
        self.assertEqual(self.src()["files"], ["SKILL.md", "new.sh", "pic.bin"])
        self.assertTrue((self.dir / "new.sh").exists() and (self.dir / ".upstream/new.sh").exists())
        self.assertFalse((self.dir / "ref.md").exists())
        self.assertIn("grp:one: +1 -1  +new.sh -ref.md", self.out)

    def test_executable_bit_is_kept(self):
        f = self.up / "skills/one/run.sh"
        f.write_text("x")
        f.chmod(0o755)
        self.upstream({})
        self.sync()
        self.assertTrue(os.access(self.dir / "run.sh", os.X_OK))

    def test_edited_file_is_never_deleted(self):
        (self.dir / "ref.md").write_text("ours\n")
        self.upstream({}, gone=["skills/one/ref.md"])
        self.sync()
        self.assertIn("removed upstream but edited here: ref.md", self.out)
        self.assertEqual(self.read("ref.md"), "ours\n")
        self.assertIn("ref.md", self.src()["files"])

    def test_own_file_at_a_path_upstream_adds_is_kept_and_named(self):
        (self.dir / "extra.md").write_text("ours\n")
        self.upstream({"skills/one/extra.md": "theirs\n"})
        self.sync()
        self.assertEqual(self.read("extra.md"), "ours\n")
        self.assertEqual(self.read(".upstream/extra.md"), "theirs\n")
        self.assertIn("kept our own extra.md", self.out)

    def test_binary(self):
        self.upstream({"skills/one/pic.bin": b"\0\1\3"})
        self.sync()
        self.assertIn("Updated:    1", self.out)
        self.assertEqual((self.dir / "pic.bin").read_bytes(), b"\0\1\3")
        (self.dir / "pic.bin").write_bytes(b"\0ours")
        self.upstream({"skills/one/pic.bin": b"\0\1\4"})
        self.sync()
        self.assertIn("pic.bin(binary, ours kept)", self.out)
        self.assertEqual((self.dir / "pic.bin").read_bytes(), b"\0ours")

    def test_skill_gone_upstream(self):
        self.upstream({"skills/two/SKILL.md": "x"}, gone=["skills/one/SKILL.md"])
        self.sync()
        self.assertIn("gone upstream: no skills/one/SKILL.md", self.out)
        self.assertEqual(self.read(), BASE_MD)

    def test_ignore_manual_and_dry_run_write_nothing(self):
        before = {p: p.read_bytes() for p in self.dir.rglob("*") if p.is_file()}
        self.upstream({"skills/one/SKILL.md": BASE_MD + "more\n", "skills/one/big/x.js": "x"})
        self.sync("--dry-run")
        self.assertIn("Behind, clean:     1", self.out)
        self.assertEqual(before, {p: p.read_bytes() for p in self.dir.rglob("*") if p.is_file()})
        s = self.src()
        (self.dir / "source.json").write_text(json.dumps(dict(s, manual="generated files")))
        self.sync()
        self.assertIn("2 changed or added, 0 removed since %s: generated files" % s["commit"][:7], self.out)
        self.assertEqual(self.read(), BASE_MD)
        (self.dir / "source.json").write_text(json.dumps(dict(s, ignore=["big/*"])))
        self.sync()
        self.assertEqual(self.src()["files"], ["SKILL.md", "pic.bin", "ref.md"])
        self.assertEqual(self.src()["ignore"], ["big/*"])

    def test_size_limit_and_its_accepted_exception(self):
        self.upstream({"skills/one/many/%d.md" % i: "x\n" for i in range(501)})
        self.sync()
        self.assertIn("504 files upstream, over 500", self.out)
        self.assertFalse((self.dir / "many").exists())
        src = dict(self.src(), max_files=510)
        (self.dir / "source.json").write_text(json.dumps(src))
        self.sync()
        self.assertTrue((self.dir / "many/500.md").exists(), self.out)
        self.assertEqual(self.src()["max_files"], 510)
        self.upstream({"skills/one/big.bin": os.urandom(21 << 20)})
        self.sync()
        self.assertIn("over 20;", self.out)
        self.assertFalse((self.dir / "big.bin").exists())
        (self.dir / "source.json").write_text(json.dumps(dict(self.src(), max_mb=30)))
        self.sync()
        self.assertTrue((self.dir / "big.bin").exists(), self.out)

    def test_root_skill_keeps_its_own_list(self):
        self.upstream({"SKILL.md": "root\n", "a.md": "a\n", "other.md": "o\n"})
        d = self.root / "claude/skills/rooted"
        self.vendor(d, ".", ["SKILL.md", "a.md"])
        self.upstream({"SKILL.md": "root 2\n", "more.md": "m\n"}, gone=["a.md"])
        self.sync("rooted")
        self.assertIn("Updated:    1", self.out)
        self.assertEqual(json.loads((d / "source.json").read_text())["files"], ["SKILL.md"])
        self.assertEqual((d / "SKILL.md").read_text(), "root 2\n")
        self.assertFalse((d / "a.md").exists())

    def test_first_failed_fetch_stops_contact(self):
        d = self.root / "claude/skills/aa"
        self.vendor(d, "skills/one", ["SKILL.md"])
        s = json.loads((d / "source.json").read_text())
        (d / "source.json").write_text(json.dumps(dict(s, repo="o/missing")))
        self.upstream({"skills/one/ref.md": "changed\n"})
        self.sync()
        self.assertIn("Failed:     2", self.out)
        self.assertNotEqual(self.sync("--adopt-listing", "one"), 0)


def run_side_by_side():
    """Each test waits on its own git processes in its own folder, so four run at once."""
    tests = list(unittest.defaultTestLoader.loadTestsFromTestCase(SyncTest))

    def one(test):
        result = unittest.TestResult()
        test.run(result)
        return result
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(one, tests))
    bad = [b for r in results for b in r.failures + r.errors]
    for test, trace in bad:
        print("FAIL %s\n%s" % (test.id(), trace))
    print("external skill sync: %d passed, %d failed" % (len(tests) - len(bad), len(bad)))
    return 1 if bad or not tests else 0


if __name__ == "__main__":
    if len(sys.argv) > 1:
        unittest.main()
    sys.exit(run_side_by_side())
