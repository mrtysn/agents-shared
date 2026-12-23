---
description: Start a new HTML page — a report, document, diagram wrapper or write-up — on the house style, with a sticky contents column on the left built from its section headings. Use whenever the agent writes anything for the user to read (a report, survey, comparison, plan or write-up), whenever the user asks for an HTML page or visual output, for slides, a deck or a presentation (deck mode), for a page of videos or pictures built from their files, loaded on a tap (media mode), and to turn a skill's Markdown report into a page (--from-markdown). Also the decision form — questions put to the user on a page, with screenshots and long context, answered back to the agent — for decisions AskUserQuestion would show badly. Also the live progress page, bars served on 127.0.0.1 that move while work runs (a copy, a render, an agent run of many steps), when the user asks for a progress page or bar, or what the progress is of work still running.
argument-hint: '[title] [section headings…]'
allowed-tools: Bash, Read, Write, Edit, Skill
---

# New HTML Page Skill

Every HTML page an agent writes starts from `project-lifecycle page-new`: the house head
(links the repo's `ws/` folder filled from web-shared, offline, light and dark, provenance stamp) plus a left contents column.
The user has asked for that column by hand many times; it is the default, not an extra.

Pages are local files (see the artifacts rule): never publish to Anthropic.

Where `project-lifecycle` is not installed (`command -v project-lifecycle` finds nothing), skip
the steps below that run it and write the page as one plain semantic HTML file: inline CSS, no
network imports, headings for sections, a contents list of anchor links at the top.

## Steps

1. **Pick the mode from the content.** What the page presents decides its shape:

   | Mode | When the content is |
   |---|---|
   | `report` | findings, a write-up (default) |
   | `decision-brief` | a recommendation among options: verdict first |
   | `dashboard` | numbers: headline figures, a breakdown, a table |
   | `guide` | a procedure: steps in order, with pictures |
   | `card-board` | items grouped by category or interval |
   | `schedule` | events by day, filterable by track |
   | `gallery` | a handful of pictures to browse, filled by hand |
   | `media` | videos and pictures to watch or review, built from their files; see "Media page" below |
   | `status-board` | where work stands when nothing is running, as a snapshot; running work is `progress` |
   | `link-collection` | links worth keeping, grouped |
   | `status-grid` | where things are and how many copies or owners each has |
   | `tool` | a calculator: inputs, live results |
   | `deck` | a talk to present: one slide per section, speaker notes, keyboard and touch |
   | `progress` | work still running that the user will watch: a transfer, a render, or an agent run of many steps (units, builds, reviews, gates); see "Progress page" below. A "progress page" means this mode |

   Each mode has default sections; give `--section` to name your own (`schedule`,
   `link-collection` and `deck` always need them: the days, the groups, the slides).
   A deck is the one mode with no contents column. The title becomes the first slide, each
   `--section` is a slide holding one point, and the `.ws-notes` div on a slide is what the
   presenter says (`N` shows it; printing leaves it out). Pass no `--layout`. Give a slide its
   composition with `--section "Heading::layout"`: `stat` (one big number), `split` (two columns),
   `art` (text beside a picture), `figure`, `quote`, or `list` (default); vary them, a deck of lists
   reads flat. `+accent` or `+soft` after the layout sets the slide's ground, and the `ws-kicker`
   line above each title takes a two-word label. **Turning an existing report into a deck:** read the
   whole report first, including its later sections, because a follow-up section ("Result", "Decisions")
   can overturn the first half; order slides so evidence comes before the claim that depends on it; give each
   split column one point; a one-sentence finding is a line on a slide, not a stat slide; the dropped tables
   stay in the report, which the deck accompanies. Have a fresh agent audit the deck against the report
   before handing it over. A decision form or a reference page with no argument to rank is a poor deck
   source: the deck keeps the decisions and loses the risks and triggers, so give it a one-page record instead.
2. **Pick the sections.** The headings are the contents column: two to eight, each a noun
   phrase. No question to the user unless the content itself is undecided.
3. **Scaffold** into the repo or folder the page belongs in (notebook pages are
   `YYYY-MM-DD-slug.html`):

       project-lifecycle page-new --mode <mode> --title "<two to four words>" [--section "<Heading>" …] \
         [--palette warm|pastel|slate|FILE] --repo <repo> --session <this session's id> --out <FILE>.html

   From a Markdown report (one a skill wrote, or your own draft), skip choosing sections:
   `page-new --from-markdown <FILE>.md --mode <mode> … --out <FILE>.html` takes the title from
   its `#` heading and the sections from its `##` headings; then finish it as in step 4 with
   the mode's components (a verdict callout, tiles, tags) that Markdown has no syntax for.
   A checklist or tracker the user works through gets `--tickable`: its `- [ ]` boxes can then
   be ticked on the page, the ticks stay in the user's browser (a session cannot read them), and
   the contents column counts them. Without the flag the boxes are read-only.

   It prints the file's absolute path and refuses to overwrite. Two or more sections get the
   contents column, one section is plain. `--palette` recolours: web-shared's `warm` (cream,
   violet), `pastel` (peach, rounded type), `slate` (neutral, system type), or a file of custom
   properties; a repo's own `page-palette.css` is used without asking. No palette is the house
   style, and the right default.
