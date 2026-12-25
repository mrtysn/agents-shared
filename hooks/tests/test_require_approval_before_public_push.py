"""Cases for require-approval-before-public-push.py, on throwaway repos and transcripts built here.

Visibility is seeded in the hook's cache, so no case calls `gh`."""

import json
import os
import subprocess
import sys
import tempfile

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "require-approval-before-public-push.py")
TMP = tempfile.mkdtemp()
CACHE = os.path.join(TMP, "cache")
os.makedirs(os.path.join(CACHE, "agents-shared", "repo-visibility"))
for slug, vis in (("t__pub", "PUBLIC"), ("t__priv", "PRIVATE"), ("t__site-kit", "PUBLIC"), ("t__madeprivate", "PUBLIC")):
    with open(os.path.join(CACHE, "agents-shared", "repo-visibility", slug), "w") as fh:
        fh.write(vis + "\n")


def sh(cwd, *args):
    subprocess.run(args, cwd=cwd, check=True, capture_output=True)


def repo(name, url, files):
    """A repo whose origin has the first commit; later commits, one per file, are outgoing."""
    d = os.path.join(TMP, name)
    os.makedirs(d)
    sh(d, "git", "init", "-q", "-b", "main")
    sh(d, "git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "base")
    sh(d, "git", "remote", "add", "origin", url)
    sh(d, "git", "update-ref", "refs/remotes/origin/main", "HEAD")
    for f in files:
        with open(os.path.join(d, f), "w") as fh:
            fh.write(f)
        sh(d, "git", "add", f)
        sh(d, "git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", f)
    return d


PUB = repo("pub", "git@github.com:t/pub.git", ["a.ts"])
PUB_IMG = repo("pubimg", "https://github.com/t/pub.git", ["a.ts", "shot.jpg"])
PRIV = repo("priv", "git@github.com:t/priv.git", ["a.ts"])
SAME = repo("same", "git@github.com:t/pub.git", [])
OTHER = repo("other", "git@gitlab.com:t/pub.git", ["a.ts"])
PRIV_SAME = repo("privsame", "git@github.com:t/priv.git", [])
KIT = repo("kit", "git@github.com:t/site-kit.git", ["b.ts"])
SAME_IMG = repo("sameimg", "git@github.com:t/pub.git", [])
with open(os.path.join(SAME_IMG, "new.png"), "w") as fh:
    fh.write("png")


def synced(name, url, tracked):
    """A repo whose origin already has every tracked file: nothing is outgoing."""
    d = repo(name, url, [])
    for f in tracked:
        with open(os.path.join(d, f), "w") as fh:
            fh.write(f)
        sh(d, "git", "add", f)
    sh(d, "git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", "files")
    sh(d, "git", "update-ref", "refs/remotes/origin/main", "HEAD")
    return d


def touch(d, f, text="changed"):
    with open(os.path.join(d, f), "a") as fh:
        fh.write(text)


# Tracked a.js, b.js and pic.png; b.js is modified, junk.png was never added.
DIRTY = synced("dirty", "git@github.com:t/pub.git", ["a.js", "b.js", "pic.png"])
touch(DIRTY, "b.js")
touch(DIRTY, "junk.png")
# The same, with the tracked image modified instead.
DIRTY_PIC = synced("dirtypic", "git@github.com:t/pub.git", ["a.js", "b.js", "pic.png"])
touch(DIRTY_PIC, "pic.png")
# One staged image and nothing else.
STAGED_IMG = synced("stagedimg", "git@github.com:t/pub.git", ["a.js"])
touch(STAGED_IMG, "shot.png")
sh(STAGED_IMG, "git", "add", "shot.png")
# One unpushed commit already exists and an untracked image waits.
HOLE = repo("hole", "git@github.com:t/pub.git", ["a.ts"])
touch(HOLE, "new.png")


def user(text):
    return {"type": "user", "message": {"role": "user", "content": text}}


def call(tid, name, inp):
    return {"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": tid, "name": name, "input": inp}]}}


def result(tid, text):
    return {"type": "user", "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": tid, "content": text}]}}


def failed(tid, text, error=True):
    """A result as Claude Code writes one for a call that was refused or failed."""
    row = result(tid, text)
    row["message"]["content"][0]["is_error"] = error
    return row


ASK = [call("q1", "AskUserQuestion", {"questions": []}),
       result("q1", 'User has answered your questions: "Push these two items?"="yes push those two items"')]
