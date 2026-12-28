# TODO

## Stop naming the repo path inside the shared settings.json

### Finding

`~/.claude/settings.json` is synced across machines by the dev-env repo:
`export.sh` copies it verbatim (minus `.feedbackSurveyState`) to
`dev-env/agents/claude/settings.json`, and `import.sh` copies it back. It has no
per-machine variant — that split exists for `.zshrc.<label>`,
`Brewfile.<label>`, `tmux/<label>.conf`, and `asdf/tool-versions.<label>`, but
not for settings.json.

So every path written into settings.json has to be valid on c01
and c02 at the same time. That is why
the hook entries carry a two-candidate probe:

```
for d in "$HOME/dev/personal/agents-shared" "$HOME/dev/agents-shared"; do
    [ -x "$d/hooks/focus-policy.sh" ] && exec "$d/hooks/focus-policy.sh"
done
```

The probe is a workaround for a file that cannot vary per machine, not a
convention worth keeping. It currently appears twice (`focus-policy.sh`,
`block-tree-discard.sh`) and grows by one with every hook added.

The cc-statusline event hook in the same file hardcodes nothing — it is
registered as `${CLAUDE_CONFIG_DIR:-$HOME/.claude}/hooks/cc-statusline-event.zsh`,
a symlink that cc-statusline's `scripts/install-event-hook.zsh` creates into the
repo, so the synced entry is valid wherever the repo is checked out.

### Status

Step 1 is done: `scripts/init-global.sh` links every executable script in `hooks/` into `$CLAUDE_DIR/hooks/`, repairs wrong targets, prunes
dangling links, leaves another repo's links alone (cc-statusline's event hook), and the hooks
resolve their own folder through the symlink. A fresh config folder therefore has
`${CLAUDE_CONFIG_DIR:-$HOME/.claude}/hooks/subagent-guard.sh`, the one entry that already names
that path. Steps 2 and 3 remain: the settings.json entries live in the dev-env repo, and each
config folder (`~/.claude`, `~/.claude-<name>`) needs `init-global.sh` run once.

### What to do

Move the hook scripts into the Claude config dir as symlinks, and reference them
the way the cc-statusline event hook is referenced.

1. (Done.) Add a third source pair to `scripts/init-global.sh`: `hooks/` →
   `$CLAUDE_DIR/hooks/`, alongside the existing commands and skills pairs. The
   script already resolves the repo root from `${BASH_SOURCE[0]}`, honors
   `CLAUDE_CONFIG_DIR`, repairs wrong-target symlinks, and prunes orphans, so
   the new pair is the same shape as the two already there.
2. Rewrite the two agents-shared entries in `~/.claude/settings.json` to
   `${CLAUDE_CONFIG_DIR:-$HOME/.claude}/hooks/<name>.sh`.
3. Run `init-global.sh` on both machines.

Result: the shared settings.json names no repo location. The machine-specific
part is the symlink, created by a script that knows its own path.

### Wrinkles

- `$CLAUDE_CONFIG_DIR` is session-contextual — the `claudep` alias flips it
  (noted in `dev-env/export.sh:14`). `init-global.sh` honors the same variable,
  so the symlinks have to be created once per config dir: `~/.claude` and
  `~/.claude-personal`. dev-env exports both settings.json files separately.
- `~/.claude/hooks/` is not synced by dev-env — only settings.json is. That is
  what makes this work: hook scripts stay machine-local while their
  registration stays shared.
- The `statusLine` entry has the same problem in the same file, but points at
  the `cc-statusline` repo, so this change cannot fix it. cc-statusline now has
  an installer (`scripts/install-event-hook.zsh`) that links its event hook this
  way; extending it to link `cc-statusline.js` too would retire this probe.

### Not doing

Setting `AGENTS_SHARED_DIR` somewhere. In settings.json `env` it would be a
single shared value, so it cannot differ where the repo differs — the problem it
was meant to solve. In `.zshrc.base` with a `.zshrc.c02` override it would
travel correctly, but hook resolution would then depend on the CLI having been
launched from a login shell, which is not true for desktop-app launches.

## Confirm jobs/warm-new-claude-build on the next Claude Code update

The job (installed Dec 3 2026, every 600 s) runs each new native build once with `--version` so
macOS's first-launch Gatekeeper scan happens there, not on the next `clo` launch. It has not yet met
a new build: 2.1.335 was already scanned when it was installed. After the next update, read
`~/Library/Logs/warm-new-claude-build.log` for `warmed <version> … in ~2 s`, then run the
`syspolicyd` `performScan` query in `jobs/warm-new-claude-build/README.md`: a scan at the job's run
time and none at the next launch confirms it. A warm-up of about 0.01 s with a scan at the launch
means `--version` from launchd does not pay the scan, and the job should be removed with
`project-lifecycle uninstall`. A new build shows as a new folder in `~/.local/share/claude/versions/`.
Run the query within a day of the update: the unified log on this Mac kept only about a day of
`syspolicyd` lines, so an empty window older than that means no data, not no scan. Diagnosis session:
0114a3e5-74c0-4f61-93b6-8999d6dd436b.


## Stop checks still refusing needlessly (open decision, 2026-12-16)

The owner has not decided whether to fix these or leave them; the agent's advice was to leave them.
Counts cover two weeks and were judged from short excerpts. Session
d1d94b44-5768-4238-a716-8ca446039612.

- `hooks/note-unrecorded-setting-fix.sh`: 2 of 3 refusals judged wrong (no setting had changed).
- `hooks/refuse-idle-end-of-turn.sh`, the drafts-named closing line refusal (3 of 4). Not re-run against the current code.

## Stop-hook survey of 2026-12-17 (pointers, not fixes)

Session feebcbb7-53a4-42db-acc4-b4680e1e43aa surveyed 363 Stop-hook refusals over 30 days and fixed
the defects it found (98599d8, 440eece, 2f30518, bbef2de, e135e18, af90a23, 6992006, 5081ed8). The owner
kept the "Nothing left" line required and shelved a model-judged Stop check (result in the header of
`scripts/trial-stop-judge.py`). Trigger 4 now lets the first work call after a mid-turn message pass when
it cannot see the call's own message (6992006). Still open, each waiting on the owner choosing to take it
up:

- The prose-offer refusal of `hooks/refuse-idle-end-of-turn.sh` still refuses 65 of 85 past cases; about
  41 of 48 read were right. The class it leaves alone: 27 refusals that ended in text only (a wait the
  user set, an offer the agent then dropped). Not yet read as a group.
- One prose-offer refusal fired after the user's typed reply was itself a question, a case the hook's
  header says passes (investigator's row 41 of the 2026-12-17 replay; not reproduced yet).
- A `git push` (or commit) run in this repo from a session launched in another repo is refused once by
  Claude Code's auto-mode check ("was not told about that repository"): it reviews a command with the
  session's own repository. The refusal text says to repeat the call, `hooks/allow-retry-after-classifier-denial.py`
  grants the retry, and the retry is reviewed with this repo and passes. Designed behaviour, nothing to
  fix; launching the session in the repo it pushes avoids it.