4. **Fill the sections.** Edit the file. The scaffold's markup names web-shared's classes and
   its HTML comments say how to fill them: replace each placeholder, repeat the item markup
   (a card, an event, a status row) as often as needed. Outside those, plain semantic HTML
   (headings, lists, `<table>` of three or four short columns, `<blockquote>`, `<code>`). A table whose
   cells hold sentences takes `class="ws-table--wrap"`; the default table keeps cells on one line, for figures. Any
   page may use any mode's components (`ws-callout`, `ws-facts`, `ws-stats--tiles`, tags with
   `data-tone="1"`…`"8"`, never one tone for two categories); README of web-shared and `components.css` list them. Add `<h3>`
   inside a section freely; the contents column lists only the `<h2>` sections.
5. **Check it and look at it** before saying it is done: `project-lifecycle page-check FILE
   --shots DIR` (DIR in the scratchpad) loads it at 375 and 1280 px in light and dark, fails on
   hover that moves things, sideways overflow, clipped text, headings out of scale, small
   targets and low contrast, and saves the renders. Fix every finding, then read the PNGs:
   the column sits left on wide and stacks on top when narrow. The rules behind the check, and
   the ones it cannot measure, are web-shared's `DESIGN.md`.
6. **Hand over** the absolute path on its own line, then the finding in a line or two. The
   closing reply never says how the page was checked (widths, "rendered", "reads cleanly"),
   how it is built (contents column, `ws-` components, offline, light and dark), or where the
   file lives ("stays local", "nothing to commit"), and never lists its sections. Two things
   are said: a problem a render found, with its fix, and a check that could not run. Where a rule names a publishing
   tool for this machine, mention once that it can serve the page, as that rule says; never
   run it unprompted.

## Progress page: long work shown live

When the user will wait on long work (a copy to a drive, an adb push, an rsync to a server, a
render), give them a page that moves instead of answering "what's the progress" by hand.

1. **Scaffold** in a folder of its own (the repo the work belongs to, or a dated notebook
   folder; never the scratchpad): `page-new --mode progress --title "<what moves>" --out <DIR>/<NAME>.html`.
   Write the Notes section: what moves, from where to where, what happens after.
