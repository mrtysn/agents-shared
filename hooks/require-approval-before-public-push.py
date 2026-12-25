#!/usr/bin/env python3
# DESC: PreToolUse hook on Bash — refuses a git push to a public GitHub repo until the push says what it discloses
"""Refuse a push to a public repository that has not been cleared for personal content.

Pushing to a public repo publishes; a force-push afterwards does not unpublish, because
GitHub keeps serving the commits by id. The rule (claude/rules/commit-atomically-as-you-build.md)
is that new personal information goes to a public repo only after the user approves it item
by item. This hook enforces it at the push, for GitHub remotes whose visibility is PUBLIC.

A push to a public repo passes when the command carries one of two markers, in a comment:

  git push  # public-push: no personal content
      The agent states that the outgoing commits add no personal information. Refused when
      those commits add or change an image, video, audio or PDF file: a picture of private
      work is the disclosure this marker cannot vouch for.

  git push  # public-push: user approved "<the user's words>"
      The quotation (8+ characters, case and spacing ignored) must appear in a prompt the
      user typed, an answer they gave to an AskUserQuestion, or an answer they submitted on a
      decision form (`project-lifecycle decision-wait FORM`, read from FORM.answers.json: each
      note's text, and each pick as "<question id>: <option id>"), later than this session's
      previous approved push to the same repo. One answer can approve pushes to several repos:
      once it has approved a push to one repo, it approves a push to another only if the
      question it answered (or the prompt that holds it) names that repo.

A push that sends no new commits (a rewind, a branch delete, an up-to-date push) passes with
no marker. The hook runs before the command, so when a commit is made earlier in the same
command (commit, merge, pull, cherry-pick, revert, am or rebase, then the push) that commit
does not exist yet: it counts as outgoing (even when other commits are already unpushed, and both
are checked), and for the media check what it will contain is derived from the command itself: a
pathspec commit takes the named paths, `commit -a` the modified tracked files, a bare commit what is
staged now, and untracked files count only when a `git add` earlier in the command names them. A form
this hook does not confidently recognise (`add -A`, `.` or `-u`, `--amend`, `-i`, `git mv`, merge, pull,
rebase, stash, `-C`, any other command that may stage or commit) falls back to every changed, staged and untracked file.
Heredoc bodies are text, not commands,
and are skipped when looking for a push. The repo is worked out from `cd` and `git -C`. A push after
`pushd`, `popd` or `cd -`, or inside ( ) that hold a `cd`, is refused unless it names an absolute
`-C`: this hook does not follow those. A push written as `git --git-dir=…`, `git --no-pager push` or
`git -P push` is not handled. Private, internal and non-GitHub remotes pass. Visibility comes from `gh repo view`,
cached a day under ${XDG_CACHE_HOME:-~/.cache}/agents-shared/repo-visibility/ (a cached PUBLIC is
asked again before a refusal, so a repo just made private is not refused for a day); when it cannot be
found the push is refused. Provenance: 2026-11-10, a site rebuild full of new personal content
went to a public repo in a routine push, and the user said "we will only commit such sensitive
data after my individual approvals".
"""

import json
import os
import re
import shlex
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))

