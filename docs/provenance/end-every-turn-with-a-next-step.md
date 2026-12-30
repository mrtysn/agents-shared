# Provenance: End every turn with a next step

Why [the rule](../../claude/rules/end-every-turn-with-a-next-step.md) and
`hooks/refuse-idle-end-of-turn.sh` exist.

2026-10-28, music-playground. A feature was built, committed and installed, and the turn
ended on a report whose open items were all the user's hardware steps. The user asked a
research question; the answer pointed at the obvious next work (an accuracy harness
against ground truth) and the turn ended. "Why have you stopped?" got "a question gets an
answer, not a build" and "the choice that shapes it is where the answer key comes from",
in prose, and the turn ended again. Asked why it had not run `/ask-open-decisions`, the
agent said nothing triggers it and the remaining items were "steps for your hands, not
choices, so there was nothing to ask".

The rules were loaded and were read as permission to stop: question handling ("answer,
do not act"), stated desires ("Stop. Wait for the build order."), the outstanding
skill's "If nothing needs the user, skip this step", and the split between decisions
(asked) and the user's own steps (listed). Asking for decisions forbade the prose ask but
nothing checked it at the end of a turn; the only Stop check, `log-buried-go-ahead.sh`,
had logged since 2026-10-13 and never blocked.

Mined logs, 2026-09-25 to 2026-10-28: 122 typed nudges ("continue", "proceed", "why did
you stop", "why are you idle") in 66 sessions, and `/ask-open-decisions` typed by hand 408
times and `/outstanding` 472 times in 34 days. Of 47 last turns before a nudge that were
not connection losses, the shapes were: announced the next step then ended, a bare report,
permission asked in prose for settled work, a choice posed in prose, a list of the user's
steps, and idling beside a running background agent.

So the fix is one Stop detector that blocks, replacing the log-only one, plus wording:
the user's own steps are items of the proceed question, an answer that points at work ends
with the question, and the proceed question is never skipped.

Later the same day, notebook. Asked for a banner image, an agent made it and then ended
with "What's left is all yours": upload the banner, paste the bios, check the mail
forwarding, plus an offer to restyle the site nobody asked for. The user: "that is not an
open task. I asked the agent session to create assets. that was it", and this clutters
every chat. The wording above had caused it: "one per step only the user can do" and "a
step for the user is an item" never said which steps, so the user's own use of a finished
deliverable qualified, and "one option per piece of work you could do next" had no bound.
A notebook-only memory was rejected as "not scoped like that". So the rule now counts only
the unfinished part of the request: the user's use of a deliverable is never an item, a
user step counts only when the agent's own remaining work waits on it, and unasked work is
not offered. The hook's message says the same, and it counts a sub-agent resumed with
SendMessage as pending, after it refused a turn that was waiting on one.

## Requested content is a text-only turn

The rule above pushes every turn to end in an AskUserQuestion, and that pushed requested content
into the wrong place. A survey of the user's sessions since 2026-09-11 found 14 instances in 12
sessions where the user asked to see something and did not get it: "list me all the names you
suggested chronologically", "claude why do you ignore my table request", "I said give me the text
already". Two shapes: the agent wrote the content as text in the same turn as a following tool call,
and the screen showed a one-line summary in its place (confirmed with screenshots for text before an
AskUserQuestion and text before a Skill call); or it asked a question or took an action instead of
giving the content.

The fix is at the source. The rule now says content the user asked to see is the last text of a turn
with no tool call, and needs no proceed question until the next turn. `hooks/refuse-idle-end-of-turn.sh`
lets such a turn end, so it does not fight the rule, and `hooks/refuse-requested-content-before-tool-call.sh`
refuses, once per turn, the content written ahead of a question, skill, agent or session-message call.
Both read one pattern, `hooks/show-request-pattern.txt`.

2026-11-12: a user queued `/pattern-discovery-agent-fix` a few seconds into a long task. Claude Code folds a
queued plain-text message into the running turn but holds a queued slash command until the turn ends, and the
agent never sees it. The agent worked for 12 minutes, then closed with the AskUserQuestion this rule asked for,
twice, and the command waited 18 minutes. The user: "IT STILL IS QUEUED ... WHY". The Stop hook already let
such a turn end (since 2026-11-01, a `/be-literal` that sat 20 minutes), but nothing covered the question that
kept the turn open. The rule's exceptions now name a queued slash command, and
`hooks/end-turn-for-queued-slash-command.py` says so after a tool call and refuses the question, and a hand-run
of the same skill, which ran it twice more here before the queue ran it a third time.

2026-11-12, notebook: a user asked for a button in the Finder toolbar. The agent built the app, never placed it
in the toolbar, and closed "Nothing left: … the signing guard is in place", counting the placement as the user's
use of a finished deliverable. The user: "why does this agent say nothing left while we clearly havent added it
to the finder window yet. this was clearly discussed". The hook passes any `Nothing left` line without judging
it, so the rule now says the deliverable is the end state the request names. Meanwhile the Stop hook refused
three turns in a row after the user rejected two AskUserQuestion calls ("I asked a question stay on the fucking
topic"): a `[Request interrupted by user for tool use]` marker was read as a fresh prompt, so the rejected
question fell outside the turn and the turn counted as idle. The marker is no longer a prompt, and a question
rejected between the previous prompt and this one lets the turn end.

2026-11-12: at the user's choice ("Message backend-multi-10"), a session sent a ledger change to the
orchestrator session that owned it. Its next /outstanding listed that change as its own `Running` item. The
user: "ok but thats not this sessions outstanding?", then "then why list it?". Nothing in the rule or in
/outstanding, ask-open-decisions and closing-time said whose an item is. All four now leave out work handed
to another session unless this session's remaining work waits on it, and /outstanding records it under Set
aside as Handed off, saying whether it has landed. A Fable review turned down filing it under Done, which
would have claimed an unchecked change as finished.

Nov 13 2026 (inventory): an agent needed `/reload-plugins` and asked for it as an AskUserQuestion option
("I'll reload, then go"). The user picked it and typed the command, which Claude Code queued behind the
turn; the agent acted on the answer, called the Skill tool twice ("Unknown skill") and ended blaming the
reload. The queued-command hook never fired: a Skill call the tool rejects as unknown appears to reach no hook. User: "if you
freaking allow me to run the command i typed, instead of keeping it queued while you are trying to load.
why wouldnt you wait for me first?" `hooks/end-turn-for-queued-slash-command.py` now refuses a question
that asks the user to type a slash command, `hooks/refuse-idle-end-of-turn.sh` lets a turn end in text
asking for one, and the rule says to end the turn in text instead.

Nov 13 2026 (clo-remote): the user answered a question with "Leave it until you say go (Recommended)". The agent's
reply "Nothing left: the tmux takeover waits for your go" was refused by `hooks/refuse-idle-end-of-turn.sh`,
whose offer check ran before the answered-question check and whose feedback had one exit, "Call AskUserQuestion
now". The agent obeyed and asked the same decision again as a multiSelect; the user rejected it: "why did you
ask me the same question twice in a row". A survey agent and a Fable review agreed on the cause; the Fable
review turned down matching the phrase's last word against the chosen label (it passed "left until you say go"
and blocked "waits for your go" by accident of wording). After an answered question with no work after it, the
hook now passes a line that only waits on the user ("waits for your", "waiting on your", "on your word",
"on your go-ahead", "on your say-so"), blocks any other prose choice with feedback saying the decision is
closed, and the rule bans re-asking an answered question as well as a rejected one. `your call` and `up to you`
still block, because they can hide a new choice. The line "An answer that points at work still ends with the
question", which drove the first needless question (both options did nothing), is left as it was, pending the
user's decision.

Nov 13 2026 (clo-remote): the same incident's first question, asked after the answer "it has to be all at once",
had two options that both did nothing ("Leave it until you say go", "Stop here"). The user, asked whether the
line "An answer that points at work still ends with the question" should change, chose an exception clause: a
question whose every option does nothing is not asked; the turn ends in text with one line on what is unfinished.

Nov 13 2026 (session 4218922c-be05-4fef-8b66-67738a973da4): the user typed "ok, list me /outstanding and continue". The agent ran
many Bash and Edit calls, with a 45-character announcement ("Finishing the repo sync first, then the list."), before
showing the list. `hooks/refuse-requested-content-before-tool-call.sh` exempted Bash, Edit and Write from the show
trigger, and its 40-character text test passed the announcement. It now also refuses, once, the first Edit, Write or
state-changing Bash call of a turn whose prompt asks to see content that is not delivered yet (delivered means 200+
characters of text or two list or table lines). Read-only Bash is exempt, so the data gathering for the answer still
runs; the test is the kind of call and not a count, because a count would refuse the reads or let a few edits through.

Nov 13 2026 (session 4218922c-be05-4fef-8b66-67738a973da4, same incident): after the list was finally delivered, the turn
ended on text alone and the work the user had said to continue ("and continue") never resumed.
`hooks/refuse-idle-end-of-turn.sh` passed any text-only end when the prompt asked to see content and never read
the rest of the prompt. It now reads `hooks/continue-request-pattern.txt` (beside `show-request-pattern.txt`): when
both match, the text-only end passes only if the turn armed a ScheduleWakeup, a Monitor or background work (a
background Agent or Bash call), or an earlier launch is still unreported; otherwise it is refused once.

2026-11-15, a small web page. The user said "lets try both 1 and 2 ... you can duplicate all and print the whole page twice in the html to demonstrate".
The agent built a frozen scratch file, never opened it, and ended each turn asking which style to keep. The Stop hook
told it to ask (its offer branch ran before its rejected-question check), the user rejected the question three times,
and "Nothing left: ... only the opening of the browser is undone" passed because the hook never judges that line. The user:
"I ASKED YOU TO MAKE A COMPARISON MODE TO BUILD IT AND I CANT EVEN GET TO THAT MODE AND YOU ARE ASKING ME ABOUT MY VERDICT."
The rule now says a comparison is delivered when it is open on the user's screen; the hook has a rejected-question message and
refuses a "Nothing left" line that names something undone. `hooks/refuse-requested-content-before-tool-call.sh` also
re-reads the transcript before refusing a call after a question, and treats GET-only curl as read-only.

2026-11-21, notebook. The user asked "why would web-fetch get an exemption" and "explain …" about an agent's
proposal. The agent withdrew the proposal unchecked, then answered the "explain" typed in a question's answer box
inside a re-asked question, as `asking-for-decisions.md` then said to. The user rejected it: "I said EXPLAIN. not
ask". A prompt opening with explain, why or how come now counts as a request to see content
(`hooks/show-request-pattern.txt`), so the answer is the last text of a turn with no tool call; a typed answer that
asks something gets a plain reply, and the decision is asked again in a later turn.

**2026-11-30, notebook (shopping research).** An agent handed over a resistance-bands comparison page and closed with
"which set to buy is your call"; the Stop hook refused that offer and told it to call AskUserQuestion with the open
decision, so the agent asked which set to buy in the turn that delivered the page, and did it again on the next
version. The user: "claude I urged you to stop doing this. Creating your output and reporting that to me is NOT the
same turn as asking my decision about your output". The clause on comparisons covered only "which of two options to
keep"; it now covers any page or report and the decision it informs, the closing line no longer names the choice,
and the hook's question message says to ask nothing about output just handed over.

**2026-11-30, same session, later.** Right after that fix, the user ran `/outstanding`; its last step runs
ask-open-decisions, which asked the same band choice again. The user: "claude I fucking said I will not decide when
you present me the info. I decide after I READ the info. what are you doing with the same question again". The
clause now says such a decision waits until the user raises it, in any later turn, recap or open-decisions run, and
ask-open-decisions step 2 drops it from its questions.

**2026-12-02, mertyas.in.** The user asked "do we keep this text left aligned or swap to right aligned". The agent
answered (keep left, per the site's rule 13), then ended with an AskUserQuestion offering the alignments, its own
answer marked recommended. The user: "you must be mistaken, this is the question I asked you." The rule said a turn
never ends on an answer and that an answer pointing at work ends with a question; describing what the rejected option
would take counted as that work. The content clause now covers a question choosing between two ways, a separate
pattern (`hooks/either-or-question-pattern.txt`, kept out of `show-request-pattern.txt` because that file also refuses
edits and short answers) makes the content hook refuse the AskUserQuestion after the answer, and the Stop hook lets
the answer end the turn as text. A Fable review shaped the hook part: one regex in the shared file would have refused
"fix the lint. should we bump it or not" edits, so the choice clause must open the prompt and end it.

**2026-12-02.** In a work repo, five local tasks waited on database tests. An agent's command to start a throwaway
Postgres had been denied by the auto-mode check, and the session read that one denial as "containers are off-limits":
it listed "Start Docker Desktop" under `Your steps:` for several turns without trying. It also wrote "unlock
1Password" for a failing signed commit when the app was not running at all. The user: "you should be allowed to start
docker desktop yourself", and on the fix: "if it is something that might block system resources, it should be mindful
of that tho and not auto launch by default maybe?" The clause on steps only the user can take now says that starting
an installed local app is the agent's step, that a heavy service is started only for work the user asked for,
announced and stopped afterwards, and that "unlock X" is never written before checking that X runs.

**2026-12-03.** In a work repo the Stop hook kept refusing plain questions that the agent had answered after
looking something up ("whats left", "where was this ...", "do i have to ..."): the turn had tool calls, the prompt
did not open with explain or why, and the answer was refused as idle. The agent then added a hollow `Nothing left`
line or forced a question. A 30-day survey (`scripts/survey-stop-hook-refusals.py --days 30 --episodes`) found 147
idle refusals on turns with tool calls; read in context, a refusal helped only when the reply named the agent's own
unfinished step ("I have not searched ... yet", "Still pending: ...") or the prompt asked for more work. The owner
picked the fix from a proposal that showed the wording: a plain question now ends with its answer after reads too,
unless the reply names work of the agent's own still undone (`hooks/plain-question-pattern.txt`,
`hooks/own-pending-work-pattern.txt`). Replayed on the 147, the change passes 26: it removes 17 of the 46 that only
produced noise and loses 9 the survey counts as helpful, of which 1 to 2 were real help.

Dec 9 2026, keep-mac-awake: an agent wrote a layout sketch in a fenced block and then called
AskUserQuestion. `hooks/refuse-requested-content-before-tool-call.sh` refused the call and told it
to "do the tool work in the next turn", so it ended the reply announcing the question for later,
which never comes, since the agent writes only after the user does. The Stop hook let the turn
through because it counted the refused question as asked, and its pattern for a promised question
did not match the wording. The refusal now says to move the block into the question and ask at
once, the Stop hook no longer counts a hook-refused question, and it refuses a first-person promise
to ask later while nothing of the session is still running. The rule line that said the proceed
question "comes in the next turn" now says it is asked after the user's reply and never announced.

Dec 17 2026, the personal site's repo: while the owner was still choosing the wording and look of a link preview card, an agent ended each revision with a proceed question whose recommended option was to push and deploy, three times; the owner objected to being asked before the decisions were final, and the agent read the objection as the go-ahead and began to push. The clause on shipping during a design still being settled is the result; the misread objection is covered by asking-for-decisions.md's order for typed answers.

Dec 19 2026, notebook: during a browser-stall diagnosis the owner picked two next checks and told the agent to find its own test links. After a reviewer overturned the first theory, the agent still closed both picks as "not done" with reasons from that theory, filed them under a set-aside label the outstanding skill does not allow, and called the session safe to close twice; a later survey found four requested items missing. The rule had accepted "not done and why", so the agent's own reason closed the pick. The rule now lets only "done" or the owner's words close a pick, and the outstanding skill forbids setting aside an owner's pick.

Dec 24 2026: a survey of the turns where sessions stopped for the owner's approval found many that asked again for work already ordered or picked. The proceed question offered every unfinished part, so a picked item came back as an option. It now holds only work that still waits for the owner's word; what was ordered or picked is done.

Dec 24 2026: the Stop hook's pick check, which since Dec 9 had judged every closing reply against the picks of the last three prompts, was replayed over its 105 refusals of two weeks. One had caught an undone pick, on the reply straight after the answer. 34 judged a transcript that lagged the reply, 42 asked again about a pick an earlier reply had reported, and 26 missed a pick reported in other words. The owner chose to judge only the reply straight after an answer, knowing that a pick forgotten over later turns, the Dec 9 case, is no longer refused; the duty to account for it stays in the rule.

Dec 29 2026, from a review and test sessions: two sentences each claimed the end of a reply (the closing line and
the steps), so the order is now the closing line, then only `Your steps:`. A test session offered a step of the
user's as an option of a question, so the proceed question now says where such a step goes.

## The launch text until 2026-12-25

The rule was shortened because every session loads it: a session started at about 106,000 tokens and the
global rules were about 26,000 of them. This is the earlier wording in full, with the cases behind each line.
Nothing in it was withdrawn; read it when the short rule leaves a case open.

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
([asking for decisions](../../claude/rules/asking-for-decisions.md)). A step of the user's with a later date is not an item: write it where the repo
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
when the theory changes. The Stop hook checks this only on a reply straight after the answer, once per pick; on every later close the account is yours to keep, in plain words.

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
no edits ([question handling](../../claude/rules/question-handling.md)); offering the work as an option
is what replaces stopping. A wish ends the same way: the proposal, then the question
([stated desires](../../claude/rules/stated-desires.md)). A question whose every option does nothing (a "wait" and a "stop")
is not asked: end the turn in text, saying in one line what is unfinished.

Exceptions: the user said stop, an `/away` stretch (decide, never ask), a background job you
are waiting on with nothing else to do, or a slash command the user queued (a hook says so):
Claude Code runs it only once the turn ends, so finish the current step and end in text,
never asking and never invoking it yourself. When your next step needs a slash command only
the user can type, end the turn in text naming it and continue once its output appears; never
ask for it through AskUserQuestion, whose answer arrives first. The user rejected or answered your last question: do not ask
it again, reworded or not, even when a Stop hook refuses the turn; say in one line what is unfinished and end in text (the hook passes such a turn). A rejected question is not an answer: its decision stays open ([asking for decisions](../../claude/rules/asking-for-decisions.md)). Nor is a typed answer that disputes the question ("false premise"): the corrected question is asked, as that rule says.

`hooks/refuse-idle-end-of-turn.sh` (Stop) refuses, once, a turn that ends otherwise, lets a turn
through that ends on numbered steps under `Your steps:`, and lets
a text-only turn through when the user asked to see content, unless the prompt said "and continue" ("show X and continue"): then the turn must also arm a ScheduleWakeup or start the remaining work in the background, so the work resumes;
`hooks/refuse-requested-content-before-tool-call.sh` (PreToolUse) refuses, once, that content
written ahead of a question, skill or agent call, and a copy-ready draft (a fenced block) written ahead of any tool call; it also refuses, once, the first Edit, Write or state-changing Bash call of a turn whose prompt asked to see content that is not delivered yet (a one-line announcement is not delivery; reads that gather the data are fine); on a choice question (`hooks/either-or-question-pattern.txt`) it refuses, once, an AskUserQuestion after the answer, and the Stop hook lets the answer end the turn as text; `hooks/end-turn-for-queued-slash-command.py`
says when a slash command is queued and refuses the question or the skill call meanwhile.

## A close checked against git, log only

Dec 29 2026: `/closing-time` committed leftovers in 20 of 92 runs, so a closing line can be wrong about the one
thing a script knows exactly. Matching the words of a reply against a list had failed before (see the pick check),
so the new check refuses on exact facts only: an uncommitted file this session wrote, or a commit of its own not
pushed, in the owner's repositories. It starts in log-only mode, since past git state cannot be replayed, and is
switched on only if every logged case is right.

## A single open part is asked as a plain question

Dec 29 2026: with one unfinished part the proceed question was still a multiSelect of that part and "Stop here".
It is now a plain question, "Do it" or "Leave it", and the hook does not count "Leave it" as a pick to account for.

## The closing line says what is still open

Dec 29 2026, counted over 44 days of this Mac's transcripts: of 212 typed `/outstanding` and `/ask-open-decisions`
runs whose previous turn ended "Nothing left", 100 found something. Of 147 items listed in `/outstanding` runs, 2
were uncommitted work and none a running process, so checking git could not fix it. The rule had defined "Nothing
left" as nothing left of what the user asked for and told the agent to leave side findings out; the line then read as
"the session is empty", and the command was typed to hear the rest. The line now names what is open, as a statement:
`Done: <what>. Open: <items>.` `Nothing left:` is kept for a session with nothing open.
