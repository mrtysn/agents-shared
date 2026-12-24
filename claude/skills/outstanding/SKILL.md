---
description: Recap the current session — what got done, what remains outstanding, and where each item stands. Use when the user asks "any outstanding tasks?", "are there any outstanding tasks we have not covered / finished yet?", "any outstanding work we haven't covered?", "remind me what's left", "where were we", "recap what you did", or "did it work or not". Scope is this session only — sessions killed by a terminal relaunch are another skill's job.
argument-hint: [optional scope hint, e.g. "just code" or "include deploy"]
user-invocable: true
allowed-tools: Bash, Read, Glob, Grep, Skill, AskUserQuestion
---

Say where this session stands: what was done, and every item still outstanding.

**Scope for this run:** $ARGUMENTS

Empty: report everything. Otherwise filter to it.

## Sort every item raised or touched in this session into one list

Nothing raised is silently left out. Unsure which list: Outstanding.

**Outstanding**, next targets and open decisions only:

- discussed, not done; started, not finished (a stub, a TODO left in the path); done, not committed, pushed or
  deployed; blocked on a decision, credential or answer only the user can give;
- a defect you found and did not fix, unless the user declined it (a note under Done only when a repo doc
  records it as expected or the user said it needs no fix).

**Set aside**, four kinds and no other:

- **Deferred**: the user postponed it in their own words. Your guess is not a postponement.
- **Decided, not doing**: "leave it", "no", or an offer they turned down.
- **Dropped**: a later decision rescoped or replaced it.
- **Handed off** to another session because the user chose that or that session holds the file. Check whether it
  landed and say so. It stays Outstanding when this session's work waits on it, when you passed it on unasked, or
  when the recipient was not confirmed by evidence.

A pick or instruction of the user's is set aside only by their own words. A set-aside item is shown in the first
recap after it is set aside, and again only when it changed or its date is near (unsure whether shown: show it;
items a repo file holds may be one line naming the file); a repeat rechecks its reason.

**Not reported:** an option of yours the user did not pick; backlog that comes only from project docs or TODOs;
what the user does with a finished deliverable (upload, paste, send, deploy). Invent nothing.

## Procedure

1. Scan the conversation for both lists and for completed work. Use the user's own name for each task.
2. `git status --porcelain=v1 --branch` in the working tree: your uncommitted or unpushed work. No repo: skip.
3. `"$AGENTS_SHARED/scripts/list-session-background-shells.sh" --session <this session's id>` (the UUID in the
   scratchpad path). Each block it prints is a `Running` item (pids, elapsed, command, port) whose next step is to
   stop every pid in it or confirm it is still wanted.
4. **Check each item against current state before listing it**: `git log --oneline -15`, and the file itself for any
   "still missing" claim. What you could not verify is `Partial?` with a note. Check the same way before saying
   nothing is outstanding.

## Output

First line: the verdict. A verdict question in the ask ("did it work", "is it committed") is answered there, plainly.

Then `**Done**`, one past-tense line per completed item; left out when nothing was completed or the user asked only
what is left. Then one numbered list, never a table or a code block, in the same shape at every size:

```
**Outstanding: 2**

1. `Blocked    ` Delete the safety copy ~/Downloads/elements-safety-copy (30 GB)
    - Needs your go-ahead. Both items in it were re-verified against Elements.
2. `Uncommitted` repair-ntfs-drive/README.md, the added "Pitfalls" section
    - git -C ~/dev/repair-ntfs-drive commit -am "document pitfalls" && git push
```

- **State**: exactly one of, in this order: Blocked, Yours, Uncommitted, Partial, Running, Not started. Pad it with
  spaces inside the backticks to 11 characters. It is the only inline code in an item: paths and commands are plain.
- `Yours` is a step only the user can perform (a button, a login) that your own remaining work waits on, after
  checking you cannot do it yourself. `Running` is only this session's own processes.
- **Next step**: one nested `- ` bullet, indented four spaces: the exact edit (`file:line`), command, or the decision
  needed. For `Yours`: the numbered steps, the app, screen and control, what they should see, and how to undo it. A
  reopen after an install is one sentence in the report, never an item, and a change a test or render already verified is never
  re-checked through the user.
- One list numbered 1 to N, no per-state headings. Each item reads cold, weeks later: full repo-relative paths and
  URLs, no session shorthand. Never soften one ("can wait", "nice to have").
- Asked who does what: split into **Mine**, which you then carry out, and **Yours**.

Then, when anything was set aside, plain bullets with no state and no next step:

```
**Set aside**
- <item, self-contained>. Decided, not doing: "<the user's words>"
- <item>. Deferred: "<the user's words>"
- <item>. Dropped: <what replaced it>
- <item>. Handed off: to <session>, "<the user's words>"; <landed in <commit> | not landed when checked>
```

Nothing outstanding: `**Nothing outstanding.** Every task raised this session is done and the tree is clean.` For a
thin session, say that instead.

Write the recap yourself, in the reply, never through a subagent. It reports; it does not act on the list.

## Last step

With any row in the list, invoke the `ask-open-decisions` skill with the Skill tool: it asks the open decisions and
the proceed question, and lays out `Yours` steps as text. Items the user already ordered or picked are not asked
about: say in one line that you go on with them, and do. An empty list ends with `Nothing left: <what was delivered>.`