MIN_QUOTE = 8
CACHE_SECONDS = 86400
MEDIA = re.compile(r"\.(png|jpe?g|gif|webp|avif|heic|bmp|tiff?|svg|ico|mp4|mov|webm|mkv|m4v|mp3|wav|m4a|ogg|flac|pdf)$", re.I)
PUSH = re.compile(r"(?:^|[;&|(\n])\s*git((?:\s+-[Cc]\s+\S+)*)\s+push\b([^;&|\n#]*)")
# Something earlier in the same command that makes new commits before the push runs.
MAKES_COMMITS = re.compile(r"(?:^|[;&|(\n])\s*git(?:\s+-[Cc]\s+\S+)*\s+(?:commit|merge|pull|cherry-pick|revert|am|rebase)\b")
# A heredoc: its opening line, then its body up to the line holding only its delimiter.
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n.*?\n\s*\2\s*(?:\n|$)", re.S)
# `$(cat <<'EOF' ... EOF)` as a commit message: replaced by a plain word before the command is read.
CAT_HEREDOC = re.compile(r"\$\(\s*cat\s*<<-?\s*(['\"]?)(\w+)\1[^\n]*\n.*?\n[ \t]*\2[ \t]*\n?\s*\)", re.S)
REDIRECT = re.compile(r"(?:^|\s)\d*(?:>>?|<)&?\s*(?:[^\s&|;<>]+)?")
GIT_CMD = re.compile(r"^(?:\w+=\S*\s+)*git((?:\s+-[Cc]\s+\S+)*)\s+([a-z][\w-]*)\b(.*)$", re.S)
# Git commands that neither stage nor commit anything.
READ_ONLY = {"status", "diff", "log", "show", "fetch", "rev-parse", "remote", "ls-files", "describe", "config", "tag", "push"}
COMMIT_FLAGS = {"--quiet", "--verbose", "--no-verify", "--allow-empty", "--allow-empty-message", "--signoff",
                "--no-gpg-sign", "--only", "--no-post-rewrite", "--no-edit"}
COMMIT_VALUE_FLAGS = {"--message", "--file"}
ADD_FLAGS = {"-v", "--verbose", "--ignore-errors", "-N", "--intent-to-add"}
MARK_CODE = re.compile(r"#\s*public-push:\s*no personal content", re.I)
MARK_USER = re.compile(r'#\s*public-push:\s*user approved\s+"([^"]+)"', re.I)

COMMIT_FIRST = ("Commit first, then push as a separate command, so the hook reads the commit itself "
                "instead of guessing what this command will commit.")

HOW = (
    "Before pushing, list what the outgoing commits make public that was not public before:\n"
    "names of people or companies, contact addresses, clients, business terms or prices,\n"
    "unreleased projects, private repos described, screenshots or images of private work.\n\n"
    "  - Nothing of that kind: add  # public-push: no personal content  to the command.\n"
    "  - Anything of that kind: show the list to the user, ask with AskUserQuestion, push only\n"
    "    what they approve, and add  # public-push: user approved \"<their words>\"  to the command.\n\n"
    "Unapproved work stays committed locally, on a branch with no upstream."
)


# The repo whose PUBLIC answer came from the cache. A repo made private keeps a cached PUBLIC for up
# to CACHE_SECONDS, so before refusing on it the hook asks gh once more; if gh fails, the cache stands.
CACHED_PUBLIC = None


def refuse(reason):
    if CACHED_PUBLIC:
        live = visibility(*CACHED_PUBLIC, fresh=True)
        if live and live.upper() != "PUBLIC":
            sys.exit(0)
    print("BLOCKED: " + reason + "\n\n" + HOW, file=sys.stderr)
    sys.exit(2)


def norm(s):
    return " ".join(s.lower().split())


def git(cwd, *args):
    r = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, timeout=10)
    return r.stdout if r.returncode == 0 else None


def expand(target, assigned):
    """A cd or -C target as the shell would see it: $VAR expanded unless single-quoted, from
    the command's own assignments first (D=/repo; git -C $D push), then the environment."""
    if target.startswith("'"):
        return os.path.expanduser(target.strip("'"))
    def sub(m):
        name = m.group(1) or m.group(2)
        return assigned.get(name, os.environ.get(name, m.group(0)))
    t = re.sub(r"\$\{(\w+)\}|\$(\w+)", sub, target)
    return os.path.expanduser(t.strip("'\""))


def unresolved(d):
    if "$" in d:
        refuse(f"could not tell which repo this push is from: {d!r} holds a variable this hook cannot "
               "resolve. Write the repo's path out in full (git -C /full/path push), then push again.")
    return d


