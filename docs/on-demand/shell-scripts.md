# Shell scripts — prefer zsh

**zsh is the shell here.** New scripts get `#!/bin/zsh` and may use zsh features
freely: glob qualifiers (`*(N/)`), `${var:t}` / `${var:h}` modifiers, `${arr:#pattern}`
filtering, `read "VAR?prompt"`, real arrays without `declare -a`.

**Run a script with the interpreter in its shebang.** Never `bash some-script.sh`
when the file says `#!/bin/zsh` — zsh-only syntax dies with a bare
`syntax error near unexpected token` that looks like a bug in the script rather
than in how it was invoked. Execute it directly (`./script.sh`, or `zsh script.sh`)
and check the shebang first when a shell script fails to parse.

## When bash or sh is correct instead

- The script runs in CI, a container, or on Linux, where `/bin/zsh` may be absent
- It is a git hook, or anything another tool invokes with a fixed interpreter
- It must be POSIX `sh` for portability

Say which one applies rather than defaulting to bash out of habit.

## Either way

- `set -euo pipefail` at the top of anything non-trivial
- Quote expansions; `"$var"`, not `$var`
- In zsh, text that may start with a dash is printed with `print -r -- "$text"`: a bare
  `print "- item"` reads the leading dash as an option and fails or prints nothing.
- In zsh, never name a variable `path` (nor `cdpath`, `fpath`, `manpath`): each is tied to its
  upper-case twin, so `while read name path` or `path=${x#*=}` replaces `PATH` and every later
  command fails with "command not found". Use `slug`, `file` or `p`. On 2026-11-28 a loop over
  shop pages lost its fetch command, `head` and `sed` that way, twice.
- A list of background pids is an array: `pids=(); … & pids+=($!); kill $pids`, or `kill $(jobs -p)`.
  zsh does not word-split an unquoted string, so `pids="$pids $!"` then `kill $pids` passes the
  whole string as one bad argument and kills nothing. On 2026-10-20 a load test left 12 busy loops
  on every core for three hours that way: `kill $pids 2>/dev/null; echo killed` hid the failure and
  reported success. A cleanup step never sends its errors to /dev/null, and says "stopped" only after
  checking the pids are gone.
- A wait on another process is a wait on its pid (`while kill -0 $pid; do sleep 10; done`) or on a
  background command's completion notice, never `while pgrep -f "<its command>"` or
  `until ! pgrep -f "<its command>"`. On macOS `pgrep` leaves out itself and its ancestors, so a lone
  waiter does not match itself; but waiters carrying one pattern match each other and keep each
  other alive (an agent reissuing a wait that timed out is the usual source), and a pattern that
  misses the target (the real command line did not hold the text) ends the loop at once and
  reports the work finished early. On Linux `pgrep` does match its own ancestors, so the loop
  never ends. On 2026-11-13 three such waiters ran for almost three hours after the pull they
  watched had finished, and on 2026-12-03 six ran 26 to 39 minutes after their agents were done.
  `hooks/block-pgrep-wait-loop.py` refuses the shape.

## Long commands go in a file, not the chat

**The enemy is line length, not heredocs.** Claude Code soft-wraps long lines in
rendered code blocks; on copy, every wrap point becomes a real newline plus gutter
indentation. That breaks a heredoc — the terminator is no longer at column 0 — and
breaks a single-line base64 blob just as thoroughly. "Make it one line" does not
fix it.

Write anything longer than roughly one terminal line to a file yourself, then hand
over a short runner: `zsh /tmp/thing.sh`. Paste raw commands only when they are
short enough never to wrap.
