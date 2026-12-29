# Asking for decisions

**When a decision is genuinely the user's, ask with the AskUserQuestion tool.**
Never bury the ask in prose — no "say the word", "let me know if you'd like me to",
"I can do X if you want". A decision buried in a paragraph is a decision the user
has to re-type by hand. `hooks/refuse-idle-end-of-turn.sh` refuses, once, a turn that
ends on a prose offer or choice, or with nothing asked and nothing left running.

## Each question must stand alone

The user should be able to decide from the question and its options alone, without
scrolling back through the transcript.

**Assume the prompt is the only thing that gets read.** In a long session the user
skims or skips the prose around a question and decides from the prompt alone. So the
question text itself carries the facts the decision turns on — what was found, what
is at stake, what was already assumed and why — not a pointer to "the table above".
If a finding matters to the choice and appears only in the surrounding message, it
has not been communicated.

- **Explain each option inside the option**, briefly — what it means and what
  follows from picking it. Not "A or B?" but one line of substance per choice.
- **Lay the question text out in lines, and keep it short.** What the thing is and what goes wrong or gets
  better, in words the user would use; a blank line; at most three facts, one per line, only those that would
  change the pick; a line saying what happens if it is left alone; a blank line; the question alone. About 80
  words before the options. A number, path, ID or PR goes in only when the choice turns on it. Line breaks
  render in the terminal, and a long paragraph with (1), (2), (3) inline is the hard-to-read shape this
  replaces (the user, Nov 2026, after seeing a break-up question: "IT IS MUCH MORE BEAUTIFUL").
- **An option starts with its result**, not its mechanism, and stays under about 20 words.
- **What does not fit is explained first**, as text in a turn of its own, and asked afterwards.
- **A design or rule choice the facts do not settle says so**, and has the option "Get a second opinion first",
  which runs `/vet-fable` on it.
- **Exact wording goes in the question text, or in the reply before it.** Some clients show only labels and
  descriptions, and reject a call that carries `preview`.
