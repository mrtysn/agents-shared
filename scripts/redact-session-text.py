#!/usr/bin/env python3
"""Blank text that should not have been read out of Claude Code session logs.

A session that read private files leaves their text in its transcript, in its
sub-agents' transcripts, in its saved tool results and in the copies Claude Code
keeps of every file it edits. This removes that text and leaves the logs usable:
every line stays valid JSON, every row keeps its place, and only the strings that
carried the text are replaced by a marker.

    redact-session-text.py <session-id>... --under DIR --patterns FILE           # dry run: counts only
    redact-session-text.py <session-id>... --under DIR --patterns FILE --apply   # rewrite the logs

  --under DIR      a folder whose contents were private (repeatable). Every tool
                   call that names a path under it loses its result, and the long
                   strings of its input (file contents written or edited).
  --patterns FILE  a local file, one regular expression per line (# for comments):
                   names and figures to blank wherever they appear, in any row.
                   Keep it out of every repo and delete it after the last run.

What it changes, per session: the transcript, the transcripts under its
subagents/ folder, the files under its tool-results/ folder, and the copies under
<config>/file-history/<session-id>/.

  - a tool result of a call under DIR         -> the marker
  - a string anywhere that matches a pattern  -> the marker, whole string
  - a thinking block that matches a pattern   -> dropped (its text is signed, so it
                                                 cannot be edited in place)
  - a saved tool result or file copy that matches a pattern, belongs to a call
    under DIR, or is a copy of a file under DIR -> the marker

  --include-running  also rewrite a session that is still running. Meant for the
                   session that runs this command on itself, after its context was
                   compacted and no longer holds the text: a context that still holds
                   it writes it back with the next summary. Check first that its
                   process does not keep the transcript open (`lsof -p <pid>` lists
                   no .jsonl); Claude Code appends by path, so the rewritten file
                   takes the later rows.

It never prints a matched string, only counts. Without --include-running it refuses
a session that is still running (a live pid in <config>/sessions/, or a transcript
written in the last 15 minutes): a running session appends to its own log, and may
still hold the text in its context. Rows appended to a log while it is being
rewritten are carried over, not lost. A session with redacted rows may not resume;
that is the price.
A local rewrite cannot reach what already left the machine: the text also went to
the model provider when it was read.

To check afterwards, count what still matches the patterns. A pattern that is also an
ordinary word matches sessions that never read the private folder: a dry run with
--under alone tells them apart (0 rows means the session made no call under it).
`extract-session-text.py --session-mentions … --subagents --window` counts each
sub-agent log as a session, so its number is files, not sessions.
"""
import argparse
import datetime
import json
import os
import pathlib
import re
import shutil
import sys
import time

MARK = "[redacted %s by redact-session-text.py]" % datetime.date.today().isoformat()
KEEP_INPUT_KEYS = {"file_path", "path", "description", "pattern", "glob", "skill", "subagent_type"}
LONG = 300
RECENT_SECONDS = 15 * 60


def load_patterns(path):
    out = []
    for line in pathlib.Path(path).read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            out.append(re.compile(line))
    return out


class Redactor:
    def __init__(self, prefixes, patterns):
        self.prefixes = [p.rstrip("/") for p in prefixes]
        self.patterns = patterns
        self.counts = {"rows": 0, "strings": 0, "results": 0, "thinking": 0, "files": 0}

    def hit(self, s):
        return any(p.search(s) for p in self.patterns)

    def under(self, s):
        return any(p + "/" in s or s.endswith(p) for p in self.prefixes)

    def sweep(self, node):
        """Replace every string in node that matches a pattern. Returns (node, changed)."""
        if isinstance(node, str):
            if node != MARK and self.hit(node):
                self.counts["strings"] += 1
                return MARK, True
            return node, False
        if isinstance(node, list):
            changed = False
            for i, v in enumerate(node):
                node[i], c = self.sweep(v)
                changed = changed or c
            return node, changed
        if isinstance(node, dict):
            changed = False
            for k in list(node):
                node[k], c = self.sweep(node[k])
                changed = changed or c
            return node, changed
        return node, False

    def flagged_ids(self, rows):
        ids = set()
        for row in rows:
            for block in blocks(row):
                if block.get("type") == "tool_use" and self.under(json.dumps(block.get("input", ""), ensure_ascii=False)):
                    ids.add(block.get("id"))
        ids.discard(None)
        return ids

    def blank_input(self, node, key=None):
        if isinstance(node, str):
            if key not in KEEP_INPUT_KEYS and (len(node) > LONG or self.hit(node)):
                self.counts["strings"] += 1
                return MARK, True
            return node, False
        if isinstance(node, list):
            changed = False
            for i, v in enumerate(node):
                node[i], c = self.blank_input(v, key)
                changed = changed or c
            return node, changed
        if isinstance(node, dict):
            changed = False
            for k in list(node):
                node[k], c = self.blank_input(node[k], k)
                changed = changed or c
            return node, changed
        return node, False

    def row(self, row, ids):
        changed = False
        msg = row.get("message") if isinstance(row, dict) else None
        content = msg.get("content") if isinstance(msg, dict) else None
        result_here = False
        if isinstance(content, list):
            kept = []
            for block in content:
                if not isinstance(block, dict):
                    kept.append(block)
                    continue
                kind = block.get("type")
                if kind == "thinking" and self.hit(json.dumps(block, ensure_ascii=False)):
                    self.counts["thinking"] += 1
                    changed = True
                    continue
                if kind == "tool_use" and block.get("id") in ids:
                    block["input"], c = self.blank_input(block.get("input"))
                    changed = changed or c
                if kind == "tool_result" and block.get("tool_use_id") in ids:
                    if block.get("content") != MARK:
                        block["content"] = MARK
                        self.counts["results"] += 1
                        changed = True
                    result_here = True
                kept.append(block)
            if not kept:
                kept = [{"type": "text", "text": MARK}]
            msg["content"] = kept
        if result_here and "toolUseResult" in row and row["toolUseResult"] != MARK:
            row["toolUseResult"] = MARK
            changed = True
        row, c = self.sweep(row)
        changed = changed or c
        if changed:
            self.counts["rows"] += 1
        return row, changed


