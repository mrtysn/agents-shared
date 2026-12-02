# Read a test run's exit code, not its tail

**A test run is never piped into `tail`, `head` or `grep` to read its verdict.** A pipeline exits
with the status of its last command, so `pytest -q | tail -5` exits 0 when tests fail, and `tail`
or `head` can cut the summary line. A failing run then reads as passing.

Send the output to a file, print the run's own exit code, then show the summary:

    out=$(mktemp); pytest -q >"$out" 2>&1; echo "exit $?"; tail -n 5 "$out"

The exit code is the verdict; the tail is only for reading. Exit 0 with a cut summary is still a
pass, a non-zero exit is a failure whatever the last lines say. When the summary is not in the
tail, read the file (`grep -nE 'passed|failed|error' "$out"`), not a longer tail.

A commit chained after a piped test run is refused outright: see
[run the tests before the commit command](run-tests-before-the-commit-command.md).

## Provenance

Dec 2 2026: the owner asked for this note after agents read test runs through `| tail`. A 30-day
scan of Bash calls (`extract-session-text.py --all --days 30 --kinds calls`) found 309 test runs
piped into `tail`, `head` or `grep` in 41 sessions; 3 of them set `pipefail` or read `PIPESTATUS`.
