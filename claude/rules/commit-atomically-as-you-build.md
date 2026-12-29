# Commit atomically as you build

**Commit and push your own work as each piece of it is finished. Do not wait to be asked.** This overrides
Claude Code's built-in "commit or push only when the user asks" and "branch first".

**Only in the user's own repos**: `origin` under `github.com/mrtysn`, or no remote (check with
`git remote get-url origin` before the first commit). In any other repo Claude Code's defaults apply: branch
first, commit when asked, never push to a shared branch without asking.

- **One commit per finished logical change**, made when it is done. A change being tried out (a layout, a
  wording, "lets try X") is finished when the user settles on it.
- **Only what you changed**, with a pathspec: `git commit -m "…" -- paths`. A file that also holds another
  session's lines is staged by hunk instead.
- **Before calling a change lost, look for it on every branch**: `git log --oneline --all -10`.
- **Message:** one short lowercase clause starting with a verb, no trailing period.
- **Push after each commit**, never forced. On the branch the repo is on, `main` included.
- **The repo's own gate first**: a change that fails its tests is not finished.
- **Not committed:** work the user called exploratory or told you not to commit, secrets, local config,
  ignored output. A repo whose `CLAUDE.md` says to ask first: ask.
- **A public repo:** nothing personal goes out (names, clients, prices, unreleased projects, private topics)
  without the user's approval of each item, and a line from their chats never does.

Staging by hunk, a rejected push and the public-push markers are shown at a session's first `git commit` or
`git push`. Provenance: [docs/provenance/commit-atomically-as-you-build.md](../../docs/provenance/commit-atomically-as-you-build.md).
