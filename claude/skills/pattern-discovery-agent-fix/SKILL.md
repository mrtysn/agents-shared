---
description: Find out why something keeps going wrong or keeps being asked for, and which fix it deserves: a skill, rule, trigger row, hook, mod or script. Works from the failure just discussed, or counts a habit across recent transcripts. Gives the verdict first, and on a yes writes the fix and sets a later check that it held. Use when the user says "fix it at its source", "fix your rule", "scour my recent chats for my patterns", "how often do I ask for X", "find the times this happened", "I got tired of asking the same thing", "would this tool help me", or asks whether a repeated request should become a skill.
user-invocable: true
allowed-tools: Bash, Read, Edit, Write, Agent, AskUserQuestion
argument-hint: [the message, habit or failure to look for; empty means the failure just discussed]
---

# pattern-discovery-agent-fix

**Subject:** $ARGUMENTS

Empty, "fix it at its source" or "fix your rule": the failure or rule discussed just before in this session. Ask what
to look for only when nothing in the session names one. A how-to question is answered, not hunted.

**The user asks how often, names a habit across sessions, or weighs a tool:** read `count-a-pattern.md` beside this
skill and follow it to a count, then come back at step 2.

The user is usually in the middle of something else. Answer any question of theirs that is still open first, keep this
to one reply and one question, and afterwards go back to what was under way, naming it.

## 1. Name the failure and its wider form

- **The instance**, in one line: what the agent did, and what the user wanted.
- **The wider form**, in one line that does not name this instance's subject: the same mistake where the tool, the
  place or the wording differs. "Asked the user for a mail it could read" is one case of "asks the user for something
  the session can look up". Most fixes that did not hold covered only the instance.

## 2. Find what already covers it, and why it did not hold

Search `claude/rules/`, `claude/skills/`, `hooks/`, `docs/on-demand/` and the memory indexes
(`~/.claude/projects/*/memory/MEMORY.md`), and `record-unfixed-trip list --all` for an earlier fix of the same thing.
Check that a hit addresses the wider form, not just a shared word. Then read the turn before the failure and say which it
is: the agent never knew of it, it loads too late, it was read and ignored, it is too narrow, or it is wrong.

## 3. Choose one fix

Read `$AGENTS_SHARED/docs/on-demand/choose-the-fix-for-a-pattern.md` and take one row, or none.

- **It was read and ignored, or an earlier fix came back: the fix is mechanical** (a check in the tool, a hook, a
  script). More rule text is not a fix for text that was read. Where no check can see the moment, say so, and what would.
- **It must catch the wider form and leave the ordinary case alone.** Name two cases it has to catch, the instance and a
  different one, and one it must not touch.
- It edits, merges or replaces the piece that exists; it never adds a second one beside it.
- **The mechanism the user names is the one built, even over the first point.** Where that point calls for a
  mechanical check and they named something else, the verdict recommends the check beside theirs.

## 4. Verdict

One reply, about 150 words: the cause; the wider form; the fix, its file by absolute path, and what it replaces; the
two cases it catches and the one it leaves alone. A rule says the one way to do it, as the user said it, and leaves out
what is fine and the incident. In a public repo nothing quotes the user's chats.

Then ask once with AskUserQuestion, the question holding the verdict's facts and the path: build it as shown
(recommended), have it vetted first (/vet-fable), change it, or leave it. An order ("fix your rule") gets the same one
question, for the wording.

The exact new or changed lines go in the recommended option's `description`, or in its `preview` where the client shows
one; a call rejected for `preview` is sent again with them in `description`. They never go in a code block ahead of the
question: a hook refuses a question that follows one.

## 5. Build, on a yes

1. Write it in the repo that owns it, under that repo's `CLAUDE.md` and tests, with a test for the three cases where the
   fix is code. Commit it alone and push.
2. **Set the later check**, so that someone notices if it comes back:

       record-unfixed-trip record --what "<the wider form>" --reproduce "<how it shows>" --cost "<counts>" \
         --fix-in <repo>/<path> --fixed <commit> \
         --watch-for '<regex>' --sample '<the user's correction>'

   The regex matches what the user would type if it came back, in any of its forms, not only this time's words. Before
   recording, make up a second correction about another subject and run
   `python3 -c 'import re,sys; print(bool(re.search(sys.argv[1], sys.argv[2], re.I)))' '<regex>' '<it>'` (the survey
   matches the same way): `False` means the pattern holds this time's subject, so widen it. The sample is tested against the regex and
   not stored. The daily survey reads new prompts against it for 45 days and announces hits; `/fix-it-at-its-source
   list` judges them. A failure the user would never type about: leave `--watch-for` out and say that nothing watches
   it. Exit 3 means this file already has a trip. For a different failure, repeat the call with `--new`. For the same
   one, which came back and so needs a mechanical fix (step 3): `record-unfixed-trip again <id>`, then
   `record-unfixed-trip close <id> --fixed <commit>` with the same `--watch-for` and `--sample`.
3. Report in one line: what tripped, what now prevents it, what watches it. Then go back to what was under way.