APPROVED_PUSH = [call("b1", "Bash", {"command": 'git push  # public-push: user approved "yes push those two items"'}),
                 result("b1", "pushed")]
APPROVED_PUSH[0]["cwd"] = PUB
# One answer to a question that names two repos, already used for the push to the first.
ASK_BOTH = [call("q2", "AskUserQuestion", {"questions": []}),
            result("q2", 'User has answered your questions: "Push to pub and site-kit?"="Push both repos now"')]
ASK_ONE = [call("q3", "AskUserQuestion", {"questions": []}),
           result("q3", 'User has answered your questions: "Push to pub?"="Push both repos now"')]
PUSHED_PUB = [dict(call("b3", "Bash", {"command": 'git push  # public-push: user approved "Push both repos now"'}), cwd=PUB),
              result("b3", "pushed")]


FORM = os.path.join(TMP, "form.html")
with open(os.path.join(TMP, "form.answers.json"), "w") as fh:
    json.dump({"answers": {"arch-page": {"choice": "remove", "text": "no names in the images as well"},
                           "side": {"choices": ["oj", "lavalamp"]}}}, fh)
FORM_CALL = [call("f1", "Bash", {"command": f"project-lifecycle decision-wait {FORM} --json"}), result("f1", "running")]


def run(command, cwd, rows=(), gh=None):
    with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False, dir=TMP) as fh:
        for r in rows:
            r.setdefault("sessionId", "s")
            fh.write(json.dumps(r) + "\n")
    payload = {"tool_name": "Bash", "cwd": cwd, "transcript_path": fh.name, "tool_input": {"command": command}}
    env = {**os.environ, "XDG_CACHE_HOME": CACHE, "PUSH_TEST_PUB": PUB}
    if gh:  # a stand-in gh that answers `gh repo view … -q .visibility` with `gh`
        bindir = tempfile.mkdtemp(dir=TMP)
        with open(os.path.join(bindir, "gh"), "w") as f:
            f.write(f"#!/bin/sh\necho {gh}\n")
        os.chmod(os.path.join(bindir, "gh"), 0o755)
        env["PATH"] = bindir + os.pathsep + env["PATH"]
    return subprocess.run([sys.executable, "-I", HOOK], input=json.dumps(payload), text=True,
                          capture_output=True, env=env).returncode


