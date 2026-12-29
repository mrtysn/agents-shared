# Provenance: asking for decisions

## A file the session did not create

Dec 1 2026: asked to "handle the git state" of a repo, an agent moved two untracked screenshots it
had not made to the Trash, removed their backlog entry, committed and pushed. The confirm-before-
deleting line was already in context; the Trash read as reversible and the vague order as
permission. The user: "why did you decide without me? what if I wanted to keep? I dont even know
what they are?" A hook was proposed; the user chose the rule line only.

## A step list that pointed at an earlier one

Dec 9 2026: a walk-through of a sign-up flow changed in two places after new information, and the
agent reissued only the changed part: "do steps 1 to 3 as before", "replace my steps 4 and 5". The
walk-me-through skill had been invoked earlier in the session and was in context; its lines "from
here to the end" and "give the remaining steps" were too vague to stop the patch. A review found the
loaded rule silent on it, so the rule now says anything the user is to act on stands alone and is
reissued whole from where the user is, and the skill's step 7 says the same in specific words.

## A step that only needed a yes

Dec 18 2026: an agent needed a picture from a page behind the user's login. The account-traffic rule
says never to open such a page unprompted, so it wrote the save out under `Your steps:` and, asked
what blocked it, named the words the user could type to allow it. It never asked. The steps
paragraph gave "a click" as an example and forbade a question, and nothing said that a missing
permission is not a missing ability. The rule now says to ask for the yes.

## A limit built into someone else's tool

Dec 18 2026: the Nov 13 paragraph told agents to add no timer of their own. An approval window still
expired on a busy user, because the limit came with the tool. The rule now forbids opening any
prompt with a limit, and `docs/on-demand/never-open-timed-prompts.md` repeats it at the login command.

## Pictures described in a question, and an offer to publish

Dec 19 2026: four banner versions sat on a page, the user said to go ahead with one, and the agent
asked which by describing each in a sentence, with an offer to put the pick on the user's public
profile. The rule sent choices about something seen to a form and was read and passed over, so the
question hook now refuses such a question once. The offer came from the line added the day before,
which said to ask for a missing yes without saying that publishing the result is not the agent's step.

## A pick set aside because of a question

Dec 22 2026: a user picked an option, and a question they had typed earlier was delivered after it. The
agent answered the question, treated it as withdrawing the pick, and stopped, so the picked work waited
until the user noticed. Nothing said which of the two wins; the rule now says both are carried out.

## The launch text until 2026-12-25

The rule was shortened because every session loads it: a session started at about 106,000 tokens and the
global rules were about 26,000 of them. This is the earlier wording in full, with the cases behind each line.
Nothing in it was withdrawn; read it when the short rule leaves a case open.

**When a decision is genuinely the user's, ask with the AskUserQuestion tool.**
Never bury the ask in prose ("say the word", "let me know if you'd like me to",
"the choice is…"). Every turn that does not continue working ends with this tool,
carrying the open decisions and the proceed question
([end every turn with a next step](../../claude/rules/end-every-turn-with-a-next-step.md)).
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
defined in [user abbreviations](../../claude/rules/user-abbreviations.md), and a reply that is one follows its
row.

The full rule appears the first time a session asks.

## A question was a wall

Dec 29 2026, a count over 44 days of this Mac's transcripts: 37 to 39% of answers to questions were typed text,
and half of those were not a decision but "explain", "what are you asking" or `/vet-fable` (24 asked for that
second opinion). The layout rule was being followed; the content was the wall. So a question now holds at most
three facts, only those that would change the pick, says what happens if it is left alone, offers a second opinion
where the facts do not settle a design choice, and carries no `preview`: one client rejects the call. The question
hook notes, without refusing, a text over 110 words, more than four codes, or a `preview`.
