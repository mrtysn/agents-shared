# Media page: videos and pictures from their files

For renders, recordings, takes, screenshots or any set of media the user will watch or review,
on a phone as much as a desk. The page is built from the files, so it is rebuilt, never edited.

    project-lifecycle page-new --mode media --title "<what they are>" --media <DIR> [--media <DIR> …] \
      [--spec <LIST>.json] [--view grid] --out <FILE>.html [--replace]

- **Inputs.** `--media DIR` takes the videos and pictures directly in DIR; with several, each
  folder is a group (a section, so two or more get the contents column). A sidecar `NAME.json`
  beside a file gives its `label`, `date`, `caption`, `note` and `status`. `--spec` is a JSON list
  for anything else: per item `file` plus those keys, `group` and `poster`; at the top `groups`
  (order and a note per group), `lead`, `view`, and `"sidecars": false` for a copy without the
  sidecars' notes. Format in `project_lifecycle/media_page.py`.
- **What the page does.** Each entry: date and status badge, label, caption, note (the verdict,
  kept in sight), the media, then length, pixel size and file size. A video is a light card
  (poster, size) that loads only when tapped; "Download all media" in the bar loads the rest;
  pictures load lazily. Timeline (default): newest first, older captions fold behind Details, media
  never folds. Grid: tiles, a playing video lifted over the page. The reader's choice of view is
  remembered.
- **Built at write time:** sizes, length and pixel size (ffprobe), and a poster per video
  (`NAME-poster.jpg` beside it; an existing one is kept, delete it to remake). ffmpeg is needed.
- **Rebuild** with the same command and `--replace`. A script that rebuilds a page after each
  render writes the list and calls this, rather than carrying its own HTML.
- **To send it out,** `project-lifecycle page-encrypt <FILE>.html --out <OUT>.html --key <NAME>
  --split-media`: each video becomes its own encrypted file beside the page, loaded when tapped.
