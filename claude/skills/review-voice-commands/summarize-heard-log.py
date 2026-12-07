#!/usr/bin/env python3
"""Summarise Talon's heard-phrase log for the review-voice-commands skill.

Reads ~/.talon/heard-log.jsonl, written by a logger in the Talon user folder: one JSON object
per phrase with t, heard, accepted, emit, decode, reject, app, mode and, for a rejected phrase,
audio (a wav in ~/.talon/heard-rejected) and peak. Only entries newer than the last review
(~/.talon/heard-log.reviewed) are counted unless --all is given.

  summarize-heard-log.py                 the summary since the last review
  summarize-heard-log.py --transcribe    first transcribe rejected recordings with whisper-cli
  summarize-heard-log.py --mark          record that everything up to now is reviewed
  summarize-heard-log.py --trash-audio   move reviewed recordings to the Trash (dry run
                                         unless --yes is added)

Transcription is local only: whisper-cli (Homebrew's whisper-cpp) and a model file named by
WHISPER_MODEL, or the first *.bin in ~/.cache/whisper-cpp. No audio leaves the machine.
"""

import argparse
import collections
import json
import os
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

TALON = Path.home() / ".talon"
LOG = TALON / "heard-log.jsonl"
MARK = TALON / "heard-log.reviewed"
AUDIO = TALON / "heard-rejected"
TRANSCRIPTS = TALON / "heard-rejected.transcripts.json"
PAIR_SECONDS = 8  # two accepted phrases this close together count as a sequence
# What whisper writes for a clip with no speech in it (a key click, a cough, room noise).
STOCK_PHRASES = {"thank you", "thanks", "you", "thanks for watching", "bye", "okay", "so", "the"}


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


def load_transcripts() -> dict:
    return json.loads(TRANSCRIPTS.read_text()) if TRANSCRIPTS.exists() else {}


def find_model() -> Path | None:
    named = os.environ.get("WHISPER_MODEL")
    if named:
        return Path(named)
    models = sorted((Path.home() / ".cache" / "whisper-cpp").glob("*.bin"))
    return models[0] if models else None


def transcribe(entries: list[dict]) -> None:
    tool = shutil.which("whisper-cli")
    model = find_model()
    if not tool or not model or not model.exists():
        sys.exit(
            "cannot transcribe: needs whisper-cli (brew install whisper-cpp) and a model file "
            "in ~/.cache/whisper-cpp or named by WHISPER_MODEL"
        )
    done = load_transcripts()
    todo = [e["audio"] for e in entries if e.get("audio") and e["audio"] not in done]
    for name in todo:
        wav = AUDIO / name
        if not wav.exists():
            continue
        out = subprocess.run(
            [tool, "-m", str(model), "-f", str(wav), "-l", "en", "-nt", "-np"],
            capture_output=True,
            text=True,
        )
        done[name] = " ".join(out.stdout.split()) if out.returncode == 0 else ""
    tmp = TRANSCRIPTS.with_suffix(".tmp")
    tmp.write_text(json.dumps(done, indent=1))
    tmp.replace(TRANSCRIPTS)
    print(f"transcribed {len(todo)} recording(s) with {model.name}\n")


def trash_reviewed_audio(act: bool) -> None:
    """Move the recordings of reviewed entries to the Trash; a dry run unless act is set."""
    if not MARK.exists():
        sys.exit("nothing is marked reviewed yet: run --mark after a review first")
    since = MARK.read_text().strip()
    names = []
    for line in LOG.read_text().splitlines():
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        name = entry.get("audio")
        if name and entry.get("t", "") <= since and (AUDIO / name).is_file():
            names.append(name)
    if not act:
        print(f"dry run: {len(names)} reviewed recording(s) in {AUDIO} would go to the Trash; "
              "add --yes to move them")
        return
    trash = Path.home() / ".Trash"
    for name in names:
        shutil.move(str(AUDIO / name), str(trash / f"talon-rejected-{name}"))
    print(f"moved {len(names)} reviewed recording(s) to the Trash; their transcripts are kept")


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
    print(f"{entries[0]['t']} to {entries[-1]['t']}: {len(entries)} phrases, "
          f"{len(accepted)} accepted, {len(rejected)} rejected\n")

    print("Accepted commands (count, phrase):")
    print(table(collections.Counter(e["heard"] for e in accepted), 40))

    heard_anyway = collections.Counter()
    silent = 0
    stock = 0
    untranscribed = 0
    for e in rejected:
        text = e.get("emit") or transcripts.get(e.get("audio", ""), None)
        if text is None:
            untranscribed += 1
        elif not text.strip():
            silent += 1
        elif text.strip().lower().strip(".!?*[]() ") in STOCK_PHRASES or text.strip()[:1] in "*[(":
            stock += 1
        else:
            heard_anyway[text.strip().lower()] += 1
    print("\nRejected, by what was said (count, words):")
    print(table(heard_anyway, 60))
    print(f"  {stock} that are noise: whisper answered with a stock phrase or a sound label")
    print(f"  {silent} with no words (noise, or speech the model could not read)")
    if untranscribed:
        print(f"  {untranscribed} not transcribed yet: run with --transcribe")

    pairs = collections.Counter()
    for a, b in zip(accepted, accepted[1:]):
        if 0 <= seconds(b["t"]) - seconds(a["t"]) <= PAIR_SECONDS:
            pairs[f"{a['heard']}  ->  {b['heard']}"] += 1
    print(f"\nAccepted pairs said within {PAIR_SECONDS} s (count, sequence):")
    print(table(collections.Counter({k: v for k, v in pairs.items() if v > 1}), 20))

    by_app = collections.Counter()
    for e in entries:
        by_app[f"{e.get('app', '?')}: {'accepted' if e.get('accepted') else 'rejected'}"] += 1
    print("\nBy app (count, app and outcome):")
    print(table(by_app, 20))

    peaks = [e["peak"] for e in rejected if e.get("peak")]
    if peaks:
        print(f"\nLoudest sample of rejected phrases, median {statistics.median(peaks):.3f} "
              "(1.0 is full scale; under 0.05 the microphone is hearing very little)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--all", action="store_true", help="include entries already reviewed")
    parser.add_argument("--transcribe", action="store_true", help="transcribe rejected recordings first")
    parser.add_argument("--mark", action="store_true", help="mark everything up to now as reviewed")
    parser.add_argument("--trash-audio", action="store_true",
                        help="move recordings of reviewed entries to the Trash (dry run without --yes)")
    parser.add_argument("--yes", action="store_true", help="with --trash-audio: do it")
    args = parser.parse_args()
    if args.mark:
        MARK.write_text(time.strftime("%Y-%m-%dT%H:%M:%S") + "\n")
        print(f"marked reviewed up to now in {MARK}")
        return
    if args.trash_audio:
        trash_reviewed_audio(args.yes)
        return
    entries = read_entries(args.all)
    if args.transcribe:
        transcribe(entries)
    summary(entries)


if __name__ == "__main__":
    main()
