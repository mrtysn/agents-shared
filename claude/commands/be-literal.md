---
description: Answer the question typed with this command, exactly as asked, and change nothing it does not order. Runs when the user types /be-literal, anywhere in a message, or tells the agent to answer literally; never on the agent's own initiative.
argument-hint: [the question]
---

This is a question. Answer it as asked. (Empty: the user's last question, which your reply missed.)

$ARGUMENTS

- Line 1 answers exactly it: yes, no, the value, the cause, or "I don't know" and what would settle it. Several
  questions: each, in order.
- "Why" asks for the cause; for something you did, what in your context led to it. "Why don't you do X" asks what stops
  you: say it, and do not start X.
- Then only what they need to use the answer, in the question's own words. About 100 words in all.
- Change nothing, unless the message also holds an instruction: carry it out first. The final reply opens with the answer.
- That reply is the last text of the turn, also when a report arrives meanwhile. The state of other work is no answer.
