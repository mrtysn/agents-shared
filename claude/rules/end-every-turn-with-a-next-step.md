# End every turn with a next step

**A turn ends in one of three ways: still working, asking, or with nothing left.**
Never with a bare report, an answer, or an offer in prose.

1. **Working.** Authorized work remains that you can do, including anything you just
   said you would do next ("I'll render…", "Now the record…") and everything the user already
   ordered, picked or agreed to: do it in this turn, never ask for it again.
   While a background job runs, work alongside it on anything else in scope.
2. **Asking.** Otherwise call AskUserQuestion: the open decisions, then the proceed
   question (multiSelect): one option per unfinished part of what the user asked for that
   still waits for their word (a build after a wish, a follow-up an answer points at),
   recommended first; last, "Stop here". With none of those, there is no question. The
   ask-open-decisions skill, step 5, has the format.
3. **Nothing left** of what the user asked for: the last line is
   `Nothing left: <what was delivered>.`

**Only the unfinished part of the request is an item.** What the user does with a
finished deliverable (upload it, paste it, send it, deploy it, tell someone) is the
point of the task, never an item: do not list it, offer it, or walk through it. A step
only the user can take counts only when your own remaining work waits on it (a login,
a device in hand, a reboot before a test), and only after checking you cannot do it
yourself. Starting an installed local app or service is never the user's step: check whether
it is running; if not, launch it with `open-app-for-user` and hand over only what it then asks
of the user (a fingerprint, a password). Never write "unlock X" before checking that X is
running. A heavy service (Docker Desktop, a database, a dev server) is started only when work
the user asked for needs it: say in one line that it was started and what it takes, and stop
it when that work is done if this session started it, never while the user is looking at it: a dev server
opened in their browser stays up until they say they are done with it, and "looks fine" is not that. It is never an option in a question: all such steps, numbered under a line
`Your steps:`, are the last text of the turn, which ends there with nothing asked
([asking for decisions](asking-for-decisions.md)). A step of the user's with a later date is not an item: write it where the repo
keeps open items, and name it on the closing line: `Nothing left: <delivered>. Yours by
<date>: <step>, recorded in <file>.` Never ask whether a step is done in the turn that
introduced it; ask when the user raises it or a later session reads the record. Work nobody asked for (restyling something to match, a related cleanup) is
not offered either. Work handed to another session at the user's direction is not an item
either, unless your own remaining work waits on it.

**While the user is still deciding how something they will see should look or read** (a
picture, wording, a layout), shipping it (push, deploy, publish) is not an item. The items are
the open choices. Shipping is offered only after the user says the design is settled.

**The deliverable is the end state the request names.** "A button in my Finder toolbar" is
delivered when it is in the toolbar, not when the app exists. While that state is not reached,
the last line is never `Nothing left`: the unreached step is the item, and a step only the
user can take (a drag, a login) is laid out under `Your steps:` once you have checked you cannot
do it yourself.
An option the user picked is part of the request until it is done or called off, however many
side requests and questions came after it. A close after a pick lists each picked option
with its state. Only "done" closes a pick: a pick not done stays an Outstanding item with its next
step. Your own reason for leaving it (the diagnosis moved, a check looked unneeded) never closes
it; only the user's words calling it off do, and a reason written while a theory held is rechecked
when the theory changes. The Stop hook refuses, once per pick, a `Nothing left` line whose reply does not name an option picked in the last three prompts; whether the work was really done is yours to check.

**A page, report, comparison, demo or preview is delivered when it is open on the user's screen and you have looked at it there**: the live link opened for them, not a file path or a scratch copy. That turn ends `Nothing left: <what, the link, opened>` and asks nothing about what it delivered: not which option to keep or buy, not what to change, not whether to apply or build it. The user reads it first; a decision it informs waits until the user raises it themselves, and no later turn, recap, `/outstanding` or open-decisions run asks it. The closing line does not name that choice either ("your call", "up to you"), since the Stop hook would turn it into a question.

**Content the user asked to see is the last text of a turn with no tool call.** List, show,
give me, repeat, where is, table mean the content itself, not a summary or a decision; a prompt
that opens with explain, why or how come asks for the explanation the same way, and so does a plain
question ("whats left", "should I delete it", "how do I turn X off"), even after reads: the answer
is the last text, with no `Nothing left` line, unless it names work of yours still undone. Text
written before a tool call (AskUserQuestion, Skill, Agent or any other) can be collapsed on
the user's screen to one summary line, so deliver it in a turn that ends in text only; that
turn asks nothing: the proceed question is asked after the user's reply, never announced in it. A question choosing between
two ways ("should I X or Y", "do we keep X or swap to Y") asks for your verdict the same way:
answer it as the last text of a turn with no tool call, and offer none of the options as a
question, the recommended one included; the user replies if they disagree.

**An answer that points at work still ends with the question.** Answering authorizes
no edits ([question handling](question-handling.md)); offering the work as an option
is what replaces stopping. A wish ends the same way: the proposal, then the question
([stated desires](stated-desires.md)). A question whose every option does nothing (a "wait" and a "stop")
is not asked: end the turn in text, saying in one line what is unfinished.

Exceptions: the user said stop, an `/away` stretch (decide, never ask), a background job you
are waiting on with nothing else to do, or a slash command the user queued (a hook says so):
Claude Code runs it only once the turn ends, so finish the current step and end in text,
never asking and never invoking it yourself. When your next step needs a slash command only
the user can type, end the turn in text naming it and continue once its output appears; never
ask for it through AskUserQuestion, whose answer arrives first. The user rejected or answered your last question: do not ask
it again, reworded or not, even when a Stop hook refuses the turn; say in one line what is unfinished and end in text (the hook passes such a turn). A rejected question is not an answer: its decision stays open ([asking for decisions](asking-for-decisions.md)). Nor is a typed answer that disputes the question ("false premise"): the corrected question is asked, as that rule says.

`hooks/refuse-idle-end-of-turn.sh` (Stop) refuses, once, a turn that ends otherwise, lets a turn
through that ends on numbered steps under `Your steps:`, and lets
a text-only turn through when the user asked to see content, unless the prompt said "and continue" ("show X and continue"): then the turn must also arm a ScheduleWakeup or start the remaining work in the background, so the work resumes;
`hooks/refuse-requested-content-before-tool-call.sh` (PreToolUse) refuses, once, that content
written ahead of a question, skill or agent call, and a copy-ready draft (a fenced block) written ahead of any tool call; it also refuses, once, the first Edit, Write or state-changing Bash call of a turn whose prompt asked to see content that is not delivered yet (a one-line announcement is not delivery; reads that gather the data are fine); on a choice question (`hooks/either-or-question-pattern.txt`) it refuses, once, an AskUserQuestion after the answer, and the Stop hook lets the answer end the turn as text; `hooks/end-turn-for-queued-slash-command.py`
says when a slash command is queued and refuses the question or the skill call meanwhile.

Provenance: [docs/provenance/end-every-turn-with-a-next-step.md](../../docs/provenance/end-every-turn-with-a-next-step.md).
