#!/usr/bin/env python3
# DESC: PreToolUse hook on Bash and Monitor — refuses a loop that waits while `pgrep -f` or `ps | grep` finds a fixed text
"""Refuse a wait loop built on a process listing matched against fixed text.

`while pgrep -f "<text>"; do sleep 20; done` fails in both directions:

  * On macOS pgrep leaves out itself and its ancestors, so a lone waiter does not match
    itself. But waiters carrying one pattern match each other and keep each other alive:
    an agent that reissues a wait which timed out adds another. On 2026-12-03 six such
    loops, left by finished agents, ran for 26 to 39 minutes. (On Linux pgrep does match
    its own ancestors, so the loop never ends there at all.)
  * A pattern that misses the target (the real command line did not hold the text) ends the
    loop at once and reports the work finished early.

Refused, when at command position (never inside quotes, a comment or a heredoc body):
  while pgrep -f/-lf/-fl/-af <fixed text> ...        until ! pgrep -f <fixed text> ...
  while [ -n "$(pgrep -f <fixed text>)" ] ...        while ps ... | grep <fixed text> ...
The bracket trick (`[c]heck`) is refused too: it waits on whatever process matches.

Also refused: a `while`/`until` loop holding `sleep`, at command position, when a process on the
machine already runs a command line holding the same loop text. A foreground wait that times out
moves to the background and keeps running; an agent that reissues it adds a copy (2026-12-04: 47
copies of `while kill -0 <pid>; do sleep 30; done`). The Bash tool runs a command as
`zsh -c "... eval '<command>' ..."`, so the running copy holds the text with each `'` written
`'\\''`; both spellings are matched. This hook's own process and its ancestors never count.
BLOCK_WAIT_LOOP_PS_FILE names a file of `ps -axo pid=,ppid=,command=` output used instead of the
live listing, and BLOCK_WAIT_LOOP_ME the pid taken as this process (the tests' fixture).

Passed: `pgrep -x`, a lone `while kill -0 $pid` with no copy running, `while ps -p $pid`, `until pgrep ...` (waiting for
something to start), `for` loops, a pattern held in a variable, every non-loop use of pgrep.

Monitor carries its script in tool_input.command, as Bash does. Exit 2 refuses, every time.
"""
import json
import os
import re
import subprocess
import sys

MSG = """BLOCKED: a wait loop on `pgrep -f` / `ps | grep` with a fixed text.
Such a wait fails both ways: identical waiters match each other and never end (an agent
reissuing a wait that timed out adds one), and a pattern that misses the target ends at once
and reports the work finished early.
Wait on the background command's completion notice; do not loop. With nothing else to do, end
the turn in one line naming the command waited on."""

DUP_MSG = """BLOCKED: this wait loop is already running (pid {pids}).
The earlier wait moved to the background when its foreground call timed out, and it is still
running; its completion notice will come. Do not start another copy. With nothing else to do,
end the turn in one line naming the command waited on."""

HEREDOC = re.compile(r"<<(-?)\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")


def scan(s, i, nested):
    """Return (code, i): s from i with quoted text, comments and heredoc bodies masked.

    A quoted string becomes Q, or V when it holds a `$` (a variable or substitution); the
    code of a `$(...)` or backtick inside double quotes is kept, so a listing run there
    is still seen. With nested, stop at the `)` that closes the substitution."""
    out = []
    pending = []  # heredoc delimiters waiting for the end of the line: (word, dash)
    depth = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c == "\\":
            out.append(s[i:i + 2])
            i += 2
        elif c == "'":
            j = s.find("'", i + 1)
            i = n if j < 0 else j + 1
            out.append("Q")
        elif c == '"':
            i += 1
            var = False
            inner = []
            while i < n and s[i] != '"':
                if s[i] == "\\":
                    i += 2
                elif s.startswith("$(", i):
                    sub, i = scan(s, i + 2, True)
                    inner.append(" " + sub + " ")
                    var = True
                elif s[i] == "`":
                    j = s.find("`", i + 1)
                    j = n if j < 0 else j
                    sub, _ = scan(s[i + 1:j], 0, False)
                    inner.append(" " + sub + " ")
                    var = True
                    i = j + 1
                else:
                    if s[i] == "$":
                        var = True
                    i += 1
            i += 1
            out.append("V" if var else "Q")
            out.extend(inner)
        elif c == "`":
            j = s.find("`", i + 1)
            j = n if j < 0 else j
            sub, _ = scan(s[i + 1:j], 0, False)
            out.append(" " + sub + " ")
            i = j + 1
        elif c == "#" and (i == 0 or s[i - 1] in " \t\n;&|("):
            j = s.find("\n", i)
            i = n if j < 0 else j
        elif c == "(":
            depth += 1
            out.append(c)
            i += 1
        elif c == ")":
            if nested and depth == 0:
                return "".join(out), i + 1
            depth -= 1
            out.append(c)
            i += 1
        elif c == "<" and s.startswith("<<", i) and not s.startswith("<<<", i):
            m = HEREDOC.match(s, i)
            if m:
                pending.append((m.group(3), m.group(1) == "-"))
                i = m.end()
                out.append(" ")
            else:
                out.append(c)
                i += 1
        elif c == "\n":
            out.append(c)
            i += 1
            while pending:
                word, dash = pending.pop(0)
                while i < n:
                    j = s.find("\n", i)
                    j = n if j < 0 else j
                    line = s[i:j]
                    i = min(j + 1, n)
                    if (line.lstrip("\t") if dash else line).rstrip() == word:
                        break
        else:
            out.append(c)
            i += 1
    return "".join(out), i


