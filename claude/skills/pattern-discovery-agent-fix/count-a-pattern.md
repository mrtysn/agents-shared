# Count a pattern

Read when the question is how often, across sessions, or whether a tool would help. Its result feeds step 2 of SKILL.md.

**Run it out of the user's way.** The search and the reading (steps 2 to 4) go to one background agent, briefed with this
file's path, the kind and the user's words, and asked for counts, kinds and quotes. It reads the matches itself and
starts no agent. The session goes on with the user's work and relays the verdict.

The agent is `subagent_type: general-purpose`, `model: sonnet`, `effort: medium`, per
`$AGENTS_SHARED/docs/size-subagents-to-the-task.md`. It is not the read-only reviewer because it writes files: the
matches and its verdict on each (real or noise), in the scratchpad.

## 1. Say which kind of pattern

- **A repeated request**: their own prompts ("ask a fable subagent for their opinion").
  Counted in their prompts, steps 2 to 5 below.
- **A repeated agent failure**: something an agent did that they then corrected
  ("connection dropped, I had to say continue"). The evidence is in the
  assistant's text and the user's reaction after it. Get the candidates as step 3 of
  the `mine-chat-logs` skill describes (rows with the user's next message), sort them
  as step 3 below says, then read the turn before each (step 4).
  `scripts/find-listed-unasked-decisions.py` is a worked example.
- **A tone cue**: a marker the user says signals a mood ("messages with more than
  one question mark mean I was frustrated"). The marker is the whole search, so
  the question is what share of the matches carry the mood and what provoked it.
  Step 3 classifies tone; no keyword is ANDed in.
- **A tool or feature the user is weighing** ("see if such a feature would be
  helpful for me"): not a pattern yet. Hunt the moments it would have helped, such as an
  agent asking the user to click something and the user then asking where, and count
  those as a repeated failure. The verdict is adopt or not, and for adoption which fix
  makes agents reach for it.

## 2. Search

Write two or three regexes every instance would contain (alternation inside each,
patterns are ANDed). Take any keywords the user gave and use them first.

```bash
python3 "${AGENTS_SHARED:?run agents-shared/scripts/init-global.sh to set it}/scripts/find-repeated-user-prompts.py" \
  --days 30 --pattern 'REGEX' --pattern 'REGEX' --skip-prefix 'Reply with exactly'
```

It prints matches per week, per project, busiest days, and one 160-character line per
match. `--full` prints whole prompts and `--json` gives them as data.

State the window edge in the report: "transcripts begin <date>; nothing earlier is
visible". Get the date from
`python3 "$AGENTS_SHARED/scripts/extract-session-text.py" --all --window`.
Never claim a habit is older than the logs, and never say it is new.

For a repeated request, read what the work itself leaves behind before judging how often it
happens: the repo's first commit and history, dated inputs and outputs, an existing script for
the job. A habit done by hand or by script before agents shows there and in no transcript, and
the verdict weighs it with the count.

## 3. Clean the count

Match lines are too thin to judge. For more than about 30 matches, run `--json` and
read the full prompts about 30 at a time. Split real instances from lookups ("find the
chat where we set this up"), the current session's own prompts, pasted logs and test
harnesses. Then search once more with a looser pattern for phrasings of the same intent
and merge. Report the corrected count with its session count, never the raw one: pastes
and noise are subtracted before the number is stated.

A tone cue is classified the same way, one label per prompt (frustrated, calm question, numbered reply, paste).
A keyword filter alone is an estimate, and is called one.

## 4. Read the context

For about eight instances, read what came before the prompt. Draw them from every
group, at least two each, not only the group the pattern is suspected in, with
`extract-session-text.py <session-id> --kinds user,assistant --around <time> --context 6`
(`mine-chat-logs` step 5). Use the full session id (`ls ~/.claude/projects/*/<prefix>*.jsonl`).
Look for the trigger: a plan just written, an answer the user doubted, finished work, a mistake.

## 5. Group and explain

- Two to four kinds, by moment or purpose, each with a count and one verbatim prompt.
  Every kind gets a quote, the calm ones too; a share claimed without a quoted
  example is unsupported.
- The trend: matches per week from step 2 with the busiest days, and a rate per
  active day (days with at least one prompt of any kind), since a quiet day says
  nothing about the habit. Mark a partial week as partial. When the daily counts
  jump around, say "spiky, no readable trend" rather than "steady" or "rising".
- Why the user does it, in their own words where a prompt says it. Quote it, and say
  what the quote explains (the repetition, the punctuation, the failure).

## 6. Back to SKILL.md

Step 2 there finds the coverage. For step 3: a skill earns its place when the pattern repeats weekly or more, the
instances share a purpose, and the right response has steps worth fixing. It does not when each instance needs different
judgment. The verdict adds, before the cause: the corrected count, its sessions, the window edge, the trend, the kinds
with a quote each, and the command lines used. More than about 15 rows of it is a page from `/new-html-page` in the
notebook repo. A search script worth running again goes in `agents-shared/scripts/`.

The counted path ends like the other, with the one question of step 4. Only a verdict of no fix asks nothing.
