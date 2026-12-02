#!/usr/bin/env python3
# DESC: Pre/PostToolUse hook: hold Firefox add-on signings to addons.mozilla.org's own rate limits
"""Refuse a signing that addons.mozilla.org would throttle, before it is sent; correct the count after.

AMO limits each account, across all its API keys and add-ons (addons-server
src/olympia/api/throttling.py): submissions (a POST, PUT, PATCH or DELETE to its add-on,
version, preview or author endpoints) 3 a minute, 10 an hour and 24 in any 24 hours; uploads 6,
20 and 48. A request counts before AMO validates it, and one refused by one window still counts
in the others, so retrying on a 429 spends the day. Past the daily limit the add-on cannot be
updated for up to a day: on 2026-10-07 a session that signed after every change hit it for 11
hours.

PreToolUse (Bash): a command signs when one of its segments (; && || | and inside sh/bash/zsh -c)
runs `web-ext … sign` (through npx, yarn, pnpm dlx, env, doppler run --), sends an unsafe request
to AMO's add-ons API with curl, wget or httpie, or runs a script or package.json script whose
code (comment lines aside) does either, itself or through one script or package script it
names; a mode that signs nothing still counts when the script's code signs. A script is read
where it will run: the payload's cwd, moved by any cd earlier in the command; one that cannot be
read there counts only when it is named release.zsh. Judged by what it runs, not its name: on
2026-12-02 another repo's release.zsh, which signs nothing, was counted 24 times in a day and the
hook refused every real signing. Heredoc bodies, a shell's arguments after its script, quoted
text, a grep and a commit message are not commands. A script asked only to describe or test
itself (--dry-run, --help, -h, --self-test) signs nothing.

PostToolUse and PostToolUseFailure (Bash): web-ext's own output lines show each request AMO
counted. A submission or upload beyond what the check before already logged is added, and AMO's
"throttled … N seconds" is kept as a time before which every signing is refused. Nothing is ever
taken off the log: a script may send web-ext's output to a file, and an under-count is what gets
the account throttled. Output of a command that only reads text (cat, grep, git, …) is ignored,
and a command run in the background has no output here.

  SIGNED_RELEASE_LOG   appended, never rewritten; one line per entry:
                         <epoch> [<tool_use_id>]   a submission (a bare epoch is one, as before)
                         upload <epoch> <id>       an upload
                         until <epoch>             AMO refused; nothing is allowed before then
                       (default <config>/signed-releases.log; <config> = $CLAUDE_CONFIG_DIR or ~/.claude)

The limits are AMO's and per account, so one log serves every repo; a second config dir should
point SIGNED_RELEASE_LOG at the same file. There is no override: past a limit, the user runs the
command in their own shell. Fails closed on input it cannot read.
"""

import json
import os
import re
import shlex
import sys
import time

SUBMISSION_LIMITS = [(60, 3, "a minute"), (3600, 10, "an hour"), (86400, 24, "24 hours")]
UPLOAD_LIMITS = [(60, 6, "a minute"), (3600, 20, "an hour"), (86400, 48, "24 hours")]
LAUNCHERS = {"npx", "dlx", "exec", "bunx", "env", "command", "time", "sudo", "nice", "nohup"}
RUNNERS = {"npm", "yarn", "pnpm", "bun"}
SHELLS = {"sh", "bash", "zsh"}
HTTP_CLIENTS = {"curl", "wget", "http", "https", "xh"}
SEPARATORS = {";", "&&", "||", "|", "&", "\n", "(", ")", "{", "}"}
DRY = {"--dry-run", "--help", "-h", "--self-test"}
AMO_API = re.compile(r"addons\.mozilla\.org/api/v\d+/addons/")
UNSAFE_ARGS = {"-X", "--request", "-F", "--form", "--form-string", "-d", "--data", "--data-binary",
               "--data-raw", "--data-urlencode", "-T", "--upload-file", "--json", "--post-data",
               "--post-file", "--method", "POST", "PUT", "PATCH", "DELETE"}
