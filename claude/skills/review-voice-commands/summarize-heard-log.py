#!/usr/bin/env python3
"""Summarise Talon's heard-phrase log for the review-voice-commands skill.

Reads ~/.talon/heard-log.jsonl, written by a logger in the Talon user folder: one JSON object
per phrase with t, heard, accepted, app, mode and, for a rejected phrase, audio (a wav in
~/.talon/heard-rejected). Only entries newer than the last review (~/.talon/heard-log.reviewed)
are counted unless --all is given.

  summarize-heard-log.py                 the summary since the last review
  summarize-heard-log.py --transcribe    first transcribe rejected recordings with whisper-cli
  summarize-heard-log.py --mark          record that everything up to now is reviewed

Transcription is local only: whisper-cli (Homebrew's whisper-cpp) and a model file named by
WHISPER_MODEL, or the first *.bin in ~/.cache/whisper-cpp. No audio leaves the machine. The
logger expires old recordings itself; this script never deletes one.
"""

import argparse
import collections
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

TALON = Path.home() / ".talon"
LOG = TALON / "heard-log.jsonl"
MARK = TALON / "heard-log.reviewed"
AUDIO = TALON / "heard-rejected"
TRANSCRIPTS = TALON / "heard-rejected.transcripts.json"
COMMANDS = TALON / "user"
NEAR_SECONDS = 8  # phrases this close together belong to one attempt or one sequence
CLOSE = 0.75  # how alike a rejected phrase and a command must be to count as a near miss
# What whisper writes for a clip with no speech in it (a cough, room noise).
STOCK_PHRASES = {"thank you", "thanks", "you", "thanks for watching", "bye", "so", "the"}


def norm(text: str) -> str:
    """Lower case, no punctuation, single spaces: so "Next tab." and "next tab" are one phrase."""
    return " ".join(re.sub(r"[^a-z0-9' ]+", " ", text.lower()).split())


def read_entries(include_reviewed: bool) -> list[dict]:
    if not LOG.exists():
        sys.exit(f"no log at {LOG}: the Talon logger has not written anything yet")
    since = "" if include_reviewed or not MARK.exists() else MARK.read_text().strip()
    entries = []
    for line in LOG.read_text().splitlines():
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if entry.get("t", "") > since:
            entries.append(entry)
    return entries


def command_phrases() -> list[str]:
    """The plain-word commands in the user's own .talon files (captures and lists left out)."""
    phrases = set()
    for talon_file in COMMANDS.glob("custom/*.talon"):
        lines = talon_file.read_text().splitlines()
        body = lines[lines.index("-") + 1:] if "-" in lines else lines  # skip the context header
        for line in body:
            match = re.match(r"^\^?\(?([a-z' |]+?)\)?\$?:", line)
            if match:
                phrases.update(norm(p) for p in match.group(1).split("|") if norm(p))
    return sorted(phrases)


def load_transcripts() -> dict:
    return json.loads(TRANSCRIPTS.read_text()) if TRANSCRIPTS.exists() else {}


def find_model() -> Path | None:
    named = os.environ.get("WHISPER_MODEL")
    if named:
        return Path(named)
    models = sorted((Path.home() / ".cache" / "whisper-cpp").glob("*.bin"))
    return models[0] if models else None


def transcribe(entries: list[dict]) -> None:
    """One whisper run over every recording not transcribed yet, primed with the command words."""
    tool = shutil.which("whisper-cli")
    model = find_model()
    if not tool or not model or not model.exists():
        sys.exit(
            "cannot transcribe: needs whisper-cli (brew install whisper-cpp) and a model file "
            "in ~/.cache/whisper-cpp or named by WHISPER_MODEL"
        )
    done = load_transcripts()
    todo = [AUDIO / e["audio"] for e in entries
            if e.get("audio") and e["audio"] not in done and (AUDIO / e["audio"]).is_file()]
    if todo:
        subprocess.run(
            [tool, "-m", str(model), "-l", "en", "-np", "-nt", "-otxt",
             "--prompt", ", ".join(command_phrases()), *map(str, todo)],
            capture_output=True,
            text=True,
        )
        for wav in todo:
            text_file = Path(str(wav) + ".txt")
            done[wav.name] = " ".join(text_file.read_text().split()) if text_file.exists() else ""
            text_file.unlink(missing_ok=True)
        tmp = TRANSCRIPTS.with_suffix(".tmp")
        tmp.write_text(json.dumps(done, indent=1))
        tmp.replace(TRANSCRIPTS)
    print(f"transcribed {len(todo)} recording(s) with {model.name}\n")


