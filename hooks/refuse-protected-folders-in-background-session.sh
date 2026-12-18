#!/bin/bash
# PreToolUse hook (Bash, Monitor, Read, Edit, Write, NotebookEdit, Grep, Glob): in a background
# session on macOS, refuse a call that names ~/Documents, ~/Desktop or ~/Downloads.
#
# macOS guards those folders per program, and a background session (`claude --bg`, the agents view)
# runs under Claude Code's own version-named file, ~/.local/share/claude/versions/<n>. The first
# read there puts up a dialog titled with a bare number ("2.1.352" would like to access files in
# your Documents folder). That macOS takes the title from the file name is inferred, not proven.
# A tmux session runs under the signed tmux host, so no dialog names a number there.
#
# Background is told by CLAUDE_JOB_DIR. Measured 2026-12-18 on 2.1.352: hooks see it at SessionStart
# and PreToolUse, for the session's own calls and its sub-agents'; hooks of a foreground session do
# not, and no tmux session running then had it.
#
# Refused every time, not once: a retry would raise the dialog. Only text in the call is checked, so
# these slip through: a folder held in a variable set elsewhere, named inside a script, reached by
# `cd ~` and a relative name, or by a search of the whole home folder. A command that only mentions
# a folder (a commit message) is refused too; the message says what to do.
#
# Bash, not zsh, to match the other hooks and to keep working on Linux boxes that sync
# agents-shared without /bin/zsh.

INPUT=$(cat)  # read before any exit: leaving it unread breaks the writer's pipe
[ -n "${CLAUDE_JOB_DIR:-}" ] || exit 0
case "$OSTYPE" in darwin*) ;; *) exit 0 ;; esac

# Commands are searched as written. Paths are made absolute first (cwd, then . and ..). Grep's
# pattern is text to find, not a path, so it is left out; Glob's pattern can be a path.
HIT=$(printf '%s' "$INPUT" | jq -r '
    .tool_name as $t
    | if $t == "Bash" or $t == "Monitor" then "command", (.tool_input.command // "")
      else "path", (.cwd // ""),
          (.tool_input | .file_path, .notebook_path, .path, (if $t == "Glob" then .pattern else null end)
           | select(. != null))
      end' | perl -e '
    my $kind = <STDIN>; chomp $kind;
    my $home = $ENV{HOME}; $home =~ s{/+$}{};
    my $user = (split m{/}, $home)[-1];
    my $names = "(?:Documents|Desktop|Downloads)";
    my $end = "(?![A-Za-z0-9_-]|\\.[A-Za-z0-9])";
    if ($kind eq "command") {
        local $/; my $c = <STDIN>;
        my $base = "(?:(?<![A-Za-z0-9_.~/-])~(?:\Q$user\E)?|\\\$HOME|\\\$\\{HOME\\}|(?<![A-Za-z0-9_.-])\Q$home\E)";
        # quotes may close and open around the slash: "$HOME"/Documents, ~/"Documents"
        my $q = qr/["\x27]?/;
        if ($c =~ m#($base$q/+$q(?:$names$end|\{[^}\s]*\b$names\b[^}\s]*\}))#i) { print $1 }
    } else {
        my $cwd = <STDIN>; chomp $cwd;
        while (my $p = <STDIN>) {
            chomp $p;
            $p =~ s{^~(?=/|$)}{$home};
            $p = "$cwd/$p" unless $p =~ m{^/};
            my @out;
            for (split m{/+}, $p) { next if $_ eq "" || $_ eq "."; if ($_ eq "..") { pop @out } else { push @out, $_ } }
            $p = "/" . join("/", @out);
            if ($p =~ m{^\Q$home\E/$names(?:/|$)}i) { print $p; last }
        }
    }')

[ -n "$HIT" ] || exit 0

cat >&2 <<EOF
BLOCKED: this is a background session, and the call names a folder macOS protects: $HIT

macOS would stop the user with a privacy dialog that names only Claude Code's version number.
Documents, Desktop and Downloads are read from a tmux session, where that dialog does not come up.

- Do not reach the folder another way (a variable, a script, a copy command): the dialog is the same.
- Carry on with whatever does not need it. In your reply, name the file and the step that need it, and
  say that step has to run in a tmux session.
- If the command only mentions the folder (a commit message, a note), put that text in a file with
  Write and pass the file (\`git commit -F FILE\`), or leave the folder's name out.
EOF
exit 2
