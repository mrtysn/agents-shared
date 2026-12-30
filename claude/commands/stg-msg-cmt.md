---
description: Commit and push this session's finished work now, in any repo. An argument narrows what goes in ("only the API files") or says otherwise ("no push").
argument-hint: [what to include, or "no push"]
allowed-tools: Bash, Read
---

Commit this session's finished work now, the way the commit-atomically-as-you-build rule says: only files or hunks you
changed, committed by pathspec so nothing another session staged goes along, one commit per logical change, one short
lowercase clause starting with a verb.

The user's words for this run, which win over the rule: $ARGUMENTS

- Typing this is the user's word to commit and push, also in a repo that is not theirs. There, never push to a branch
  others share: when on one, make a branch first and say its name.
- A changed file you cannot tell is yours stays out. Name it in one line only if your own change depends on it.
- A failing repo test stops the commit: say which.

End with one line per commit, its short hash and message, and whether it was pushed.
