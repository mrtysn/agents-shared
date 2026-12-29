---
description: Say whether now is a good time to run /compact, and end with a ready /compact message naming what the summary must keep. Use when the user asks "is this a good time to run compact", "should I compact", "can I compact now", "what should the compact message say", or is about to run /compact.
argument-hint: [optional scope, e.g. "just the message"]
user-invocable: true
allowed-tools: Bash, Read, Grep, Glob, Write
---

The user is considering `/compact`: the session stays, and the conversation is replaced by a summary. Files, git, rules,
memory, background shells and agents survive it. What only the conversation holds may not.

**Scope for this run:** $ARGUMENTS

1. Run `"$AGENTS_SHARED/scripts/collect-session-facts.py"`. Stop and commit nothing.
2. List what a summary could lose and the files would not give back: the next concrete step; ids and output paths of
   what runs; decisions that wait on the user; corrections they gave here; a rule a hook showed once and still applies;
   an agent id to continue with SendMessage.
3. **A finding, plan or agreed wording that exists only in this conversation and is longer than a line** is written word
   for word to one file in the repo's gitignored notes folder, else the scratchpad, and the message names its path. That
   is the only file this skill writes.
4. Verdict. `Wait:` with the reason and when it ends, if an edit is half done or a result is due in minutes that only
   this conversation can interpret. Otherwise `Good time.` Something running in the background is no reason to wait.

## Reply

The verdict, one line. Then, only if it applies: what keeps running; a `/loop`, Monitor or wakeup, marked "not known to
survive"; the file you wrote. Last, with nothing after it, the message in a code block, on one line:

```
/compact Keep: <next step>; <ids and paths>; <waiting decisions>; <corrections>
```

Too long: keep the next step, ids and decisions. Nothing to keep: say "nothing is lost" and give a bare `/compact`.
Give the message with `Wait:` too, since the user may compact anyway. Never run `/compact` yourself.