def seconds(stamp: str) -> float:
    return time.mktime(time.strptime(stamp, "%Y-%m-%dT%H:%M:%S"))


def table(counter: collections.Counter, limit: int) -> str:
    return "\n".join(f"  {n:4d}  {text}" for text, n in counter.most_common(limit)) or "  (none)"


def summary(entries: list[dict]) -> None:
    if not entries:
        print("no entries since the last review")
        return
    accepted = [e for e in entries if e.get("accepted")]
    rejected = [e for e in entries if not e.get("accepted")]
    transcripts = load_transcripts()
    commands = command_phrases()
    print(f"{entries[0]['t']} to {entries[-1]['t']}: {len(entries)} phrases, "
          f"{len(accepted)} accepted, {len(rejected)} rejected\n")

    print("Accepted commands (count, phrase):")
    print(table(collections.Counter(e["heard"] for e in accepted), 40))

    # What each rejected phrase was, where a transcript says.
    said = {}
    noise = untranscribed = 0
    for e in rejected:
        text = e.get("emit") or transcripts.get(e.get("audio", ""))
        if text is None:
            untranscribed += 1
        elif not norm(text) or norm(text) in STOCK_PHRASES or text.strip()[:1] in "*[(":
            noise += 1
        else:
            said[e["t"]] = norm(text)

    near = collections.Counter()
    other = collections.Counter()
    for words in said.values():
        match = difflib.get_close_matches(words, commands, n=1, cutoff=CLOSE)
        if match:
            near[f"{words}   (close to: {match[0]})"] += 1
        else:
            other[words] += 1
    print("\nRejected, but close to a command they have (count, said, command):")
    print(table(near, 30))
    print("\nRejected, matching no command (count, said):")
    print(table(other, 40))
    print(f"  {noise} rejected clips were noise; {untranscribed} are not transcribed"
          + (": run with --transcribe" if untranscribed else ""))

    # A rejected phrase followed at once by an accepted one: what they meant the first time.
    retried = collections.Counter()
    for a, b in zip(entries, entries[1:]):
        if (not a.get("accepted") and b.get("accepted") and a["t"] in said
                and 0 <= seconds(b["t"]) - seconds(a["t"]) <= NEAR_SECONDS):
            retried[f"{said[a['t']]}   ->   {b['heard']}"] += 1
    print(f"\nRejected, then accepted within {NEAR_SECONDS} s (count, said, then accepted):")
    print(table(retried, 20))

    # Key presses dictated key by key: each is a command they wanted and did not have.
    presses = collections.Counter(e["heard"] for e in accepted if e["heard"].startswith("press "))
    print("\nKeys dictated with 'press' (count, phrase): a repeated one earns its own command")
    print(table(presses, 20))

    # A command followed at once by cancel or escape: a misfire, or a wrong word.
    undone = collections.Counter()
    for a, b in zip(accepted, accepted[1:]):
        if b["heard"] in ("cancel", "escape", "cancel talking") \
                and 0 <= seconds(b["t"]) - seconds(a["t"]) <= NEAR_SECONDS:
            undone[f"{a['heard']}   ->   {b['heard']}"] += 1
    print("\nUndone straight away (count, command, undo):")
    print(table(undone, 20))

    pairs = collections.Counter()
    for a, b in zip(accepted, accepted[1:]):
        if a["heard"] != b["heard"] and 0 <= seconds(b["t"]) - seconds(a["t"]) <= NEAR_SECONDS:
            pairs[f"{a['heard']}   ->   {b['heard']}"] += 1
    print(f"\nPairs said within {NEAR_SECONDS} s, more than once (count, sequence):")
    print(table(collections.Counter({k: v for k, v in pairs.items() if v > 1}), 20))

    unused = [c for c in commands if not any(norm(e["heard"]) == c for e in accepted)]
    print("\nCommands of theirs not said in this stretch:")
    print("  " + (", ".join(unused) or "(none)"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--all", action="store_true", help="include entries already reviewed")
    parser.add_argument("--transcribe", action="store_true", help="transcribe rejected recordings first")
    parser.add_argument("--mark", action="store_true", help="mark everything up to now as reviewed")
    args = parser.parse_args()
    if args.mark:
        MARK.write_text(time.strftime("%Y-%m-%dT%H:%M:%S") + "\n")
        print(f"marked reviewed up to now in {MARK}")
        return
    entries = read_entries(args.all)
    if args.transcribe:
        transcribe(entries)
    summary(entries)


if __name__ == "__main__":
    main()