2. **Report** with `project-lifecycle progress-write <DIR>/<NAME>.progress.json --item ID --label …`:
   - `--done N --total N` from a loop, in any `--unit` (bytes, seconds, files, steps).
   - `--watch PATH --total N` for a local cp or ditto whose destination grows; the server reads
     its size. Not rsync without `--inplace`, not adb (the file grows on the device).
   - `--from rsync|ffmpeg|lines` with the worker piped in: `rsync --info=progress2` (3.1+, so
     Homebrew's or the server's, not macOS's openrsync), `ffmpeg -progress pipe:1` with
     `--total` as the input's seconds, or plain `done [total]` lines. A job on another machine
     pipes through its ssh session: `ssh host rsync --info=progress2 … | progress-write --from rsync …`.
   - An agent run: one item per unit, `--unit steps --total <steps>`, moved at each step change,
     `--note` naming what runs now, stall and stale limits longer than the longest gate. A
     subagent's brief carries its own `progress-write` line.
   No total known yet: leave it out. `--state failed` on a failure, `--note` for one line under
   the bar. A step that is silent for minutes by design gets `--stall-after`/`--stale-after`.
   An item made of titled parts gets a list the page opens on a click: `--step TITLE` repeated sets it, `--step-state TITLE running|done|failed` moves one. An item counted in `--unit steps` shows no rate or time left.
   Scope grows: when a wave of work is added (new items, or more steps on one), pass `--stage "<what this wave is>"` on its writes. The page then shows the overall bar as done of the work known so far, split and coloured by stage, with a legend of what each stage added and when, so a larger total never reads as lost progress. A server started before this feature needs a restart to show it, and the repo's `ws/` a `page-vendor` refresh for the colours.
   Every item can carry a record, on any progress page: `--log TEXT` appends a timestamped entry to the item's log, with `--image PATH` (repeat; any path, copied beside the progress file; alone it logs just the pictures), and `--target TEXT` / `--target-image PATH` (repeat) set what the item aims at. The page opens such a row on a click: the target beside the latest entry, earlier entries newest first, pictures as thumbnails. Log at each round or step change, and give a subagent its item's target in its brief. A page and server from before this need `page-vendor`, then the server restarted (it swaps in the current script itself).
3. **Serve** with `project-lifecycle progress-serve <DIR>/<NAME>.html --until-finished` as a
   background command. It opens the page without taking focus and exits 0 when every item is
   done, 1 when one failed, 2 on `--timeout`. Give the user the `http://127.0.0.1:<port>/` address its first
   line prints, not the HTML file's path: the page moves only while it is served, and from disk it stays still.

## Media page: videos and pictures from their files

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

## Decision form: asking the user on a page

When a decision turns on more context than a terminal prompt holds
(see the asking-for-decisions rule), the questions go on a page instead of AskUserQuestion.

1. **Write the spec** as JSON where the form goes (the repo the decision is about, or the
   notebook; never the scratchpad): per question an `id`, a `heading`, a `summary` (the choice in
   two or three plain sentences, no code, no `file:line`, no code names; shown as "In short"),
   `decides` (the one fact or preference that settles it, as a question or a clause), `why` (the
   recommendation's reason), `touches` (one to five short names of what the choice affects),
   `options` (`id`, `label`, `what` (what the option is, in plain words), `impact` (an answer to
   each name in `touches`), `recommended` on one), `context_html` with the facts the choice turns
   on, and `images` (`src` relative to the form, `caption`). The page shows them in that order:
   the question and its options fit on the first screen, "In detail" comes below them. So the
   summary, `decides` and the options must be enough to pick from, and the detail is where the
   reader checks them. **Set `multi` on every question**; the
   scaffold refuses a question with options and no `multi`. `true` for options that can be
   combined (several features to keep, a "both" answer would make sense), `false` only when
   exactly one must win (a font, one layout). When unsure, ask whether the user could want two:
   if yes, `true`. A long list the user prunes (items scored keep, to untick) gets `"checked": true`
   on each option that starts ticked; a "Recommended" badge alone leaves the box empty.
   `allow_other` and `skippable` default to true. Full format: `project_lifecycle/decision.py`. Screenshots go
   in the same folder. The scaffold also refuses a question with under 80 characters of context, one with no
   plain `summary`, `decides`, `why` or `touches`, an option with no `what` or whose `impact` misses a
   name in `touches` (the older one-text `impact` and `consequence` included), and a
   question with no recommended option. The form lists the recommended
   option first, so a scale (levels, sizes, ranks) carries its rank in every label ("4 of 4 · Decisive"):
   its order differs from question to question.

   **Impact is the same points answered by every option**, so the options compare row by row.
   Name in `touches` what changes now and what is affected later: who sees something different,
   a total or report that reads it, work that waits on it, what it costs to undo. Trace those
   from the code or the plan before writing them; a point nobody traced is left out, or its answer says
   it was not checked. Each answer states the result, not the action.

   - Good: `touches` "Visitors", "Nightly report", "Undoing it"; one option answers "see a new price
     within the hour", "counts each price once", "one setting"; the other "can see yesterday's
     price until midnight", "counts a changed price twice", "needs a cache purge".
   - Bad: "Your note says how", "Better", "No impact", or a restatement of `what`. The scaffold
     refuses an answer that only defers, an option whose every answer is "no change", and a row
     on which all options say the same: that row decides nothing and belongs in the summary.

   **Approve or not is not a question.** "Do it / Not yet" and "Keep / Change" have one real answer
   and a second that says nothing: show the thing as reading, and the user objects in a note or
   the chat. Ask only when both options are things a reasonable person would pick.

   **A code change is shown as an approach and evidence, never as the whole diff.** Write each diff
   with `git diff` to a file beside the spec, name it in the spec's top-level `"diffs": {"api":
   "api.diff"}`, and give each section or question `approach` (how the change works, in plain words)
   and `evidence`: per file the `diff`, `file`, the `hunks` it covers, `change` (one plain line) and
   `read`, the few excerpts to read (`lines`, `side`, `by`: who flagged them, `why`). Excerpts are the
   lines a review, a check or a test flagged, then your own pick, marked `"by": "agent"`; about 40
   lines a section. A file with none says why in `folded_because`. Every file becomes one closed row that
   opens its diff. The scaffold refuses a hunk no section claims, so nothing is left out unseen
   (format: `project_lifecycle/evidence.py`).

   **Several questions on one subject are one topic with `parts`**, not several forms or one
   question with a long note. Give the topic its `id`, `heading`, `context_html` (at least 80
   characters: the subject, said once), its `summary` and `images`, then `"parts": [{"id", "prompt",
   "detail_html", "multi", "options", "allow_other"}]` in place of `options`. Each part is one short
   plain question (at most 160 characters, no code or `file:line`), with the facts behind it in its
   own `detail_html` (opens under its options as "In detail"), its own `decides`, `why`, `touches`,
   options and `multi`, and it recommends an option
   itself (each part is read alone). The parts render as one card, the prompt above its options.
   `allow_other` on the topic is a note on the whole topic (default true); on a part it adds a note
   for that part (default false). A topic holds `parts` or `options`, never both, and parts do not
   nest. A plain question stays as it was.

   **What the user only reads is a reading section, never a question without options.**
   `{"id", "heading", "reading": true, "context_html", "images"}` among the questions keeps its place in
   the page and the contents column, has no answer box, and stays out of the answers and of the "N of M
   answered" count. A question with no options gets a "Your answer" box and counts as unanswered, so it
   is only for a value the user must type. A form needs at least one real question; a page with none
   is the same spec built with `--mode report --spec`, which has no answer boxes and no submit.

   **Write each question from the files and the user's own messages, never from a session summary
   or an earlier spec.** After a compaction, read the current source and the user's words on that
   item again: a summary can invert what they said, and an earlier form's wording goes stale as the
   work moves. A question about text on a page quotes that text, names where it sits, carries a
   screenshot of it, says who wrote it (the user, or an agent draft), and quotes what the user
   already said about it. Check a fact the question rests on (is it deployed, what page holds it)
   before asking. Pre-tick a box only when unticking is the task, and say so in the question.
2. **Scaffold**:

       project-lifecycle page-new --mode decision-form --spec <SPEC>.json --title "<what is decided>" \
         --repo <repo> --session <this session's id> --out <FORM>.html

   Check the render now, before serving: `project-lifecycle page-check <FORM>.html --shots DIR`
   in the foreground; if it moves to the background, wait for its completion notice. Read the
   PNGs, fix the spec and scaffold again until it is right. Nothing is served before that.

3. **Wait** with a background Bash command (`run_in_background: true`), never in the foreground:

       project-lifecycle decision-wait <FORM>.html --json

   It opens the form in the browser without taking focus, so the user may not see it, and exits
   when the user submits. Read the address it prints first (`serving … at http://127.0.0.1:<port>/`)
   and hand over both, each on its own line: that address first, saying it is the one that
   submits answers back, then the form's absolute path, saying a copy opened from disk cannot
   submit. Then stop.

   **Once the address is handed over, the form is the user's.** Never stop `decision-wait`, and
   never delete, move or re-scaffold the form or its `.draft.json` while it waits: the user may
   be typing in it. Ask before any change; on a yes, rewrite the HTML file in place (the server
   reads it on each load and the draft refills by question id) and tell the user to reload.
4. **On the completion notice**, read the answers from its output or `<FORM>.answers.json`:
   `{"choice": id}`, `{"choices": [ids]}` when several may be picked, `"other"` with `text` for
   free text, `text` beside a pick as a note, `{"skipped": true}`, `{"choice": null}` when
   unanswered. A topic with parts answers `{"parts": {partId: {"choice": id} or {"choices": [ids]},
   ...}, "text": the topic's note}` (a part's own note is `text` inside it; an unpicked part is
   `{"choice": null}`); a skipped topic is `{"skipped": true}`. Act on them as on AskUserQuestion answers.

A rerun prints answers already given; `--revise` reopens the form with them filled in. If the
user pastes JSON from a form opened from disk, write it to `<FORM>.answers.json` yourself.

Provenance: Nov 28 2026, a client repo: an agent stopped and rebuilt a served form to fix a
label while the user was filling it in, and the answers typed after that went to a server that
no longer existed. The user: "why did you touch what i was working on?"

## Pitfalls

- **Never write CSS or script for the page.** If the layout needs something web-shared lacks, add
  it to web-shared (`src/styles/components.css`) in the standalone clone that the
  `web_shared_root` setting names, never in a site's submodule, and not to the page. The scripts page-new emits
  itself (theme, links, contents highlight, filters, the decision form's) are part of the tool.
  The one exception is the `tool` mode's script block, which holds the page's calculation.
- **A value shown as data rides in a custom property** (`style="--value: 42%"` on a `.ws-bar`),
  never a style rule.
- **No `<aside>` in the main column**: classless.css floats it into the margin as a sidenote.
  Use `<div class="ws-callout">`.
- **A table whose cells hold sentences needs `<table class="ws-table--wrap">`.** A plain
  `<table>` is styled as data: every cell `nowrap` and right-aligned, so prose cells run off
  the column and scroll. Use the plain one only for short values and numbers.
- **Inline SVG text uses `font-family: inherit`**, never `system-ui`: in a PDF printed from Chrome,
  the system font is embedded as Type 3 glyphs that Foxit and other readers show as garbage.
  Check with `pdffonts FILE.pdf`: no `Type 3` rows.
- **The column lists `<h2>` sections only**; a page whose headings are `<h3>` has no column.
- **Links are set up by the head**: every link except an in-page `#anchor` opens in a new tab
  with `rel="noopener noreferrer"`. Write plain `<a href>`; never add `target` yourself.
- **No runtime third-party hosts (map tiles, APIs), and test from `file://`, with every fetched image
  viewed**: see the artifacts rule.
- A diagram (`/archify`) or a long data table is a section's content, not a reason to skip
  the scaffold.
