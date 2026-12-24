---
description: Ask the user every decision still open in this session with the AskUserQuestion tool — one self-contained question per decision, your recommendation first — instead of leaving them listed in prose or a table, then ask which outstanding items to proceed with and start on them. Its proceed question (step 5) is also how every turn with unfinished work left ends. Use when the user invokes /ask-open-decisions, says "ask me the questions", "ask me the open questions", "ask them via the ask user question tool", or when a long reply listed decisions the user now has to answer by hand. /outstanding runs it as its last step.
argument-hint: [optional scope hint, e.g. "just the deploy ones"]
user-invocable: true
allowed-tools: AskUserQuestion, Bash, Read, Glob, Grep
---

The user wants the open decisions put to them as questions they can answer by
picking, not as text they have to read, parse, and answer by hand.

**Scope for this run:** $ARGUMENTS

If that line is empty, cover every open decision. If it narrows the request, ask only those.

## Assume the user read nothing else

This is the governing constraint. The user skims or skips long replies, including the
one just above. Each question is read **alone**, possibly weeks from now, with nothing
else on screen. So each question carries everything the decision turns on:

- **What the thing is.** Name the file, feature, tool, service, or number in full. No
  session shorthand: no "option B", "the fix", "the second approach", "as above", bare
  codes, or names coined earlier in this conversation without restating them.
- **Why it is being asked now.** The finding or constraint that makes it a decision.
- **What each option does and what follows from picking it.** One line of substance per
  option, in the option's description. Not "A or B?".

A question that makes sense only to someone who read the conversation has failed, however
accurate it is.

## Procedure

1. **Collect every open decision** in this session: anything whose next move needs a
   choice, an approval, a value, a credential, or an answer only the user can give.
   Sources: your recent replies (tables, "your call", "want me to…", "say the word",
   "open questions", "needs you"), proposals the user has not answered, and Blocked items.
   Do **not** filter out decisions you could have settled yourself. Ask them too, with
   your recommendation first: the user sees what you would do and still decides.

2. **Drop what is already answered.** Re-read the user's messages after each decision
   was raised; a decision they already made is not open. Check current state (git log,
   the file) for any decision the work itself has since settled.
   A decision that a page, report or comparison handed to the user informs (which option to
   buy, keep or change) is not asked either: the user decides after reading it and raises it
   themselves. It stays in the record as open, with no question.

3. **Write one question per decision.**
   - `question` — the full context from the section above, ending in a question mark.
     Two to four sentences is normal. Length is fine; missing context is not. Lay it out
     in lines with `\n`, never one paragraph: the topic on line 1, a blank line, one fact
     per line (numbered when they are items), a blank line, the question alone on the last
     line.
   - `header` — at most 12 characters, naming the subject (`Deploy`, `Cache TTL`,
     `Tailscale`), not the question type.
   - `options` — two to four, mutually exclusive. **Your recommendation is first, with
     `(Recommended)` at the end of its label.** Each description says what happens if
     picked. Include "leave it as is" / "drop it" when that is a real choice. Never add an
     "Other" option; the tool provides one.
   - `multiSelect` — only when the choices genuinely combine.
   - `preview` — when options are concrete artifacts to compare side by side (exact
     wording, a diff, a layout, a snippet, a config), put each one in its option's preview.
     Single-choice questions only: a multi-select shows the artifact in the question text.

