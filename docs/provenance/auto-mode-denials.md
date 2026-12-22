# Provenance: An auto-mode denial judges one command

Why [the rule](../../claude/rules/auto-mode-denials.md) exists.

2026-11-28: a session bundled a commit, a fetch and a push to agents-shared into one
command. Auto mode denied it as "Sensitive Information Leakage": the commits still carried
quotes of the user that the user had just asked to drop. The session rebuilt the commits
without them, which removed the cause, and never pushed again. A compaction summary recorded
"the user must push", and for about 20 hours every turn ended with the push under `Your
steps:`. Asked why, the session said the check "rejects pushes to a public repo from an
agent", a mechanism it had never seen. A plain push then passed on the first try. The user:
"claude i dont get it why are you not pushing this is a problem".

A blind review found no rule, doc or hook that mentioned auto-mode denials, and judged a
Stop-hook guard on `Your steps:` lists the wrong layer: it would fire after the false belief
had formed, and would not have stopped the invented explanation.

2026-12-18: a session bundled a tool install and a probe, neither asked for, into one command,
and auto mode denied it. A Stop-hook check added on 2026-12-07 told it to run the command again,
while the denial text said not to get the action done in smaller steps. A blind review read all
four refusals that check had made: three were for calls nobody had asked for, one had already
been retried under another tool name. The check was removed, since it cannot tell a needed
command from an unneeded one, and the rule now asks that first.

2026-12-22: a session ended its turn on a refused command, as the denial text says, and told
the user that Claude Code would ask about it. No question appeared: the turn ended on a line
pointing at `/permissions`, where the user found the call under Recently blocked. A blind
review found the end-of-turn prompt in the build but could not read what holds it back, and
noted that a multi-line command can be listed there as one that cannot be approved. The rule
now has the closing reply name the `/permissions` row in advance and keeps such a command
to one short line.
