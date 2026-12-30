---
description: Start a new HTML page on the house style, with a contents column on the left. Use whenever the agent writes anything for the user to read (a report, survey, comparison, plan or write-up), when the user asks for an HTML page or visual output, slides or a deck, or a page of videos and pictures, and to turn a Markdown report into a page (--from-markdown). Also the decision form (questions put to the user on a page and answered back to the agent, for decisions AskUserQuestion would show badly) and the live progress page (bars that move while a copy, a render or an agent run works), when the user asks for a progress page or bar, or what the progress is of work still running.
argument-hint: '[title] [section headings…]'
allowed-tools: Bash, Read, Write, Edit, Skill
---

# New HTML page

Every HTML page an agent writes starts from `project-lifecycle page-new`: the house style, offline, light and dark,
with a contents column on the left. Pages are local files: never publish one to Anthropic.

## Steps

1. **Pick the mode.** A mode with a file is worked from that file, beside this one, read before you scaffold:

   | The page is | Mode | Read |
   |---|---|---|
   | findings, a plan, a write-up, a comparison that picks nothing | `report` (default) | nothing more |
   | a recommendation among options, for the reader to act on | `decision-brief` | nothing more |
   | questions the user answers | `decision-form` | `decision-form.md` |
   | work still running that they will watch ("progress page") | `progress` | `progress.md` |
   | videos or pictures built from their files | `media` | `media.md` |
   | anything else: slides, a guide, a dashboard, a schedule, a board, a calculator | see the file | `other-modes.md` |

2. **Write for one read.** The first section answers what the user asked, in a few lines; each later one earns its
   place by changing what they do or think. Two to eight sections, each heading a noun phrase. A long table, a log or
   the evidence behind a claim goes in `<details>` or a last section.
3. **Scaffold** in the repo or folder the page belongs in (notebook pages are `YYYY-MM-DD-slug.html`). Writing the
   text as Markdown first is the short way:

       project-lifecycle page-new --from-markdown <FILE>.md --repo <repo> --session <this session's id> --out <FILE>.html

   A `decision-brief` adds `--mode decision-brief`. The title comes from its `#` heading, the sections from its `##`
   headings, and `--replace` rebuilds the page after an edit to the Markdown (what was added to the HTML by hand is then
   lost). Without Markdown, give `--title "<two to four words>" --section "<Heading>" …` in its place and fill the file
   by hand; such a page is edited in place, never scaffolded again. In a folder git ignores add `--inline`: without it
   `page-new` writes `ws/` into the repo. `--tickable` makes `- [ ]` boxes tickable on the page. A palette is not chosen
   unless asked for.
4. **Fill it** with plain semantic HTML; the scaffold's comments say how. Useful in any mode: `ws-callout` for the
   verdict, `ws-facts`, `ws-stats--tiles`, `<h3>` inside a section. A table whose cells hold sentences takes
   `class="ws-table--wrap"`; the plain one is for figures.
5. **Check it and look at it:** `project-lifecycle page-check FILE --shots DIR` (DIR in the scratchpad). Fix every
   finding, then read the PNGs. At 375 px, a column holding the answer that is off screen is a finding too: put that
   column first.
6. **Hand over** the absolute path on its own line, then the finding in a line or two, with no table that retells the
   page. Two things about the page itself may be said: a problem the render showed, with its fix, and a check that could
   not run. Not how it was checked or built, where the file lives, or its list of sections. Where a rule names a
   publishing tool for this machine, mention it once; never run it unprompted.

## Pitfalls

- **Never write CSS or script for the page.** Something web-shared lacks is added to web-shared, in the clone the
  `web_shared_root` setting names.
- **No `<aside>` in the main column** (it floats into the margin): `<div class="ws-callout">`.
- **Inline SVG text uses `font-family: inherit`**: `system-ui` prints as garbage in some PDF readers.
- Write plain `<a href>`; the head sets how links open.
- **No runtime third-party hosts**, and view every fetched image: see the artifacts rule.
- A diagram (`/archify`) or a long table is a section's content, not a reason to skip the scaffold.

`command -v project-lifecycle` finds nothing: write one plain semantic HTML file with inline CSS, no network imports
and a contents list of anchor links at the top.
