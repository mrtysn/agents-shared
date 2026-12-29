# Provenance: The shape of an answer

Why [the rule](../../claude/rules/answer-shape.md) exists.

All three come from one session: a question about Android share-sheet ordering
whose real answer was "long-press → Pin; the contact
row cannot be turned off". It took a two-column table, four numbered remedies, two
of them retracted the following turn, three rounds of pushback, and finally a
"SIMPLER" that deleted the only forward-looking idea in the message.

The fourth, *verify before excluding*, came on 2026-11-12 while pricing earbuds across
Turkish shops. A music shop was written off as selling no earbuds after one search for
AirPods and a read of a page that had not finished loading. Its menu had a consumer
headphone category, and it stocked two of the Marshall models being priced. The user:
"zuhal sells a lot of goodies. learn to read it!!!" A
pattern-discovery run found no earlier instance in the logs from 2026-09-11 on, and no
rule covered a claim that a source lacks something. The fix is that paragraph, plus a
line in the search-turkish-shops skill.

## Say what it means for the reader, and say-it-simpler (2026-12-29)

The new section of the rule asks of the first answer what the rewrite was asked for.
[say-it-simpler](../../claude/skills/say-it-simpler/SKILL.md) was read from two Macs' transcripts, where the reader
asked for a simpler or higher-level answer about twice a day: the rewrites they accepted gave the answer first and then
a short plain map; the ones that drew another ask kept the first reply's outline, answered a question they had not
asked, or used a code name in place of their own word. A later read: 38 asks by the command in ten days, 5 of 42 asked
again at once, 3 real misses, all on the first day.

SIMPLER changed meaning the same day, from "plainer words, every piece of information kept" to "one level higher,
everything you act on kept": the row had been written after a rewrite deleted the only forward-looking idea of a
message, which the new wording still keeps, and no later complaint about a rewrite asked for a dropped mechanism back.
