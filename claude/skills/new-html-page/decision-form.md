# Decision form: asking the user on a page

For decisions that turn on more context than AskUserQuestion holds.

## 1. Decide what is asked

**At most seven choices and 3,000 words. The scaffold does not check this: count both before serving (section 3).**
Each form the user called too long was over one of these. Before writing a question, ask what would change if the
answer were different, and whether only the user can give it. If nothing would change, or the files, the plan or
their earlier messages settle it, take the recommended answer and list it in one reading section, "Settled without
you", one line each. More than seven that survive: the ones the next step waits on go first, others fill the form to
seven, and the rest go on a later form.
Only a request for everything on one form (/open-decisions-form is one) lifts the limit and this filter.

- **"Do it / Not yet" and "Keep / Change" are not questions:** one answer is real and the other says nothing. Show the
  thing as reading; the user objects in a note.
- **Several questions on one subject are one topic with `parts`**, each a short plain question with its own options.
- **What the user only reads is a reading section** (`"reading": true`), never a question without options. A question
  without options is only for a value they must type.

## 2. Write the spec

JSON, in the repo the decision is about or the notebook, never the scratchpad. Every field and an example are in the
docstring of `project_lifecycle/decision.py`, in the folder that `readlink -f "$(command -v project-lifecycle)"`
leads to; read it once. The scaffold refuses a missing or empty field and says what belongs there. What it cannot
check:

- **The first screen is enough to pick from**: `heading`, `summary` (the choice in plain words), `decides`, `why`, the
  options. `context_html` is where the reader checks them.
- **`touches` names what changes now and later** (who sees something different, a total that reads it, work that waits,
  what undoing costs), traced from the code or the plan. An answer nobody traced says it was not checked. Each answer
  states the result: "see a new price within the hour", not "better" or "the change is made".
- **`multi: true`** when the user could want two; `false` only when one must win. `"checked": true` only where
  unticking is the task, and the question says so.
- **A scale carries its rank in every label** ("4 of 4 · Decisive"): the recommended option is listed first.
- **A code change is an approach and evidence**, never the whole diff: `diffs`, `approach`, `evidence`, in
  `project_lifecycle/evidence.py`.
- **Write each question from the files and the user's own messages, never from a session summary or an earlier spec.** A
  question about text quotes it, says where it sits and who wrote it, shows a screenshot, and quotes what the user
  already said. Check a fact the question rests on before asking.

## 3. Scaffold, count and look

    project-lifecycle page-new --mode decision-form --spec <SPEC>.json --title "<what is decided>" \
      --repo <repo> --session <this session's id> --out <FORM>.html
    jq '[.questions[] | select(.reading | not) | (.parts // [.]) | length] | add' <SPEC>.json   # choices: 7 at most
    jq -r 'del(.diffs) | .. | strings' <SPEC>.json | sed 's/<[^>]*>/ /g' | wc -w                # words: 3000 at most
    project-lifecycle page-check <FORM>.html --shots DIR

In the foreground, before serving. Read the PNGs. To change anything, fix the spec, delete the form you just made
(`page-new` never overwrites one) and scaffold again.

## 4. Serve and wait

    project-lifecycle decision-wait <FORM>.html --json

As a background command. Hand over the address it prints first (`serving … at http://127.0.0.1:<port>/`), as the one
that submits, then the form's absolute path, as a copy that cannot submit. Then stop.

**Once the address is handed over, the form is the user's.** Never stop `decision-wait`, and never delete, move or
re-scaffold the form or its `.draft.json`: they may be typing in it. Ask before any change; on a yes, rewrite the HTML
in place and tell them to reload.

## 5. Read the answers

From its output or `<FORM>.answers.json`; the shapes are in `decision.py`. A note beside a pick is read with it; a
note with no pick is not a pick. Act on them as on AskUserQuestion answers. A rerun prints answers already given;
`--revise` reopens the form. JSON the user pastes from a form opened from disk goes into `<FORM>.answers.json`.
