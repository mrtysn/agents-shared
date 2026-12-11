# Provenance: Paths the user has to navigate to are absolute

Why [the rule](../../claude/rules/absolute-paths-for-handoff.md) exists.

Asked for by hand at least five times across Aug 10–31: "full path of that file
please", "I need full path not this relative path", "either give me full path or
launch it yourself".

2026-10-25, homelab: told to run `notes-publish --audience public
2026-09-19-maybe-watch.html` "in a normal terminal", with no folder and no note
that the name was a document on the box. The rule said "outside the terminal",
which a second terminal window is not, so the wording excluded the case. A search
of 992 sessions from Sep 22 found one earlier relative-path command handed to a
terminal (`./install.sh`, 2026-09-25); the wording was widened to cover commands.

2026-11-30, dev-env: two menu bar screenshots, made with `sips --out` into the
session scratchpad, were handed over as 135-character `/private/tmp/…` paths. In a
117-column tmux pane each wrapped onto two rows and neither could be Cmd-clicked.
The user: "i cant cmd click them, why not? … i need links like these to be always
cmd+clickable", then, on the fix: "this rule should not prevent the agent from giving
me the path if it doesnt fit the criteria. think of all possbile scenarios". The
file-location trigger watched only the Write tool, so it never fired. The clickable
paragraph and `hooks/refuse-unclickable-path-in-reply.py`, which blocks once and
always passes the next try, are the result.

2026-12-11, a work-laptop session: after a guard began refusing an agent-run CLI, the
agent handed the user four `! <command>` lines to type into the Claude Code prompt,
following Claude Code's built-in suggestion for commands the user must run. The user
runs such commands in their own terminal and asked for `cd` plus the command instead.
A count over the previous 30 days found 32 replies handing over `! …` in 10 sessions
(logins for tsh, gcloud, op and MCP servers, two of them secret-handling commands),
with nothing in the rules to override the built-in suggestion. The "never hand the user
`! <command>`" paragraph and a second check in `hooks/refuse-unclickable-path-in-reply.py`
(an inline span or fenced line opening `! ` and a command, refused once) are the result.
