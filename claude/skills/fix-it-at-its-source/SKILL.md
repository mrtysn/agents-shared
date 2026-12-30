---
name: fix-it-at-its-source
description: Fix what just tripped at its source, now, in the repo that owns it. A typed nudge: it does not search chat logs.
disable-model-invocation: true
argument-hint: [what tripped, or "list" for the recorded trips; empty means the trip just discussed in this session]
allowed-tools: Bash, Read, Edit, Write, Glob, Grep, AskUserQuestion
---

The user is telling you a trip was worked around instead of fixed. Fix it where it lives,
as `claude/rules/fix-what-tripped-you-at-its-source.md` says, so the next session does
not hit it.

$ARGUMENTS

The argument is `list`: go to *Working through the list*. Otherwise:

1. **Name the trip in one line**: what went wrong, from the argument or, with none, the
   last failure discussed in this session. Do not search chat logs; measured evidence
   across sessions is `/pattern-discovery-agent-fix`.
2. **Find the owner**: the tool, script, pipeline, skill, doc or rule that let it happen,
   and the repo it lives in. Read that repo's `CLAUDE.md` before changing anything in it.
   Another session holds the file: message it instead of editing.
3. **Pick the first fix that fits**, in this order: a guard or earlier check in the tool
   itself; a better error message that says what is wrong and what to do; a doc line or
   Lessons-table row where the repo keeps one; a memory entry, last, only for a fact with
   no repo home. A rule, hook, skill or script is chosen from
   `$AGENTS_SHARED/docs/on-demand/choose-the-fix-for-a-pattern.md`.
4. **Words an agent reads** (a rule, skill, doc line or memory) are shown first: the exact
   lines in a visible reply, then written once the user agrees. A rule says what to do; it
   does not list what is fine or narrate the incident. A code guard or error message is
   made directly.
5. Run the repo's tests, commit with a pathspec as one atomic commit, and push, and record the later check as
   `/pattern-discovery-agent-fix` step 5 says.
6. Report one line: what tripped, what now prevents it.

## Working through the list

`record-unfixed-trip list` prints the open trips, worst first: those that came back after a fix, then the
most repeated.

0. **Judge each "maybe back" first.** Read the prompt at its session and time with `extract-session-text.py --around`.
   The same failure in any form: `record-unfixed-trip again <id>`, and its fix is now mechanical. Not it:
   `record-unfixed-trip not-it <id>`.
1. **Reproduce each one** with its own steps. It no longer happens: find the commit that fixed it and
   `record-unfixed-trip close <id> --fixed <commit>`. It does not reproduce and no commit explains it: leave it open
   and say so.
2. **Fix the ones that do**, steps 2 to 5 above, one commit each, with a test that failed before the fix. Then
   `close <id> --fixed <commit>`.
3. **Ask the user, in one round,** about the rest: wording an agent reads, a permission, a guard that would
   let through something it refuses rightly today, or a trip not worth fixing (`close <id> --dropped "<reason>"`).
4. Report one line per trip: fixed, already fixed, dropped or still open.

Not for a one-off environment fluke, a third-party service you do not own (record the
lesson where the repo keeps refusals), or the user's own creative choices.
