---
description: Add or fix a Talon voice command the moment the user asks, and review what Talon has heard to find more. Use when the user says "add a voice command for X", "I said X, it heard Y", "talon misheard X", "make X a voice command", "review my voice commands", "what did talon mishear", "what do I keep saying", or invokes /review-voice-commands.
user-invocable: true
allowed-tools: Bash, Read, Edit, Write, AskUserQuestion
argument-hint: [the command wanted, or "I said X, it heard Y"; empty means review the log]
---

# review-voice-commands

The user drives the computer by voice with Talon and keeps their own commands in their
Talon user folder (`~/.talon/user`, usually a `custom/` folder with a `README.md` of its
conventions). This skill grows that command set in their words.

**One instance is enough.** A wish arrives minutes after the need, said once. Do not wait
for a pattern in a log before building what the user just asked for.

**Nothing leaves the machine.** The log and the recordings are the user's voice. Never send
a recording, a transcript or the log to a network service.

## 1. The user asked for something: build it now

| They said | Do |
|---|---|
| "add a voice command for X" | Decide the phrase and the action, write it (step 3) |
| "I said X, it heard Y" / "it misheard X" | Add X as a wording of the command they meant; if Y is a command that fired wrongly, say which and offer a more distinct wording for it |
| "X is too long" / "X never works" | Offer a shorter or more distinct wording beside it |

- The phrase is the one the user used. If they gave none, propose one in a line and build
  it; they will correct it.
- Read their command files first: a phrase that already exists, or sits one word from an
  existing one, is said before writing.
- Then run the helper without `--transcribe` and put the lines that bear on this command
  beside the result: how often it was said, rejected or undone. Counts support the change;
  they never gate it.

With no request in the prompt, go to step 2.

## 2. No request: review the log

Run the helper beside this file (resolve the skill's directory first; never a guessed path):

    summarize-heard-log.py --transcribe

It prints, for the entries since the last review, in the order worth reading:

| Section | What it means | Proposal |
|---|---|---|
| Rejected, but close to a command | they said a command and Talon refused it | add their wording, or rename a word that keeps failing |
| Rejected, then accepted | what they meant the first time | add the first wording |
| Rejected, matching no command | a command they expected to exist | a new command |
| Keys dictated with "press" | a key sequence they spell out by hand | a named command for a repeated one |
| Undone straight away | a misfire, or a word that fires too easily | a more distinct wording, or a confirm step |
| Pairs said close together | two commands always said in a row | one phrase for both |
| Commands not said | dead weight in the grammar | removal, after a long stretch only |

A transcript of a clip under a second is a guess: one instance of a rejected phrase is
shown, and built only when the user recognises it. If the helper cannot transcribe, it says
which piece is missing; continue with the rest. If the log does not exist, there is no
logger: step 1 still works, step 2 does not.

Show the findings as one table (what was said, how often, the proposal), then ask with
AskUserQuestion (multiSelect) which to build: the strongest three as options, the rest under
one option, plus "None". After the user has seen them, run `summarize-heard-log.py --mark`.

## 3. Write the command

- In the user's own Talon files, following what is there: the same mode header, the same
  anchoring (`^phrase$` where their commands are whole-phrase), one command per line.
- A wording the user said goes beside the existing one (`^(next tab | tab next)$`); never
  replace a wording that works.
- Anything that types, sends, closes or deletes gets the confirm step their files already
  use, if they have one.
- Keep the set small: say how many phrases are active after the change.
- After writing, read `~/.talon/talon.log` for an error naming the file (`grep` the file's
  name; the tail alone may be crowded). A command that failed to load is fixed before
  reporting.
- Never make Talon run or simulate a phrase to test it: that presses keys in whatever app
  the user has in front. The user's next spoken try is the test.
- Update their cheat sheet page if the README names one, and render-check it.

Report: the words to say and what they do; what was found but not built.
