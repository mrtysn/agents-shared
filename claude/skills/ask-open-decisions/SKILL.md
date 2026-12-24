---
description: Ask the user every decision still open in this session with the AskUserQuestion tool — one self-contained question per decision, your recommendation first — instead of leaving them listed in prose or a table, then ask which outstanding items to proceed with and start on them. Its proceed question (step 5) is also how every turn with unfinished work left ends. Use when the user invokes /ask-open-decisions, says "ask me the questions", "ask me the open questions", "ask them via the ask user question tool", or when a long reply listed decisions the user now has to answer by hand. /outstanding runs it as its last step.
argument-hint: [optional scope hint, e.g. "just the deploy ones"]
user-invocable: true
allowed-tools: AskUserQuestion, Bash, Read, Glob, Grep
---

Put the open decisions to the user as questions they answer by picking.

**Scope for this run:** $ARGUMENTS

Empty: every open decision. Otherwise only those it names.

**Assume the user read nothing else.** Each question is read alone, possibly weeks from now. It names the thing in
full (no "option B", "the fix", bare codes), says why it is asked now, and says what each option does and leads to.

## Procedure

1. **Collect every open decision** of this session: a choice, approval, value, credential or answer only the user can
   give, from your replies, unanswered proposals and Blocked items. Include ones you could settle yourself, with your
   recommendation first.

2. **Drop what is answered**: by a later message of the user's, or by the current state (git log, the file). A decision
   that a page, report or comparison you handed over informs is not asked: the user raises it after reading.

3. **Write one question per decision.**
   - `question`: laid out with `\n`: the topic, a blank line, one fact per line, a blank line, the question alone.
   - `header`: at most 12 characters, naming the subject.
   - `options`: two to four, mutually exclusive, the recommended one first with `(Recommended)` in its label. Each
     description says what happens if picked. Include "leave it as is" when it is a real choice; never "Other".
   - `multiSelect` only when choices combine. Exact wording, a diff or a layout goes in `preview` (single-choice only;
     in a multi-select, in the question text).

4. **Ask in rounds of at most four**, those that block other work first, then irreversible or outward-facing ones.
   - A typed answer is read in the order the asking-for-decisions rule gives. One that asks something leaves the
     decision open: first start every pick the round settled (in the background, or begin it), then answer in plain
     text as the last text of a turn with no tool call, naming the decision still open, and ask it again, rewritten,
     in a later turn. One that disputes the question: re-ask it corrected in the same turn.
   - A pick waits on another question only when its own option text says so.
   - **While an agent or background command of this session runs**, ask on a decision form instead (`/new-html-page`,
     decision-form mode, `decision-wait` in the background), the proceed question included, give its address and keep
     working: AskUserQuestion would hold every report until the user answers.

5. **Finish with the proceed question**, every run, unless the user has already given their word on every item.
   - **Items** are unfinished parts of what the user asked for that still wait for their word, and Blocked items, in the
     order of the session's own list. **Not items:** what they already ordered, picked or agreed to, and what a standing
     instruction covers ("run the units in turn", an `/away` stretch): do it, say so in one line, and never ask its
     order. Nor a step a guard
     or permission prompt will ask about, what the user does with a finished deliverable, work nobody asked for, work
     handed to another session (unless yours waits on it), or anything they set aside.
   - A step only the user can take is never an option, unless you could do it instead ("Do it yourself"). Its steps,
     numbered under `Your steps:`, are the last text of a turn that ends with no question. A walk-through they passed
     over once is not offered again; name it on the closing line.
   - `multiSelect: true`, at most four options: one per item, naming it in full, the description giving the concrete
     action, `(Recommended)` on those you would do; the last is `Stop here`. More than three items: the rest share one
     option, labelled with what it covers.
   - One concern per question: items about different things are separate questions, and how something should work is a
     decision, not an item.
   - It goes in the same call as the decisions when a slot is free; as its own round straight after when an answer could
     change the items.

6. **Close with a record**: a table, `Decision | Chosen | What happens next`, with a row for the items picked. `Chosen`
   holds only a pick; anything else is still open. Then carry out the picks in listed order without waiting: a pick is
   an instruction, and an explicit pick of an outward-facing or irreversible action is its confirmation. A pick not started this turn
   is named, with the reason, in every later closing reply until it is done or called off.

**Nothing to ask.** No open decision and no item: `Nothing left: no open decisions and no outstanding items.` No open
decision but items that wait for the user's word: still the proceed question. Everything left already ordered: ask
nothing and go on with it.

No preamble beyond one line saying how many decisions are open.
