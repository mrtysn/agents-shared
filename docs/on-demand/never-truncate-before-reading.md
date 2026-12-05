# Never open a file for writing before reading it

**A file that already exists is edited with the Edit tool, or read into memory
first and written back from that copy — never in one expression that opens it
for writing and reads it.**

    open(path, "w").write(change(open(path).read()))   # empties the file first
    sed … file > file                                   # same, in the shell
    text = open(path).read(); open(path, "w").write(change(text))   # empties it too when change() raises

The last shape reads first and still loses the file: Python opens it for writing before it
calls `change`, so an exception or a failed `assert` inside leaves it at 0 bytes. Build the new
text into a variable, and open for writing only once that line has run.

The `"w"` open truncates the file to 0 bytes before the read runs, so the read
returns nothing and the file is written back empty. Whatever was only in the
working tree — another session's uncommitted lines — is gone, with no copy in
git, Time Machine or Claude's file history.

## What to do

- **Prefer the Edit tool** for any change to an existing file. It reads, matches
  and writes in one checked step.
- **In a script:** read into a variable, check it is not empty, transform, write
  to a temp file, copy the original's mode onto it, then replace:
  `text = p.read_text(); assert text; tmp.write_text(new); shutil.copymode(p, tmp); tmp.replace(p)`.
  Without `copymode` the new file has the default mode, and an executable script loses its `x` bit.
- **Shared docs** (a file other sessions or agents also edit, such as a project's
  pipeline doc): Edit tool only. Stage your own lines from a HEAD blob
  (`git update-index --cacheinfo`) so others' uncommitted lines stay theirs.
- **Briefing a sub-agent** that will edit such a file: say this in the brief.

Provenance: [docs/provenance/never-truncate-before-reading.md](../provenance/never-truncate-before-reading.md).
