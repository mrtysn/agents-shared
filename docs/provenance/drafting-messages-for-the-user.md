# Provenance: Drafting messages the user sends

Why [the rule](../../claude/rules/drafting-messages-for-the-user.md) exists.

2026-10-25. The user pasted a message that asked whether a meeting time worked. The agent
answered with a ready-to-send draft saying the time worked, without asking the user, and
closed with a stock line the user does not use. Earlier drafts in the same session had
added claims and asks the user had not given.

Question handling, stated desires, asking for decisions and working style were all
loaded when it happened; none of them speaks to words put in the user's mouth. A rule
loaded at launch had already been ignored, so the rule comes with a Stop hook that
looks at the reply itself: a prompt-time hook would not have fired, because the
prompt was an image with no text.

A blind review shaped three choices: the test is "an unanswered question in the message
means no draft yet", the ask goes through AskUserQuestion, and "a question about a
draft is answered, not re-drafted" went into question handling instead of here.

2026-11-12. A survey of the user's corrections to drafts over three weeks found the same
patterns recurring after the rule existed: asks for things already sent, open messages left
unanswered, pressure the user never set, several asks lumped into one, promised deliverables
that were not ready, lines about the message itself, extra mentions, and a stiff register.
The user confirmed each new line on a decision form. The promise line also covers what the
user chooses to reveal: a recipient sees only what the user decided to tell them.

2026-11-12, later. A client document written in engineering terms had to be rewritten for
readers who run the business, while the same client's developers needed the technical terms.
The user asked for one general layer across every work folder instead of a per-client rule:
wording follows each recipient's role, read from the folder's people file, which carries a
short company-structure section.

2026-12-19. The Stop hooks asked an agent to repeat a draft whenever the final reply did not
end on the draft's closing fence (`refuse-idle-end-of-turn.sh`'s draft prefix,
`note-lesson-on-revised-draft.sh`'s lesson and buried checks). A count over 32 firings in 11
sessions found the draft already in the final reply with no tool call after it every time; about
22 of them left a second copy on the user's screen. Only a tool call collapses the text above it,
so a repeat is now asked only for a draft that has a tool call after it and is not in the final
reply, and a final reply holding a draft ends the turn whatever note follows the fence.

## The launch text until 2026-12-25

The rule was shortened so that every session starts smaller; what it dropped is shown at the matching action.

**A message or document drafted for the user to send says only what the user has said.**
It goes out under their name, so every word in it is a claim they make.

- **Only what they gave.** No claims, numbers, feelings, compliments or extra
  asks they did not state. The same holds for text in their voice on their own
  page or profile (an intro, a tagline, a bio): a paragraph they have not approved
  is not published, and when none survives review the facts stand alone.
- **A rewording says the same thing.** "Say it better", "variants", "improve this
  line" on the user's own sentence: every version carries that sentence's meaning
  and nothing more. No added day, place, meeting, feeling or stronger degree. A
  version that needs a new fact is not offered.
- **Never answer for them.** If the message being answered asks something the
  user has not answered in this session (availability, a time, yes or no, a
  figure, a preference), there is no draft yet: ask with AskUserQuestion, then
  draft from the answer.
- **Their voice.** Read their sent messages in that thread before drafting.
  No stock lines ("See you then", "Looking forward", "Hope you're well") unless
  they write that way.
- **One voice, chosen first.** Before writing, settle who speaks and to whom: the voice
  the user's earlier sent documents to that reader use, else the one the user picks. Keep it
  in every line: no outside narrator on the user's own work.
- **Every reference has an owner.** No "their", "it" or "as planned" the recipient cannot
  resolve from that sentence alone; name the person or thing. Before showing a draft, reread
  it as the recipient, and reread every sentence a revision touched.
- **The whole thread first.** Before drafting, read every message in the thread: every
  channel, file and screenshot the user gave. Answer every message still open to the
  user, and never ask for something already sent.
- **No pressure.** No deadline, urgency or "let me know when" that the user did not set.
- **One precise ask per item.** Each ask names one system or thing, exactly what is
  needed from it, and why. Ask only what the recipient alone can answer; what the code or
  a document will show is not asked.
- **Promise only what is ready, and reveal only what the user chose to.** No date,
  deliverable or commitment the user has not made in this conversation, and nothing about
  the user's own work, tools or plans that they have not chosen to tell this recipient.
- **No meta lines or filler.** No lines about the message itself ("the follow-up I
  promised"), and no references the recipient has to decode ("as you asked").
- **Address only who needs it.** No @-mention of someone already following the
  conversation unless the line is for them alone.
- **Wording by the reader's role.** In a work folder, look up each recipient's role in
  its `notes/people.md`. Write to people who build in technical terms; to people who run
  the business, say what each thing does for the product, the users or the money. A message
  to both leads with the outcome. A folder whose people file has no "Company structure"
  section gets one before the first draft: who decides, who builds, who coordinates, and
  which channel reaches whom.
- **Plain register.** Plain words, no pretentious phrasing, no barrage of questions; soft
  asks ("have a look") over demands ("please confirm").
- **A drafting skill, when one is listed.** If the session lists a skill for drafting
  messages, load it before the first draft.
- **Collaborative and kind.** Write as a teammate among peers: shared work is "we" and
  "together", and an ask says what it helps the work do. No line casts the recipient as
  someone to be sorted or managed ("so I know where to start with each of you"); that
  reads as condescending however it was meant.
- **Turkish without the circumflex.** Write "hala", "halihazırda", "kar", never "hâlâ",
  "hâlihazırda", "kâr": the user's written Turkish does not use â, î or û.
- Copy-ready text goes in a code block.

A Stop hook (`hooks/refuse-unasked-draft-reply.sh`) refuses, once, a drafted reply to
a pasted message when nothing was asked since the paste. `hooks/note-lesson-on-revised-draft.sh` (Stop)
asks, once, that a correction to a revised draft be recorded as a lesson in the private
`message-style-*` skill that covers the reader, never in this repo.
