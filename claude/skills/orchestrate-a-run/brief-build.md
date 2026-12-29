# The build part of a brief

Added after `common.md` for build and fix agents. Setup copies it into `<state>/briefs/parts/build.md`.
Only for a project whose section names a gate, git and a design-build-review cycle; fill or delete each line.

```markdown
- **Build the pieces in the design's Order of work, one or two per agent.** Commit and push each piece, as
  one commit gated once, before writing the next.
- **While a gate runs, write nothing in the working tree:** the gate checks the whole tree, and a piece
  begun meanwhile is tested under the last piece's record.
- **Gate:** `<the project's gate command> <the paths you commit>` before each commit, on the tree you
  commit. A gate that cannot run (exit `<n>`) means you stop and report; the commit is never made without it.
- **Commits:** a pathspec commit (`git add` a new file by name first, then `git commit -m "..." -- <paths>`),
  never `git add -A`; after a commit that adds files, `git show --stat HEAD` lists every one.
- **Worktree:** you work in `<worktree path>` on `<branch>`. Before each gate run `git fetch` and move onto
  `origin/main` (`git merge --ff-only origin/main`); push with `git push origin HEAD:main`. A rejected push
  means another build pushed: rebase, gate again, push; never forced.
- **Tests:** a test is never deleted because the code it exercises is rewritten; it moves with its
  behaviour. Only tests of behaviour an approved design removes, and lists, are deleted, each with its
  reason in the commit body.
- **A build that departs from its design amends the design in the same commit, with the reason.** It
  updates the reference page of every part it changes.
```