def inside_quotes_or_comment(s):
    """The positions of s that the shell reads as quoted text or as a comment."""
    inside, state, i = set(), None, 0
    while i < len(s):
        c = s[i]
        if state is None:
            if c == "\\":
                i += 2
                continue
            if s.startswith("$'", i):  # $'…': a backslash escapes the quote inside it
                state, i = "$", i + 2
                continue
            if c in "'\"":
                state = c
            elif c == "#" and (i == 0 or s[i - 1] in " \t\n;&|("):
                state = "#"
        else:
            if state == "#" and c == "\n":
                state = None
                continue
            inside.add(i)
            if state in ('"', "$") and c == "\\":
                inside.add(i + 1)
                i += 2
                continue
            if c == ("'" if state == "$" else state):
                state = None
        i += 1
    return inside


def command_words(pattern, before):
    """Matches of pattern, whose group "at" is the first word of a command. A command starts at the
    start of the text, after ; & |, or on a new line; nothing inside a quoted string or a comment is
    one."""
    quoted = inside_quotes_or_comment(before)
    for m in re.finditer(pattern, before):
        if m.start("at") not in quoted:
            yield m


def joined(text):
    """text with continued lines joined: an odd number of backslashes at a line's end continues it."""
    return re.sub(r"(?<!\\)((?:\\\\)*)\\\n", r"\1  ", text)


def assignments(before):
    assigned = {}
    for m in command_words(r"(?:^|(?<=[;&|\n]))[ \t]*(?P<at>(?P<name>[A-Za-z_]\w*)=(?P<value>\"[^\"]*\"|'[^']*'|[^\s;&|]+))",
                           before):
        value = m.group("value")
        assigned[m.group("name")] = expand(value, assigned) if not value.startswith("'") else value.strip("'")
    return assigned


def refuse_untracked_move(command, start, git_opts):
    """Refuses a push whose folder is set in a way repo_dir does not follow."""
    before = joined(command[:start])
    opt = re.findall(r"-C\s+(\S+)", git_opts)
    if opt and os.path.isabs(expand(opt[-1], assignments(before))):
        return
    word = r"(?:^|(?<=[;&|\n(]))[ \t]*(?P<at>%s)"
    moved = any(command_words(word % r"(?:pushd|popd)(?![\w-])|cd[ \t]+-(?![\w-])", before))
    # The ( and $( still open at the push, each marked when a cd was run inside it.
    quoted = inside_quotes_or_comment(before)
    cds = {m.start("at") for m in command_words(word % r"cd(?![\w-])", before)}
    open_groups = []
    for i, c in enumerate(before):
        if i in cds and open_groups:
            open_groups[-1] = True
        elif i not in quoted and c == "(":
            open_groups.append(False)
        elif i not in quoted and c == ")" and open_groups:
            open_groups.pop()
    if moved or any(open_groups):
        refuse("the hook cannot tell which repo this push is from: pushd, popd, `cd -` or a cd inside ( ) "
               "comes before it. Put the repo's full path on the push (git -C /full/path push), commit in a "
               "separate call, then push again.")


def repo_dir(command, start, git_opts, cwd):
    before = joined(command[:start])
    assigned = assignments(before)
    opt = re.findall(r"-C\s+(\S+)", git_opts)
    if opt:
        d = expand(opt[-1], assigned)
        if os.path.isabs(d):
            return unresolved(os.path.normpath(d))
    # Each cd moves from where the one before it left the shell, so a relative cd after an
    # absolute one resolves against that, not against the session's cwd.
    d = cwd
    for m in command_words(r"(?:^|(?<=[;&|\n]))[ \t]*(?P<at>cd)[ \t]+(?P<to>\"[^\"\n]+\"|'[^'\n]+'|[^\s;&|]+)"
                           r"[ \t]*(?=&&|\|\||;|\n|#)", before):
        t = expand(m.group("to"), assigned)
        d = os.path.normpath(t if os.path.isabs(t) else os.path.join(d, t))
    # A relative -C starts from where the cds left the shell.
    if opt:
        d = os.path.normpath(os.path.join(d, expand(opt[-1], assigned)))
    return unresolved(d)


