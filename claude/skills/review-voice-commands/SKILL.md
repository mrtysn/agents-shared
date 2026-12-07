---
description: Review what Talon voice control has heard since the last review and grow the user's own command set from it. Reads the local heard-phrase log, transcribes the recordings of rejected phrases on this machine, groups what failed and what is repeated, proposes new or alternate commands, and writes the ones the user picks into their Talon user folder. Use when the user says "review my voice commands", "what did talon mishear", "add more voice commands", "what do I keep saying", or invokes /review-voice-commands.
user-invocable: true
allowed-tools: Bash, Read, Edit, Write, AskUserQuestion
argument-hint: [optional: a phrase or app to look at; empty means everything since the last review]
---

# review-voice-commands

The user drives the computer by voice with Talon. A logger in their Talon user folder
appends every phrase Talon hears to `~/.talon/heard-log.jsonl`, and saves the audio of each
rejected phrase in `~/.talon/heard-rejected/`. This skill turns that record into commands.

**Nothing leaves the machine.** The log and the recordings are the user's voice. Never send
a recording, a transcript or the log to a network service, and never paste a recording's
path into a tool that uploads. Transcription is `whisper-cli`, locally.

## 1. Summarise

Run the helper beside this file (resolve the skill's directory first; never a guessed path):

    summarize-heard-log.py --transcribe

It prints, for the entries since the last review: accepted commands by count, rejected
phrases grouped by what was said, accepted pairs said close together, a split by app, and
how loud the rejected audio was. If it cannot transcribe, it says which piece is missing
(`whisper-cli`, or a model file); report that and continue with the text it has. If the log
does not exist, the logger is not installed: say so and stop.

A transcript of a clip under a second is a guess. Treat a rejected phrase as real only when
the same words recur, or sit close to a command the user has.

## 2. Read the commands they already have

List the `.talon` files in the user's Talon user folder (`~/.talon/user`), their own files
first (a `custom/` folder if there is one, and its `README.md` for conventions and where
their cheat sheet lives). Know every phrase that is active before proposing one.

## 3. Group what the log shows

| Finding | Evidence | Proposal |
|---|---|---|
| A wording they reach for | a rejected phrase, said twice or more, that means an existing command | add it as an alternate wording of that command |
| A missing command | a rejected phrase, said twice or more, that matches nothing | a new command, with what it would do |
| A repeated sequence | the same accepted pair or run, several times | one phrase that does the whole run |
| A phrase that misfires | an accepted command followed at once by an undo, cancel or escape | a more distinct wording, or a confirm step |
| A command never used | in their files, absent from the log over a long stretch | removal, so there is less to mishear |
| A quiet microphone | a low median loudness, many rejections with no words | say so; no command fixes it |

Counts come from the helper's output; quote them. A finding with one occurrence is noted,
not proposed.

## 4. Propose, then ask

Show the findings as one table: what was said, how often, the proposal. Then ask with
AskUserQuestion (multiSelect) which to build, the strongest three as options and the rest
under one option, plus "None". Build nothing before the pick.

## 5. Write the picked commands

- In the user's own Talon files, following what is there: the same mode header, the same
  anchoring (`^phrase$` where their commands are whole-phrase), one command per line.
- A phrase the user said is written as they said it. Add it beside the existing wording
  (`^(next tab | tab next)$`); never replace a wording that works.
- Anything that types, sends, closes or deletes gets the confirm step their files already
  use, if they have one.
- After writing, read the tail of `~/.talon/talon.log` for an error naming the file. A
  command that failed to load is fixed before reporting.
- Never make Talon run or simulate a phrase to test it: that presses keys in whatever app
  the user has in front. The user's next spoken try is the test.
- Update their cheat sheet page if the README names one, and render-check it.

## 6. Close the review

    summarize-heard-log.py --mark
    summarize-heard-log.py --trash-audio          # dry run: says how many
    summarize-heard-log.py --trash-audio --yes    # moves the reviewed recordings to the Trash

Mark only after the user has seen the findings. Trash the reviewed recordings unless the
user says to keep them; their transcripts stay in `~/.talon/heard-rejected.transcripts.json`.

Report: what was added, in the words to say; what was found but not built; how many
recordings went to the Trash.
