# Build runs: what SKILL.md leaves out

Read on demand, by a run whose section names git, a gate and a design-build-review cycle. A project
without them uses the section's own steps and ignores this file.

## Parallel work

- **Design waves.** Once every blocker of a set of tasks is done, a design agent writes each one's design
  in parallel and each goes to the user on a form. The orchestrator assigns each design its shared names
  (identifiers, storage, routes) and runs the reconcile pass in batches as designs land (the first two to
  four, then each later batch). A later design reads the earlier ones and states its seams, and each design
  goes to the user right after the pass that covers it.
- **Builds at once:** at most the section's number (default two), each in a git worktree of its own made
  from `origin/main` on a branch of its own, with the machine-local config files copied in. Before each gate
  the build runs `git fetch` and moves onto `origin/main`, so the tree it gates is the tree it commits;
  it commits and pushes `HEAD:main`. A rejected push is rebased, gated again and pushed; never forced, and
  never a commit pushed on a tree no gate checked.
- **The orchestrator edits** the ledger, decisions, standards and rendered pages in the main checkout, which
  is its own: while builds run no build agent works there, and the orchestrator commits its edits at once
  rather than leaving them in a tree another agent rebases.
- **The push hold.** A commit whose gate runs most of the suite loses the race to the other build's pushes
  while that build keeps pushing. The orchestrator creates `<state>/push-hold` and holds the other build's
  next piece until the long gate lands, then removes the file and resumes any held agent by message.
  Agents never poll for the file; they end their turn when it exists.
- **Locks.** Checks that cannot share the machine (a heavy build, a container run, an editor compile) take
  a lock the project's scripts own; one run by hand waits for a gate. A gate that waits says what it waits for.

## Reviews and fixes

- The reviewer is a fresh agent, in its own worktree, given only the task's text, its design, the standards,
  the commit range and the suite result. It marks each finding **must-fix** (breaks the standards, the task's
  text or a test) or **note**, reproduces each must-fix it can with a test written for the review and removed
  again, and checks each changed reference page against the code. Every finding goes in the review log.
- The orchestrator fixes the must-fix findings through a fix agent and has the same reviewer check them,
  resumed by message (an unchanged worktree is deleted when the reviewer reports, so the fix check makes a
  new one on the fix commit). When none remain, the task is verified. A disputed finding goes on the form.
- A fix searches the code for the same shape as its finding. A hit inside the task is fixed with it; a hit
  outside goes through the project's steps for a flagged pattern.
- A note is fixed in the fix round only as a docs edit, or with a test that fails before the fix.
- **Fix-round stop rule:** a review note never becomes new production mechanism without a design amendment.
  A second must-fix on code a fix round wrote means that code is removed, back to the approved design, or
  the user is asked; there is no next round on it.
- **Close:** after the fix check the orchestrator runs the close run itself, and only that run sets the final
  status. A worktree still listed once the task is verified is removed by the orchestrator.

## Trigger or park

A task that adds machinery (a new store, service, background process or mechanism; not one that cuts
operations) names a measured trigger, such as a load-test result. With no trigger met, its design is written
and the task is parked with the trigger named, not built. It is approved on a form of its own that states the
evidence of need, the cheaper alternative, the running cost in money and upkeep, and what is one-way. An
answer that removes a premise re-asks every task resting on it.