def github_slug(url):
    m = re.match(r"(?:git@github\.com:|ssh://git@github\.com/|https://(?:[^@/]+@)?github\.com/)([^/]+)/([^/]+?)(?:\.git)?/?$", url.strip())
    return (m.group(1), m.group(2)) if m else None


def visibility(owner, name, fresh=False):
    """The repo's visibility from gh, cached a day; `fresh` skips the cache. Sets CACHED_PUBLIC when
    the answer is a cached PUBLIC, so a refusal re-checks it first."""
    global CACHED_PUBLIC
    base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    path = os.path.join(base, "agents-shared", "repo-visibility", f"{owner}__{name}")
    try:
        if not fresh and time.time() - os.path.getmtime(path) < CACHE_SECONDS:
            with open(path) as fh:
                vis = fh.read().strip()
            CACHED_PUBLIC = (owner, name) if vis.upper() == "PUBLIC" else None
            return vis
    except OSError:
        pass
    try:
        r = subprocess.run(["gh", "repo", "view", f"{owner}/{name}", "--json", "visibility", "-q", ".visibility"],
                           capture_output=True, text=True, timeout=8)
    except (OSError, subprocess.TimeoutExpired):
        return None
    vis = r.stdout.strip()
    if r.returncode != 0 or not vis:
        return None
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write(vis + "\n")
    return vis


def outgoing(cwd, args):
    """Commits the push would send that the remote does not have, and the remote's name."""
    # Shell redirections are not refspecs: `2>&1` reaches here as `2>` (PUSH stops at `&`),
    # `> /dev/null` as two words. Read as a source, `2>` made rev-list fail and refused the push.
    args = re.sub(r"(?:^|\s)\d*(?:>>?|<)&?\s*(?:[^\s&|;<>]+)?", " ", args)
    try:
        words = shlex.split(args)
    except ValueError:
        words = args.split()
    opts = [w for w in words if w.startswith("-")]
    pos = [w for w in words if not w.startswith("-")]
    remote = pos[0] if pos else "origin"
    if any(o in ("--all", "--mirror", "--branches") for o in opts):
        srcs = ["--branches"]
    else:
        srcs = []
        for spec in pos[1:] or ["HEAD"]:
            src = spec.lstrip("+").split(":", 1)[0]
            if src:
                srcs.append(src)
        if "--tags" in opts:
            srcs.append("--tags")
    if not srcs:
        return remote, []
    out = git(cwd, "rev-list", *srcs, "--not", f"--remotes={remote}", "--")
    if out is None:
        refuse(f"could not list the commits this push sends from {cwd} (sources {srcs}).")
    return remote, out.split()


QUOTED = re.compile(r"'[^'\n]*'|\"(?:[^\"\\\n]|\\.)*\"")


def unquote_separators(s):
    """s with each quoted string that holds a command separator blanked to spaces, length kept, so
    `grep 'a|git push'` is not read as a push while `git -C "my repo" push` still is."""
    def blank(q):
        t = q.group(0)
        return t if not re.search(r"[;&|(\n]", t[1:-1]) else t[0] + " " * (len(t) - 2) + t[-1]
    return QUOTED.sub(blank, s)


def names(d, *args):
    """File names `git -C d <args>` prints with -z, or None when git fails."""
    out = git(d, *args)
    return None if out is None else [f for f in out.split("\0") if f]


def broad_files(d):
    """Every changed, staged or untracked file: the stand-in for a commit this hook cannot read."""
    return set(names(d, "ls-files", "-z", "--modified", "--others", "--exclude-standard") or []) | \
        set(names(d, "diff", "--cached", "-z", "--name-only", "--no-renames", "--diff-filter=AM") or [])


