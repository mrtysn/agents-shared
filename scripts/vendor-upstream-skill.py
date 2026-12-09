#!/usr/bin/env python3
# DESC: Copy upstream skills into agents-shared as external skills (files, pristine .upstream base, source.json)
"""
Vendor one or more skills from GitHub into this repo as external skills, the way the manual steps
in CLAUDE.md ("Adding a new external skill") describe, in one go:

  claude/skills/<name>/                     a flat skill, or
  claude/skills/<group>/skills/<name>/      a skill inside an existing group, or a new one (--new-group)
    <every file under the skill's upstream directory>
    .upstream/<the same files>              pristine base for the 3-way merge in sync-external-skills.sh
    source.json                             repo, path, files, commit, updated

One blobless clone per upstream repo (then a single batched fetch of the skill directories),
paced by --delay seconds; the first failed git command stops all further contact with GitHub.

Usage:
    scripts/vendor-upstream-skill.py <owner/repo> <path/to/SKILL.md> (--group NAME | --flat) [--dry-run]
    scripts/vendor-upstream-skill.py <owner/repo> <path/to/SKILL.md> --new-group NAME --description TEXT
    scripts/vendor-upstream-skill.py --plan plan.json [--new-group NAME --description TEXT] [--dry-run]

plan.json is [{"repo": "...", "path": ".../SKILL.md", "dest": "<group>" | "flat", "ignore": [...]}, ...].
--new-group creates the group the skills go into: claude/skills/NAME/.claude-plugin/plugin.json with
TEXT as its description, and "NAME": false under defaults in claude/skill-groups.json, so it starts
off everywhere and is switched on per repo (enable-skill-group.zsh). It refuses a name that already
exists, and it is created only once a skill is about to be written into it. Without it, a --group
name that does not exist fails ("no such group"), so a typo never makes a group.
`ignore` (optional, also --ignore GLOB on the command line, repeatable) lists skill-dir-relative
globs of upstream files deliberately not vendored, matched like sync-external-skills.sh matches
source.json's "ignore" (a `*` crosses `/`); they are left out of the copy and recorded in source.json.
Prints one JSON object per skill on stdout. Refuses a skill whose SKILL.md sits at the repo root
(its directory is the whole repo), more than 500 files or 20 MB after ignores, and an existing destination.

Environment: VENDOR_GIT_BASE overrides https://github.com (used by the tests, which clone local repos).
"""
import argparse
import datetime
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

DEFAULT_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
MAX_FILES = 500
MAX_BYTES = 20 * 1024 * 1024


def run(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("%s -> %s" % (" ".join(cmd[:3]), r.stderr.strip()[:300]))
    return r.stdout


def destination(root, dest, name, new_group=None):
    skills = os.path.join(root, "claude", "skills")
    if dest == "flat":
        return os.path.join(skills, name)
    if dest != new_group and not os.path.isdir(os.path.join(skills, dest, "skills")):
        raise ValueError("no such group: %s (to create it, pass --new-group %s --description TEXT)" % (dest, dest))
    return os.path.join(skills, dest, "skills", name)


def check_new_group(root, name):
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name):
        raise ValueError("group name must be lowercase kebab-case: %s" % name)
    if os.path.exists(os.path.join(root, "claude", "skills", name)):
        raise ValueError("already exists: claude/skills/%s (use --group %s)" % (name, name))
    if not os.path.isfile(os.path.join(root, "claude", "skill-groups.json")):
        raise ValueError("no claude/skill-groups.json under %s" % root)


