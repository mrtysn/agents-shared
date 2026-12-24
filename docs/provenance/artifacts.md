# Provenance: Artifacts

Why [the rule](../../claude/rules/artifacts.md) reads as it does.

## The launch text until 2026-12-25

The rule was shortened so that every session starts smaller; what it dropped is shown at the matching action.

**Never publish an Artifact.** The Artifact tool uploads content to Anthropic's (claude.ai) servers, which leaks private machine contents off-machine — unacceptable even though artifacts are private-by-default.

- A file for the user to read is a **local HTML page** on disk, whether or not they asked for HTML (the first scratch write in a session shows the rule on where a file lives and what it is); give its file path.
- Make it work offline: no CDN, API or font host at runtime. A page in a repo links that repo's `ws/`
  folder (CSS and JS, fonts inside) by a relative path; a page written outside a repo, or `--inline`,
  carries them inline. A page that leaves its repo (mail, a Finder drag, a server) goes through
  `project-lifecycle page-bundle` first; a publishing tool may already do it.
- A page the user opens from disk (`file://`) must not depend on a third-party tile, API or
  font host at runtime: such hosts block or watermark a request with no Referer (OpenStreetMap
  answers 403, CARTO's free URL stamps "API KEY REQUIRED"). Use data bundled in the page, or
  state the dependency and check the host's usage policy before choosing it.
- Verify it from the origin the user will use: open the page as `file://`, not from
  `http://127.0.0.1`, which sends a Referer and hides the failure. Where the tool cannot open
  `file://`, say the check is missing; do not report the page as fixed.
- A fetched image (a tile, a screenshot, a chart) is checked by viewing it with Read, never by
  HTTP status or file type alone.
- Do not offer to publish or share through Anthropic.

### Every page starts from `page-new`

A page an agent writes (a report in the notebook, a diagram, a document to share)
starts from the `/new-html-page` skill, never from CSS written for the occasion:

    project-lifecycle page-new --title "<two to four words>" --section "<Heading>" … --repo <the repo it describes> --session <this session's id> --out FILE.html

It writes a complete page that links the repo's `ws/` folder, which it fills from web-shared (no
network imports; a page outside a repo carries the same files inline), light and dark from the reader's preference, a
`provenance` meta tag (repo and revision described, session, date), and **a sticky contents
column on the left built from the section headings**: the user wants it on every report and
has asked for it by hand each time it was missing. The sections are plain semantic HTML:
headings, paragraphs, lists, `<table>`, `<blockquote>`, `<code>`. No classes of your own;
web-shared styles the elements. Keep tables to three or four short columns, wider ones
scroll. `--layout plain` is for a page with a single section. `project-lifecycle page-head`
alone prints just the `<head>` for a page that must be laid out by hand.

**If `project-lifecycle` is not installed** (`command -v project-lifecycle` finds nothing), write
one plain semantic HTML file by hand: inline CSS, no network imports, headings for sections,
light and dark through `prefers-color-scheme`, a contents list of anchor links at the top.

**One topic, one page.** A later step of the same work (a design after a plan, findings
after a survey) is new sections in the page that already exists, re-rendered from its
source; never a new file beside it. A decision form is the one separate file, and its
answers go into the main page.

### Publishing is a separate, deliberate step

A page is local by default. It leaves the machine only when the user asks, through the
publishing tool a rule names for this machine; never publish on your own initiative.
