---
description: Get an independent second opinion from a fresh Fable subagent on a plan, a finished piece of work, an estimate, or a judgment call — briefed blind so it is not anchored on this session's view. Use when the user says "ask a fable subagent", "ask fable", "unbiased opinion", "vet this", "weigh in on this", "have a fable agent review the plan", or names another model for the same purpose (opus, sonnet). Runs only on the user's ask, never on its own.
argument-hint: [what to review, optional]
user-invocable: true
allowed-tools: Agent, SendMessage, AskUserQuestion, Read, Bash, Glob, Grep
---

Get a verdict from an agent that is not anchored on this session's plan.

**Subject for this run:** $ARGUMENTS

Empty: what the user's last message points at.

**What the user reads.** Until the relay, the only text the run adds to a turn is "Review running.": nothing about the
quota check, the model or the brief, unless they ask. A review that could not run at all is reported.

## 1. Spawn a fresh agent, never a fork

Use `Agent` with `subagent_type: read-only-reviewer` (Bash and Read, with every rule), or `general-purpose` when the
review needs a connector, the web or a skill, or when that type is not listed. Set `model`: `fable`, or the model the
user names. Omit `effort` for `fable` and `opus`.

Before a `fable` spawn, check the quota from the local cache:

```zsh
jq -r 'select(.fable.percent >= 100) | .fable.resets_at
  | select((sub("\\.[0-9]+"; "") | sub("\\+00:00$"; "Z") | fromdateiso8601) > now)' \
  ~/.cache/cc-statusline/usage.json 2>/dev/null
```

It prints a time: the quota is used up, spawn `opus`. It prints nothing: spawn `fable`, and retry once on `opus` if that
fails on quota.

## 2. Write a blind brief

It holds:

- **The question**, in the user's words, verbatim, and any constraint they stated, quoted, never summarised.
- **The artifact by absolute path.** Never a summary of what a file says: that is where this session's view leaks in.
- **The task**: answer the question, finding what is wrong or missing first, then what holds; "looks fine" only with
  what was checked named.
- **Review only**: no edits, no file writes, ranked findings, about 250 words.

It does **not** hold your conclusion, recommendation, suspicion or "we decided". What already exists is pointed at by
file, for the reviewer to check.

**Scope of reading.**

- A question about a whole project, design or structure: give the repo root and say to read whatever it needs, the git
  history on every branch and earlier versions of files included. Do not pick files for it.
- A question about one artifact: name it by absolute path and let the reviewer follow it anywhere.
- A command on something large gets a size cap. A number you already computed goes in with how it was derived.
- A question about which fix to build (a rule, skill, hook, script): add
  `$AGENTS_SHARED/docs/on-demand/choose-the-fix-for-a-pattern.md`, as an absolute path.

**A plan that exists only in chat** is saved to a file word for word. Cut whole paragraphs only, never sentences: those
that address the user or put a decision to them (a recommendation on a decision included), and unrelated sections. Add
nothing of your own. In the brief, say how many paragraphs and sections were cut, put each open decision as a neutral
question, and say the text is a message written to the user, so its tone can be discounted.

## 3. Confront, once

When the independent answer arrives, send your position to the same agent with `SendMessage` and ask for a critique.
Mark each claim **checked** (and how) or **assumed**; one stated from memory is assumed. Stop there unless the user
asks for another round.

## 4. Relay the findings

The user has not read the report. In order:

1. The verdict and main findings, each with what the reviewer checked.
2. Its critique of your position.
3. Where it **disagrees** with you: the disagreement, the view you now hold and why; a view you changed is named as
   changed. Never "the reviewer agrees" as a summary, never a blend that hides the split.
4. Any genuine fork, or "shall I make the change?", through `AskUserQuestion`, only after the above is written out, with
   both views quoted in the question.

Say uncertainty up front. Call it "the reviewer", never a model, and say nothing about the process.

**Asked what a run cost:** `agents-shared/scripts/report-subagent-token-use.py <session id> --match 'review|opinion|vet'`
(resolve the path through the `~/.claude/skills/vet-fable` symlink); never rebuild the numbers by hand.
