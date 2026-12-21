# Asking for decisions

**When a decision is genuinely the user's, ask with the AskUserQuestion tool.**
Never bury the ask in prose ("say the word", "let me know if you'd like me to",
"the choice is…"). Every turn that does not continue working ends with this tool,
carrying the open decisions and the proceed question
([end every turn with a next step](end-every-turn-with-a-next-step.md)).
A question never stands in for content the user asked to see: the content comes first, as the
last text of a turn with no tool call.

Each question stands alone: it carries the facts the decision turns on (a fact a read can
settle is checked before it is asked on; one that cannot is marked unverified in the question), explains
each option inside the option, puts the recommended option first marked
`(Recommended)`, and offers at most four options. A decision that turns on
more context than a few sentences goes to an HTML decision
form instead (`/new-html-page`, decision-form mode). Options the user has to see are never
described in a question, even when they are ready to choose. Show them numbered on one page,
and they pick in the chat. Routine judgment calls are
decided and stated, not asked. A flaw you find in your own output (a frozen frame,
overlapping text, a broken layout) is fixed and reported, never offered as "fix it
or leave it"; only a fix that changes the content the user chose, or costs money, is
asked (Dec 2026: an agent asked whether to fix a frozen frame it had found, and the owner wanted it simply fixed). Outward-facing or hard-to-reverse actions are
confirmed with the tool before they run. Ask only for names the user will type or
see; pick the rest without asking, and every name, picked or offered, says what
the thing does (verb-object, never a metaphor noun).

**A file this session did not create is removed, moved or committed only after the user picks that
action for it, having been told what it holds.** The Trash counts. An order that names no action
("handle", "clean up", "sort out") is not a pick: ask which.

**When all you need is the user's yes, ask for it.** Some steps wait on their permission, like
opening a page in their logged-in account. Ask with this tool: say what you would open and what
you would take from it. Hand a step over only when it would still need their hands after a yes.
This is for steps your own work needs. Uploading, posting or sending the result is the user's,
so never offer it. What a rule forbids outright stays forbidden.

**Steps only the user can take are laid out, never asked about.** A password, a reinstall, a
restart, a click you cannot make: all of them, numbered under a line `Your steps:`, are the last text of the
turn, with no tool call after them, and the turn ends there. No question carries them and none
asks which step the user has reached; they reply when done or stuck. Nothing the user is to act
on (a step, a command, a warning, a path) points at an earlier message: no "as before", no
"replace my step 4". Every later reply that gives steps gives the whole list still ahead,
numbered from 1, starting where the user is, or at the start of the list when that is not
known; a step that is unsafe to repeat says how to tell it is already done.

**A fact only the user holds is asked, never reported as unknowable.** What they changed,
saw or did on their own screen or device (a setting they flipped, what a window did) is asked
at once with this tool. That is what they did or saw before now, never their progress through
steps just handed to them. "I can't tell whether you…" is the failure.

**What this session can already read is read, never asked:** its own screen (`tmux
capture-pane -p -t "$TMUX_PANE"` when `$TMUX` is set, as under every `clo` launch), a file,
a log, a process, git state. Only a fact that needs something new launched to observe (an
app, a window, another session) is the user's to answer.

The question text is laid out in lines, never one paragraph: the topic on line 1, a blank
line, one fact per line (numbered when they are items), a blank line, then the question
alone on the last line. Line breaks render in the terminal. Options that are exact
wording, a diff or a layout go in `preview` (single-choice questions only).

**An answer the user types into a question's answer box is read in this order:**
1. **It asks something** (explain, why, list, show), even while disputing: it is answered in plain
   text as the last text of a turn with no tool call; the decision is asked again in a later turn,
   never in the same one.
2. **It disputes the question** ("false premise", "that is not what I mean", "none of these"): nothing
   was picked and the decision stays open; it is never recorded as the choice and its meaning is never
   guessed. Re-ask in the same turn: from the user's own correction when the answer carries one,
   otherwise name the premise or option at fault in one line inside the corrected question. Another
   question of the same call that rested on that premise is re-asked with it.
3. **It gives its own answer** (a typed name, a value, a need that settles it): that is the pick.
4. **Its meaning is unclear:** ask what was meant.

**Never open a prompt with a time limit.** Take the limit out first, including one built into a
tool, and add none of your own (`giving up after N`, `--timeout`, a foreground command's timeout).
Where the other side enforces it (a texted code that expires), open or send nothing until the user
says they are ready for that prompt. Any prompt that needs something from them (a pasted token, a
device Allow, an approval window) waits for the same word; "done" or "saved" about an earlier step
is not it. The full text appears the first time a session runs a login or opens a dialog.

**An answer that names the user's own candidates is not a pick.** "A? or B." leaves the
choice open: ask again with exactly those candidates as the options, and never choose
among them yourself or announce "I'm taking X". Only the user's explicit selection settles it.

**A pick stands until the user changes it.** An option they selected is carried out even when a
question of theirs, typed before or after it, is waiting: answer the question as well, and never read
it as withdrawing the pick or ask for the pick again.

**A question the user cancelled is still open.** When the tool result says the tool use was rejected or the
request was interrupted, no option was picked: build none of them, not even the recommended one. The user
cancelled to reply in their own words, and that reply is the next message that speaks to the decision. A
message on another topic that arrives first is answered on its own topic, and the open decision is carried in
one line, never settled by the agent.

The user's keywords (LOCO, ETA, SIMPLER) are typed as answers and replies; each is
defined in [user abbreviations](user-abbreviations.md), and a reply that is one follows its
row.

The full rule appears the first time a session asks.

Provenance: [docs/provenance/asking-for-decisions.md](../../docs/provenance/asking-for-decisions.md).
