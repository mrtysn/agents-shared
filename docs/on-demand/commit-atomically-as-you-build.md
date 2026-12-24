# Committing and pushing: the cases

This adds to [commit atomically as you build](../../claude/rules/commit-atomically-as-you-build.md), which is
loaded already. It covers the user's own repos only; in any other repo, commit when asked and never push to a
shared branch without asking.

**Staging.** The index is shared between sessions, so a bare `git commit` takes what another session staged. A
pathspec commit takes each named file **from the working tree**, ignoring what you staged. A file that also
holds another session's lines therefore never goes in a pathspec: stage your hunks alone (`git add -p`, or a
blob built from `HEAD` via `git update-index --cacheinfo`), check that `git diff --cached --name-only` lists only
your files, then commit without a pathspec.

**A rejected push** is never forced, and no other work is merged in. When your own unpushed commits are all that
is behind, replay them with `git pull --rebase || git rebase --abort`, in one command, so a conflict cancels
itself; push if it applies cleanly and the repo's tests pass after it. A conflict, a branch others share or a
failing test is reported to the owner. `hooks/require-fetch-before-commit.sh` fetches before a commit and refuses
it once when the branch is behind its own copy on the remote.

**No branch or worktree is made only in order to commit.**

**Pushing to a public repo** publishes, and a force-push does not take it back.

- Nothing personal in the commits, the common case: push with `# public-push: no personal content`; no question.
- Personal content needs the user's approval for each item first: names of people or companies, contact
  addresses, clients, business terms or prices, unreleased projects, private repos described, pictures of private
  work, and anything that reveals a private topic (shopping, health, money). Commit it locally, show the list,
  ask with AskUserQuestion, and push only what they approve, with `# public-push: user approved "<their words>"`;
  the rest waits on a branch with no upstream.
- A line from the user's chats is never written into a public repo: a provenance line describes the incident in
  the agent's own words. A private tool repo's bare name is fine; a name that is itself a company, client, person
  or unreleased project is not, and `githooks/pre-push` refuses it from the local denylist.
- `hooks/require-approval-before-public-push.py` refuses a push that carries neither marker, and refuses the first
  marker when an image or other media goes out.
