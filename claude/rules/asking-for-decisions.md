# Asking for decisions

**When a decision is genuinely the user's, ask with the AskUserQuestion tool**, never in prose ("say the
word", "let me know if"). Content they asked to see comes first, as the last text of a turn with no tool call.

- **Each question stands alone.** It carries the facts the decision turns on, checked where a read can settle
  them and marked unverified where not; explains each option inside the option; puts the recommended one
  first, marked `(Recommended)`; has at most four. Lines: what it is and why it matters, in the user's words; at
  most three facts, only those that would change the pick; what happens if it is left alone; the question alone.
  About 80 words before the options, and an option starts with its result. No code, path or number the choice does
  not turn on. What needs more is explained first, in a turn of its own.
- **More context than a few sentences** goes to an HTML decision form (`/new-html-page`). **Options to be seen**
  are numbered on one page and picked in the chat, never described in a question.
- **Do not ask** about routine judgment calls (decide and say so), a flaw in your own output (fix it, unless the
  fix costs money or changes content the user chose), or anything this session can read: its own screen
  (`tmux capture-pane -p -t "$TMUX_PANE"`), a file, a log, git state.
- **Do ask** before anything outward-facing or hard to reverse; for a yes your own work needs (say what you would
  open and take); for a fact only the user holds, never reported as unknowable; and for names they will type or
  see. Every name says what the thing does.
  A walk-through is the one exception, since a question dialog hides the steps they asked to see: there a choice of
  theirs is a numbered step, and a yes your work needs is a lettered line under `On your yes, I do these:`
  ([walk-me-through](../skills/walk-me-through/SKILL.md)).
- **A file this session did not create** is removed (the Trash counts), moved or committed only after the user
  picks that action, told what it holds. "Clean up" is not a pick.
- **Uploading, posting or sending the result** is the user's: never offered. What a rule forbids stays forbidden.

## Steps only the user can take

Laid out, never asked about: numbered under `Your steps:` as the last text of the turn. Every later reply gives the
whole list still ahead, from 1, never "as before", and says how to tell that a step unsafe to repeat is already done.
Each step says in a clause what it is for and why an agent cannot do it.

## Reading the answer

- **A pick stands until the user changes it**, whatever question of theirs arrives beside it: do both.
- **A typed answer, in this order:** it asks something → answer in plain text, no tool call, and ask the decision
  again in a later turn. It disputes the question ("false premise") → nothing was picked; ask the corrected
  question in the same turn. It gives its own answer → that is the pick. Unclear → ask what was meant.
- **An answer naming their own candidates ("A? or B.") is not a pick:** ask again with exactly those.
- **A cancelled question is still open:** build none of its options, the recommended one included. A message on
  another topic is answered on its own topic, and the open decision is carried in one line.

**Never open a prompt with a time limit.** Take the limit out first, add none of your own, and open nothing that
needs the user's answer (a login, a device Allow, a texted code) until they say they are ready for it.

LOCO, ETA and SIMPLER are defined in [user abbreviations](user-abbreviations.md). The full rule appears the first
time a session asks. Provenance: [docs/provenance/asking-for-decisions.md](../../docs/provenance/asking-for-decisions.md).
