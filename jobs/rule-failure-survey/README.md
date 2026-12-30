# Rule Failure Survey

Every morning at 09:30 this job counts, over the last 7 days of Claude Code transcripts, the
failures that rules in `claude/rules/` exist to prevent and the signs that agents follow the rules
less well, and notifies when a count rose against the count from 7 or more days earlier.

| Count | Counter | Rule it measures |
|---|---|---|
| hand-rolled transcript parsers | `scripts/count-hand-rolled-transcript-parsers.py --days 7 --json` | never-hand-roll-a-transcript-parser |
| manual commit requests | `scripts/count-manual-commit-requests.py --days 7 --samples 0` | commit-atomically-as-you-build |
| claims about output the user never saw | `scripts/find-invisible-output-claims.py --since <7 days ago> --json` | restate-hidden-output-in-replies |
| quality signals per 100 typed prompts: refused turn endings, refused tool calls, interrupts, unclear answers, corrections, nudges, decisions the user had to ask for; plus reply length | `scripts/count-quality-signals.py --json` | the launch text as a whole; read it before and after shortening a rule |

It also announces, every morning there are any, the trips agents recorded and did not fix
(`scripts/record-unfixed-trip counts`): how many are open, met more than once, and back after a fix.
`/fix-it-at-its-source list` works through them. Before counting them it runs `record-unfixed-trip recheck`, which
reads the last 45 days of typed prompts against the watch of each recent fix; a match is announced as "may be back".

Each run appends one JSON row per day (`date`, `parsers`, `commits`, `invisible`, `signals`, `trips`) to
`${XDG_STATE_HOME:-~/.local/state}/rule-failure-survey/history.jsonl` and replaces that day's row on
a second run. A rise raises one macOS notification through `osascript` that states the
counts. A quality signal counts as risen when it is up by half and by at least 1 per 100 prompts. It never says what to do; the remedy is in the rule.

The counters read transcripts and the trip list only. The job makes no network request and calls no model.

- `project-lifecycle test` parses the script; `project-lifecycle run` runs it once now.
- A first run has no row to compare against and only records. The comparison starts 7 days later.
- To add a count, add its counter to `scripts/rule-failure-survey.zsh` and a field to the row.
