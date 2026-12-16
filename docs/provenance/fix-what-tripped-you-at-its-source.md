# Provenance: Fix what tripped you, at its source

Why [the rule](../../claude/rules/fix-what-tripped-you-at-its-source.md) exists.

Oct 13 2026, game-venture: one short's render hit, in order, a job-status JSON
shape the wait loop misread, a resume flag that silently re-ran an earlier step,
a channel art rule enforced only after voice was spent, background music shorter
than the short caught only at the final mix, one-sided source audio caught only
at the final mix, and stale claim files left by a cancelled job. Each was worked
around by hand and none fixed for the next session, until the user asked:
"while doing work, if you run into any problems, caveats --> automatically self
improve. think of the future claude code sessions and be helpful for all. maybe
this can be recorded as a rule? and you apply the rule now?"

Dec 16 2026, a game-backend repo: its commit gate gained a loopback-connect probe after test suites
failed under the user's VPN, and the probe refused with advice to disconnect the VPN. The repo's own
instructions sent every such refusal to the user, so over two weeks the user was asked to switch
the VPN off a dozen times, seven of them after the hold line above existed. The cause was test
fixtures opening thousands of fresh loopback connections, which the VPN's firewall drops under
churn. The bullet now names a refusal that blames the user's setup, and calls the tool's own advice
to change that setup a defect of the tool.
