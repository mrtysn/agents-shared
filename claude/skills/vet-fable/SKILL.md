---
description: Get an independent second opinion from a fresh Fable subagent on a plan, a finished piece of work, an estimate, or a judgment call — briefed blind so it is not anchored on this session's view. Use when the user says "ask a fable subagent", "ask fable", "unbiased opinion", "vet this", "weigh in on this", "have a fable agent review the plan", or names another model for the same purpose (opus, sonnet). Runs only on the user's ask, never on its own.
argument-hint: [what to review, optional]
user-invocable: true
allowed-tools: Agent, SendMessage, AskUserQuestion, Read, Write, Bash, Glob, Grep
---

Get a verdict from an agent that is not anchored on this session's plan.

**Subject for this run:** $ARGUMENTS

Empty: what the user's last message points at.

Until the relay, the only text this run adds to a turn is "Review running.": nothing about the model, the
brief or the quota, unless they ask. A review that could not run at all is reported.

## 1. Brief it blind

The brief holds four things:

- **The question**, in the user's words, verbatim, with any constraint they stated, quoted.
- **The artifact by absolute path**, never a summary of it: a summary is where this session's view leaks in.
- **The task**: answer the question; what is wrong or missing first, then what holds; "looks fine" only with
  what was checked named; say how each finding was checked.
- **The limits**: no edits, no file writes, ranked findings, about 250 words.

It never holds your conclusion, recommendation, suspicion or "we decided".

- A question about a whole project, design or structure: give the repo root and say to read whatever it
  needs, git history on every branch included. Do not pick files for it.
- A command on something large gets a size cap. A number you computed goes in with how it was derived.
- A question about which fix to build: add `$AGENTS_SHARED/docs/on-demand/choose-the-fix-for-a-pattern.md`,
  as an absolute path.
- **A plan that exists only in chat** is saved to a file word for word. Cut whole paragraphs only: those that
  address the user or put a decision to them (a recommendation on a decision included), and unrelated
  sections. Add nothing of your own. The brief says how many were cut, puts each open decision as a neutral
  question, and says the text is a message to the user, so its tone can be discounted.

## 2. Spawn a fresh agent, never a fork

- `subagent_type: read-only-reviewer`. It has Bash and Read, every rule and the repo's CLAUDE.md, and starts
  about 40% smaller than the other. `general-purpose` only when the answer lies in a connector, the web or a
  skill, or when the type is not listed; fetch one missing page or thread to a file yourself instead.
- `model`: the one the user names, else what `"${CLAUDE_SKILL_DIR}/pick-model.zsh"` prints. No `effort`.
  A `fable` spawn that fails on quota is retried once on `opus`: the cache the script reads can hold no figure.

**Right after the spawn, write your position to a scratchpad file**, before any answer can colour it: what you
would do and why, each claim marked **checked** (and how) or **assumed**; one stated from memory is assumed.
The reviewer is not told of it.

## 3. Confront, once

The moment the answer arrives, send that file's text to the same agent with `SendMessage`, unchanged, and ask
which claims are wrong, incomplete or unproven, and whether its own answer changes. One round, never skipped;
more only when the user asks.

Then check in the source every claim that would change what you do.

## 4. Relay

The user has not read either report. The relay is the last text of its turn, in this order:

1. **The verdict**, one or two sentences that answer their question. Uncertainty goes here.
2. **Where we differed**: one line per disagreement, every one, each at most 25 words: what I held, what the
   reviewer holds, what I hold now and why. A view you changed is named as changed; one you keep against the
   reviewer is named as kept. No disagreement: "We agree on all of it", with the one check that carries that.
3. **What to change**: up to five findings, one line each with how it was checked. More: the count of the
   smaller ones and what they concern.
4. **Not checked**, one line, when it matters.

About 1,200 characters in all. Disagreements are never cut to fit; findings, what held up and mechanics are. No
table, unless it replaces lines. Say "the reviewer", never a model, and nothing about the process. The rest is
given when they ask.

A genuine fork, or "shall I make the change?", is asked with AskUserQuestion after the relay stands on its own,
with both views quoted in the question.

**Asked what a run cost:** `$AGENTS_SHARED/scripts/report-subagent-token-use.py <session id> --match 'review|opinion|vet'`.