def create_group(root, name, description):
    """The plugin folder, and the group's off-by-default entry in claude/skill-groups.json."""
    gdir = os.path.join(root, "claude", "skills", name)
    os.makedirs(os.path.join(gdir, ".claude-plugin"))
    os.makedirs(os.path.join(gdir, "skills"))
    manifest = {"name": name, "description": description, "version": "1.0.0"}
    author = subprocess.run(["git", "config", "user.name"], cwd=root, capture_output=True, text=True).stdout.strip()
    if author:
        manifest["author"] = {"name": author}
    with open(os.path.join(gdir, ".claude-plugin", "plugin.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
        f.write("\n")
    # Rewrite only the defaults block, so the hand-kept layout of the rest of the file stays as it is.
    path = os.path.join(root, "claude", "skill-groups.json")
    with open(path, encoding="utf-8") as f:
        text = f.read()
    defaults = json.loads(text)["defaults"]
    defaults[name] = False
    block = '"defaults": {\n' + ",\n".join(
        "    %s: %s" % (json.dumps(k), json.dumps(defaults[k])) for k in sorted(defaults)) + "\n  }"
    new_text, n = re.subn(r'"defaults":\s*\{[^{}]*\}', lambda _: block, text, count=1)
    if n != 1:
        raise OSError("could not find the defaults block in %s" % path)
    with open(path, "w", encoding="utf-8") as f:
        f.write(new_text)


def vendor_repo(root, repo, entries, base, new_group=None):
    """entries: list of (path, dest, ignore). Returns one result dict per entry."""
    results = []
    work = tempfile.mkdtemp(prefix="vendor-")
    d = os.path.join(work, "repo")
    run(["git", "clone", "-q", "--depth=1", "--filter=blob:none", "--no-checkout",
         "%s/%s.git" % (base, repo), d])
    sha = run(["git", "rev-parse", "HEAD"], cwd=d).strip()
    dirs = []
    for path, dest, ignore in entries:
        sdir = os.path.dirname(path)
        if sdir in ("", "."):
            results.append({"repo": repo, "path": path, "ok": False,
                            "error": "SKILL.md at the repo root: its directory is the whole repo"})
            continue
        dirs.append((path, dest, sdir, ignore))
    if dirs:
        run(["git", "sparse-checkout", "set", "--cone"] + sorted({x[2] for x in dirs}), cwd=d)
        run(["git", "checkout", "-q"], cwd=d)
    for path, dest, sdir, ignore in dirs:
        res = {"repo": repo, "path": path, "dest": dest}
        try:
            name = os.path.basename(sdir)
            target = destination(root, dest, name, new_group)
            if os.path.exists(target):
                raise ValueError("already exists: %s" % os.path.relpath(target, root))
            listing = [x for x in run(["git", "ls-tree", "-r", "HEAD", "--", sdir], cwd=d).split("\n") if x]
            if not listing:
                raise ValueError("%s is not in %s at upstream HEAD %s: the skill was moved, renamed or "
                                 "folded into another one there (list the upstream skills/ folder to see)"
                                 % (sdir, repo, sha[:7]))
            files, total, dropped = [], 0, 0
            for line in listing:
                meta, rel = line.split("\t", 1)
                mode = meta.split()[0]
                skill_rel = rel[len(sdir) + 1:]
                if any(fnmatch.fnmatchcase(skill_rel, pat) for pat in ignore):
                    dropped += 1
                    continue
                files.append((skill_rel, mode))
                total += os.path.getsize(os.path.join(d, rel))
            if not files or not any(f == "SKILL.md" for f, _ in files):
                raise ValueError("no SKILL.md under %s" % sdir)
            if len(files) > MAX_FILES or total > MAX_BYTES:
                raise ValueError("too large (%d files, %.1f MB); add ignore globs or vendor by hand"
                                 % (len(files), total / 1048576))
            res.update({"name": name, "target": os.path.relpath(target, root), "files": len(files),
                        "ignored": dropped, "ok": True})
            res["_plan"] = (target, sdir, files, ignore)
        except (ValueError, OSError, RuntimeError) as e:
            res.update({"ok": False, "error": str(e)})
        results.append(res)
    res_by_path = {r["path"]: r for r in results}
    return sha, d, res_by_path, work


def write_skill(d, repo, path, sha, plan):
    target, sdir, files, ignore = plan
    os.makedirs(target)
    for rel, mode in files:
        src = os.path.join(d, sdir, rel)
        for out in (os.path.join(target, rel), os.path.join(target, ".upstream", rel)):
            os.makedirs(os.path.dirname(out), exist_ok=True)
            shutil.copyfile(src, out)
            if mode == "100755":
                os.chmod(out, 0o755)
    source = {"repo": repo, "path": path, "files": sorted(r for r, _ in files), "commit": sha,
              "updated": datetime.date.today().isoformat()}
    if ignore:
        source["ignore"] = list(ignore)
    with open(os.path.join(target, "source.json"), "w", encoding="utf-8") as f:
        json.dump(source, f, indent=2, ensure_ascii=False)
        f.write("\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("repo", nargs="?")
    ap.add_argument("path", nargs="?")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--group")
    g.add_argument("--flat", action="store_true")
    g.add_argument("--new-group", metavar="NAME", help="create this group and vendor into it (needs --description)")
    ap.add_argument("--description", help="the new group's plugin.json description (with --new-group)")
    ap.add_argument("--ignore", action="append", default=[], metavar="GLOB",
                    help="skill-dir-relative glob of upstream files not to vendor (repeatable)")
    ap.add_argument("--plan", help="JSON file: [{repo, path, dest, ignore?}]")
    ap.add_argument("--dry-run", action="store_true", help="clone and check, write nothing")
    ap.add_argument("--delay", type=float, default=2.0)
    ap.add_argument("--root", default=DEFAULT_ROOT, help="agents-shared checkout (default: this one)")
    args = ap.parse_args()

    if args.new_group:
        if not (args.description or "").strip():
            ap.error("--new-group needs --description TEXT (the group's plugin.json description)")
        try:
            check_new_group(args.root, args.new_group)
        except ValueError as e:
            ap.error(str(e))
    elif args.description:
        ap.error("--description is only for --new-group")

    if args.plan:
        plan = json.load(open(args.plan, encoding="utf-8"))
    elif args.repo and args.path and (args.group or args.flat or args.new_group):
        plan = [{"repo": args.repo, "path": args.path,
                 "dest": "flat" if args.flat else (args.group or args.new_group), "ignore": args.ignore}]
    else:
        ap.error("give <repo> <path> with --group/--flat/--new-group, or --plan")

    base = os.environ.get("VENDOR_GIT_BASE", "https://github.com")
    by_repo, seen, out = {}, set(), []
    for e in plan:
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", e["repo"]) or not e["path"].endswith("SKILL.md"):
            out.append({"repo": e["repo"], "path": e["path"], "ok": False,
                        "error": "expected <owner/repo> and a path ending in SKILL.md"})
            continue
        if (e["repo"], e["path"]) in seen:
            out.append({"repo": e["repo"], "path": e["path"], "ok": False, "error": "listed twice in the plan"})
            continue
        seen.add((e["repo"], e["path"]))
        by_repo.setdefault(e["repo"], []).append((e["path"], e["dest"], list(e.get("ignore") or [])))

    failed_git = False
    group_made = False
    for n, (repo, entries) in enumerate(by_repo.items()):
        if failed_git:
            out += [{"repo": repo, "path": p, "ok": False, "error": "skipped after an earlier git failure"} for p, _, _ in entries]
            continue
        if n:
            time.sleep(args.delay)
        try:
            sha, d, results, work = vendor_repo(args.root, repo, entries, base, args.new_group)
        except RuntimeError as e:
            failed_git = True
            out += [{"repo": repo, "path": p, "ok": False, "error": "git failed, no further requests: %s" % e} for p, _, _ in entries]
            continue
        for r in results.values():
            planned = r.pop("_plan", None)
            if planned and not args.dry_run:
                try:
                    if r["dest"] == args.new_group and not group_made:
                        create_group(args.root, args.new_group, args.description.strip())
                        group_made = True
                    write_skill(d, repo, r["path"], sha, planned)
                except OSError as e:
                    r.update({"ok": False, "error": str(e)})
            r["commit"] = sha
            out.append(r)
        shutil.rmtree(work, ignore_errors=True)

    for r in out:
        print(json.dumps(r, ensure_ascii=False))
    sys.exit(0 if all(r.get("ok") for r in out) else 1)


if __name__ == "__main__":
    main()
