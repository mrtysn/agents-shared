#!/usr/bin/env python3
# DESC: 3-way merge one vendored skill file, keeping a local slash-only flag and never mangling a binary
"""
merge-skill-file.py WORK BASE NEW [--label-old TEXT] [--label-new TEXT]

Merges upstream's change BASE -> NEW into WORK, in place. sync-external-skills.sh calls it per file.

- WORK equal to BASE takes NEW as it is, text or binary.
- In a SKILL.md, a `disable-model-invocation:` line that only WORK has, and the LOCAL comments directly
  under the frontmatter that only WORK has, are lifted out before the merge and put back after it.
  They sit beside the description, so any upstream rewording of it used to be reported as a conflict.
- Everything else goes through `git merge-file`.

Exit 0: merged. 1: conflict markers left in WORK. 3: both sides changed a binary; WORK is left as it was.
Anything else is an error, and WORK is untouched.
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile

FLAG = re.compile(r"^disable-model-invocation:.*\n", re.M)
FRONT = re.compile(r"\A---\n(.*?)^---[ \t]*\n", re.S | re.M)
# one or more LOCAL comments at the very top of the body, with the blank lines around them
NOTE = re.compile(r"\A\n*(?:<!-- LOCAL(?:(?!-->).)*-->\n)+", re.S)


def lift(work, base):
    """(work without the local flag and note, flag line, note text)"""
    fm, base_fm = FRONT.match(work), FRONT.match(base)
    if not fm or not base_fm:
        return work, "", ""
    flag = FLAG.search(fm[1])
    if not flag or FLAG.search(base_fm[1]):
        return work, "", ""
    head = "---\n" + fm[1].replace(flag[0], "", 1) + "---\n"
    body = work[fm.end():]
    note = NOTE.match(body)
    text = note[0] if note and note[0].strip() not in base else ""
    rest = body[len(text):]
    # keep the blank line the base has under its frontmatter
    lead = re.match(r"\n*", base[base_fm.end():])[0] if text else ""
    return head + (lead + rest.lstrip("\n") if text else rest), flag[0], text.strip("\n")


def put_back(text, flag, note):
    if not flag:
        return text
    fm = FRONT.match(text)
    if not fm:
        raise ValueError("the merged file has no frontmatter to put disable-model-invocation back into")
    inner = fm[1] if FLAG.search(fm[1]) else fm[1] + flag
    return "---\n" + inner + "---\n" + (note + "\n" if note else "") + text[fm.end():]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("work"), ap.add_argument("base"), ap.add_argument("new")
    ap.add_argument("--label-old", default="base"), ap.add_argument("--label-new", default="upstream")
    a = ap.parse_args()
    raw = [open(p, "rb").read() for p in (a.work, a.base, a.new)]
    work, base, new = raw
    if work == new or new == base:
        return 0
    if work == base:
        with open(a.work, "wb") as f:
            f.write(new)
        return 0
    try:
        work, base, new = (b.decode("utf-8") for b in raw)
        if any("\0" in t for t in (work, base, new)):
            raise UnicodeError
    except UnicodeError:
        return 3
    flag = note = ""
    if os.path.basename(a.work) == "SKILL.md":
        work, flag, note = lift(work, base)
    with tempfile.TemporaryDirectory() as d:
        paths = []
        for name, text in (("work", work), ("base", base), ("new", new)):
            paths.append(os.path.join(d, name))
            with open(paths[-1], "w", encoding="utf-8", newline="") as f:
                f.write(text)
        r = subprocess.run(["git", "merge-file", "-q", "-p", "-L", "local:" + os.path.basename(a.work),
                            "-L", a.label_old, "-L", a.label_new, *paths], capture_output=True)
    if r.returncode < 0 or r.returncode >= 128:
        sys.stderr.write(r.stderr.decode(errors="replace"))
        return 2
    merged = put_back(r.stdout.decode("utf-8"), flag, note)
    with open(a.work, "w", encoding="utf-8", newline="") as f:
        f.write(merged)
    return 1 if r.returncode else 0


if __name__ == "__main__":
    sys.exit(main())
