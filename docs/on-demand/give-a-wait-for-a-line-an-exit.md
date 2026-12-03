# Give a wait for a line an exit

**An `until grep -q <line> <log>` loop never ends when the command it waits on dies without printing the line.**
Give it a second way out: the process it waits on being gone.

    until grep -q "<line>" "$log" || ! kill -0 "$pid" 2>/dev/null; do sleep 5; done

Then read the log once after the loop to tell the line from the death. A wait on `pgrep -f` instead of a pid is refused outright
(`hooks/block-pgrep-wait-loop.py`): wait on the background command's completion notice, or on `kill -0 <pid>` of a process you started.
