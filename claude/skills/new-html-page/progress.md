# Progress page: long work shown live

When the user will wait on long work (a copy to a drive, an adb push, an rsync to a server, a
render), give them a page that moves instead of answering "what's the progress" by hand.

1. **Scaffold** in a folder of its own (the repo the work belongs to, or a dated notebook
   folder; never the scratchpad): `project-lifecycle page-new --mode progress --title "<what moves>" --out <DIR>/<NAME>.html`.
   Write the Notes section: what moves, from where to where, what happens after.
2. **Report** with `project-lifecycle progress-write <DIR>/<NAME>.progress.json --item ID --label …`:
   - `--done N --total N` from a loop, in any `--unit` (bytes, seconds, files, steps).
   - `--watch PATH --total N` for a local cp or ditto whose destination grows; the server reads
     its size. Not rsync without `--inplace`, not adb (the file grows on the device).
   - `--from rsync|ffmpeg|lines` with the worker piped in: `rsync --info=progress2` (3.1+, so
     Homebrew's or the server's, not macOS's openrsync), `ffmpeg -progress pipe:1` with
     `--total` as the input's seconds, or plain `done [total]` lines. A job on another machine
     pipes through its ssh session: `ssh host rsync --info=progress2 … | project-lifecycle progress-write --from rsync …`.
   - An agent run: one item per unit, `--unit steps --total <steps>`, moved at each step change,
     `--note` naming what runs now, stall and stale limits longer than the longest gate. A
     subagent's brief carries its own `progress-write` line.
   No total known yet: leave it out. `--state failed` on a failure, `--note` for one line under
   the bar. A step that is silent for minutes by design gets `--stall-after`/`--stale-after`.
   An item made of titled parts gets a list the page opens on a click: `--step TITLE` repeated sets it, `--step-state TITLE running|done|failed` moves one. An item counted in `--unit steps` shows no rate or time left.
   Scope grows: when a wave of work is added (new items, or more steps on one), pass `--stage "<what this wave is>"` on its writes. The page then shows the overall bar as done of the work known so far, split and coloured by stage, with a legend of what each stage added and when, so a larger total never reads as lost progress.
   Every item can carry a record, on any progress page: `--log TEXT` appends a timestamped entry to the item's log, with `--image PATH` (repeat; any path, copied beside the progress file; alone it logs just the pictures), and `--target TEXT` / `--target-image PATH` (repeat) set what the item aims at. The page opens such a row on a click: the target beside the latest entry, earlier entries newest first, pictures as thumbnails. Log at each round or step change, and give a subagent its item's target in its brief.
3. **Serve** with `project-lifecycle progress-serve <DIR>/<NAME>.html --until-finished` as a
   background command. It opens the page without taking focus and exits 0 when every item is
   done, 1 when one failed, 2 on `--timeout`. Give the user the `http://127.0.0.1:<port>/` address its first
   line prints, not the HTML file's path: the page moves only while it is served, and from disk it stays still.
