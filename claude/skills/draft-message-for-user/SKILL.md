---
name: draft-message-for-user
description: Draft, redraft or restyle a message or document the user sends under their own name (a chat message, a thread reply, an email, a request, a comment). Holds the procedure only; the user's voice and corrections live in the installed `message-style-*` skills, which this skill loads first. Use when the user types /draft-message-for-user, says "write this in my style", "redraft this", "draft a reply to", or pastes text to send.
argument-hint: "[the text to restyle, or what to reply to]"
---

# Draft a message the user sends

Every word goes out under the user's name. Three layers hold what a draft needs:

| Layer | Holds | Where |
|---|---|---|
| [what-a-draft-may-say.md](what-a-draft-may-say.md), the full list behind the always-loaded rule `drafting-messages-for-the-user.md` | What a draft may claim, ask, promise or reveal | this repo, public |
| This skill | The procedure: which case it is, what to read, how the draft is shown, where a correction is recorded | this repo, public |
| `message-style-*` skills | How the user writes: messages they sent, their corrections, the checks for one group of readers | private repos, one skill each |

**The user's voice comes only from messages they sent to people, and from their corrections to
drafts.** The rule above and this skill are instructions for agents. They say nothing about how
the user writes to a person, and are never cited as a description of the user's style.

## Steps

1. **Read [what-a-draft-may-say.md](what-a-draft-may-say.md) in full, then load every listed skill whose name starts with `message-style-`**, with the Skill tool, all
   of them, before anything else. Each says which readers it covers. Say in one line which
   loaded. If none is listed, say so and draft from the rule and the user's own messages in the
   thread.
2. **Where two layers disagree on wording, the narrower one wins**: a style skill for one
   workplace or client over a style skill for every reader, and any style skill over this
   procedure. No layer overrides what a draft may claim: that stays the always-loaded rule.
3. **Which case is it?**
   - **Restyle: the user gave the text.** That text is the only source of content. Read no
     thread, task note, document or chat history about its subject. Keep every thing it says,
     its tags and its order of ideas; change only wording and shape. Add nothing they did not
     write: no greeting, thanks, offer or question. Reading the style skills' samples for that
     reader is still step 1; they are style, not content.
   - **New draft or reply: the user gave a situation.** Read the message being answered, the
     whole thread or channel they name, and the closest message they sent there. A question in
     it that only the user can answer is asked first, with AskUserQuestion; there is no draft
     before the answer.
   - **Inbound message pasted with no ask: the user shared what arrived.** Help them take it in:
     what it says, what changed from before, what it leaves open. Ask nothing and draft nothing
     until they say how they want to answer; a question about their response is pressure.
   - **Walk-through: the user says "walk me through" or "step by step".** They build the reply
     themselves. Give one piece at a time (what the reply has to answer, then each point in
     order) and wait for their answer before the next. No finished draft until they ask for one.
4. **Write one version**, for this reader and this channel. The samples give its shape
   (length, opening, punctuation, how it ends), never its facts: a date, a team, a time
   ("this month") or an act in a sample is true of that message only. Every slot the shape
   calls for (how the reader knows the user, what the user did, what they ask) holds only
   what the user said in this session or the record shows they did; a slot with nothing
   behind it is left out, or asked with AskUserQuestion. When the user chose the kind of
   ask but not the ask itself, offer candidates as options; never write one into the draft.
5. **Run the checks** of every loaded style skill that covers this reader, and fix what fails
   before the draft is shown.
6. **Show it.** At most three short lines naming what changed, each by the rule behind it. Then
   the draft in one fenced block as the last text of the turn, with no tool call after it.
   Several finished drafts go together, each in its own block.
7. **When the user corrects the draft**, record the correction before the turn ends, in the
   place the table below gives, then show the revised draft in full, in a fenced block, as the
   last text.
8. **After the user says it was sent**, run the step the covering style skill names for a sent
   message (a compare of draft and sent text, a state line on the filed draft).

## Where a correction goes

| The correction is about | It is recorded in |
|---|---|
| One reader, channel, company or kind of message | the style skill that covers it, in the place that skill names, with the user's words verbatim and the date |
| How the user writes to anyone | the style skill that covers every reader, if one is listed; otherwise the covering one |
| What a draft may claim, ask, promise or reveal, for any user | `what-a-draft-may-say.md`, in the agent's own words |
| A mistake in this procedure | the Lessons table below, in the agent's own words |

Nothing in this repo ever holds the user's words, a recipient's name or a sample of a message:
this repo is public. A correction that needs those goes to a private style skill.

## What a `message-style-*` skill holds

A style skill is private and lives in the repo of the context it covers. It names the readers
it covers, the checks to run before a draft is shown, whole messages the user sent (grouped by
reader), one rule per correction, where a new correction is written, and what runs after a
message is sent. Its name says what it covers (`message-style-<context>`), so this skill finds
it by the prefix alone and needs no list of them.

## Never

- Send, post, react or draft into a connected tool. The draft is text in the reply.
- Write that a message was posted or sent, or word a line as if it had been. Only the user
  sends, and only they say when.
- Show two versions, unless the user asks for variants.
- Keep a wording the user replaced in any later version.

## Lessons

Mistakes in the procedure, in the agent's own words. The user's words stay in the private style
skill for the context where it happened.

| Date | What went wrong | Now |
|---|---|---|
| 2026-12-08 | Asked for a walk-through of a reply, step by step, the agent handed over a finished draft with sources and open choices | Step 3, Walk-through: one piece at a time |
| 2026-12-08 | A reply around two drafts read as if the agent had posted them to the chat tool | Never: no wording that says a message went out |
| 2026-12-09 | Asked to put the user's own text in their style, the agent began searching notes for the thread it belonged to | Step 3, Restyle: the given text is the only source of content |
| 2026-12-11 | The agent argued that the always-loaded drafting rule already described the user's voice; that rule is what the user tells agents, not how they write to people | The line under the layer table: voice comes only from sent messages and corrections |
| 2026-12-15 | A counter-offer pasted with no words was met with a recommendation and a question on how to answer it, before the user had taken it in | Step 3, Inbound message pasted with no ask: explain, ask nothing |
| 2026-12-22 | Three first messages to people the user had no history with each opened with an invented connection (having read the reader's work, which the agent had done) and a joining date copied from a sample, and asked questions the agent had chosen | Step 4: samples give shape, never facts; an empty slot is left out or asked |