CASES = [
    ("not a push", "git status", PUB, [], 0),
    ("git push inside a quoted grep pattern is not a push",
     "grep -rn 'classifier|git push|public-push' hooks docs", PUB, [], 0),
    ("a real push after a quoted pattern is still a push",
     "grep -n 'a|b' notes; git push", PUB, [], 2),
    ("public push with no marker", "git push", PUB, [], 2),
    ("public push via cd prefix", f"cd {PUB} && git push origin main", "/", [], 2),
    ("cd prefix from an unrelated cwd", f"cd {PUB} && git push origin main  # public-push: no personal content", PRIV, [], 0),
    ("cd to a variable resolves it", 'cd "$PUSH_TEST_PUB" && git push origin main  # public-push: no personal content', PRIV, [], 0),
    ("cd to a variable still needs the marker", 'cd "$PUSH_TEST_PUB" && git push origin main', PRIV, [], 2),
    ("a relative cd after an absolute one resolves from it",
     f"cd {TMP} && echo x; cd pub && git push origin main", PRIV, [], 2),
    ("a relative cd after an absolute one, private repo",
     f"cd {TMP} && echo x; cd priv && git push origin main", PUB, [], 0),
    ("a cd on its own line is followed, public repo",
     f"cd {TMP} && cat > f <<'EOF'\nx\nEOF\ncd pub && git push origin main", PRIV, [], 2),
    ("a cd on its own line is followed, private repo",
     f"cd {TMP} && echo x\ncd priv && git push origin main", PUB, [], 0),
    ("a cd that ends its line is followed", f"cd {PUB}\ngit push origin main", PRIV, [], 2),
    ("two cd lines in a row are both followed", f"cd {TMP}\ncd pub\ngit push origin main", PRIV, [], 2),
    ("a variable set on its own line resolves", f"echo x\nD={PUB}\ngit -C $D push", PRIV, [], 2),
    ("a cd inside a heredoc body is not followed",
     f"cat > f <<'EOF'\ncd {PUB}\nEOF\ngit push origin main", PRIV, [], 0),
    ("a cd line inside a quoted commit message is not followed",
     f'git commit -m "x\n\ncd {PRIV}\n" && git push origin main', PUB, [], 2),
    ("a cd line inside echoed text is not followed", f"echo 'a\ncd {PRIV}\n'; git push origin main", PUB, [], 2),
    ("a cd line inside printf text is not followed", f'printf "a\ncd {PRIV}\n"\ngit push origin main', PUB, [], 2),
    ("an apostrophe in a comment hides no later cd", f"echo x # it's fine\ncd {PUB}\ngit push", PRIV, [], 2),
    ("cd with a failure branch is followed", f"cd {PUB} || exit 1\ngit push", PRIV, [], 2),
    ("cd with a trailing comment is followed", f"cd {PUB}  # there\ngit push", PRIV, [], 2),
    ("cd continued by a backslash is followed", f"cd {PUB} \\\n&& git push", PRIV, [], 2),
    ("a quoted cd line after a quoted ; is not followed",
     f'echo "step one;\ncd {PRIV}\n"\ngit push origin main', PUB, [], 2),
    ("a quoted cd line after a quoted && is not followed",
     f'git commit -m "x\n\nmake &&\ncd {PRIV}\n" && git push origin main', PUB, [], 2),
    ("an escaped quote in $'...' does not shift the quoting",
     f"echo $'a\\'b'\necho \"it's\ncd {PRIV}\n\"\ngit push origin main", PUB, [], 2),
    ("an escaped backslash at a line's end continues nothing", f"echo foo\\\\\ncd {PUB}\ngit push", PRIV, [], 2),
    ("pushd before a push is refused", f"pushd {PUB} && git push origin main", PRIV, [], 2),
    ("popd before a push is refused", "popd; git push origin main", PRIV, [], 2),
    ("cd - before a push is refused", "cd - && git push origin main", PRIV, [], 2),
    ("a push inside ( ) after a cd is refused", f"(cd {PUB} && git push origin main)", PRIV, [], 2),
    ("a push inside $( ) after a cd is refused", f"x=$(cd {PUB} && git push origin main)", PRIV, [], 2),
    ("pushd is passed when the push names an absolute -C", f"pushd /tmp && git -C {PRIV} push", PUB, [], 0),
    ("work in ( ) that closes before the push passes", f"(cd {TMP} && echo ok) && git push origin main", PRIV, [], 0),
    ("tests in ( ) on their own line pass", f"(cd {TMP} && true)\ngit push origin main", PRIV, [], 0),
    ("pushd in a comment or in text is not a pushd", "echo 'pushd x' # popd\ngit push origin main", PRIV, [], 0),
    ("public push via git -C",f"git -C {PUB} push", "/", [], 2),
    ("a relative git -C starts from the cd before it, public repo", f"cd {TMP}\ngit -C pub push", PRIV, [], 2),
    ("a relative git -C starts from the cd before it, private repo",
     f"cd {TMP} && git -C priv push", PUB, [], 0),
    ("git -C a variable set in the command resolves it",
     f"D={PUB}; git -C $D push -q  # public-push: no personal content", PRIV, [], 0),
    ("git -C a variable set in the command still needs the marker", f"D={PUB}; git -C $D push -q", PRIV, [], 2),
    ("git -C a variable set in the command, private repo",
     f'D="{PRIV}"; git -C "$D" push -q', PUB, [], 0),
    ("cd to a variable set in the command", f"R={PUB} && cd $R && git push  # public-push: no personal content", PRIV, [], 0),
    ("code-only marker passes", "git push  # public-push: no personal content", PUB, [], 0),
    ("code-only marker refused when an image goes out", "git push  # public-push: no personal content", PUB_IMG, [], 2),
    ("approved quote passes", 'git push  # public-push: user approved "yes push those two items"', PUB_IMG, ASK, 0),
    ("quote the user never gave", 'git push  # public-push: user approved "push everything now"', PUB, ASK, 2),
    ("short quote", 'git push  # public-push: user approved "yes"', PUB, [user("yes")], 2),
    ("an approval covers one push", 'git push  # public-push: user approved "yes push those two items"', PUB,
     ASK + APPROVED_PUSH, 2),
    ("one answer whose question names both repos covers the second",
     'git push  # public-push: user approved "Push both repos now"', KIT, ASK_BOTH + PUSHED_PUB, 0),
    ("an answer already used elsewhere does not cover a repo its question did not name",
     'git push  # public-push: user approved "Push both repos now"', KIT, ASK_ONE + PUSHED_PUB, 2),
    ("an answer used for one repo does not cover a second push to that repo",
     'git push  # public-push: user approved "Push both repos now"', PUB, ASK_BOTH + PUSHED_PUB, 2),
    ("an unused answer covers any repo, as before",
     'git push  # public-push: user approved "Push both repos now"', KIT, ASK_ONE, 0),
    ("a refused push does not use up the approval", 'git push  # public-push: user approved "yes push those two items"',
     PUB, ASK + [APPROVED_PUSH[0], result("b1", "PreToolUse:Bash hook error: BLOCKED")], 0),
    ("a push the auto-mode check sent back does not use up the approval", 'git push  # public-push: user approved "yes push those two items"', PUB,
     ASK + [APPROVED_PUSH[0], failed("b1", "This is not a judgement against Bash. Repeat the identical Bash call once now; it will be reviewed", True)], 0),
    ("a push the auto-mode check denied does not use up the approval", 'git push  # public-push: user approved "yes push those two items"', PUB,
     ASK + [APPROVED_PUSH[0], failed("b1", "Permission for this action was denied by the Claude Code auto mode classifier. Reason: x", True)], 0),
    ("a push the user turned down does not use up the approval", 'git push  # public-push: user approved "yes push those two items"', PUB,
     ASK + [APPROVED_PUSH[0], failed("b1", "The user doesn't want to proceed with this tool use. The tool use was rejected", True)], 0),
    ("a push that ran and printed a refusal's words uses up the approval", 'git push  # public-push: user approved "yes push those two items"', PUB,
     ASK + [APPROVED_PUSH[0], failed("b1", "This is not a judgement against Bash. Repeat the identical Bash call once now; it will be reviewed", False)], 2),
    ("a push that ran and failed uses up the approval, its outcome unknown", 'git push  # public-push: user approved "yes push those two items"', PUB,
     ASK + [APPROVED_PUSH[0], failed("b1", "Exit code 1 rejected", True)], 2),
    ("a decision-form note passes", 'git push  # public-push: user approved "no names in the images as well"', PUB, FORM_CALL, 0),
    ("a decision-form pick passes", 'git push  # public-push: user approved "arch-page: remove"', PUB, FORM_CALL, 0),
    ("a pick the form does not hold", 'git push  # public-push: user approved "arch-page: keep it"', PUB, FORM_CALL, 2),
    ("a command that only contains the marker text is not a push",
     'git push  # public-push: user approved "arch-page: remove"', PUB,
     FORM_CALL + [call("w1", "Bash", {"command": "cat > t.py <<'X'\n('git push  # public-push: user approved \"x y z w v\"', 0)\nX"}),
                  result("w1", "")], 0),
    ("the push being checked, already in the transcript, does not use up the approval",
     'git push  # public-push: user approved "arch-page: remove"', PUB,
     FORM_CALL + [call("p1", "Bash", {"command": 'git push  # public-push: user approved "arch-page: remove"'})], 0),
    ("prose mentioning a push is not a push", 'echo "this is a git push test"', PUB, [], 0),
    ("a form served before the last approved push does not count",
     'git push  # public-push: user approved "arch-page: remove"', PUB,
     FORM_CALL + [call("b2", "Bash", {"command": 'git push  # public-push: user approved "arch-page: remove"'}), result("b2", "pushed")], 2),
    ("private repo passes", "git push", PRIV, [], 0),
    ("a redirect on a private push is not a refspec", "git push -q origin main 2>&1 | tail -1", PRIV, [], 0),
    ("a redirect to a file is not a refspec", "git push origin main > /dev/null 2> err.txt", PRIV, [], 0),
    ("a redirected public push still needs the marker", "git push origin main 2>&1", PUB, [], 2),
    ("non-GitHub remote passes", "git push", OTHER, [], 0),
    ("nothing new to send passes", "git push", SAME, [], 0),
    ("rewind to an ancestor passes", "git push --force-with-lease origin HEAD~1:refs/heads/main", PUB, [], 0),
    ("explicit refspec with new commits", "git push origin main:refs/heads/main", PUB, [], 2),
    ("commit and push in one command, nothing outgoing yet", "git commit -q -m x -- b.ts && git push -q", SAME, [], 2),
    ("commit and push in one command with the marker",
     "git commit -q -m x && git push  # public-push: no personal content", SAME, [], 0),
    ('a bare commit cannot take an untracked image',
     'git commit -q -m x && git push  # public-push: no personal content', SAME_IMG, [], 0),
    ('a pathspec commit takes only the named paths',
     'git commit -q -m x -- b.js && git push  # public-push: no personal content', DIRTY, [], 0),
    ('a pathspec commit naming a modified image is refused',
     'git commit -q -m x -- pic.png && git push  # public-push: no personal content', DIRTY_PIC, [], 2),
    ('a pathspec commit that leaves the modified image out passes',
     'git commit -q -m x -- b.js && git push  # public-push: no personal content', DIRTY_PIC, [], 0),
    ('a path written before the flags is a path too',
     'git commit pic.png -m x && git push  # public-push: no personal content', DIRTY_PIC, [], 2),
    ('commit -a takes the modified tracked files, not untracked ones',
     'git commit -am x && git push  # public-push: no personal content', DIRTY, [], 0),
    ('commit -a with a modified tracked image is refused',
     'git commit -a -m x && git push  # public-push: no personal content', DIRTY_PIC, [], 2),
    ('a bare commit with nothing staged passes',
     'git commit -m x && git push  # public-push: no personal content', DIRTY, [], 0),
    ('a bare commit with a staged image is refused',
     'git commit -m x && git push  # public-push: no personal content', STAGED_IMG, [], 2),
    ('a commit message from a heredoc is read like any other',
     'git commit -m "$(cat <<\'EOF\'\nadd things\nEOF\n)" -- b.js && git push  # public-push: no personal content', DIRTY, [], 0),
    ('add of a code file then commit passes',
     'git add b.js && git commit -m x && git push  # public-push: no personal content', DIRTY, [], 0),
    ('add of an untracked image then commit is refused',
     'git add junk.png && git commit -m x && git push  # public-push: no personal content', DIRTY, [], 2),
    ('add of an untracked image then a pathspec commit naming it is refused',
     'git add junk.png && git commit -m x -- junk.png && git push  # public-push: no personal content', DIRTY, [], 2),
    ('add of an image then a pathspec commit of another file passes',
     'git add junk.png && git commit -m x -- b.js && git push  # public-push: no personal content', DIRTY, [], 0),
    ('add -A falls back to every untracked file',
     'git add -A && git commit -m x && git push  # public-push: no personal content', DIRTY, [], 2),
    ('add . falls back to every untracked file',
     'git add . && git commit -m x && git push  # public-push: no personal content', DIRTY, [], 2),
    ('commit --amend falls back to every untracked file',
     'git commit --amend --no-edit && git push  # public-push: no personal content', DIRTY, [], 2),
    ('stash pop then commit falls back to every untracked file',
     'git stash pop && git commit -m x && git push  # public-push: no personal content', DIRTY, [], 2),
    ('a script that commits falls back to every untracked file',
     './ship.sh && git commit -m x -- b.js && git push  # public-push: no personal content', DIRTY, [], 2),
    ('an unrecognised commit flag falls back to every untracked file',
     'git commit --fixup HEAD && git push  # public-push: no personal content', DIRTY, [], 2),
    ('one unpushed commit plus an image added in the same command is refused',
     'git add new.png && git commit -m x && git push  # public-push: no personal content', HOLE, [], 2),
    ('one unpushed commit plus a code file added in the same command passes',
     'git add a.ts && git commit -m x && git push  # public-push: no personal content', HOLE, [], 0),
    ("commit and push to a private repo", "git commit -q -m x && git push", PRIV_SAME, [], 0),
    ("a push written inside a heredoc body is text",
     "cat > n.md <<'X'\nso in git commit && git push the commit does\nX\necho done", PUB, [], 0),
    ("a real push after a heredoc is still checked", "cat > n.md <<'X'\nhello\nX\ngit push", PUB, [], 2),
]

failed = 0
for name, command, cwd, rows, want in CASES:
    got = run(command, cwd, [dict(r) for r in rows])
    ok = got == want
    failed += not ok
    print(("ok   " if ok else "FAIL ") + f"{name} (want {want}, got {got})")

# A repo made private keeps a cached PUBLIC for a day; the refusal asks gh again first.
MADE_PRIVATE = repo("madeprivate", "git@github.com:t/madeprivate.git", ["c.ts"])
for name, gh, want in (("a cached PUBLIC that gh now calls PUBLIC is still refused", "PUBLIC", 2),
                       ("a cached PUBLIC that gh now calls PRIVATE passes", "PRIVATE", 0)):
    got = run("git push", MADE_PRIVATE, gh=gh)
    failed += got != want
    print(("ok   " if got == want else "FAIL ") + f"{name} (want {want}, got {got})")
sys.exit(1 if failed else 0)
