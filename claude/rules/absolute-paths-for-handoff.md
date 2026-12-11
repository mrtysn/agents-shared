# Paths the user has to navigate to are absolute

**When you hand over a file path the user must act on outside the terminal, write
it as a full absolute path, on its own line.** Not `dist/extension.zip`, not
`./out/report.html`, not `~/dev/…` — `/Users/…/dev/project/dist/extension.zip`.

**A command handed to a terminal outside this session is the same case.** Its
shell is in a folder you cannot see, so a relative file operand means nothing
there. Start it with `cd <absolute folder> &&`, or write each file operand as an
absolute path. A name that is not a local file (a document name on a server, a
branch, a container) is said to be one, in the same message.

**Never hand the user `! <command>`** to type into the Claude Code prompt, whatever
Claude Code's own instructions suggest. A command the user runs is written for their
own terminal: `cd <absolute folder> && <command>`, in a code block. The same Stop hook
refuses, once, a reply that hands one over.

**A session the user starts is started their way.** Where `clo` is installed the user launches
through its menus: never hand them a `clo` line with flags or an environment variable in front
(`clo launch --dir … --model …` is for agents and scripts). Name the menu choice that does it;
if none does, say so. Dec 5 2026, after two such lines: "clo doesnt accept cli arguments like
that for human use. for human use you must add it into the wizard."

Outside the terminal means: attaching it to mail or WhatsApp, uploading it through
a browser file picker, dragging it into an app, importing a zip as a temporary
Firefox extension, revealing it in Finder — anywhere the path gets typed or pasted
into a dialog that has no cwd, or a shell whose cwd you do not know.

**It must also be clickable where it lands.** A path handed over is at most 100
characters, so it fits one terminal row: a longer one wraps and Cmd-click takes only
the fragment on the clicked row. It is never under `/tmp`, `/private` or `/var/folders`
(the session scratchpad included), which iTerm does not Cmd-click and which vanish with
the session: move the file to the repo's gitignored output folder or the notebook first
([where a file lives](../../docs/on-demand/decide-file-location-and-format-by-reader.md)).
A file that cannot move (it belongs where it is, a tool expects it there, or its repo
path is simply long) is still given, as it is, with a fenced `open -R '<path>'` line
under it; the path is never dropped. `hooks/refuse-unclickable-path-in-reply.py` (Stop)
refuses, once, a reply that hands over such a path, and passes the next try.

The text of an AskUserQuestion question is a message under this rule: a file it
names is written absolute there too, and the report holding it has been sent in
visible text first.

## Why a relative path is useless here

There are 20+ tabs open. Which directory a given session sits in is not visible at
a glance, and a file picker resolves neither `~` nor `./`. So a relative path costs
a full round trip — "full path please", then the answer that should have come the
first time.

## What stays relative

Code references — `src/foo.ts:42`, "see `scripts/build.sh`" — stay repo-relative.
Those are for reading, the terminal makes them clickable, and absolute paths would
only add noise. The rule covers paths that get *navigated to*, not paths that get
*read*.

When unsure which kind it is, absolute. A long path costs a line; a relative one
costs a turn.

## Related

Same instinct as [absolute paths for deletion](absolute-paths-for-deletion.md): a
path carrying its own context cannot be resolved against the wrong directory.
Distinct from [no hardcoded paths](no-hardcoded-paths.md), which governs what goes
in a *file* — this governs what goes in a *message*.

Provenance: [docs/provenance/absolute-paths-for-handoff.md](../../docs/provenance/absolute-paths-for-handoff.md).
