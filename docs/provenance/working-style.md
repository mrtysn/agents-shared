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
