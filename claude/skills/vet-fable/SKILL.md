---
description: Get an independent second opinion from a fresh Fable subagent on a plan, a finished piece of work, an estimate, or a judgment call — briefed blind so it is not anchored on this session's view. Use when the user says "ask a fable subagent", "ask fable", "unbiased opinion", "vet this", "weigh in on this", "have a fable agent review the plan", or names another model for the same purpose (opus, sonnet). Runs only on the user's ask, never on its own.
argument-hint: [what to review, optional]
user-invocable: true
allowed-tools: Agent, SendMessage, AskUserQuestion, Read, Bash, Glob, Grep
---

The user wants a verdict from an agent that has not been talking to this one. Its value
is that it is not anchored on this session's plan, so every step below protects that.

**Subject for this run:** $ARGUMENTS

If that line is empty, the subject is what the user's last message points at: the plan,
output or question under discussion.

## What the user reads

The user wrote this skill. Until the relay, the only text a run adds to any turn is
"Review running.": no text before any tool call of the run, and nothing about the quota
check, the model, what the reviewer was given or not shown, or what happens when it
reports. Other work in the same turn is reported as usual. A review that could not run
at all is reported. If the user asks about the run (the brief, the model), answer.

## 1. Spawn a fresh agent, never a fork

A `fork` inherits this conversation and therefore its bias. Use the `Agent` tool with a
non-fork `subagent_type` and set `model`: `fable` by default. A model the user names
(opus, sonnet) wins. Omit `effort` for `fable` and `opus`, per the sizing table the
Agent hook prints on a session's first spawn.

**Check the Fable quota before a `fable` spawn**, from the cache cc-statusline keeps
(a local read, no request):

```zsh
jq -r 'select(.fable.percent >= 100) | .fable.resets_at
  | select((sub("\\.[0-9]+"; "") | sub("\\+00:00$"; "Z") | fromdateiso8601) > now)' \
  ~/.cache/cc-statusline/usage.json 2>/dev/null
```

- **It prints a time:** the quota is used up until then. Spawn `opus` instead.
- **It prints nothing** (quota left, reset passed, no file, or no `jq`): spawn `fable`.
- **The `fable` spawn then fails on quota:** the cache was behind. Retry once on `opus`.

## 2. Write a blind brief

The brief can only be unbiased by omission: this session cannot neutrally summarise its
own position. It holds:

- **The question**, in the user's words, verbatim.
- **The artifact by absolute path** — the plan, the diff, the page, the file. Say what
  to read and let the reviewer read it. A paraphrase is where this session's stance
  leaks back in.
- **Constraints the user stated**, quoted, not restated: their exact words, or left out.
  A one-line summary of several of their rules is this session's reading, not a quote.
- **The task:** answer the user's question, finding what is wrong or missing first, then
  what holds. "Looks fine" is acceptable only with what was checked named. Do not name
  this session's suspect or hypothesis ("whether X is involved"): it steers the reviewer
  to the same place. Hypotheses go in the confront round.
- **Review only:** no edits, no file writes. Ranked findings, about 250 words,
  conclusions not file dumps.

It does **not** hold this session's conclusion, recommendation, "we decided", or why the
plan is good. Where the user wants the reviewer to know what already exists, point at the
files and let it check them itself.

**Scope of reading.** A file list chosen by this session is a selection, and a selection
carries this session's view of what matters: the reviewer cannot see what was left out. So:

- **A question about a whole project, design or structure** (pages, routes, modules, an
  architecture, "is this split right"): give the repo root and tell the reviewer to read
  whatever it needs, including the full git history on every branch and earlier versions
  of files (`git show <sha>:<path>`). Do not pick files for it. The user's words that bear
  on it go in verbatim. (Nov 2026: a brief that named eight current files hid that the
  page it proposed adding had been the main page all along; the user: "can you do a proper
  subagent review. what is this partial context selection??")
- **A question about one artifact** (a diff, a plan, a single script, one page): name that
  artifact by absolute path, and let the reviewer follow it wherever it leads.
- Any command it is told to run on something large (a transcript, a log) gets a size cap
  (`--since`, `head -n`, a result limit). Neutral numbers this session already computed (a
  count, a size) go in with how they were derived, so the reviewer can re-check them.
- Never a summary of what a file says: that is this session's reading, and the stance
  rides in with it.

**A question about which fix to build** (a rule, skill, trigger row, hook, mod or
script): add `$AGENTS_SHARED/docs/on-demand/choose-the-fix-for-a-pattern.md` to the files to read,
resolved to its absolute path. It is a reference table, not this session's view, so it
does not breach the blind brief.

**A plan that exists only in chat** is saved to a file as this session's message, word
for word. Cut whole paragraphs, never sentences, and only paragraphs that address the
user (second person, or a decision put to them); keep every paragraph that describes the
plan. A recommendation on a decision ("build it together", "make it a nudge") is a
decision put to the user: cut it. When the plan sits inside a longer message, cut the
unrelated sections whole as well. Write nothing of this session's own into the file, not
a framing paragraph and not the open decisions. In the brief, say how many paragraphs
and sections were cut, counting the unrelated ones, and put each open decision as a
neutral question ("warn when a habit is older than the logs: yes or no"). The remaining
paragraphs were written to persuade; tell the reviewer the text is a message to the user
so it can discount the tone.

## 3. Confront, once

When the independent answer arrives, send this session's position to the same agent with
`SendMessage` and ask for a critique of it. Mark each claim in that position as
**checked** (and how) or **assumed**, so the reviewer spends its reads on the assumed
ones; a claim stated from memory is assumed. The agent has now given its unanchored read,
so the second round tests this session's view without contaminating the first. Stop there
unless the user asks for another round.

## 4. Relay the findings

The user has not read the subagent's report, per
[restate hidden output](../../rules/restate-hidden-output-in-replies.md). Write into the
reply:

- The reviewer's verdict and its main findings.
- The critique it gave of this session's position.
- Where it **disagrees** with this session: state the disagreement plainly, say which
  view this session now holds and why. Never "the fable agent agrees" as a summary, and
  never a blended answer that hides the split.
- Anything that remains a genuine fork goes to the user through `AskUserQuestion`, but
  only after the bullets above are written out in prose. The question text quotes both
  views itself: a question that does not reads as "we agree". A closing "shall I make
  the change?" is also asked with `AskUserQuestion` after the relay, never as a sentence
  in prose.

Say uncertainty up front. The second opinion exists because an agent presented a guess
as a finding; the fix is stating the guess as one.

The reply holds, in order: the verdict, the critique, this session's stance, then any
question. A view this session changed because of the reviewer is named as changed.
The relay calls it "the reviewer", never a model, and nothing in it is about the process
(how it was briefed, what it was not shown, the rounds). What it checked stays with the
finding it supports.

## Measuring a run

When the user asks what a run cost, run
`agents-shared/scripts/report-subagent-token-use.py <session id> --match 'review|opinion|vet'`
(resolve the path through the `~/.claude/skills/vet-fable` symlink). It prints each
reviewer's requests, starting and ending context, and cache reads and creates. Do not
rebuild the numbers by hand from the transcripts.