def parse_commit(args):
    """(all, paths) for a `git commit` whose every flag is recognised, else None."""
    try:
        words = shlex.split(args)
    except ValueError:
        return None
    every, paths, rest, i = False, [], False, 0
    while i < len(words):
        w = words[i]
        i += 1
        if rest:
            paths.append(w)
        elif w == "--":
            rest = True
        elif w.startswith("--"):
            name = w.split("=", 1)[0]
            if name in COMMIT_VALUE_FLAGS:
                i += "=" not in w
            elif name == "--all":
                every = True
            elif name not in COMMIT_FLAGS:
                return None
        elif w.startswith("-") and len(w) > 1:
            for j, c in enumerate(w[1:], 2):
                if c in "mF":
                    i += j >= len(w)
                    break
                elif c == "a":
                    every = True
                elif c not in "qvnsoS":
                    return None
        else:
            paths.append(w)
    return every, paths


def parse_add(args):
    """The paths of a `git add` of named paths only, else None (`-A`, `.`, `-u`, `-p`, `-f`, no path)."""
    try:
        words = shlex.split(args)
    except ValueError:
        return None
    paths, rest = [], False
    for w in words:
        if rest or not w.startswith("-"):
            paths.append(w)
        elif w == "--":
            rest = True
        elif w not in ADD_FLAGS:
            return None
    return paths or None


def plain_paths(paths):
    """False for a path the shell would rewrite or that names the whole tree."""
    return all(p not in (".", "..", ":/") and not p.endswith("/.") and not re.search(r"[$`]|^~", p) for p in paths)


def pending_files(d, before):
    """The files the commit made earlier in this command will contain, read from the command itself;
    every changed, staged and untracked file when a step is not confidently recognised."""
    text = REDIRECT.sub(" ", before)
    adds, commits = [], []
    for seg in re.split(r"&&|\|\||[;&|\n()]", text):
        seg = seg.strip()
        if not seg:
            continue
        m = GIT_CMD.match(seg)
        if not m:
            # Only plainly harmless commands are skipped: anything else (a script, `sh -c`) may stage or commit.
            if not re.match(r"(?:\w+=\S*\s*$|(?:cd|echo|printf|export|true|false|test|\[|ls|pwd|cat|grep|sleep|set)\b)", seg) \
                    or re.search(r"\bgit\b", seg):
                return broad_files(d)
            continue
        opts, sub, args = m.groups()
        if re.search(r"-C\b", opts):
            return broad_files(d)
        if sub in READ_ONLY:
            continue
        if sub == "add":
            paths = parse_add(args)
            if paths is None or not plain_paths(paths):
                return broad_files(d)
            adds.append(paths)
        elif sub == "commit":
            parsed = parse_commit(args)
            if parsed is None or not plain_paths(parsed[1]):
                return broad_files(d)
            commits.append(parsed)
        else:
            return broad_files(d)
    if not commits:
        return broad_files(d)
    listing = ("ls-files", "-z", "--modified", "--others", "--exclude-standard")
    added = set()
    for paths in adds:
        got = names(d, *listing, "--", *paths)
        if got is None:
            return broad_files(d)
        added |= set(got)
    files = set()
    for every, paths in commits:
        if not paths or every:
            got = names(d, "diff", "-z", "--name-only", "--no-renames", "--diff-filter=AM", *(["HEAD"] if every else ["--cached"]))
            if got is None:
                return broad_files(d)
            files |= set(got) | added
        if paths:
            got = names(d, "diff", "HEAD", "-z", "--name-only", "--no-renames", "--diff-filter=AM", "--", *paths)
            named = names(d, *listing, "--", *paths) if added else []
            if got is None or named is None:
                return broad_files(d)
            files |= set(got) | (added & set(named))
    return files