4. **Ask in rounds of at most four questions** (the tool's limit), most consequential
   first: decisions that block other work, then irreversible or outward-facing ones,
   then the rest. Continue with the next round after each answer until none are left.
   A typed answer is read in the order the asking-for-decisions rule gives. One that asks
   something (explain, why, show) leaves the decision open: answer it in plain text as the
   last text of a turn with no tool call, whose last line names the decision still open, and
   ask the decision again, rewritten with what was learned, in a later turn. First start every
   pick the same round settled: spawn it as a background agent, or begin it, and only then write
   the answer as the last text. A pick waits on another question only when its own option text
   says so. An option of one question is never the precondition for another question's picks. One that disputes
   the question ("false premise", "none of these") leaves it open too: re-ask it corrected in
   the same turn, from the user's correction or naming the premise at fault.
   While an agent or a background command this session started is still running, ask
   on a decision form instead (`/new-html-page`, decision-form mode, `decision-wait` in
   the background), the proceed question included: AskUserQuestion holds the turn until the
   user answers, and every report and wakeup waits behind it. Give the form's address and
   keep working.

5. **Finish with the proceed question.** Answering the decisions is the last step before
   moving forward, so the final question asks what to build next. It is asked every run,
   including when no decision is open, unless the user has already given their word on every item.
   - **What the user already ordered, picked or agreed to is not an item.** Do it, and say in one
     line that you are; asking again makes them answer twice. A step that a guard or a permission
     prompt puts to them is asked by that prompt, never here first. What stays an item is
     work that still waits for their word: a build after a wish, a follow-up an answer points at.
   - **Work a standing instruction covers is not an item.** When the user set the session
     running through a list ("run the units in turn", "keep going until a unit needs me", an
     `/away` stretch), what remains of that list is already authorized, in the order the
     session runs it: no option asks whether to go on with it or in what order. The proceed
     question holds only work outside that instruction, and is left out when there is none;
     say in one line what the run goes on with instead. (Dec 2026, an orchestrated run's form
     offered its own remaining units; the owner: "i dont think you should ask me the order,
     you are orchestrator".)
   - **Items** are the unfinished parts of what the user asked for in this session: tasks
     that still wait for their word, and Blocked or Yours items. A Yours item is a step only the
     user can take that your own remaining work waits on (a login, a device in hand). It is an option only where an agent path exists
     ("Do it yourself"); otherwise it is never an option and never asked about: its steps,
     numbered under a line `Your steps:`, are the last text of a turn that ends there with no
     question (the asking-for-decisions rule). What the user does with a finished deliverable (upload,
     paste, send, deploy) is never an item, and neither is work nobody asked for. Work
     handed to another session is not an item unless your own remaining work waits on it. Take
     them in the order the session's own list shows; that order is the execution order,
     so there is no ranking question.
   - `multiSelect: true`. One option per item: the label names the item in full, the
     description says the concrete action that will be taken. Items you recommend doing
     carry `(Recommended)`, and in practice that is usually all of them. Last option:
     `Stop here`, which does nothing.
   - **Four options at most.** With more than three items, the first three get their own
     option and the rest share one labelled with what it covers.
   - **One concern per question.** Items about different things (a build and a device install)
     are separate questions, each carrying only its own facts; items of one concern share one
     multiSelect question. A choice about how something should work is a decision, asked on its
     own with its options, never an item.
   - **Same call as the decisions** when a slot is free (the limit is four questions). If
     a decision's answer changes what the items are or whether one is needed, or the slots are full, ask it as its
     own round straight after, with no prose in between.
   - Parked or deferred items the user already set aside are not offered again.
   - A walk-through the user has passed over once is not offered again in the same session;
     the Yours item is named on the closing line instead.

6. **Close with a record** of what was decided: a short table, one row per decision,
   `Decision | Chosen | What happens next`, plus a row for the items picked to proceed.
   `Chosen` holds only a pick; a decision answered with a question or a dispute is listed
   as still open, with what is being corrected. Then carry out the chosen actions that belong to this session's work, picked items in
   the session's listed order, without waiting for another message. A pick is an
   instruction, and the user already chose. Outward-facing or irreversible actions were
   themselves the question, so an explicit pick of one is the confirmation. A pick not
   started this turn is named, with the reason, in every later closing reply until it is done
   or called off.

## When there is nothing to ask

With no open decision and no outstanding item of any owner, say so in one line:
`Nothing left: no open decisions and no outstanding items.` Do not invent questions to have
something to ask.

With no open decision but items that wait for the user's word, there is still the proceed
question. Do not stop at "no open decisions". When everything left was already ordered or picked,
ask nothing and go on with it.

## Bearing

Plain, direct, peer to peer. No preamble before the first question beyond one line
saying how many decisions are open. The questions are the deliverable, not a summary of
them.
