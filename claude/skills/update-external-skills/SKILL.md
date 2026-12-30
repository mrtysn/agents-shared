---
description: Add a third-party skill by vendoring it, or update the vendored ones from upstream, preserving local overrides through a 3-way merge. Use when the user asks to install or add a third-party skill or skill pack, to update, sync, or refresh external skills, or asks which skills are behind upstream.
argument-hint: [skill-or-group-name]
allowed-tools: Bash, Read, Edit
---

# Update external skills

Run from the `agents-shared` repo root. The mechanism is `scripts/sync-external-skills.sh`;
the model (`.upstream/` base, `override.patch`, 3-way merge) and the `source.json` fields are in
`docs/external-skills.md`: read it first. This skill is the procedure around it.

`$ARGUMENTS` is an optional skill name or group (`gamedev`, `interface:better-ui`).
Empty means every external skill.

## Add a new skill

**A third-party skill is installed one way only: vendored here with
`scripts/vendor-upstream-skill.py`.** Never with upstream's plugin, marketplace, installer or
`npx` line, and never into a repo's own `.claude/skills/`. "Install X skill" is the order to do
this now; no question about the route is asked.

1. List upstream's tree once and find the `SKILL.md` paths of the pack.
2. Read every file to be vendored and check it as `discover-skills` → *Evaluating candidates*
   says (what it runs, what it sends out, its allowed-tools). Report what is flagged; vendor
   nothing that executes remote code or hides actions from the user.
3. Vendor flat with `--flat`, and set each skill to `"name-only"` under `skillOverrides` in
   dev-env's `agents/claude/settings.json` and the live `settings.json`: the user types it on
   demand in any repo and its description stays out of context. A group (`--group <name>`, or
   `--new-group <name> --description "…"`, which starts off everywhere) is only for a pack of
   one toolchain that a repo switches on as a whole; a skill in an off group cannot be typed.
   Several skills of one repo go in one `--plan` run. Run it with `--dry-run` first.
4. Upstream parts outside the skill folders (hooks, plugin manifest, status line, installers,
   telemetry) are not vendored. Say in one line what that leaves out ("runs only when called;
   its session-start hook and per-turn ledger are not installed").
5. A new group or flat skill needs `bash scripts/init-global.sh`; a skill added to an existing
   group is live at once. Check the settings with dev-env's
   `agents/claude/settings-profile.sh check ~/.claude`, then `project-lifecycle test`, commit
   and push both repos.
6. A new group is switched on where it is wanted with `enable-skill-group.zsh`
   (`docs/on-demand/enable-skill-groups.md`).

## Traffic first

These are requests to GitHub from the user's IP. Before the first run, say the count:
one tree-only fetch per distinct upstream repo (about 33 for everything), plus one batched
request per skill that changed. Never loop the script to test; run each mode once. No command that
asks a blobless clone for file sizes (`git ls-tree -l`): it downloads every file, one request each.
A 429 or 403 is retried after a pause (its `Retry-After`, else a minute or more); three
refusals spread over several minutes end the run: stop and report.

## Procedure

Every step below is `zsh scripts/sync-external-skills-reviewed.zsh <step>`. The sync runs in a worktree
because `~/.claude/skills` links into the checkout: a write there is live in every session before anyone
has read it. Never run `sync-external-skills.sh` itself here, except `--check-links`.

1. **`start $ARGUMENTS`**, output to a scratchpad file, then read its `=== Sync Summary ===` to the end. It is the
   preview as well: nothing is live, so there is no separate dry run (that would fetch everything twice).
   Uncommitted changes under `claude/skills/` stop it. It prints the worktree path.
   Report the counts, conflicts first. If nothing was updated, conflicted or failed, `abort` and stop.
2. **Failures and lists.** A skill's files follow upstream: added ones come in, deleted ones go, tests stay
   out. `File list changes` names them; that needs no question. The messages say what to do for the rest:
   - *gone upstream*: the skill was removed, renamed or merged into another. Read upstream's README for
     where it went, then ask the user, per skill: follow upstream, or keep the copy frozen.
   - *removed upstream but edited here*: move our edit to where upstream moved the text.
   - *over the size cap*: `ignore` globs in `source.json` for what the skill does not need; when it needs
     all of it, `max_files` or `max_mb` there, set just above the real size.
   - *Behind, updated by hand*: `"manual"` in `source.json` says why; the skill's own `LOCAL.md` has the steps.
   - *Notes, kept our own file*: compare it with the one upstream now ships and keep one on purpose.
   New upstream skills are the user's call, per skill, in Skill Tree's **Upstream** view; do not ask in bulk.
3. **Resolve conflicts**, in the worktree. The markers are `<<<<<<< local`, `=======`,
   `>>>>>>> upstream@<sha>`; upstream's whole new file is in the skill's `.sync-pending/`. Keep our
   `<!-- LOCAL -->` intent. When upstream rewrote the section, take its file whole and re-apply our edits
   onto it, dropping an edit only when its reason is gone, and say so. A binary marked *ours kept* is
   chosen by hand. Then **`finish [<name>]`**: it refuses while markers remain, moves `.sync-pending/`
   into `.upstream/`, rewrites `override.patch` and bumps the pin, with no network.
4. **`review`**, output to a file, read in full. It shows what upstream changed: every added line that can
   make an agent act (commands, installs, URLs, credentials, permissions), then the files with nothing
   flagged. Prose counts as much as code, because the model obeys it. Judge each as in `discover-skills` →
   *Evaluating candidates*; `review --full <name>` prints a skill's whole change when a line needs its
   context. A skill that now runs remote code or hides an action from the user does not land:
   **`drop <name>`** puts its installed version back in the worktree; report it.
   Then read each changed `override.patch`: our change must still make sense against the new text.
5. **`land "update <what> from upstream"`** commits in the worktree, merges into the checkout (the first
   moment it is live) and removes the worktree. It refuses while markers or an unfinished conflict remain,
   and until `review` without names has run on exactly this content. For a large sync, commit the finished
   groups by path in the worktree first, one commit each; `land` merges those too. Then push.
   To land only part, commit it by path there and `git merge skill-sync` in the checkout; the rest waits.
   `abort` drops a sync that should not land.
6. **Wire.** If a skill directory was added or removed, run `bash scripts/init-global.sh`.

## Report

Say per skill: updated, already current, conflicted-and-resolved, or failed, and name any
override that needed manual merging. Failures (a failed fetch or a missing upstream file) are
listed with the reason and left alone.
