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