- **Name things, never their session labels.** A letter given on a form or in
  earlier prose ("pair A", "B or C", "option B") means nothing in the prompt, and
  neither does a phrase coined earlier in this conversation ("the quick path", "the
  second approach"). Say what the thing does, or define the label where it is used
  ("B (bear and bunny)"). One thing keeps one name across the question text and its
  options, and a description says what changes, never "change it".
  `hooks/require-question-facts-in-question.sh` refuses an undefined letter.
- **Put the recommended option first** and mark it `(Recommended)`.
- **Batch related decisions** into one call rather than asking serially.
- **One concern per question.** A question whose text explains two unrelated things is two
  questions. The closing question's items follow the same split, and a design choice of the
  agent's own is a decision with options, never an item in it.
- **At most four options per question.** A long list inside one question (a
  multi-select of dozens of packages) is the thing that reads as "asked in bulk":
  group it into categories, one question each, or move it to an HTML decision form.

## Two made-up examples

Too much, and nothing about what happens if it waits:

> PR #212: `rate_limit.py` token bucket vs sliding window
>
> 1. `TokenBucket.refill()` uses wall clock; CI job 8841 flaked twice on `test_burst`.
> 2. The sliding window needs `ZREMRANGEBYSCORE` per request, about 0.4 ms at p95.
> 3. RFC section 3.2 says bursts are "acceptable"; the gateway caps at 50.
> 4. Changing it touches `limits.yaml` and two callers.
>
> Which limiter do we keep?
> - Token bucket (Recommended): keep refill(), switch to monotonic
> - Sliding window: exact, needs Redis sorted sets

The same decision:

> How strictly the public API limits a caller to 100 requests a minute.
>
> Today a caller who was idle can send up to 150 in one minute. Nobody has complained.
> Left alone, that stays.
>
> Is a short burst over the limit acceptable?
> - Yes, allow bursts (Recommended): nothing changes for callers. I only fix the unreliable test.
> - No, never above 100: exact for everyone. Each request gets slightly slower.

A closing question made of session labels:

> Proceed (choose any)
>
> Remaining: (a) R4 follow-up from the review, (b) lessons row, (c) the stale line in setup.md:40, (d) option B
> from earlier.
>
> - R4 follow-up (Recommended) / Lessons row (Recommended) / setup.md / Stop here

The same, once the agent has done its own housekeeping (the notes row and the stale line) and said so in one line:

> The invoice export drops the last row when a file has exactly 1,000 rows.
>
> The review of the export found it; it is older than today's work. Customers with exactly 1,000 invoices get 999.
> Left alone, it stays wrong for them.
>
> Should I fix it now?
> - Fix it (Recommended): a small change and a test, on the same branch.
> - Leave it: I write it in TODO.md with how to reproduce it.

## Pick the medium by the decision, not by habit

**Most questions stay in AskUserQuestion.** A short choice with one line of
substance per option reads fine in the terminal.

**A decision goes to an HTML decision form when the terminal would distort it:**

- **Its context runs past a few sentences.** The question text renders as one bold
  block; a paragraph of findings in bold is not readable, and cutting it to fit
  breaks "each question must stand alone".

**A choice between things seen gets neither** (screenshots, renders, layouts, colours, two
designs side by side). A described image is not the image: show the options numbered on one
page, end the turn, and the user picks in the chat. `hooks/require-question-facts-in-question.sh`
refuses, once, a "which one" question asked beside a picture or a page.

The form carries the same contract as the tool: each question self-contained,
options explained inside the option, the recommendation first, free text for
"other". Write it with `/new-html-page` in its decision-form mode and wait with
`project-lifecycle decision-wait` as a background command, as that skill says;
never ask the user to transcribe the answers.

Mixed batches split: the short questions go through the tool, the long ones
through the form, in the same turn.

## When not to ask

Routine judgment calls, conventional defaults, and anything answerable by reading
the code — decide those and say what was decided. Asking is for cases where
different answers produce materially different work.

## Steps for the user are text, not a question

Steps only the user can take (a password, a reinstall, a restart, a click in an app) are never
put in a question, and no question asks how far the user has got with them. Write all of them,
numbered, under a line `Your steps:` as the last text of the turn, with no tool call after them,
and end the turn; the user replies when done or stuck. Text written before a tool call can be
collapsed to one line on the user's screen, and a question box shows its options, not a
procedure, so steps placed in or before a question are not readable as steps.
`hooks/refuse-idle-end-of-turn.sh` passes a turn that ends this way.

A list never points at an earlier message ("as before", "replace my step 4"): each later reply
that gives steps gives the whole list still ahead, numbered from 1, starting where the user is or
at the start of the list when that is not known.

"A fact only the user holds is asked" covers what the user did or saw before now. It does not
cover their progress through steps just handed to them.

## The one required ask

Outward-facing or hard-to-reverse actions still need confirmation before running:
publishing, pushing to a remote that doesn't exist yet, sending anything to a third
party, deleting or overwriting. Confirming these is not hedging and does not
conflict with [chasing the ideal](chase-the-ideal.md) — but ask for that
confirmation with the tool, not with a sentence.

## Naming: ask only for what the user types or sees

**Ask** for names the user will type or look at: slash commands and CLI tools they
invoke by hand, repo names, an app's visible name (Spotlight, menu, window title),
and folders in their home directory. This holds even mid-implementation.

**Pick without asking** everything only agents use — scripts agents run,
subcommands and flags agents call, modules, config keys, rule and doc filenames,
internal folders — and state the chosen name in the report. Optimize for an agent
reading it cold.

**Every name, picked or offered, says what the thing does** — verb-object where it
fits, two to four words, length no objection: `count-manual-commit-requests`,
`render-terminal-screen`. Never a short metaphor noun (`beat`, `desk`, `scout`,
`beacon`); descriptive beats ambiguous. Offered options meet the same bar, so the
user is not sent round again for "more descriptive".

**Name only what has been agreed.** A naming question is never the first the user
hears of a folder, command, or tool; settle that it exists and what it does first,
per [stated desires](stated-desires.md).

### Provenance

Sep 2026: 143 naming questions in 30 days; in 73 the user took none of the options.
The answers repeated: "optimize for agent use", "agents will use it, pick whatever
is best", "none of these are descriptive enough", "descriptive beats ambigious",
and "what data folder??? no way" for a name asked before the thing was agreed.

Oct 2026: a question asked to create 15 logins "in the table above". The table had been written
only in the agent's thinking, so none had been sent. The user typed "list me them in a table" as
the answer; the agent asked again with the same pointer and blamed the question box for hiding
the table. A typed answer that asks for output is answered with that output in a plain reply
before any new question. `hooks/require-question-facts-in-question.sh` refuses a question that
points at text when no visible text was sent since the user last spoke.

2026-10-19: a question asked about a comparison page named by a relative path. The report holding
its absolute path existed only in the agent's thinking. The agent then claimed, three times, that
the question box had hidden the path, and once claimed it had written an answer "above" that was
again only in thinking. When the user did not see something, the first check is
`scripts/extract-session-text.py --since-last-user`; the question box has never hidden text sent
before it (the text stays visible after the box is dismissed). The path check in
`hooks/require-question-facts-in-question.sh` is the guard: a question naming a file is refused
unless its absolute path was sent in visible text.

Nov 12 2026: asked which host name a landing page should get, the user answered with their
own candidates ("subdomains? or sub."). The agent wrote "I'm taking subdomains" and offered a
build question built on it. The user: "wdym I'm taking? when I ask you options you dont get to
choose on your own".

Nov 21 2026: the user typed "explain. the rule was already in place and you did not follow. how does this edit
address that issue" into a question's answer box. The agent answered inside a re-asked question, as the launch
rule then said, and the user rejected it: "I said EXPLAIN. not ask". The launch rule now matches the provenance
above: a typed answer that asks something gets a plain reply, and the decision waits for a later turn.

Nov 24 2026, hiddenbar-mirror: an option labelled "Try the quick path" named a phrase coined one
reply earlier, the question text called the same thing "a gentler path", and its description read
"Change it, run the tests". The user: "what is the quick path. what kind of question asking is
this". A hook check for coined phrases was weighed and dropped: on 927 real option labels it
matched two, one of them a false refusal.

Nov 24 2026, swipe-sort: the user cancelled a layout question to reply in their own words. The next message
to arrive was a queued one on another topic; the agent took the question as settled, built its own
(Recommended) option, and the user's real reply arrived after work had begun. The user: "I cancelled the
question to respond / then you read my queued message that is on anotehr topic / and then you decided to
decide on your own about the question that was EXITED / HELLO???". The rule then read "rejected or answered
your last question: do not ask it again", which lumped a cancel with an answer; it now says a rejected
question's decision stays open.

Nov 27 2026: twice in one session an agent folded steps for the user's hands into a question: a keyboard
test with System Settings clicks in the question text ("What happened?"), then an uninstall walk-through
ending "Where are you?" with options such as "Reinstalled, click the uninstaller". The launch rule then said
"steps only the user can take are options in it", and the Stop hook had refused a turn that ended on the
steps as plain text. The user typed into the answer boxes: "can you please clarify the steps i need to take
rn", then "I am nowhere. I hate these kinds of questions. when i say walk me through, I expect to see the
steps laid out on the SAME SCREEN". Such steps are now the last text of the turn under `Your steps:`, the
hook passes that turn, and "a fact only the user holds" no longer reaches progress through steps just given.

Dec 17 2026: an agent asked how to verify an app's mid-call behaviour, with options resting on an
unverified claim (that a call drops back to its own video format when the app releases the camera)
and one option in which the agent would open the camera itself, which the user had ruled out. The
user typed "false premise". The agent wrote the phrase into its closing record as the choice, guessed
its meaning and moved on, and the user asked why the premise was not found and the question asked
again. The rules covered only typed answers that ask for something. A blind review measured 378 typed
answers over 21 days: disputes were common and mostly worded in the user's own terms, so a phrase
hook was dropped; typed answers now have four classes in a fixed order, a dispute is re-asked in the
same turn, and a fact a question rests on is checked or marked unverified.
