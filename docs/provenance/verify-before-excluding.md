# Provenance: Verify before writing "not found"

Why [the trigger](../on-demand/verify-before-excluding.md) exists, on top of the "Verify before
excluding" section of [answer-shape](../../claude/rules/answer-shape.md).

A search of 60 days of transcripts (visible from 2026-09-11) found the same failure in six sessions,
eight corrections: an agent wrote that a shop had no price, a studio could not be identified, or a
brand had no site after one failed probe, and the user pointed at the browser or the first search
result that had the answer.

Dec 19 2026, notebook: a vendor page recorded "no official site found" for a brand after one
gateway 403 and one web search, and left four more vendors "unconfirmed" after gateway 502s without
trying the user's Chrome. The verdict was never written as a prose claim: it was a string in a
generator script's data, so the launch-time rule did not fire at the moment of writing. The traffic
rule covered 403 and 429 but not the gateway's own 502 and 503 backoff, and its advice to wait
named no next route.

Dec 31 2026: the trigger is a note, no longer a refusal. The words it matches also stand in quoted
text, code and pages about something else: of its 15 refusals in 45 days, 14 were such writes and one was a line in a
shopping note, and each cost the whole file (up to 20,000 characters) a second time. A file can be
corrected after the note arrives.