# What a script's code (its comment lines left out) must hold to count as signing: web-ext's sign
# command where a command stands, not a mention in prose ("`web-ext sign` gave up") nor
# web-ext-artifacts; or AMO's add-ons API beside an unsafe method.
WEB_EXT_SIGN_TEXT = re.compile(r"""(?:^|[\s"'(=;&|])(?:\S*/)?web-ext(?:@\S+)?\s+(?:-\S+\s+)*sign\b""", re.M)
COMMENT_LINE = re.compile(r"^\s*(?:#|//).*$", re.M)
UNSAFE_TEXT = re.compile(r"\b(?:POST|PUT|PATCH|DELETE)\b|\bmethod\s*[=:]|--data|--form|--request|--upload-file|\s-[XFdT]\s")
RAW = re.compile(r"web-ext\S*\s+(-\S+\s+)*sign\b|" + AMO_API.pattern)
HEREDOC = re.compile(r"(?<!<)<<-?(?!<)\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")
SCRIPT_REF = re.compile(r"[\w./-]+\.(?:zsh|sh|bash|mjs|cjs|js|py)\b")
RUN_REF = re.compile(r"\b(?:npm|pnpm|bun)\s+run(?:-script)?\s+([\w:.-]+)|\byarn\s+(?:run\s+)?([\w:.-]+)")
MAX_DEPTH = 2
MAX_READ = 1_000_000
# web-ext's own lines (src/util/submit-addon.js, src/program.js), whole lines only, so a source
# file or a doc that quotes them inside other text does not count. Each is one request AMO counted.
PREFIX = r"^[ \t]*(?:\[[^\]\n]*\][ \t]*)*(?:\w*Error: )?"
SUBMITTED = re.compile(PREFIX + r"(?:Waiting for approval(?:\.\.\.| and download)|Submission failed \(\d\): |Submitting \S+ to version)", re.M)
UPLOADED = re.compile(PREFIX + r"(?:Waiting for validation\.\.\.|Upload failed: )", re.M)
REFUSED = re.compile(PREFIX + r"(?:Submission failed \(\d\)|Upload failed): ", re.M)
THROTTLED = re.compile(r"throttled\D{0,80}?(\d+)\s*sec", re.I)
VIEWERS = {"cat", "less", "more", "head", "tail", "grep", "egrep", "fgrep", "rg", "sed", "awk", "jq",
           "bat", "diff", "git", "wc", "sort", "uniq", "cut", "tr", "column", "echo", "printf", "ls",
           "find", "file", "stat", "xxd", "od", "strings", "nl", "fold", "tee"}


def strip_heredocs(command):
    """Drop heredoc bodies: their lines are text for a file or a program, never commands."""
    out, end = [], None
    for line in command.split("\n"):
        if end is not None:
            if line.strip() == end:
                end = None
            continue
        out.append(line)
        m = HEREDOC.search(line)
        if m:
            end = m.group(2)
    return "\n".join(out)


def segments(command):
    lex = shlex.shlex(command, posix=True, punctuation_chars=";&|()\n")
    lex.whitespace = " \t\r"
    lex.whitespace_split = True
    seg = []
    for tok in lex:
        if tok in SEPARATORS or set(tok) <= set(";&|()\n"):
            if seg:
                yield seg
            seg = []
        else:
            seg.append(tok)
    if seg:
        yield seg


def resolve(path, cwd):
    """An absolute path for a command's operand, or None when it cannot be known before it runs."""
    if "$" in path or "`" in path or path == "-":
        return None
    path = os.path.expanduser(path)
    if os.path.isabs(path):
        return os.path.normpath(path)
    return os.path.normpath(os.path.join(cwd, path)) if cwd else None


def dry(args):
    """A script asked only to describe or test itself signs nothing."""
    return any(a in DRY for a in args)


def package_script(start, name):
    """The text of package.json's scripts[name], from start or up to three folders above it."""
    d = start
    for _ in range(4):
        try:
            with open(os.path.join(d, "package.json")) as f:
                return (json.load(f).get("scripts") or {}).get(name)
        except (OSError, ValueError):
            d = os.path.dirname(d)
    return None


def text_signs(text):
    code = COMMENT_LINE.sub("", text)
    return WEB_EXT_SIGN_TEXT.search(code) is not None or (
        AMO_API.search(code) is not None and UNSAFE_TEXT.search(code) is not None)


