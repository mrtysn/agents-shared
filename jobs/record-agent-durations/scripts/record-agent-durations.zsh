#!/bin/zsh
# DESC: Record Agent Durations: reads sub-agent transcripts, forecasts each open item and rebuilds the scores page
set -euo pipefail

# Each run reads the sub-agent transcripts that changed since the last run, writes one forecast
# for every item and unit seen for the first time, and rebuilds the page. It reads transcripts
# through the shared library; no network, no model, and no session reads what it writes.

root=$(git -C "${0:A:h}" rev-parse --show-toplevel)
python3 "$root/scripts/record-agent-durations.py" run
