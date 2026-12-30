# Third-party skills: layout, `source.json`, merges

Reference for the skills copied from other repos. The procedure to add or update one is
`/update-external-skills`; every option of the scripts is in their headers
(`scripts/sync-external-skills.sh`, `sync-external-skills-reviewed.zsh`, `vendor-upstream-skill.py`).

## Layout

A pack of one toolchain is a group, `claude/skills/<group>/skills/<name>/`, switched on per project. A single
skill, or a few used on demand, is flat, `claude/skills/<name>/`, and set to `name-only` in `skillOverrides`.
Either way:

```
<name>/
├── SKILL.md, …     # working files, what runs: base + our edits
├── source.json     # where it came from, and the file list
├── .upstream/      # the base: upstream's files as last synced, verbatim, committed
├── override.patch  # generated diff(.upstream -> working); absent when nothing was changed
└── LOCAL.md        # optional: notes for updating a skill that needs hand work
```

## `source.json`

```json
{
  "repo": "owner/repo",
  "path": "path/to/SKILL.md",
  "files": ["SKILL.md", "references/foo.md"],
  "commit": "<pinned SHA>",
  "updated": "YYYY-MM-DD"
}
```

- `path`: the upstream path of `SKILL.md`; its folder is the upstream skill.
- `files`: what is vendored, relative to the skill. A sync keeps it equal to upstream's folder. A skill whose
  `SKILL.md` sits at the repo root keeps a list made by hand, since its folder is the whole repo. Local-only
  files (`.venv/`) are never listed and never touched.
- `ignore` (optional): globs for upstream files left out on purpose. Upstream's tests are left out without it.
  A file already in `files` is never dropped by it.
- `max_files`, `max_mb` (optional): raise the limit of 500 files and 20 MB of changes, for a skill whose size
  was looked at and accepted.
- `manual` (optional): why the script must not update this skill: it cannot be merged (generated files, a build
  step), or a newer upstream was read and refused. A sync reports it as behind and never writes it. Read the reason
  before taking a newer version by hand.

## How a sync merges

- One tree-only fetch per upstream repo; only files whose content changed are downloaded. A skill with no
  changed file keeps its pin, even when the repo moved.
- Upstream's change from the base to its HEAD is merged three ways into the working files, so our edits are
  replayed on top. `.upstream/`, `override.patch` and the pin then move forward.
- A `disable-model-invocation` line that only we have, and the LOCAL comments under the frontmatter, are lifted
  out first and put back, so a reworded description is no conflict.
- When both sides changed the same lines, markers stay in the working file and upstream's files wait in
  `.sync-pending/`. Resolve, then `--finish` moves the base; it needs no network.
- These stop a skill with a message: it is gone upstream, a file we edited was deleted upstream, or it is over
  the size limit.

`--dry-run`, `--check-links` and `--establish-base <name>` may run in the live checkout; a sync runs in the
worktree that `sync-external-skills-reviewed.zsh` makes. `--establish-base` rebuilds the base and the patch from
the pinned commit and changes no working file; `--check-links` needs no network.

## New upstream skills

A full run counts, per repo, the upstream skills that no `source.json` vendors; `--list-new-skills` prints their
paths. The owner decides them, one by one, in the **Upstream** view of the Skill Tree app: copying runs
`scripts/vendor-upstream-skill.py`, ignoring adds a line `<owner/repo> <glob>` to
`scripts/external-skills-ignore.txt`. `scripts/catalog-unvendored-skills.py --out <absolute html path>` builds the
same list as a page.
