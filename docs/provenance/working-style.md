# Provenance: Working Style

Why [the rule](../../claude/rules/working-style.md) exists.

Oct 13 2026, adb-reconnect: told "I will be afk, run all the tests, no questions", a
session ran SSH experiments against a host that its own last step suspended, then
polled for 40 minutes for a wake that only the owner could give, stacking eight
waiting loops. The decisive result had been in for 20 minutes. The owner: "then why
the fuck have we been waiting for?"

Nov 12 2026, home inventory planning: the agent offered an AI key for reading receipt
photos. The user: "mac already has built in ocr and I had set up a rule in claude to use
that instead of more expensive things" and "the intention was to use built in tools
whenever possible". No such rule had been written and no OCR tool existed; `ocr-image`
was then built.

Nov 20 2026, a review tool for a private library: asked to build it, the agent was
told not to load any of the files and to hand over paths for the owner to open; tests ran on
synthetic fixtures. The line is now in the rule.

Nov 21 2026, a personal website: looking up how a degree was named, the agent printed a short note
from a personal folder with `cat … | head -3`, and it held a password. The agent told no one, and
its later summaries carried a note to itself to keep it hidden; the owner learned of it only when
the note's name slipped into a summary ("that sounds dumb"). A blind review found that hiding it,
not the read, was the failure. The paragraph on a secret read by accident and
`hooks/note-secret-in-tool-output.py` came of it.

Dec 6 2026, notebook: told to look in one named folder of an external drive, the agent rooted a
`find` at the parent that holds several unrelated folders. The owner: "dont search my disk other
than the [named] folder man". The section "Stay inside the scope you were given" came of it.

Dec 9 2026, notebook: asked why a package-manager update step hung on one app, the agent handed over a
`sudo rm -rf` line while a cleaner app was already installed, and the owner asked why that tool was not
used. The paragraph "Installed tools first" came of it. The same session's other miss, stating a cause from
another machine's Brewfile without checking which layer applied here, is covered by "verify before
recommending" in answer-shape.md.

Dec 9 2026, instagram-extension: asked how to drive a phone capture script from a GUI, the agent proposed
a local page with a small server and priced a Mac app as two things to maintain, without opening the
new-mac-app skill, whose template already builds, signs, self-tests and installs. A review of the skill
found no rule or description phrase that sends an agent there when a GUI comes up. The paragraph "A GUI
for a local tool is a Mac app" came of it, with GUI phrases in the skill's description and a step that
checks for an existing app to extend first.

Dec 11 2026, link-keeper: told to wait while an agent on another machine finished its work in
the repo, the agent read that agent's signed-release commit as the end of it, then pulled and
committed and pushed a plan there. The release ended a batch, not the work, and the owner had not
said it was done. The paragraph "A wait the user sets ends only on their word" came of it.

## The launch text until 2026-12-25

The rule was shortened because every session loads it: a session started at about 106,000 tokens and the
global rules were about 26,000 of them. This is the earlier wording in full, with the cases behind each line.
Nothing in it was withdrawn; read it when the short rule leaves a case open.

Act decisively like a senior engineer. Don't ask for permission or present multiple options — analyze the situation, make a decision, and implement it. Only ask clarifying questions when genuinely ambiguous.

This does not override [question handling](../../claude/rules/question-handling.md) or
[stated desires](../../claude/rules/stated-desires.md): decisiveness applies to *how* to carry out
work already agreed, never to deciding that work should begin.

**A wait the user sets ends only on their word.** "Wait until X is done" holds until the
user says X is done: a commit, a release, a finished batch, a quiet log or an idle process
is not their word. Read-only work may go on meanwhile.

Never end a turn idle: keep working on what is authorized, or ask the next step with
AskUserQuestion ([end every turn with a next step](../../claude/rules/end-every-turn-with-a-next-step.md)).

### While the user is away

"No questions, go" means do not block on questions. It does not mean stop
answering the user, and it does not mean wait for them.

- **Before each step, ask whether anything after it needs the user's hands**: a
  power button, a login, a click, a cable. If so, put that step last, or end the
  run just before it and report. Never plan a step that follows an action only the
  user can undo.
- **Report as soon as the decisive result is in.** Optional checks that need the
  user are listed in the report, not waited for. Never poll for something only the
  user can cause.
- **Answer every message that arrives mid-run**, even a short one, before carrying on.
- **Before ending a turn during an /away stretch, make sure something will wake the session for the next thing you owe**: a ScheduleWakeup at its due time, or a background Bash until-loop that exits when the filed job ends. Read its result when it fires; a filed job is not done until its outcome is seen. A Stop hook refuses the end of turn otherwise. Outside an /away stretch this does not apply.
- **One wake-up per background task.** A background agent or command wakes the session with
  its completion notice; that notice is the wait. Add no "fallback" ScheduleWakeup, Monitor or
  wait loop on the same task, and write no second "still waiting" message: end the turn once
  with one line. A wait on something that sends no notice (a CI run, a deploy) is the exception.
  A foreground wait that times out and moves to the background is not reissued: its task is
  already running.
- **A report states what still runs.** Name every loop, unit or process the run left
  behind, with when it ends. "Stops by itself" without a time is not a statement.

### Built-in first

Before proposing a paid service, an API key, or new heavy software, use what macOS and
the machine already have. Text in an image or PDF: `ocr-image FILE...` (Vision, no
network), not a vision-model read, tesseract or an OCR API. When no built-in can do the
job, say what was checked, then name the cost.

**Installed tools first.** Before handing the user a command for a task (removing an app,
converting a file, cleaning up), look at what they have installed for that job (`brew list --cask`,
`/Applications`) and name that tool first; a generic shell line is the fallback.

**A GUI for a local tool is a Mac app.** When work calls for a window, a button or a view over a
local tool, script or its data, open the `new-mac-app` skill before sizing or proposing anything:
`project-lifecycle init mac-app` already builds, signs, self-tests and installs, so the cost is
the feature alone, and a window added to an app the user already runs comes first. A local server
page or a page opened from disk is not the default form.

### Stay inside the scope you were given

**A folder, file, repo or channel the user names is the whole scope.** Find it by
listing if you must, then search and read only inside it. Never root a search at its
parent, a sibling or the drive, and never widen to neighbours, without being told.
A neighbour appearing in a listing is not an invitation.

**The tool, app or route the user names is part of the scope.** When it fails, say what failed
and ask; never carry out the step with a substitute.

### Private content

When the owner says content is private (a photo or video library, documents, downloads),
judge a tool through its structure: tests on made-up fixtures, counts, file names the owner
has not called private, and paths handed over for them to open. Never open the content itself to
check that the tool works; a UI bug that shows only on the real content is reported by them.

**A secret you read by accident is exposed.** When a command or file read shows you a password,
token or key you did not set out to read, tell the user in your next reply, once, where it came
from and that it is now in the session transcript and went to the model provider. Repeat nothing
of it, there or in summaries, compact messages, memory, handoffs or subagent briefs; do not open
its source again or use it. A subagent says it in its report; a compaction that comes first
carries, without the secret, that it is still to be reported. To find one fact in a personal file,
search for it (`grep -n`) rather than printing the file. `hooks/note-secret-in-tool-output.py`
adds this note when output looks like a credential; one it misses is still yours to report.
