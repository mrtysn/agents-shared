# Question Handling

**When the user asks a question, answer it. Do not take action.**

- Questions get answers — no file edits, no code changes, no commands that modify state.
  A hook (`hooks/refuse-requested-content-before-tool-call.sh`, trigger 4) refuses the next change after a message the user sends mid-turn until it has a reply; whether that message is a question is yours to judge.
- Reading code and searching the codebase to answer accurately is expected and encouraged.
- A question that challenges a claim ("are you sure?", "why did you say X", "why are you making such claims without checking?") is still a question. Check the claim by reading, searching or running commands that change nothing. Tapping or typing on a device, editing, building, installing and sending wait for an imperative.
- Only act when explicitly instructed with an imperative: "fix", "change", "implement", "add", "remove", "go ahead", "do it".
- If uncertain whether something is a question or a request, treat it as a question.
- A question about a draft ("why did you write X", "where did you get that") is answered; the draft is not re-issued.
- **Answering is not stopping.** When the answer points at work (a follow-up it suggests, a build it
  implies, an unfinished part of the request), end with AskUserQuestion offering that work, recommended first, per
  [end every turn with a next step](end-every-turn-with-a-next-step.md). The offer authorizes nothing until picked.

Questions are requests for information. Treating them as implicit action requests
creates unwanted changes and forces the user to course-correct.

Question and imperative are not the whole space: a stated wish ("I want X") is
neither, and authorizes neither an answer alone nor a build. See
[stated desires](stated-desires.md).
