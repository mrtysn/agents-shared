---
description: Recap the current session: what got done, what is still open and where each item stands, then ask what needs the user. Use when the user asks "any outstanding tasks?", "any outstanding work we haven't covered?", "remind me what's left", "where were we", "recap what you did", or "did it work or not". This session only; sessions killed by a terminal relaunch are another skill's job.
argument-hint: [optional scope hint, e.g. "just code" or "include deploy"]
user-invocable: true
allowed-tools: Bash, Read, Glob, Grep, AskUserQuestion
---

Say where this session stands, then ask what needs the user. It reports first; nothing on the list is done before that.

**Scope for this run:** $ARGUMENTS

Empty: everything. Otherwise only that.

## Collect

1. Run `"$AGENTS_SHARED/scripts/collect-session-facts.py"` (`--changed` when it already ran in this session: then
   correct the last list instead of building a new one).
2. Go through the conversation for what the script cannot see: a request or part of one not done, a stub, a defect you
   found and left, something said to come later.
3. Check each item against how things are now before listing it: the file, `git log`, the PR. Not checkable: `Partial?`
   with a note. When unsure whether an item is open, it is.

**Not items:** an option of yours the user did not pick; backlog that comes only from project docs; what the user does
with a finished deliverable; work handed to another session, unless yours waits on it. A pick or instruction of theirs
leaves the list only when done or by their own words, never for your reason. What the script marks maybe another
session's is left alone, unless this conversation shows you made it: not listed, not committed, not pushed, and it
does not stop the verdict.

## Reply

First line: the verdict. A question in the ask ("did it work", "is it committed") is answered there.

`**Done**`: one line per completed item. Left out when they asked only what is left.

`**Outstanding: 2**`, one numbered list, what needs the user first:

```
1. `Blocked    ` Delete the safety copy ~/Downloads/elements-safety-copy (30 GB)
    - Needs your go-ahead. Both items in it were checked against Elements.
2. `Partial    ` README.md, the "Pitfalls" section
    - The example for macOS is missing: README.md:88.
```

- State, padded to 11 characters, the only inline code in an item: Blocked, Yours, Uncommitted, Partial, Running,
  Not started. `Yours` is a step only they can perform that your work waits on, with its numbered steps.
- Under it, the next concrete step or the decision needed. Each item reads cold: full names, no session shorthand.
- The list is written as text in the reply, never in a table or a code block.
- Items that only wait on other people are one last line: `Waiting on others: 3 (Dana, the review of #41; ...)`.

`**Set aside**`: only items postponed, declined, replaced or handed off since the last recap, one line each with the
user's words or the reason.

Write it yourself, never through a subagent. Nothing outstanding: no list and no headings.

## Then ask, in the same turn

Finished work of yours that is uncommitted is committed now, per the commit rule, not asked about. Go on with what they
already ordered or picked. What needs their word (a Blocked item that is a decision, an unfinished part of the request)
is asked with AskUserQuestion, written as the asking-for-decisions rule says. `Yours` steps are not asked: they go
under `Your steps:`, below the closing line.

**Closing line**, from the facts: `Nothing left: <what>.` or `Done: <what>. Open: <item>; <item>.` Add `Safe to close.`
when the close check is clear (changes you judged not yours aside), nothing started with `nohup`, `open`, `docker run`,
`tmux` or `launchctl` is alive, and every open item is written down in a file. Only a `Your steps:` block may follow it.
