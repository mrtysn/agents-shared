---
description: List every installed Claude Code skill and whether it is active in this folder, including skills in groups switched off for it in Skill Tree. Use when the user asks "what skills do I have", "show me all installed skills", "what is installed but off here", or invokes /list-installed-skills. To find a skill for one need use discover-skills.
context: fork
allowed-tools: Bash(*/find-local-skills.zsh:*)
argument-hint: [group name to expand]
---

# list-installed-skills

Give an overview of every installed skill and its state in this folder: **$ARGUMENTS**

Run once:

```
$AGENTS_SHARED/scripts/find-local-skills.zsh --all "$PWD"
```

It prints `state<TAB>name` lines and no skill text. That is the whole point: a skill switched off for this folder must not reach context, so **never Read, cat or grep the body of any skill** here. Names and states are all you have, and all the report needs.

## Report

One table, a row per group or standalone skill set, at most 3 short columns:

| Group | State here | Skills |
|---|---|---|

- A group (`name/skill` lines) is one row: its state, and its skill names comma-separated. A group whose state is `not-enabled-here (group off)` says "off here".
- After the table, for each group off here, one line addressed to the calling agent, never to the
  user: "For the calling agent: switch on a group the task needs yourself,
  `$AGENTS_SHARED/scripts/enable-skill-group.zsh <group> --reason \"<why>\"` from the repo, then end
  the turn in text asking the user to type `/reload-plugins`." The fork cannot run it (its only tool is the finder) and the user is
  never told to run it or to flip Skill Tree's switch.
- Standalone skills (lines with no `/`) go in one row, "no group", with their names. Mark `name-only` and `slash-only` ones inline.
- `off-in-group` and `off (override)` skills are listed under a single "switched off everywhere" row.

## When the arguments name a task

If `$ARGUMENTS` describes work to do (not just a group name), you are routing that task, so the
table alone is not the answer. After the table's script, for each of two or three terms the task
turns on (the tool, format or domain's own name: `color`, `svg`, `animation`, `accessibility`), run:

    $AGENTS_SHARED/scripts/find-local-skills.zsh "<term>" "$PWD"

It prints `state<TAB>name` lines only; never open a body. End the report with:

- **Load now:** the matches whose state is `active`, with the skill names exactly as listed, best fit first.
- **Off here:** each match whose group is off, as "For the calling agent: this task needs `<skill>`;
  switch on `<group>` yourself with `$AGENTS_SHARED/scripts/enable-skill-group.zsh <group> --reason \"<why>\"`,
  then end the turn in text asking the user to type `/reload-plugins`."
- **For the calling agent:** load the "Load now" skills with the Skill tool before starting the work,
  and name them in the brief of any subagent you spawn for it, since a subagent does not see this report.
- No match for a term: say "no installed skill matches <term>" and point to `discover-skills`.

If an argument names a group, expand only that group, one skill per line, still names only. End with one line of counts: active, off here, off everywhere.