def file_signs(path, depth):
    """Whether a script's text signs, itself or through one script it names. None: unreadable."""
    try:
        with open(path, "rb") as f:
            raw = f.read(MAX_READ)
    except OSError:
        return None
    if b"\0" in raw[:4096]:
        return False  # a binary; web-ext is a node script, so a signer is never one
    text = raw.decode("utf-8", errors="replace")
    if text_signs(text):
        return True
    if depth >= 1:
        return False
    here = os.path.dirname(path)
    for ref in sorted(set(SCRIPT_REF.findall(text)))[:40]:
        for base in (here, os.path.dirname(here)):
            cand = os.path.normpath(os.path.join(base, ref))
            if cand != path and os.path.isfile(cand) and file_signs(cand, depth + 1):
                return True
    for a, b in RUN_REF.findall(text):
        body = package_script(here, a or b)
        if body and is_signing(body, here, depth + 1):
            return True
    return False


def script_signs(tok, args, cwd, depth):
    if dry(args):
        return False
    path = resolve(tok, cwd)
    verdict = file_signs(path, depth) if path else None
    if verdict is None:
        # Cannot be read where it will run: only a release script's name still counts.
        return tok.endswith("release.zsh")
    return verdict


def command_word(seg):
    """The segment's command after assignments, launchers and their flags, or None."""
    for tok in seg:
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", tok) or tok in LAUNCHERS or tok.startswith("-"):
            continue
        return tok
    return None


def signs(seg, cwd, depth):
    """Whether one segment's command is a signing; recurses into sh -c and package scripts."""
    i = 0
    while i < len(seg):
        tok = seg[i]
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", tok) or tok in LAUNCHERS or tok.startswith("-"):
            i += 1
            continue
        if tok == "doppler":
            # doppler run [flags] -- <command>
            i = seg.index("--", i) + 1 if "--" in seg[i:] else len(seg)
            continue
        if tok in RUNNERS:
            rest = [t for t in seg[i + 1:] if not t.startswith("-")]
            if rest and rest[0] in ("run", "run-script") and len(rest) > 1:
                body = package_script(cwd, rest[1]) if cwd else None
                return bool(body) and is_signing(body, cwd, depth + 1)
            if rest and tok in ("yarn", "pnpm") and cwd and package_script(cwd, rest[0]):
                return is_signing(package_script(cwd, rest[0]), cwd, depth + 1)
            i += 1  # yarn web-ext sign, pnpm dlx web-ext sign: a launcher
            continue
        if tok in SHELLS:
            rest = seg[i + 1:]
            if "-c" in rest and rest.index("-c") + 1 < len(rest):
                return is_signing(rest[rest.index("-c") + 1], cwd, depth)
            # The shell runs its first operand; the operands after it are that script's arguments.
            j = next((k for k, t in enumerate(rest) if not t.startswith("-")), None)
            return j is not None and script_signs(rest[j], rest[j + 1:], cwd, depth)
        if re.fullmatch(r"(.*/)?web-ext(@\S+)?", tok):
            for arg in seg[i + 1:]:
                if not arg.startswith("-"):
                    return arg == "sign"
            return False
        if tok in HTTP_CLIENTS:
            args = seg[i + 1:]
            return any(AMO_API.search(t) for t in args) and any(
                t in UNSAFE_ARGS or t.split("=")[0] in UNSAFE_ARGS for t in args)
        if "/" in tok or tok.endswith("release.zsh"):
            return script_signs(tok, seg[i + 1:], cwd, depth)
        return False
    return False


def judge(text, cwd, depth):
    for seg in segments(text):
        if seg[0] in ("cd", "pushd"):
            cwd = resolve(seg[1], cwd) if len(seg) > 1 else os.path.expanduser("~")
            continue
        if signs(seg, cwd, depth):
            return True
    return False


def is_signing(command, cwd=None, depth=0):
    if depth > MAX_DEPTH:
        return False
    command = strip_heredocs(command)
    try:
        return judge(command, cwd, depth)
    except ValueError:
        # Unbalanced quotes: judge each line on its own; a line that still cannot be read
        # counts only when its text runs the signing tool or AMO's API, never for a script's name.
        for line in command.split("\n"):
            try:
                if judge(line, cwd, depth):
                    return True
            except ValueError:
                if RAW.search(line):
                    return True
        return False


def only_reads(command):
    """Whether every segment only reads or prints text, so its output is not web-ext speaking."""
    try:
        words = [command_word(seg) for seg in segments(strip_heredocs(command))]
    except ValueError:
        return False
    return bool(words) and all(w is not None and os.path.basename(w) in VIEWERS for w in words)