LOOP = re.compile(r"(?:^|[;&|(){\n]|\bdo\b|\bthen\b|\belse\b)\s*(while|until)\s")
LOOP_END = re.compile(r"[;\n]\s*do\b")
PGREP = re.compile(r"\bpgrep\b((?:\s+[^\s;&|()]+)*)")
# pgrep options that take a value
PGREP_ARG = set("uUgGPtdFs")


def lists_fixed_text(cond):
    """True when the condition matches a process listing against fixed text."""
    for m in PGREP.finditer(cond):
        toks = m.group(1).split()
        full = False
        k = 0
        while k < len(toks) and toks[k].startswith("-") and toks[k] != "-":
            flags = toks[k][1:]
            if "f" in flags:
                full = True
            k += 1
            if flags and flags[-1] in PGREP_ARG:
                k += 1
        if full and k < len(toks) and not toks[k].startswith(("$", "V")):
            return True
    for m in re.finditer(r"\bps\b([^;&\n]*)", cond):
        seg = m.group(1)
        if re.search(r"(^|\s)-[a-zA-Z]*p\b|\s-p\s", " " + seg):
            continue
        g = re.search(r"\|\s*grep\b((?:\s+[^\s;&|()]+)*)", seg)
        if not g:
            continue
        ops = [t for t in g.group(1).split() if not t.startswith("-")]
        if any(not t.startswith(("$", "V")) for t in ops):
            return True
    return False


def waits_while_found(kind, cond):
    """True when the loop keeps going as long as the listing finds the text."""
    negated = len(re.findall(r"(?:^|[\s\[(])!\s", " " + cond))
    negated += len(re.findall(r"(?<!\S)-z\b", cond))
    negated += len(re.findall(r"-eq\s+0\b|-lt\s+1\b", cond))
    positive = negated % 2 == 0
    return positive if kind == "while" else not positive


def refused(command):
    code, _ = scan(command, 0, False)
    for m in LOOP.finditer(code):
        rest = code[m.end():]
        e = LOOP_END.search(rest)
        cond = rest[:e.start()] if e else rest
        if lists_fixed_text(cond) and waits_while_found(m.group(1), cond):
            return True
    return False


WAIT_LOOP = re.compile(r"\b(while|until)\b.*?\bdone\b", re.S)


def loop_texts(command):
    """The text of each wait loop (a while/until holding sleep) at command position."""
    code, _ = scan(command, 0, False)
    if not any(LOOP.finditer(code)):
        return []
    out = []
    for m in WAIT_LOOP.finditer(command):
        t = m.group(0)
        if re.search(r"\bsleep\b", t) and t not in out:
            out.append(t)
    return out


def process_list():
    path = os.environ.get("BLOCK_WAIT_LOOP_PS_FILE")
    try:
        if path:
            text = open(path).read()
        else:
            text = subprocess.run(["ps", "-axo", "pid=,ppid=,command="],
                                  capture_output=True, text=True, timeout=10).stdout
    except Exception:
        return []
    procs = []
    for line in text.splitlines():
        parts = line.split(None, 2)
        if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
            procs.append((int(parts[0]), int(parts[1]), parts[2]))
    return procs


def running_copies(command, procs, me):
    """Pids of processes (not me or my ancestors) whose command line holds a wait loop of command."""
    texts = loop_texts(command)
    if not texts:
        return []
    parent = {p: pp for p, pp, _ in procs}
    skip = set()
    p = me
    while p and p not in skip:
        skip.add(p)
        p = parent.get(p, 0)
    found = []
    for pid, _, cmd in procs:
        if pid in skip:
            continue
        for t in texts:
            if t in cmd or t.replace("'", "'\\''") in cmd:
                found.append(pid)
                break
    return found


def main():
    try:
        command = json.load(sys.stdin).get("tool_input", {}).get("command") or ""
    except Exception:
        return 0
    if command and refused(command):
        print(MSG, file=sys.stderr)
        return 2
    pids = running_copies(command, process_list(), int(os.environ.get("BLOCK_WAIT_LOOP_ME") or os.getpid())) if command else []
    if pids:
        print(DUP_MSG.format(pids=", ".join(map(str, pids))), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
