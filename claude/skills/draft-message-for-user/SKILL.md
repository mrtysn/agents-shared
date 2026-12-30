---
name: draft-message-for-user
description: Draft, redraft or restyle a message or document the user sends under their own name (a chat message, a thread reply, an email, a request, a comment). Holds the procedure only; the user's voice and corrections live in the installed `message-style-*` skills, which this skill loads first. Use when the user types /draft-message-for-user, says "write this in my style", "redraft this", "draft a reply to", or pastes text to send.
argument-hint: "[the text to restyle, or what to reply to]"
---

# Draft a message the user sends

Every word goes out under the user's name.

- **What a draft may claim, ask, promise or reveal:** [what-a-draft-may-say.md](what-a-draft-may-say.md). No style
  skill overrides it.
- **How the user writes:** the `message-style-*` skills (private, one per workplace or group of readers). Their voice
  comes only from messages they sent and from their corrections, never from this skill or the rules, which are written
  for agents. The narrower style skill wins over a wider one, and any style skill over this procedure.

## Steps

1. **Read what-a-draft-may-say.md in full, then load every listed skill whose name starts with `message-style-`**, with
   the Skill tool, before anything else, and say in one line which loaded. What this session already loaded is not
   loaded again. None listed: say so, and draft from the user's own messages in the thread.
2. **Which case is it?**
   - **Restyle: the user gave the text.** That text is the only source of content. Read no thread, note or history about
     its subject. Keep every thing it says, its tags and its order; change only wording and shape. Add no greeting,
     thanks, offer or question.
   - **New draft or reply: the user gave a situation.** Read the message being answered, the whole thread or channel
     they name, and the closest message they sent there. A question in it that only the user can answer is asked first,
     with AskUserQuestion; there is no draft before the answer.
   - **Inbound message pasted with no ask: the user shared what arrived.** Say what it says, what changed from before and
     what it leaves open. Ask nothing and draft nothing until they say how they want to answer.
   - **Walk-through: "walk me through", "step by step".** They build the reply. One piece at a time, waiting for their
     answer before the next; no finished draft until they ask for one.
3. **Find the closest sent message of the same kind**: same reader first, then the same act (a decline, an apology, a
   first contact, a review ask). It gives the shape: length, opening, punctuation, how it ends. It never gives facts: a
   date, a team or an act in a sample is true of that message only. No sent message of that kind: say so above the
   draft, since the tone is then a guess.
4. **Write one version** for this reader and channel. Every slot the shape calls for holds only what the user said in
   this session or the record shows they did; an empty slot is left out, or asked. When they chose the kind of ask but
   not the ask itself, offer candidates as options, never in the draft.
5. **Run the checks** of every loaded style skill that covers this reader, reread the draft as the recipient, and fix
   what fails before it is shown.
6. **Show it.** At most three short lines first: what changed and by which rule; and, when the other person wrote
   something personal the draft does not answer (an apology, a joke, a thank-you), that it does not, so the user can add
   their own line. Then the draft in one fenced block as the last text of the turn, no tool call after it. Several
   finished drafts go together, each in its own block.
7. **When the user corrects a draft, record it first, then show.** Before any new text: write the correction where the
   table below says and commit it. Then the revised draft in full, in a fenced block, as the last text. A reply that is
   no correction (a question, "sent", the next task) records nothing, and you do not mention that.
8. **After the user says it was sent**, run the step the covering style skill names for a sent message.

## Where a correction goes

| The correction is about | It is recorded in |
|---|---|
| One reader, channel, company or kind of message | the style skill that covers it, where that skill says, with the user's words verbatim and the date |
| How the user writes to anyone | the style skill for every reader, if one is listed; otherwise the covering one |
| What a draft may claim, ask, promise or reveal | `what-a-draft-may-say.md`, in the agent's own words |
| A mistake in this procedure | the step above that it breaks, and the case in agents-shared `docs/provenance/draft-message-for-user.md`, in the agent's own words |

This repo is public: it never holds the user's words, a recipient's name or a sample of a message.

## Never

- Send, post, react or draft into a connected tool. The draft is text in the reply.
- Write that a message was posted or sent, or word a line as if it had been. Only the user sends.
- Show two versions, unless the user asks for variants.
- Keep a wording the user replaced in any later version.