def log_path():
    return os.environ.get("SIGNED_RELEASE_LOG") or os.path.join(
        os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"), "signed-releases.log")


def read_log(log):
    """Submissions and uploads as sorted epochs, AMO's latest 'until', and the tool_use_ids stamped."""
    subs, uploads, until, ids = [], [], 0.0, set()
    try:
        with open(log) as f:
            for line in f:
                p = line.split()
                try:
                    if not p:
                        continue
                    if p[0] == "until":
                        until = max(until, float(p[1]))
                    elif p[0] == "upload":
                        uploads.append(float(p[1]))
                    else:
                        subs.append(float(p[0]))
                        if len(p) > 1:
                            ids.add(p[1])
                except (IndexError, ValueError):
                    continue
    except FileNotFoundError:
        pass
    return sorted(subs), sorted(uploads), until, ids


def append(log, lines):
    os.makedirs(os.path.dirname(log) or ".", exist_ok=True)
    # Appended, never rewritten, so two sessions writing at once cannot lose a line.
    with open(log, "a") as f:
        f.write("".join(line + "\n" for line in lines))


def refuse(lines):
    for line in lines:
        print(line, file=sys.stderr)
    sys.exit(2)


def before(payload, command, log, now):
    if not command or not is_signing(command, payload.get("cwd") or None):
        return
    subs, uploads, until, _ = read_log(log)
    if until > now:
        when = time.strftime("%a %H:%M", time.localtime(until))
        refuse([f"BLOCKED: addons.mozilla.org refused a signing as throttled and allows the next after {when}.",
                "Every request before then is refused and still counts against the account's other limits.",
                "If a release cannot wait, ask the user to run the signing themselves after that time."])
    for stamps, limits, what in ((subs, SUBMISSION_LIMITS, "add-on signings"),
                                 (uploads, UPLOAD_LIMITS, "add-on uploads")):
        for window, limit, name in limits:
            recent = [s for s in stamps if s > now - window]
            if len(recent) >= limit:
                when = time.strftime("%a %H:%M", time.localtime(recent[-limit] + window))
                refuse([f"BLOCKED: {len(recent)} {what} in the last {name}; addons.mozilla.org allows {limit}.",
                        f"The next one is allowed after {when}. Sign once per finished batch: keep committing and ship",
                        "the batch then. If a release cannot wait, ask the user to run the signing themselves."])
    use_id = payload.get("tool_use_id")
    append(log, [f"{int(now)} {use_id}" if use_id else f"{int(now)}"])


def after(payload, command, log, now):
    """Count what AMO saw, from web-ext's output."""
    if (payload.get("tool_input") or {}).get("run_in_background"):
        return  # no output here; a stamp made before stays
    resp = payload.get("tool_response")
    if isinstance(resp, dict):
        text = f"{resp.get('stdout') or ''}\n{resp.get('stderr') or ''}"
    else:
        text = str(resp or payload.get("error") or "")
    submitted = len(SUBMITTED.findall(text))
    uploaded = len(UPLOADED.findall(text))
    throttled = THROTTLED.search(text) if REFUSED.search(text) else None
    if not (submitted or uploaded or throttled) or only_reads(command):
        return
    use_id = payload.get("tool_use_id") or "-"
    stamped = use_id != "-" and use_id in read_log(log)[3]
    lines = []
    if throttled:
        lines.append(f"until {int(now) + int(throttled.group(1))}")
    lines += [f"{int(now)} {use_id}+{k}" for k in range(1, submitted - (1 if stamped else 0) + 1)]
    lines += [f"upload {int(now)} {use_id}"] * uploaded
    if lines:
        append(log, lines)


def main():
    try:
        payload = json.load(sys.stdin)
        command = (payload.get("tool_input") or {}).get("command") or ""
    except Exception:
        print("BLOCKED: limit-signed-releases could not read the tool call", file=sys.stderr)
        sys.exit(2)
    event = payload.get("hook_event_name") or "PreToolUse"
    if event in ("PostToolUse", "PostToolUseFailure"):
        try:
            after(payload, command, log_path(), time.time())
        except Exception as e:  # noqa: BLE001 - the command has run; never fail the turn over the count
            print(f"limit-signed-releases could not read the result: {e}", file=sys.stderr)
        sys.exit(0)
    before(payload, command, log_path(), time.time())
    sys.exit(0)


if __name__ == "__main__":
    main()
