# Before a message goes to another session

`hooks/require-user-quote-before-session-message.py` refuses the call when its `summary` does
not quote the user. Two questions decide whether the quote exists:

1. **Did the user tell you, in words, to send this or pass it on?** A question or a
   remark about another session ("isn't session X working on that?") is not an
   instruction to contact it. If a session other than this one is doing the work,
   the user already knows; saying so to the user is the answer.
2. **Is your own work stuck until that session acts or stops waiting?** If not,
   nothing needs sending.

If neither is yes, do not send. Findings you think a peer lacks, a status update, a
courtesy copy and "staying out of your files" are not reasons: the peer has its own
user and its own context.

If the user told you to: quote their words in `summary` as `User said "..."`, check the
recipient by evidence (not by its name), and send. If only your own work is stuck, ask the
user with AskUserQuestion; their answer is then the quotation.

An instruction covers the conversation with its peer, not one message. Once a send to a
peer went out quoting the user, every later send to that same peer may quote the same
words again, however long the exchange runs. A different peer needs its own quote, unless the
user's prompt names it: an instruction that names several sessions covers a send to each, quoted
from that same prompt, in any order (2026-11-20: one prompt named three sessions and the third
send was refused as stale).

A standing grant reaches further. When the user hands coordination to the
sessions for good ("you guys collaborate among each other", "no need to ask me"), every
further send to a peer this session has already messaged may quote it as
`User said (standing) "…"`, whenever in the session the user typed it. A peer never messaged
before needs a fresh quote first, and an ordinary instruction cannot be marked standing: the
quote has to say so in its own words.

A reply to a peer that messaged this session first needs no earlier send. The peer's own
`<cross-session-message>` identifies it (its `from` address or `from-name`), and a standing quote
that grants answering ("you can answer", "you can reply", "answer them", "reply to them") covers
that reply, marked `(standing)` or not, however old the quote is. If the hook refuses a quote the
user did say, it tells you to mark it `User said (standing) "..."`; do not ask the user again.

A reply to a peer that messaged first also passes when the session that wrote asked on the
user's word: the quote in `summary` is a prompt the user typed in that sender's own
transcript, and that prompt names this session ("ask session notebook-69"). The hook finds
the sender from the inbound `from="uds:/tmp/cc-socks/<pid>.sock"` through
`~/.claude/sessions/<pid>.json`, and reads the user's words there; the peer's account of
them counts for nothing.

    summary: User said (in notebook-0a) "ask session notebook-69"

Provenance: 2026-11-12, after the user wrote "if any other agents asks you questions, I sent
them, you can answer" and the reply to a peer that then asked questions was refused anyway:
"didnt I already approve this. why are you tripping on this and asking me again?". 2026-11-28,
the user typed "ask session notebook-69" in notebook-0a, and this session's reply was refused
because the instruction was in the other transcript: "I did ask the agent to send a message. it
is lying or the rule is broken. fix".
