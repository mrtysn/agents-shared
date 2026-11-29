# An auto-mode denial judges one command

**A denial from Claude Code's auto-mode check refuses that one command, for the reason
it states. It says nothing about the repo, the tool, or what agents may do there.** Read
the reason, remove its cause (a quote the user dropped, a step bundled in), and run the
command again on its own. Only a second denial goes to the user, with its text quoted.
Never explain a denial by a mechanism you have not seen.

A "can't" carried in a compaction summary or an earlier turn is re-tested before it is
repeated: run the command once more before it goes under `Your steps:`.

Provenance: [docs/provenance/auto-mode-denials.md](../../docs/provenance/auto-mode-denials.md).
