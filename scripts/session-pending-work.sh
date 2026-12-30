#!/bin/zsh
# DESC: List the background work one Claude Code session still has pending: unreported agents and workflows, live background shells
#
# usage: session-pending-work.sh --session ID --transcript PATH
#
# Prints one line per pending item and exits 0; prints nothing when nothing is pending. Exits 0 with nothing
# on stdout when the transcript cannot be read: a caller that blocks on this output fails open.
#
# Pending means an agent or workflow launched in any turn that has not reported, or a live background shell,
# monitor or orphan of this session. A wakeup or cron job is not pending work here: a heartbeat is armed for a
# whole run, so counting it would make the answer always yes. The matching lives in collect-session-facts.py
# (SESSION_SHELLS_LISTER replaces the shell lister, for tests). No network, no model call.
exec python3 ${0:A:h}/collect-session-facts.py --only running,agents --pending-lines "$@"
