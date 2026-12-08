#!/usr/bin/env python3
# DESC: PreToolUse hook on SendMessage — refuses a first message to another session that cites no words the user typed
"""Refuse a first message to a peer session unless the call quotes the user; let replies through.

A message to another session lands in a context the user meant to keep, and cannot be
taken back (docs/on-demand/messages-between-sessions.md). Starting a conversation with a
session is the user's call: the call's `summary` (the one field the recipient never sees) must
contain a quotation, in double quotes, that appears in a prompt the user typed, or in an answer
they gave to an AskUserQuestion, later than this session's previous message to a peer. A question
or remark about a session ("isn't X working on that?") authorises nothing unless it is quoted as
the instruction it is not.

A form answer counts too. Where this session runs an orchestrated run (`.private/run-active` naming
this session, or a project run's folder named by `~/.claude/run-markers/<session-id>`), the run's
`decisions/*.answers.json` files are the user's answers: the label and consequence text of a picked option,
and any typed note, are quotable, only when the answer was submitted after this session's previous send
(2026-12-08, owner: "The gate also reads decisions/*.answers.json of an active run, so a form pick
authorizes the send it names."). Another session's run, an unreadable file or a missing spec counts for nothing.

A reply is not gated. When the transcript holds a `<cross-session-message>` from the recipient
(its `from` address or `from-name`), the send passes with no quote: the peer opened the exchange,
and the user counts its questions as their own ("fully answers questions coming from other agent
sessions. those are also my instructions", 2026-12-02, after a peer asking which files this session
held was refused an answer). The risk in session messaging is a session that read untrusted
content and was injected, or an agent misreporting what the user said, passing that on as the
user's word. A reply only returns information to the session that asked; what keeps the receiver
safe is how it treats an inbound request (the rule: consequential asks are checked in the sender's
transcript), and a reply never carries credentials. Six exceptions for replies were added here
one complaint at a time between 2026-10-27 and 2026-11-29 (standing grants, quotes in the sender's
transcript); this replaces them.

An instruction covers the conversation with the peer it was first quoted to, not one message:
a later send to that same peer may quote the same words again ("what if the convo needs to take
20 turns??", 2026-10-28). Another peer needs a fresh quote, unless the quoted prompt names it: one
instruction naming three sessions ("message the other 3 sessions ... site-work-28 site-work-50
notebook-61") is three sends (2026-11-20). A prompt that holds the quote and the recipient's name
covers that recipient however many sends came between.

  summary: User said "let that session know of what they are causing"

It checks provenance, not intent: any quoted user words pass. What it removes is the first
send with no user words behind it, and it leaves a grep-able claim on every such send.

Not gated: a send to `main`; a send to a sub-agent this session spawned (matched by the
agentId in its spawn result, or the name it was given), which is no other session. A sub-agent
has no typed prompts, so its send to anyone else is refused: it hands back to `main`.

The user's text is read through scripts/transcript_items.py (is_typed_prompt, is_reply_boundary),
never parsed here. Fails closed on input or a transcript it cannot read.
"""

import json
import os
import re
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
from transcript_items import is_reply_boundary, is_typed_prompt, items  # noqa: E402

MIN_QUOTE = 8
MIN_NAME = 4  # a recipient name shorter than this is too easily part of the prompt by accident


def norm(s):
    return " ".join(s.lower().split())


def inbound_peers(rows):
    """The `from` address and `from-name` of every peer message the transcript holds."""
    peers = set()
    for it in rows:
        if it["group"] != "user":
            continue
        m = re.match(r"\s*<cross-session-message\b([^>]*)>", it["text"] or "")
        if not m:
            continue
        for attr in ("from", "from-name"):
            a = re.search(r"(?<![\w-])" + attr + r"=(?:\"([^\"]*)\"|(\S+))", m.group(1))
            if a and (a.group(1) or a.group(2)):
                peers.add(a.group(1) or a.group(2))
    return peers


