---
description: Add a third-party skill by vendoring it, or update the vendored ones from upstream, preserving local overrides through a 3-way merge. Use when the user asks to install or add a third-party skill or skill pack, to update, sync, or refresh external skills, or asks which skills are behind upstream.
argument-hint: [skill-or-group-name]
allowed-tools: Bash, Read, Edit
---

# Update external skills

Run from the `agents-shared` repo root. The mechanism is `scripts/sync-external-skills.sh`;
the model (`.upstream/` base, `override.patch`, 3-way merge) is in CLAUDE.md under
*External (Third-Party) Skills*. This skill is the procedure around it.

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
one blobless fetch per distinct upstream repo (about 26 for everything), plus the blobs
of files that actually changed. Never loop the script to test; run each mode once.
A 429 or 403 is retried after a pause (its `Retry-After`, else a minute or more); three
refusals spread over several minutes end the run: stop and report.

## Procedure

1. **Clean tree.** `git status` must show no uncommitted change under `claude/skills/`.
   Otherwise a sync's diff cannot be told from earlier work. Stop and say so.
2. **Preview.** `bash scripts/sync-external-skills.sh --dry-run $ARGUMENTS > <scratchpad>/dry-run.out 2>&1`,
   then read the `=== Sync Summary ===` section from that file. Writes nothing in the repo. The
   summary sits above a long "New upstream skills" list that ends the output, so `tail` drops it
   and `head` drops the drift: never pipe the run, because a lost summary costs a second run of
   GitHub traffic.
   Report the counts and the behind skills, conflicts first. If nothing is behind, stop.
   The summary's **Listing drift** section names skills where upstream added or deleted files
   compared with `source.json`'s `files`. A listed file deleted upstream makes that skill fail
   until the list is adopted. Whether to adopt is the user's decision, per skill: ask with
   AskUserQuestion, naming the files added and removed. On yes:
   `bash scripts/sync-external-skills.sh --adopt-listing <name>`.
   The summary can also list **New upstream skills** (a `SKILL.md` in a repo we fetch that
   no `source.json` vendors) and **Dangling links**. New skills are the user's call, per skill, with each skill's own description in front
   of them: point them at the **Upstream skills** button in Skill Tree rather than deciding or
   asking in bulk. A dangling link means the merge pulled in a link to a
   file we do not vendor: add that file to `files` and sync again.
3. **Sync in a worktree.** `zsh scripts/sync-external-skills-reviewed.zsh start $ARGUMENTS`.
   Never run `sync-external-skills.sh` itself in the checkout: `~/.claude/skills` links into it, so
   every write would be live in every session before review. The wrapper prints the worktree path;
   steps 4 and 5 work on files there. For a very large set, sync by group so each landing stays
   reviewable.
4. **Resolve conflicts**, in the worktree. A conflicted skill has markers (`<<<<<<< local`, `=======`,
   `>>>>>>> upstream@<short sha>`) in the working file and an un-advanced base. Read both
   sides and keep our `<!-- LOCAL -->` intent. When upstream rewrote the section so the
   markers cannot be merged line by line, fetch upstream's new file into the scratchpad,
   take it whole, and re-apply our local edits onto it. Never leave markers committed and
   never drop a local override to make a conflict go away.
   **A conflicted generated file** (archify's `renderers/shared/generated-validators.mjs`, header
   "Generated by scripts/generate-validators.mjs") is not merged by hand: take upstream's side
   for now, finish the pin and `--adopt-listing`, then regenerate it from the merged schemas. The
   generator needs `ajv`, which the skill does not ship, and an agent's `npm ci` is refused by the
   permission classifier. Ask the user to run, from a scratchpad copy of the skill (never in the
   repo), `npm ci && node scripts/generate-validators.mjs`, copy the result back, and check it
   with `node scripts/generate-validators.mjs --check` in the copy.
   **Re-running the script does not finish a conflict**: the working file already holds
   upstream's change, so the merge would repeat it. Advance the skill by hand instead:
   set `source.json`'s `commit` to the full SHA (`git ls-remote` it; it must start with the
   short sha in the markers, else upstream moved and the merge must be redone) and `updated`
   to today, then `bash scripts/sync-external-skills.sh --establish-base <name>`. That
   refetches the files at the new pin into `.upstream/` and regenerates `override.patch`
   from the resolved working files.
5. **Check.** `zsh scripts/sync-external-skills-reviewed.zsh diff`, then read the diff of each
   updated skill that carries an `override.patch`:
   the local change must still be present and still make sense against the new text.
   If upstream renamed or removed a file, `source.json`'s `files` list needs the matching edit.
6. **Wire.** If a skill directory was added or removed upstream-driven, run
   `bash scripts/init-global.sh`. A pure content edit needs nothing.
7. **Land and push.** `zsh scripts/sync-external-skills-reviewed.zsh land "update caveman skill from upstream"`
   commits in the worktree, merges into the checkout (the first moment it is live) and removes the
   worktree; it refuses while conflict markers remain. Then push. One landing per skill or group.
   `abort` drops a sync that should not land.
   **To land only part of a sync** (some skills wait on a listing answer), do not use `land`: it takes
   everything and removes the worktree. In the worktree, `git add` and commit the finished skills by path,
   then `git merge skill-sync` in the checkout; the waiting skills stay uncommitted in the worktree. A skill
   whose updated text or code names a file we do not vendor waits too: `grep` for each added file's name.

## Report

Say per skill: updated, already current, conflicted-and-resolved, or failed, and name any
override that needed manual merging. Failures (a failed fetch or a missing upstream file) are
listed with the reason and left alone.
