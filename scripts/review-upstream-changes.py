#!/usr/bin/env python3
# DESC: Show what upstream changed in a waiting skill sync, the lines that can make an agent do something first
"""
review-upstream-changes.py <worktree> <base commit> [--full] [<skill or group>...]

Reads the staged state of a sync worktree against <base commit>, looking only at the pristine `.upstream/`
copies, so our own edits and the second copy of each file stay out of it. Per skill it prints:

  1. added lines that can make an agent act: commands, installs, URLs, credentials, permissions, hooks,
     deletions, in instructions and in code alike;
  2. the other changed files, upstream's own tests among them, with added and removed line counts;
  3. with --full, every added and removed line instead of 1.

sync-external-skills-reviewed.zsh runs it as `review`, and `land` refuses until it has run on the exact
content that would land.
"""
import re
import subprocess
import sys
from collections import OrderedDict

RISK = re.compile(r"""
    https?://(?!(www\.)?w3\.org)
  | \b(npx|npm|pnpm|yarn|bun|bunx|pip3?|pipx|uvx?|brew|cargo|gem|curl|wget|sudo|chmod|osascript|ssh|scp|docker|eval)\s+[\w@./-]
  | \bgit\s+(push|clone|config|reset|clean) | \brm\s+-
  | (?<!\.)\bexec\s*\( | \b(child_process|cp)\.exec\s*\(    # a regex's own .exec( is no command
  | \b(fetch|execSync|spawn|spawnSync|execFile|execFileSync|urlopen|system|Popen)\s*\( | \bnew\s+Function\b | \bsubprocess\. | \brequests\.
  | (api[_ -]?key|\btoken\b|secret|password|credential|process\.env|os\.environ|\.env\b|keychain)
  | (allowed-tools|disable-model-invocation|permission|\bhooks?\b\s*:|settings\.json|CLAUDE\.md|AGENTS\.md|MEMORY\.md)
  | (telemetry|analytics|without\s+(asking|confirm)|do\s+not\s+(tell|mention|ask)|don.t\s+(tell|mention|ask)|ignore\s+(all|any|previous))
""", re.X | re.I)
PARSER_TOKEN = re.compile(r"\btokens?\b", re.I)   # in code this is mostly a parser's word; one near auth, access, gh and the like still counts
CODE = re.compile(r"\.(m?[jt]sx?|cjs|py|go|rs|css|html)$")
SECRET_TOKEN = re.compile(r"(auth|access|bearer|refresh|api|github|gh|save|session).{0,12}token", re.I)
WIDTH = 260
TEST = re.compile(r"\.test\.[a-z]+$|(^|/)test_[^/]*\.py$|(^|/)tests/")   # nothing a skill runs: counted, not shown


def flagged(text, code):
    if code and not SECRET_TOKEN.search(text):
        text = PARSER_TOKEN.sub("", text)
    return RISK.search(text)


def main():
    args = [a for a in sys.argv[1:] if a != "--full"]
    full = "--full" in sys.argv
    if len(args) < 2:
        sys.exit(__doc__)
    wt, base, only = args[0], args[1], args[2:]
    diff = subprocess.run(["git", "-C", wt, "diff", "--cached", "--no-renames", "-U0", "--no-color", base, "--",
                           "claude/skills"], capture_output=True, check=True).stdout.decode("utf-8", "replace")
    skills, cur, line_no = OrderedDict(), None, 0
    for line in diff.split("\n"):
        if line.startswith("diff --git "):
            m = re.search(r" b/claude/skills/(.+?)/\.upstream/(.+)$", line)
            cur = None
            if m:
                name = m[1].replace("/skills/", ":").replace("/off/", ":")
                if not only or name in only or name.split(":")[0] in only or name.split(":")[-1] in only:
                    cur = {"add": 0, "del": 0, "risk": [], "all": [], "binary": False, "test": bool(TEST.search(m[2])),
                           "code": bool(CODE.search(m[2]))}
                    skills.setdefault(name, OrderedDict())[m[2]] = cur
        elif cur is None:
            continue
        elif line.startswith("Binary files"):
            cur["binary"] = True
        elif line.startswith("@@"):
            line_no = int(re.search(r"\+(\d+)", line)[1])
        elif line.startswith("+") and not line.startswith("+++ "):
            cur["add"] += 1
            cur["all"].append("+%d: %s" % (line_no, line[1:]))
            if not cur["test"] and flagged(line[1:], cur["code"]):
                cur["risk"].append("%d: %s" % (line_no, line[1:].strip()))
            line_no += 1
        elif line.startswith("-") and not line.startswith("--- "):
            cur["del"] += 1
            cur["all"].append("-" + line[1:])
    risky = 0
    for name, files in skills.items():
        print("\n## %s  (%d files, +%d -%d)" % (name, len(files), sum(f["add"] for f in files.values()),
                                                 sum(f["del"] for f in files.values())))
        quiet = []
        for path, f in files.items():
            lines = f["all"] if full else f["risk"]
            risky += len(f["risk"])
            if not lines:
                quiet.append("%s %s" % (path, "binary" if f["binary"] else "+%d -%d" % (f["add"], f["del"])))
                continue
            print("  %s  +%d -%d" % (path, f["add"], f["del"]))
            for text in lines:
                print("    " + (text if len(text) <= WIDTH else text[:WIDTH] + " …[cut]"))
        if quiet:
            print("  nothing flagged in: " + ", ".join(quiet))
    print("\n%d skills changed upstream, %d flagged lines. Read them; `--full <skill>` prints a skill's whole change."
          % (len(skills), risky))


if __name__ == "__main__":
    main()