def refuse(reason, stale=None):
    if stale:
        print(
            "BLOCKED: " + reason + "\n\n"
            "The quote is in the user's words, only older than your last send to a peer, and this\n"
            "recipient has not written to this session. If the user's prompt named this recipient, quote\n"
            "words from that same prompt: a prompt that holds the quote and the recipient's name covers\n"
            "it. Otherwise this is a first message the user has not asked for: tell the user what you\n"
            "would send, in your reply, instead of sending it.\n"
            "Docs: docs/on-demand/messages-between-sessions.md and send-message-gate.md.",
            file=sys.stderr,
        )
        sys.exit(2)
    print(
        "BLOCKED: " + reason + "\n\n"
        "A first message to another session needs the user's own words behind it. Put them in the\n"
        "call's `summary` (the recipient never sees it) as a quotation from something the user typed,\n"
        "or answered in an AskUserQuestion, after your previous message to a peer:\n\n"
        '    summary: User said "<their words>"\n\n'
        "A reply to a session that wrote to this one first needs no quote: address it by that\n"
        "message's `from` attribute. The quote that opened a conversation with a peer covers every\n"
        "later send to that same peer: quote it again.\n"
        "A question or remark about a session is not an instruction to message it. If the user has not\n"
        "told you to send this, do not send it; tell the user what you found, in your reply. A send\n"
        "your own work is stuck on, with no instruction, is asked of the user with AskUserQuestion.\n"
        "Docs: docs/on-demand/messages-between-sessions.md and send-message-gate.md.",
        file=sys.stderr,
    )
    sys.exit(2)


def answers(text):
    """The user's part of an AskUserQuestion result: what follows each `"="`, not the question."""
    return [p.split('"', 1)[0] for p in text.split('"="')[1:]] or [text]


