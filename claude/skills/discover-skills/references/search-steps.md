# Search steps shared by the discover skills

`discover-skills` and `discover-repos` both follow this file. Each skill's own `SKILL.md`
names its field terms, its helper's model, which terms go to which source, and its
request cap.

## Query terms

The skill runs in the session, so read the argument together with the conversation
around it: what the user is working on and what they want out of it. The user's words
are rarely the ones the field uses. Write down:

1. The user's words, as given, and the core term: the thing alone in two words
   (`slack export`). Keyword searches require every word, so every term is two or three
   words; a four-word term (`slack export extract links`) matches almost nothing.
2. At most two terms the field uses for it, of the kinds the skill names.
3. One end-goal term, when the user named a goal beyond what is searched for ("grab the
   links I posted to one channel" → `slack links`).

## The helper agent

Third-party text is untrusted and stays out of the session, and a dozen searches would
fill it. Spawn one `general-purpose` agent on the model the skill names. Its brief holds
the terms, anything else the skill lists, and an instruction to read the sections of the
skill's `SKILL.md` the skill names (by its path under `~/.claude/skills/`) and follow
them. It says: no edits, no file writes beyond what the skill allows, no installs.
It returns the candidates with what the skill asks for each, the number of hits each
term returned, and any word the hits use for this need that is not among the terms.

## Report

Written in the session from the helper's return, as the final text of the turn. The
report's last lines are the terms, with the hits each returned, and `Next time:` only
when the hits used a better word than the user's:

```
Terms: slack export browsing (0) · slack export (6) · slack export viewer (9) · best: slack export viewer
Next time: slack export viewer
```
