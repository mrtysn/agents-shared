# Warm New Claude Build

Every 10 minutes this job checks which build `~/.local/bin/claude` points at. When that build
has not been run by this job before, it runs it once with `--version` and records it in
`${XDG_STATE_HOME:-~/.local/state}/warm-new-claude-build/last-warmed`.

Why: macOS's Gatekeeper scans a newly written executable the first time it runs, and Claude
Code's native installer writes a new build on most updates. On Dec 2 and Dec 3 2026 that scan
took 2.4 s and 2.3 s, and it held up the first `clo` launch after each update. Running the
build here moves the scan off that launch. Claude Code's own first-run refreshes (its plugin
marketplace list and model catalogue) still happen on the first real launch; `--version` does
not reach them.

Each run prints one line to `~/Library/Logs/warm-new-claude-build.log`: `already warmed`, or
`warmed <version> (<--version output>) in N s`. A warm-up of about 2 s means the scan happened
here. To confirm after an update, `syspolicyd` logs a `GK performScan` for
`com.anthropic.claude-code` at the job's run time and none at the next launch:

    /usr/bin/log show --start '<run time>' --end '<run time + 30 s>' --predicate 'process == "syspolicyd" AND eventMessage CONTAINS "performScan"' --style compact

- The job exits 1 on a machine without the native install (no symlink at `~/.local/bin/claude`).
- `project-lifecycle test` parses the script; `project-lifecycle run` runs it once now.