def parse_time(t):
    try:
        d = datetime.fromisoformat(str(t).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def read_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def run_folders(session, cwds):
    """State folders of orchestrated runs owned by `session`: a repo run's `.private`, a project run's folder."""
    found = []
    for cwd in cwds:
        d = os.path.abspath(cwd) if cwd else ""
        while d and d != os.path.dirname(d):
            try:
                with open(os.path.join(d, ".private", "run-active"), encoding="utf-8") as fh:
                    if fh.readline().strip() == "session=" + session:
                        found.append(os.path.join(d, ".private"))
            except OSError:
                pass
            d = os.path.dirname(d)
    if re.fullmatch(r"[\w-]+", session or ""):
        try:
            with open(os.path.join(os.path.expanduser("~"), ".claude", "run-markers", session), encoding="utf-8") as fh:
                for line in fh:
                    if line.startswith("run="):
                        found.append(line[4:].strip())
        except OSError:
            pass
    return found


def form_answers(session, cwds, since):
    """Texts of picked options and typed notes in answers files submitted after `since` (None: any time)."""
    said = []
    for folder in run_folders(session, cwds):
        dec = os.path.join(folder, "decisions")
        try:
            names = sorted(n for n in os.listdir(dec) if n.endswith(".answers.json"))
        except OSError:
            continue
        for name in names:
            ans = read_json(os.path.join(dec, name))
            if not isinstance(ans, dict) or not isinstance(ans.get("answers"), dict):
                continue
            when = parse_time(ans.get("submitted"))
            if when is None or (since is not None and when <= since):
                continue
            stem = str(ans.get("form") or name[: -len(".answers.json")])
            stem = re.sub(r"(-form)?(\.html)?$", "", stem)
            spec = read_json(os.path.join(dec, stem + "-spec.json")) or {}
            options = {}
            for q in spec.get("questions") or []:
                if isinstance(q, dict):
                    for o in q.get("options") or []:
                        if isinstance(o, dict):
                            options[(q.get("id"), o.get("id"))] = [o.get("label"), o.get("consequence")]
            for qid, a in ans["answers"].items():
                if not isinstance(a, dict):
                    continue
                picked = ([a["choice"]] if a.get("choice") else []) + list(a.get("choices") or [])
                for oid in picked:
                    said.extend(norm(t) for t in options.get((qid, oid), []) if isinstance(t, str) and t)
                for k, v in a.items():
                    if k not in ("choice", "choices") and isinstance(v, str) and v.strip():
                        said.append(norm(v))
    return said


def main():
    try:
        data = json.load(sys.stdin)
        tool_input = data.get("tool_input") or {}
        to = str(tool_input.get("to") or "")
        summary = str(tool_input.get("summary") or "")
        path = data.get("transcript_path") or ""
        session = str(data.get("session_id") or "")
    except (ValueError, AttributeError):
        refuse("the hook could not read its input.")

    if data.get("tool_name") != "SendMessage" or to == "main":
        return
    if data.get("agent_id"):
        refuse("a sub-agent does not message other sessions; hand back to `main`.")
    if not path or not os.path.isfile(path):
        refuse("the hook cannot read this session's transcript (%r): no file exists there.\n"
               "Claude Code saves no transcript for a session it takes for another session's child, which\n"
               "it does when the session starts with CLAUDE_CODE_CHILD_SESSION=1 inherited, as from a terminal\n"
               "an agent reopened with a plain `open` (the startup banner then says \"Transcript saving is\n"
               "off\"). Without the transcript this hook can tell neither the user's words nor this session's\n"
               "own sub-agents, so every send from this session is refused. Tell the user the message could\n"
               "not be sent and why; a session started with clo from a fresh terminal saves its transcript."
               % path)

    try:
        rows = list(items(path, want={"user", "agents"}))
    except OSError:
        refuse("the hook cannot read this session's transcript.")

    own = set()  # agent ids and names of sub-agents this session spawned
    results = {}  # tool_use_id -> result text
    for it in rows:
        if it["group"] != "agents":
            continue
        if it["label"].startswith("RESULT"):
            results[it.get("tool_use_id")] = it["text"]
            m = re.search(r"agentId: (\S+)", it["text"])
            if m:
                own.add(m.group(1))
        elif it["label"] == "AGENT-SPAWN" and (it.get("input") or {}).get("name"):
            own.add(it["input"]["name"])
    if to in own:
        return

    # A reply to a peer that wrote to this session first passes with no quote.
    if to in inbound_peers(rows):
        return

    # Messages to peers that went out: sent (the result is not a refusing hook's), not to a sub-agent.
    last, sent = -1, []
    for n, it in enumerate(rows):
        if it["label"] != "SENDMSG":
            continue
        res = results.get(it.get("tool_use_id"))
        inp = it.get("input") or {}
        target = inp.get("to")
        if res is None or res.lstrip().startswith("PreToolUse:") or target in own or target == "main":
            continue
        last = n
        sent.append((target, norm(str(inp.get("summary") or ""))))

    said, said_ever = [], []
    for n, it in enumerate(rows):
        if is_typed_prompt(it):
            words = [norm(it["text"])]
        elif is_reply_boundary(it):
            words = [norm(a) for a in answers(it["text"])]
        else:
            continue
        said_ever.extend(words)
        if n > last:
            said.extend(words)

    if not session:
        session = os.path.splitext(os.path.basename(path))[0]
    since = None
    if last >= 0:
        since = parse_time(rows[last].get("time"))
        if since is None:
            since = datetime.now(timezone.utc)  # an undated previous send: no older answer can count
    cwds = {data.get("cwd") or ""} | {it.get("cwd") or "" for it in rows[:50]}
    said.extend(form_answers(session, sorted(c for c in cwds if c), since))

    quotes = [norm(q) for q in re.findall(r'"([^"]+)"', summary)]
    quotes = [q for q in quotes if len(q) >= MIN_QUOTE]
    if not quotes:
        refuse("the call's `summary` has no quotation of the user (found %r)." % summary[:80])
    if any(q in s for q in quotes for s in said):
        return
    # An instruction to message a peer covers the conversation with that peer, not one message.
    for q in quotes:
        if any(q in s for s in said_ever) and any(t == to and q in sm for t, sm in sent):
            return
    # An instruction that names several peers covers each peer it names, whatever was sent since.
    name = norm(re.sub(r"\s*\[[0-9a-f]+\]\s*$", "", to))
    # A name that is a plain word ("other", "peer") is in prompts by accident; one with a digit,
    # hyphen or underscore (site-work-28) is there because the user named the session.
    if len(name) >= MIN_NAME and re.search(r"[\d_-]", name):
        named = re.compile(r"(?<![\w-])" + re.escape(name) + r"(?![\w-])")
        for q in quotes:
            if any(q in s and named.search(s) for s in said_ever):
                return
    stale = next((q for q in quotes if any(q in s for s in said_ever)), None)
    if stale:
        refuse("the quotation in `summary` is something the user said, but before your previous "
               "message to a peer.", stale=stale)
    refuse("no quotation in `summary` appears in anything the user typed or answered since your "
           "previous message to a peer (or since the session began).")

if __name__ == "__main__":
    main()