def approved_push(command):
    """True when the command is a git push carrying the user-approved marker on that line, not a
    command that merely contains the marker text (a test file written through a heredoc)."""
    m = PUSH.search(command)
    if not m:
        return False
    end = command.find("\n", m.end())
    return bool(MARK_USER.search(command[m.end():end if end >= 0 else None]))


def form_answers(command, cwd):
    """The user's words from the answers file of a decision form a `decision-wait` call served."""
    m = re.search(r"decision-wait\s+(\"[^\"]+\"|'[^']+'|\S+)", command)
    if not m:
        return []
    form = os.path.expanduser(m.group(1).strip("'\""))
    if not os.path.isabs(form):
        form = os.path.join(cwd, form)
    try:
        with open(os.path.splitext(form)[0] + ".answers.json") as fh:
            answers = json.load(fh).get("answers") or {}
    except (OSError, ValueError, AttributeError):
        return []
    words = []
    for qid, a in answers.items():
        if not isinstance(a, dict):
            continue
        if a.get("text"):
            words.append(norm(str(a["text"])))
        picks = a.get("choices") or ([a["choice"]] if a.get("choice") else [])
        words.extend(norm(f"{qid}: {c}") for c in picks)
    return words


def push_repo(command, cwd):
    """The owner/name a past push command went to, or None when it cannot be told."""
    scan = unquote_separators(HEREDOC.sub(lambda h: h.group(0).split("\n", 1)[0] + "\n", command))
    m = PUSH.search(scan)
    if not m:
        return None
    d = repo_dir(scan, m.start(1), m.group(1), cwd or "")
    words = m.group(2).split()
    pos = [w for w in words if not w.startswith("-") and not re.match(r"\d*[<>]", w)]
    url = git(d, "remote", "get-url", "--push", pos[0] if pos else "origin") if d and os.path.isdir(d) else None
    slug = github_slug(url) if url else None
    return f"{slug[0]}/{slug[1]}".lower() if slug else None


# How the result of a call that never ran opens, besides a hook's refusal: the auto-mode check (its two
# wordings) and the user's own no. A result with any other opening is taken as a push that ran.
NEVER_RAN = ("This is not a judgement against Bash. Repeat the identical Bash call once now",
             "Permission for this action was denied by the Claude Code auto mode classifier",
             "The user doesn't want to proceed with this tool use")


def refused(result):
    """True when a tool result says its call was refused before it ran. The permission wordings count
    only on a result marked as an error, so a command that prints one does not pass for a refusal."""
    text = result["text"].lstrip()
    return text.startswith("PreToolUse:") or bool(result.get("error")) and text.startswith(NEVER_RAN)


def user_words_since_last_approved_push(path, repo):
    """What the user said that may approve a push to repo, as (words, context, reused) triples.

    The window opens after the last approved push to this same repo, so one answer can approve
    pushes to several repos. An answer that already approved a push to another repo is marked
    reused: it then counts for this repo only if its context (the question asked, or the prompt
    typed) names this repo."""
    from transcript_items import is_reply_boundary, is_typed_prompt, items  # noqa: E402
    rows = list(items(path, want={"user", "agents", "calls", "tools"}))
    # Only a push that ran counts: a refused one never did, and the call being checked now is
    # already in the transcript with no result yet.
    ran = {it.get("tool_use_id") for it in rows
           if it["label"].startswith("TOOL-RESULT") and not refused(it)}
    pushes = [n for n, it in enumerate(rows)
              if it["label"] == "CALL Bash" and approved_push(it["text"]) and it.get("tool_use_id") in ran]
    # A past push whose repo cannot be told is taken as a push to this repo, the strict reading.
    same = [n for n in pushes if push_repo(rows[n]["text"], rows[n].get("cwd")) in (repo.lower(), None)]
    last = same[-1] if same else -1
    said = []
    for n, it in enumerate(rows):
        if n <= last:
            continue
        reused = any(p > n for p in pushes)
        if it["label"] == "CALL Bash" and "decision-wait" in it["text"]:
            said.extend((w, "", reused) for w in form_answers(it["text"], it.get("cwd") or ""))
        elif is_typed_prompt(it):
            said.append((norm(it["text"]), norm(it["text"]), reused))
        elif is_reply_boundary(it):
            said.extend((norm(p.split('"', 1)[0]), norm(it["text"]), reused) for p in it["text"].split('"="')[1:])
    return said


