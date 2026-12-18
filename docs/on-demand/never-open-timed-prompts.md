# Never open a prompt with a time limit

**This command logs in or opens a dialog, so the user has to answer something. Before it runs:**

1. **Has the user said they are ready for this prompt?** "Done" or "saved" about an earlier step is
   not that. If not, do everything else first, then end the turn with the steps under `Your steps:`,
   the first being to say they are ready.
2. **Does it give up after a while?** Read the tool's help and code for its limit and take it out: a
   flag, a setting, or an edit to a local copy. Add no limit of your own: no `giving up after N`,
   no `--timeout`, and no foreground command, whose own timeout kills the prompt. Run it in the
   background.
3. **Does the other side enforce the limit** (a texted code, a device code that expires)? It cannot
   be taken out, so nothing is opened or sent before the user's word.

Never offer the user a timed prompt with a warning about its limit. A login that needs no answer
from the user (a stored token, a service account) is not covered: run it again and it goes through.

## Provenance

Dec 18 2026: an agent opened an app's approval window right after the user reported saving an earlier
settings page. The tool gave up after two minutes, the command after three, and the user was busy.
The agent then offered the same two-minute window again, though the limit was a number in the tool's
own local code. The rule against timers had been loaded at launch and did not mention limits built
into a tool; nothing repeated it at the login command.
