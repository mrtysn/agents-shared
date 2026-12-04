# Record Agent Durations

Every 10 minutes this job records how long agent work takes, forecasts each piece of work when it
first sees it, and scores the forecasts once the work has ended. It runs beside the sessions:
nothing it writes is read by a session, a hook or a rule. Its readers are the page it rebuilds,
`${XDG_STATE_HOME:-~/.local/state}/agents-shared/agent-durations/agent-durations.html`, and the
Durations window of the CC Sessions app (the cc-statusline repo), which reads `view.json` beside it.

| It reads | For |
|---|---|
| sub-agent transcripts, through `scripts/transcript_items.py` | one row per activation of a sub-agent: its brief, or a later message to it, up to its hand-back |
| the main transcript of each session that has sub-agents | when the session itself was active, and how long each question to the user stayed open |
| `pmset -g log` | the Mac's sleep and wake lines, copied each run because the system keeps about a week |
| the adapter file, when present | per repo: which unit a sub-agent's label names, where a unit's design file is, where gate records are |

The adapter file is `${XDG_CONFIG_HOME:-~/.config}/agents-shared/agent-durations.json`; copy
`agent-durations.example.json` and fill in real paths. A gate folder's `failed` subfolder, where a
repo keeps records of runs that did not pass, is read as well. The file's rules live in the script:
`record-agent-durations.py adapter show` prints it, `adapter set REPO` writes one repo's entry from a JSON
object on stdin after checking it, and `adapter remove REPO` drops one. The Durations window's form calls these.

`done_file` and `done_pattern` name the repo's own list of finished units, so a unit is scored the day it
finishes; without them a unit closes after two quiet days. `regimes` groups units that are worked the same
way: a unit is forecast only from earlier units of its regime. A unit with a single activation was planned
and not built, so it is never a basis and never scored. Without it the job still records every
sub-agent, and forecasts no units.

## What a forecast is

- **Per activation (the control):** the median working minutes of earlier closed activations of
  the same repo and kind. It is kept to show what a size-blind forecast scores.
- **Per unit:** the unit's design lines times the minutes per line of earlier closed units of the
  same repo. Its miss is split into a count term (more activations than its size predicted) and a
  per-activation term (each ran longer).

- **Several open units together:** the sum of their forecasts times how runs of that many earlier units
  landed against theirs (the 10%, 50% and 90% run), less the minutes already worked. A unit past its bound
  gets no number and is left out.

A unit still open past its forecast has already missed by at least what it shows: it widens the bound of
later forecasts and is counted in the live score before it closes.

A forecast is written once, to `forecasts.jsonl`, and never edited. One written while the work
was open is live; one written for work that had already ended is replay, uses only earlier work,
and is scored apart. Working minutes count gaps of 15 minutes or less between a transcript's
entries.

## What it cannot see

Time a prompt was held for a permission answer, whether a silent stretch was the user away or a
stall, and gate runs that failed where a repo records passes only. The page lists these.

- `project-lifecycle test` parses the script and runs the ledger on made-up transcripts;
  `project-lifecycle run` runs the job once now.
- `scripts/record-agent-durations.py run --days N` reads further back on a first run (default 30).
