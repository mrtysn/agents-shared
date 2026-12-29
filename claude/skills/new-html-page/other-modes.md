# The other modes

`project-lifecycle page-new --mode <mode> --title "<two to four words>" [--section "<Heading>" …] … --out <FILE>.html`

| Mode | When the content is |
|---|---|
| `decision-brief` | a recommendation among options: verdict first |
| `dashboard` | numbers: headline figures, a breakdown, a table |
| `guide` | a procedure: steps in order, with pictures |
| `card-board` | items grouped by category or interval |
| `schedule` | events by day, filterable by track |
| `gallery` | a handful of pictures to browse, filled by hand |
| `status-board` | where work stands when nothing is running, as a snapshot; running work is `progress` |
| `link-collection` | links worth keeping, grouped |
| `status-grid` | where things are and how many copies or owners each has |
| `tool` | a calculator: inputs, live results |
| `deck` | a talk to present: one slide per section, speaker notes, keyboard and touch |

Each mode has default sections; `--section` names your own. `schedule`, `link-collection` and `deck` always need them:
the days, the groups, the slides. The scaffold's markup names web-shared's classes and its comments say how to fill
them: replace each placeholder, repeat the item markup as often as needed. Tags carry `data-tone="1"` to `"8"`, never
one tone for two categories. A value shown as data rides in a custom property (`style="--value: 42%"` on a `.ws-bar`),
never in a style rule. The `tool` mode's script block holds the page's calculation, the one script written by hand.
`--palette warm|pastel|slate|FILE` recolours; a repo's own `page-palette.css` is used without asking.

## Deck

A deck is the one mode with no contents column. The title becomes the first slide, each
`--section` is a slide holding one point, and the `.ws-notes` div on a slide is what the
presenter says (`N` shows it; printing leaves it out). Pass no `--layout`. Give a slide its
composition with `--section "Heading::layout"`: `stat` (one big number), `split` (two columns),
`art` (text beside a picture), `figure`, `quote`, or `list` (default); vary them, a deck of lists
reads flat. `+accent` or `+soft` after the layout sets the slide's ground, and the `ws-kicker`
line above each title takes a two-word label.

**Turning an existing report into a deck:** read the
whole report first, including its later sections, because a follow-up section ("Result", "Decisions")
can overturn the first half; order slides so evidence comes before the claim that depends on it; give each
split column one point; a one-sentence finding is a line on a slide, not a stat slide; the dropped tables
stay in the report, which the deck accompanies. Have a fresh agent audit the deck against the report
before handing it over. A decision form or a reference page with no argument to rank is a poor deck
source: the deck keeps the decisions and loses the risks and triggers, so give it a one-page record instead.
