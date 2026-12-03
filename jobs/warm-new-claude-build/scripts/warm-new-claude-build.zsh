#!/bin/zsh
# DESC: Run each new native Claude Code build once with --version, so macOS's first-launch Gatekeeper scan happens here and not on the user's next launch
set -euo pipefail
zmodload zsh/datetime

# The native installer keeps builds in ~/.local/share/claude/versions/ and points this link at
# the current one; it switches the link only after the build is fully written.
link="${CLAUDE_NATIVE_LINK:-$HOME/.local/bin/claude}"
stamp="${XDG_STATE_HOME:-$HOME/.local/state}/warm-new-claude-build/last-warmed"

if [[ ! -L "$link" ]]; then
    print -u2 "warm-new-claude-build: $link is not a symlink, so this machine has no native Claude Code install to warm; remove the job with project-lifecycle uninstall"
    exit 1
fi
build="${link:A}"
if [[ ! -x "$build" ]]; then
    print -u2 "warm-new-claude-build: $link points at $build, which is not an executable file"
    exit 1
fi

if [[ -r "$stamp" && "$(<"$stamp")" == "$build" ]]; then
    print "warm-new-claude-build: ${build:t} already warmed"
    exit 0
fi

start=$EPOCHREALTIME
out="$("$build" --version 2>&1)" || {
    print -u2 "warm-new-claude-build: $build --version failed: $out"
    exit 1
}
took=$(( EPOCHREALTIME - start ))

mkdir -p "${stamp:h}"
print -r -- "$build" > "$stamp"
printf 'warm-new-claude-build: warmed %s (%s) in %.2f s\n' "${build:t}" "$out" "$took"
