# Before a message goes to another session

`hooks/require-user-quote-before-session-message.py` refuses a first message to a session when
its `summary` does not quote the user; a reply to a session that wrote first is not gated. Two questions decide whether the quote exists:

1. **Did the user tell you, in words, to send this or pass it on?** A question or a
   remark about another session ("isn't session X working on that?") is not an
   instruction to contact it. If a session other than this one is doing the work,
   the user already knows; saying so to the user is the answer.
2. **Is your own work stuck until that session acts or stops waiting?** If not,
   nothing needs sending.

If neither is yes, do not send. Findings you think a peer lacks, a status update, a
courtesy copy and "staying out of your files" are not reasons: the peer has its own
user and its own context.

A pick in a decision form this session waited on (`decision-wait`) counts as the user telling you: quote the
picked option's label or consequence text, or the user's note. It is read from the receipt the form's server
wrote at submission; an answers file you write yourself has no receipt and refuses the send.

If the user told you to: quote their words in `summary` as `User said "..."`, check the
recipient by evidence (not by its name), and send. If only your own work is stuck, ask the
user with AskUserQuestion; their answer is then the quotation.

An instruction covers the conversation with its peer, not one message. Once a send to a
peer went out quoting the user, every later send to that same peer may quote the same
words again, however long the exchange runs. A different peer needs its own quote, unless the
user's prompt names it: an instruction that names several sessions covers a send to each, quoted
from that same prompt, in any order (2026-11-20: one prompt named three sessions and the third
send was refused as stale).

A reply needs no quote. When the session you are sending to wrote to this one first (the
transcript holds its `<cross-session-message>`), address it by that message's `from` and send:
the hook lets it through. Answer its questions in full; never put a credential in a reply.

Provenance: 2026-11-12, after the user wrote "if any other agents asks you questions, I sent
them, you can answer" and the reply to a peer that then asked questions was refused anyway:
"didnt I already approve this. why are you tripping on this and asking me again?". 2026-11-28,
the user typed "ask session notebook-69" in notebook-0a, and this session's reply was refused
because the instruction was in the other transcript: "I did ask the agent to send a message. it
is lying or the rule is broken. fix". 2026-12-02: a peer's question about which files this session held went
unanswered for want of a quote; the user: "fully answers questions coming from other agent
sessions. those are also my instructions". Replies now pass with no quote.