def blocks(row):
    msg = row.get("message") if isinstance(row, dict) else None
    content = msg.get("content") if isinstance(msg, dict) else None
    return [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []


def parse_rows(text):
    rows = []
    for line in text.split("\n"):
        try:
            rows.append((line, json.loads(line) if line.strip() else None))
        except ValueError:
            rows.append((line, None))
    return rows


def write_atomic(path, text, read_bytes=None):
    """Replace path with text. read_bytes is how much of the file the text was built
    from: whatever a running session appended after that is carried over as it is."""
    tmp = path.with_name(path.name + ".redact-tmp")
    data = text.encode("utf-8", "surrogateescape")
    if read_bytes is not None:
        with open(path, "rb") as f:
            f.seek(read_bytes)
            data += f.read()
    tmp.write_bytes(data)
    shutil.copymode(path, tmp)
    tmp.replace(path)


def backups_under(rows, red):
    """Names of file-history copies whose tracked path is under a private folder."""
    names = set()

    def walk(node):
        if isinstance(node, dict):
            tracked = node.get("trackedFileBackups")
            if isinstance(tracked, dict):
                for tracked_path, info in tracked.items():
                    if red.under(tracked_path) and isinstance(info, dict) and info.get("backupFileName"):
                        names.add(info["backupFileName"])
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    for _, row in rows:
        if row is not None:
            walk(row)
    return names


def redact_log(path, red, apply, extra_ids=()):
    data = path.read_bytes()
    rows = parse_rows(data.decode("utf-8", "surrogateescape"))
    ids = red.flagged_ids([r for _, r in rows if r is not None]) | set(extra_ids)
    out, changed_any = [], False
    for line, row in rows:
        if row is None:
            out.append(line)
            continue
        new, changed = red.row(row, ids)
        if changed:
            changed_any = True
            out.append(json.dumps(new, ensure_ascii=False, separators=(",", ":")))
        else:
            out.append(line)
    if changed_any and apply:
        write_atomic(path, "\n".join(out), read_bytes=len(data))
    return ids, backups_under(rows, red)


def redact_file(path, red, apply, force=False):
    try:
        text = path.read_text(errors="surrogateescape")
    except OSError:
        return
    if text == MARK or not (force or red.hit(text)):
        return
    red.counts["files"] += 1
    if apply:
        write_atomic(path, MARK)


def live_reason(config, session_id, transcript):
    for f in (config / "sessions").glob("*.json"):
        try:
            d = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        if d.get("sessionId") == session_id:
            try:
                os.kill(int(d.get("pid")), 0)
                return "it is running (pid %s)" % d.get("pid")
            except (OSError, TypeError, ValueError):
                pass
    if time.time() - transcript.stat().st_mtime < RECENT_SECONDS:
        return "its transcript was written in the last 15 minutes"
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("sessions", nargs="+", help="session ids")
    ap.add_argument("--under", action="append", default=[], metavar="DIR")
    ap.add_argument("--patterns", metavar="FILE")
    ap.add_argument("--apply", action="store_true", help="rewrite the logs (default: count only)")
    ap.add_argument("--include-running", action="store_true",
                    help="also rewrite a session that is still running (see the header for when that is safe)")
    ap.add_argument("--config-dir", default=os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"))
    args = ap.parse_args()
    if not args.under and not args.patterns:
        ap.error("give --under DIR, --patterns FILE, or both")
    patterns = load_patterns(args.patterns) if args.patterns else []
    config = pathlib.Path(args.config_dir)
    status = 0
    for sid in args.sessions:
        found = sorted((config / "projects").glob("*/%s.jsonl" % sid))
        if len(found) != 1:
            print("%s: %d transcripts found under %s/projects; skipped" % (sid, len(found), config))
            status = 1
            continue
        transcript = found[0]
        why = live_reason(config, sid, transcript)
        if why and not args.include_running:
            print("%s: refused, %s. Run this after that session has ended, or, for the session running "
                  "this command after a compaction, with --include-running." % (sid, why))
            status = 1
            continue
        red = Redactor(args.under, patterns)
        ids, backups = redact_log(transcript, red, args.apply)
        side = transcript.with_suffix("")
        for sub in sorted((side / "subagents").glob("*.jsonl")):
            sub_ids, sub_backups = redact_log(sub, red, args.apply, ids)
            ids |= sub_ids
            backups |= sub_backups
        for f in sorted((side / "tool-results").glob("*")):
            if f.is_file():
                redact_file(f, red, args.apply, force=any(i in f.name for i in ids))
        history = config / "file-history" / sid
        for f in sorted(history.glob("*")):
            if f.is_file():
                redact_file(f, red, args.apply, force=f.name in backups)
        c = red.counts
        print("%s: %s %d rows (%d tool results, %d other strings, %d thinking blocks dropped), %d side files"
              % (sid, "redacted" if args.apply else "would redact", c["rows"], c["results"], c["strings"],
                 c["thinking"], c["files"]))
    sys.exit(status)


if __name__ == "__main__":
    main()
