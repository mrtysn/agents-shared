---
description: Search public sources for an existing Claude Code skill, or for instruction text to adapt (a CLAUDE.md or AGENTS.md section, a rule, a system prompt), matching a need. Use when user asks "is there a skill for X", "is there a prompt or rule for X", wants to find/discover skills or prompts, or before writing a new skill, rule or CLAUDE.md section from scratch.
allowed-tools: Agent, WebSearch, WebFetch, Read, Glob, Grep, Bash(gh search:*), Bash(gh api:*), Bash(ls:*), Bash(grep:*), Bash(*/find-local-skills.zsh:*)
argument-hint: <what the skill or prompt should make the agent do>
---

# discover-skills

Find existing skills or instruction text for coding agents across public sources for: **$ARGUMENTS**

If no arguments were given and the conversation names no need, ask for a description of
what the skill or prompt should make the agent do — do not search on a guessed query.

## Mode

Reusable instructions for agents now ship mostly as skills, and a skill's text is also
the best source of wording for a rule. So one search serves both purposes, in one of
two modes, read from the ask:

- **install**: the user wants something to run ("is there a skill for X", "find a skill
  that"). The answer is a skill or plugin to install.
- **adapt**: the user wants wording ("is there a prompt or rule for X", "how do others
  phrase this in CLAUDE.md", a rule or CLAUDE.md section about to be written, or a
  prompt for a topic that is not about coding). The answer is text to rewrite into the
  user's own rule, CLAUDE.md, AGENTS.md or prompt.

When the ask does not say, use install. A slash command is a skill: install mode.

## Query terms

Read `~/.claude/skills/discover-skills/references/search-steps.md`, section Query terms,
and write the terms down. The field terms here are the tool, format or platform's own
name, and the verb skill names use for the job (`pdf-extract`, `review`, `deploy`), or in
adapt mode the name rule files give the behaviour (`commit message conventions`,
`test-first`).

## Check what is already installed first

Before touching the network, run, for each term:

```
$AGENTS_SHARED/scripts/find-local-skills.zsh "<term>" "$PWD"
```

It prints one `state<TAB>name` line per installed skill whose text matches, and the text itself
is never printed. That matters: a skill in a group switched off for this folder in Skill Tree
(`not-enabled-here`) must not reach context just because it was searched for. **Never Read, cat
or grep the body of a skill whose state is not `active`.** Name it in the report and say it is
installed but off here.

- `active` — installed and live in this folder. If it covers the need, say so and stop.
- `not-enabled-here (group off)` — installed, but its group is off for this folder. That is the
  answer; do not look elsewhere. When the task in hand needs it, switch the group on yourself
  for this repo, without reading any of its skills first:
  `$AGENTS_SHARED/scripts/enable-skill-group.zsh <group> --reason "<what the task needs it for>"`
  run from the repo (writes the gitignored `.claude/settings.local.json`, as Skill Tree's switch
  does, and records why; it refuses where that file is committed). Then end the turn in
  text asking the user to type `/reload-plugins`, the only step that makes it live in the open
  session; never through AskUserQuestion, whose answer arrives before the command runs. Load the
  skill once its output is in the conversation. Otherwise report it and stop.
- `off-in-group`, `off (override)` — installed and switched off everywhere (or by a skill
  override). Same: report it and stop.
- `slash-only`, `name-only` — installed; Claude does not auto-invoke it, the user can type it.

Matching is on the whole text of each skill, so try a second, narrower word if the list is long
(more than ~15 lines) before deciding what covers the need.

In adapt mode, also grep the installed rules and instruction files. `~/.claude/rules` and
`~/.claude/commands` hold symlinks, which `grep -r` skips without `-S`:

```
grep -rilS "<term>" ~/.claude/rules ~/.claude/commands ./CLAUDE.md ./.claude 2>/dev/null | head
```

A rule that covers the topic is often named something else, so the contents are what is
grepped. If one already covers it, say so and stop. The rules in `~/.claude/rules` load
in every session, so a gap there is a real gap.

Only when nothing installed covers the need, continue to the public sources.

## Search through one helper agent

Follow the helper-agent section of `references/search-steps.md`: one `general-purpose`
agent on `sonnet`, effort medium, told to read the Sources and Evaluating candidates
sections below and run the rows of its mode. Its brief also holds the mode and, in adapt
mode, the installed rules the local check found (paths only, for the conflict check).
The one file write it may make is the prompts.csv download to the scratchpad. It returns
the candidates with the evaluation's findings for each and the coverage count.

## Sources

Query the rows of the mode in parallel, keeping `gh search code` to the pace noted below.
The core term goes to every row; the other terms go to claudemarketplaces.com, SkillsMP,
the GitHub topics rows, the prompts.csv grep and the Web row only; the `gh search code`
rows take the single term most likely to match. An install run stays at 18 requests or
fewer, an adapt run at 14, not counting greps of the saved prompts.csv. Directory sites
are searchable by URL pattern; for the rest use WebSearch.

| Source | Mode | How to query |
|--------|------|--------------|
| claudemarketplaces.com | install | WebFetch `https://claudemarketplaces.com/search?q=<query>` — server-rendered; returns a match count then `<skill-name> <owner>/<repo> <description>` lines across skills, MCP servers and marketplaces. The most structured single source. Fallback WebSearch `site:claudemarketplaces.com <query>` |
| SkillsMP | install | WebFetch `https://skillsmp.com/search?q=<query>` — also server-rendered — fallback WebSearch `site:skillsmp.com <query>` |
| skills.sh (Vercel) | install | WebSearch `site:skills.sh <query>` (client-rendered — a direct fetch returns a ~600-char shell regardless of query) |
| claudeskills.info | install | WebSearch `site:claudeskills.info <query>` (client-rendered, ~48 chars) |
| awesome-claude-skills | install | Several repos share this name; WebSearch `awesome-claude-skills <query>` and check the top hits rather than assuming one canonical repo. Doubles as a plain web search, so it surfaces directories not listed here |
| GitHub topics, skills | install | `gh search repos "<query>" --topic claude-skills --limit 10`, then again with `--topic agent-skills`. Highest-precision GitHub method — authors apply these deliberately |
| GitHub repos by keyword | install | `gh search repos "<query> claude skill" --limit 10` — the weakest source measured; returned zero for a query every other source answered well. Run it, but never conclude "nothing exists" from it |
| GitHub code, SKILL.md | both | `gh search code --filename SKILL.md "<query>" --limit 10` — matches skill bodies, so precision varies with how common the term is. In adapt mode the largest pool of agent instructions: about five times the CLAUDE.md hits on one probe, mined for wording rather than installed |
| Plugin marketplaces | install | `gh search code --filename marketplace.json "<query>" --limit 10` — many skills ship inside plugins, declared in `.claude-plugin/marketplace.json`. Consistently the better of the two code searches |
| Hacker News | both | WebFetch `https://hn.algolia.com/api/v1/search?query=<query>+claude+skill&tags=story` (adapt: `+claude+code+prompt`) — plain JSON, no key. Thin for common topics, decisive for niche ones, and the only source that carries *criticism*: open the comments on a high-point hit before recommending it. Use `tags=story`; the comment index is almost pure noise |
| anthropics/claude-plugins-official | install | `gh search code --repo anthropics/claude-plugins-official "<query>"`; catalog at `https://claude.com/plugins` |
| anthropics/claude-plugins-community | install | `gh search code --repo anthropics/claude-plugins-community "<query>"` — returned nothing usable on every probe; cheap to run, do not wait on it |
| anthropics/skills | install | `gh search code --repo anthropics/skills --filename SKILL.md "<query>"` (never pass an empty query — it silently returns nothing). Narrow by design: strong on document formats, empty on everything else |
| GitHub code, CLAUDE.md | adapt | `gh search code --filename CLAUDE.md "<query>" --limit 10` — real project instructions in use; the best source for how people actually phrase a rule |
| GitHub code, AGENTS.md | adapt | `gh search code --filename AGENTS.md "<query>" --limit 10` — the cross-agent convention; same yield profile as CLAUDE.md |
| GitHub code, rules | adapt | `gh search code "<query>" path:.claude/rules --limit 10` — rule files in the format the user keeps; a small pool |
| prompts.chat database | adapt | The largest open prompt collection (`f/prompts.chat`, about 3,300 prompts). The site is client-rendered and `gh search code` does not index the data, so fetch the dataset once: `gh api repos/f/prompts.chat/contents/prompts.csv -H "Accept: application/vnd.github.raw" > <scratchpad>/prompts.csv` (~12 MB), reuse the saved copy for every later query this session, and grep it. Mostly general-purpose prompts, the first place to look for a topic that is not about coding; judge fit for an agent before listing |
| Anthropic prompt library | adapt | WebSearch `site:docs.claude.com prompt-library <query>` — official example prompts for Claude; a fixed catalogue, so a miss is normal |
| GitHub repos, rule collections | adapt | `gh search repos "<query> cursorrules"` and `gh search repos "<query> claude rules" --limit 10` — finds curated collections (e.g. awesome-cursorrules) whose per-topic files can be read directly |
| GitHub topics, prompts | adapt | `gh search repos "<query>" --topic system-prompts --limit 10`, then `--topic prompt-engineering` — repos of system prompts and prompt collections that self-tagged |
| Web | adapt | WebSearch `<query> CLAUDE.md example` and `<query> AGENTS.md rules` — catches blog posts that print the full prompt |

Notes:
- `gh search code` is rate-limited to ~10 requests/minute. Each mode runs four or five code searches; if they start returning empty, that is the limit, not the absence of results.
- WebSearch honours `site:` loosely — expect a Wikipedia result or two in every directory search. Ignore rather than report them.
- Sources deliberately **not** in this table, having been tested and failed: `npm search` (returns libraries like `pdf-parse`, never skills), `claudeskills.cc` (a skill *generator* with a waitlist, not an index), and `gh search repos "awesome prompts <query>"` (zero repos on three of three probes, Dec 2026; the awesome-prompts lists that exist hold chat and image prompts).
- Install-row order reflects measured yield on a three-query bake-off (`pdf`, `kubernetes`, `godot`), nothing else; `scripts/probe-skill-sources.sh` re-runs it. Anthropic-published sources sit at the end because that is where their measured yield put them, and because this skill runs inside Anthropic tooling — listing them first would tilt results before any evidence is gathered. Three queries is a small and unrepresentative sample; treat the ordering as which source to read first when time is short, not as a verdict. Every candidate is judged by the criteria below, whoever published it.
- `--topic agent-skills` pulls large infrastructure repos that self-tagged (kubesphere, mirrord, dstack surfaced on a `kubernetes` probe). Star count is no help here — check that the repo actually ships a SKILL.md before treating it as a candidate.
- Publisher is not evidence of quality or safety. Anthropic states it does not control what a plugin contains and cannot verify that it works as intended, so appearing in an official or screened marketplace does not substitute for reading the skill.
- SkillsMP, claudemarketplaces, and claudeskills.info are automated GitHub scrapes, so the same skill surfaces repeatedly across them — relevant to dedup, not to quality.
- Anthropic's published system-prompt page is not in the table: it is a fixed document, not searchable by topic. Fetch it directly only when the user asks about Claude's own system prompt.
- Every hit ultimately points at a GitHub repo or a page. Resolve to the source and judge the actual file, not the listing. SKILL.md is often nested (`skills/<name>/`, `.claude/skills/`, `src/skills/`); find it with `gh api repos/<owner>/<repo>/git/trees/HEAD?recursive=1 --jq '.tree[].path' | grep -i skill`.

## Evaluating candidates

First resolve every hit to its source and collapse candidates that resolve to the same
repo or file — the directories scrape the same pool, so one skill often surfaces as
several hits. Evaluate each once.

For each remaining candidate, fetch the **whole** file (the full SKILL.md or prompt, not
a README line or the opening). A hit that could not be read in full goes in a separate
`Seen but not read:` line with the reason, never in the table. Then check:

1. **Does it do the asked thing** — not merely adjacent keywords
2. **Safety** — read what its instructions tell the agent to run; flag anything that executes remote code, phones home, disables permission checks, asks the agent to hide actions from the user, or has overly broad allowed-tools
3. **Freshness** — last commit date on the source repo; prompts written for older models often carry workarounds that now hurt
4. **install mode: self-contained** — flag skills that depend on external scripts, API keys, MCP servers, an installer or telemetry
5. **adapt mode: portable** — flag instructions tied to one project's paths, stack, or private tooling; say what would have to be rewritten
6. **adapt mode: conflict** — compare against the installed rules the local check found; flag any instruction that contradicts one

## Output

Written in the session from the helper's return, as the final text of the turn. A short
table of the best matches (max 5): name, kind (skill, plugin, rule, CLAUDE.md, system
prompt), source link (to the file, not just the repo), one-line what-it-does, caveats.
Order it by how many independent sources surfaced it, then by stars, then by last
commit — all three are already in hand from the searches above. A skill that three
directories and a GitHub topic all returned is a stronger signal than one with more stars
found once.

Then a one-line recommendation: best candidate, or "nothing good exists — worth writing"
if that's the truth. Do not pad with weak matches.

End every report — always, even when everything ran and the answer is obvious — with a
coverage line: the mode, how many of its rows in the Sources table you actually queried,
out of the number it currently has, and the name of each one you did not.

```
Sources (install): 12/13 · skipped: anthropics/claude-plugins-community
Sources (adapt): 10/10
```

Count the table rows rather than trusting the numbers in this example — rows get added.
The local-installed check is not one of them. Below the coverage line come the Terms and
`Next time:` lines, as `references/search-steps.md` describes.

The coverage line is unconditional on purpose. The earlier version fired only "if a source was skipped",
which requires noticing the condition before obeying it, and an observed run silently
skipped a source under exactly that wording. A line that is always present is one you can
check for. It matters most when the verdict is "nothing good exists" — a thin sweep of four
sources reads identically to a thorough thirteen unless the count says otherwise.

## Adopting a find

Do not install or save anything. If the user wants one adopted, they'll say so. Read the
full file from the source first by any route.

A skill, three targets, by commitment:

- **Into a group (default for a found skill):** `agents-shared/claude/skills/<group>/skills/<name>/` via the external-skill convention (`source.json` + `--establish-base`). The group can be switched off per project with `claude plugin disable <group>@skills-dir`, so an unproven skill sits at arm's reach rather than in every session.
- **Single session only:** no install — fetch the SKILL.md into scratchpad, read it, follow it.
- **Flat, always on:** `agents-shared/claude/skills/<name>/`, same convention, for a single skill wanted in every session.

Text found in adapt mode is reported, not written into `~/.claude/rules` or any CLAUDE.md.
When the user wants it adopted, adapt it rather than copying it verbatim.