def approves(said, quote, repo):
    name = repo.split("/", 1)[1].lower()
    return any(quote in w and (not reused or name in ctx) for w, ctx, reused in said)


def main():
    try:
        data = json.load(sys.stdin)
        command = str((data.get("tool_input") or {}).get("command") or "")
        cwd = data.get("cwd") or os.getcwd()
    except (ValueError, AttributeError):
        refuse("the hook could not read its input.")
    if data.get("tool_name") != "Bash":
        return
    # The command with each heredoc body dropped and its opening line kept.
    scan = unquote_separators(HEREDOC.sub(lambda h: h.group(0).split("\n", 1)[0] + "\n", command))
    m = PUSH.search(scan)
    if not m:
        return

    refuse_untracked_move(scan, m.start(1), m.group(1))
    d = repo_dir(scan, m.start(1), m.group(1), cwd)
    remote, commits = outgoing(d, m.group(2))
    pending = bool(MAKES_COMMITS.search(scan[:m.start()]))
    url = git(d, "remote", "get-url", "--push", remote)
    slug = github_slug(url) if url else None
    if not slug or not (commits or pending):
        return
    vis = visibility(*slug)
    if vis is None:
        refuse(f"could not tell whether {slug[0]}/{slug[1]} is public (`gh repo view` failed).")
    if vis.upper() != "PUBLIC":
        return

    repo = f"{slug[0]}/{slug[1]}"
    mu = MARK_USER.search(command)
    if mu:
        q = norm(mu.group(1))
        if len(q) < MIN_QUOTE:
            refuse(f"the approval quote for {repo} is shorter than {MIN_QUOTE} characters.")
        path = data.get("transcript_path") or ""
        if not path or not os.path.isfile(path):
            refuse("the hook cannot read this session's transcript to check the approval.")
        if approves(user_words_since_last_approved_push(path, repo), q, repo):
            return
        refuse(f"the quote {mu.group(1)!r} does not approve this push to {repo}: it is not in anything "
               f"the user typed or answered since this session's previous approved push to {repo}, or it "
               f"already approved a push to another repo and the question it answered did not name "
               f"{repo.split('/', 1)[1]}. One answer covers every repo its question names.")
    if MARK_CODE.search(command):
        media = ""
        if commits:
            media += git(d, "log", "--format=", "--name-only", "--diff-filter=AM", *commits[:200], "--no-walk") or ""
        files = set(f for f in media.split("\n") if f)
        if pending:
            neat = CAT_HEREDOC.sub("x", command)
            neat = unquote_separators(HEREDOC.sub(lambda h: h.group(0).split("\n", 1)[0] + "\n", neat))
            pm = PUSH.search(neat)
            files |= pending_files(d, neat[:pm.start()] if pm else scan[:m.start()])
        found = sorted({f for f in files if MEDIA.search(f)})
        if not found:
            return
        refuse(f"{repo} is public and this push adds or changes media, which needs the user's approval: "
               + ", ".join(found[:8]) + ("…" if len(found) > 8 else "") + ".\n"
               + (COMMIT_FIRST if pending else ""))
    what = f"{len(commits)} new commit(s)" if commits else "the commit made earlier in this command"
    refuse(f"{repo} is PUBLIC, and this push sends {what} with no `# public-push:` marker.")


if __name__ == "__main__":
    main()
