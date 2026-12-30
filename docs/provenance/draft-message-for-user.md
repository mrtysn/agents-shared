# Provenance: draft-message-for-user

Why [the skill](../../claude/skills/draft-message-for-user/SKILL.md) says what it says. A mistake in its procedure gets
a row under Cases; the step it breaks is fixed in the skill itself.

## The three layers

| Layer | Holds | Where |
|---|---|---|
| [what-a-draft-may-say.md](../../claude/skills/draft-message-for-user/what-a-draft-may-say.md), the full list behind the always-loaded rule `drafting-messages-for-the-user.md` | What a draft may claim, ask, promise or reveal | this repo, public |
| This skill | The procedure: which case it is, what to read, how the draft is shown, where a correction is recorded | this repo, public |
| `message-style-*` skills | How the user writes: messages they sent, their corrections, the checks for one group of readers | private repos, one skill each |

## What a `message-style-*` skill holds

A style skill is private and lives in the repo of the context it covers. It names the readers
it covers, the checks to run before a draft is shown, whole messages the user sent (grouped by
reader), one rule per correction, where a new correction is written, and what runs after a
message is sent. Its name says what it covers (`message-style-<context>`), so this skill finds
it by the prefix alone and needs no list of them.

## Cases

Mistakes in the procedure, in the agent's own words. The user's words stay in the private style skill for the context
where it happened.

| Date | What went wrong | Now |
|---|---|---|
| 2026-12-08 | Asked for a walk-through of a reply, step by step, the agent handed over a finished draft with sources and open choices | Step 2, Walk-through: one piece at a time |
| 2026-12-08 | A reply around two drafts read as if the agent had posted them to the chat tool | Never: no wording that says a message went out |
| 2026-12-09 | Asked to put the user's own text in their style, the agent began searching notes for the thread it belonged to | Step 2, Restyle: the given text is the only source of content |
| 2026-12-11 | The agent argued that the always-loaded drafting rule already described the user's voice; that rule is what the user tells agents, not how they write to people | The second bullet at the top of the skill: voice comes only from sent messages and corrections |
| 2026-12-15 | A counter-offer pasted with no words was met with a recommendation and a question on how to answer it, before the user had taken it in | Step 2, Inbound message pasted with no ask: explain, ask nothing |
| 2026-12-22 | Three first messages to people the user had no history with each opened with an invented connection (having read the reader's work, which the agent had done) and a joining date copied from a sample, and asked questions the agent had chosen | Steps 3 and 4: samples give shape, never facts; an empty slot is left out or asked |

## 2026-12-29: shorter, and the record moved before the draft

The skill went from 1,412 words to about 890: the table and the section above, and the Lessons rows, were already in
the steps. A correction is now recorded before the revised draft is shown (step 7), because recording it takes tool
calls, which collapse a draft shown before them; `nudge-named-skills-and-stale-shells.sh` says so when the user types
after a draft. Drafts that held a markdown link or a commit title had been refused as an idle end of turn; the two
Stop hooks now read those as prose.
