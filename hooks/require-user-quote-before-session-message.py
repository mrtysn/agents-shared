#!/usr/bin/env python3
# DESC: PreToolUse hook on SendMessage — refuses a first message to another session that cites no words the user typed
"""Refuse a first message to a peer session unless the call quotes the user; let replies through.

A message to another session lands in a context the user meant to keep, and cannot be
taken back (docs/on-demand/messages-between-sessions.md). Starting a conversation with a
session is the user's call: the call's `summary` (the one field the recipient never sees) must
contain a quotation, in double quotes, that appears in a prompt the user typed, or in an answer
they gave to an AskUserQuestion: the user's latest one, or any later than this session's previous
message to a peer. The user's latest prompt covers every send made before their next one, so one
instruction that names three sessions is three sends that each pass (2026-12-22). A question
or remark about a session ("isn't X working on that?") authorises nothing unless it is quoted as
the instruction it is not.

A decision form's answer counts too. Where this session owns an orchestrated run (`.private/run-active`
reading `session=<this id>`, found by walking up from the call's cwd, or the `run=` folder of
`~/.claude/run-markers/<session-id>`), the label, `what` and impact answers (or the older consequence) of each picked option (a topic's
`parts` included), and each typed note, in the run's `decisions/*.answers.json` are quotable, labels
resolved from the matching `*-spec.json`, only for answers submitted after this session started and
after the earlier of its previous send to a peer and the user's latest prompt. Nothing guards the file: an agent that wrote one could pass this gate
(2026-12-08, owner: "Yes, simple version, no guard"). A malformed answers file or spec in such a run, or
any error reading it, refuses the send. Another session's run counts for nothing.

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
20 turns??", 2026-10-28). The user's latest prompt (or latest AskUserQuestion answer) also covers
a send to every other peer made before their next prompt: one instruction to message three
sessions is three sends, each quoting it (2026-12-22, after the third send of such a fan-out was
refused and the user had to repeat the instruction). Once the user
types again, an older quote covers a new first send only where it named the recipient ("message the
other 3 sessions ... site-work-28 site-work-50 notebook-61", 2026-11-20): a prompt that holds the
quote and the recipient's name covers that recipient however many sends came between. The end of
the name counts as the name when it mixes letters and digits ("76e" for site-work-76e, 2026-12-22).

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
        # The harness prefixes the tag with "Another Claude session sent a message:".
        m = re.search(r"(?:\A|\n)\s*<cross-session-message\b([^>]*)>", it["text"] or "")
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
            "The quote is in the user's words, only older than the user's latest prompt, and this\n"
            "recipient has not written to this session. If the user's older prompt named this recipient,\n"
            "quote words from that same prompt: a prompt that holds the quote and the recipient's name\n"
            "covers it. Otherwise this is a first message the user has not asked for since: tell the user\n"
            "what you would send, in your reply, instead of sending it.\n"
            "Docs: docs/on-demand/messages-between-sessions.md and send-message-gate.md.",
            file=sys.stderr,
        )
        sys.exit(2)
    print(
        "BLOCKED: " + reason + "\n\n"
        "A first message to another session needs the user's own words behind it. Put them in the\n"
        "call's `summary` (the recipient never sees it) as a quotation from something the user typed,\n"
        "or answered in an AskUserQuestion, in their latest prompt or since your previous message to a peer:\n\n"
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


class Malformed(Exception):
    pass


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
    except (OSError, ValueError) as e:
        raise Malformed("%s cannot be read as JSON (%s)" % (path, e.__class__.__name__))


def run_folders(session, cwd):
    """State folders of orchestrated runs owned by `session`."""
    found = []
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
                found.extend(l[4:].strip() for l in fh if l.startswith("run=") and l[4:].strip())
        except OSError:
            pass
    return found


def option_texts(o):
    """What an option says on its form: label, `what`, and each impact answer both alone and as
    "point: answer". An older spec has one `impact` or `consequence` text instead."""
    texts = [o.get("label"), o.get("what"), o.get("consequence")]
    impact = o.get("impact")
    if isinstance(impact, dict):
        for touch, answer in impact.items():
            if isinstance(answer, str) and answer.strip():
                texts += [answer, "%s: %s" % (touch, answer)]
    else:
        texts.append(impact)
    return texts


def spec_options(spec, path):
    """{(question id, part id or None, option id): its quotable texts} from a spec."""
    out = {}
    if not isinstance(spec, dict) or not isinstance(spec.get("questions"), list):
        raise Malformed("%s has no questions list" % path)
    for q in spec["questions"]:
        if not isinstance(q, dict):
            raise Malformed("%s holds a question that is not an object" % path)
        units = [(None, q)] + [(p.get("id") if isinstance(p, dict) else None, p) for p in q.get("parts") or []]
        for pid, u in units:
            if not isinstance(u, dict) or not isinstance(u.get("options") or [], list):
                raise Malformed("%s holds a malformed question or part" % path)
            for o in u.get("options") or []:
                if not isinstance(o, dict) or not isinstance(o.get("id"), str):
                    raise Malformed("%s holds a malformed option" % path)
                out[(q.get("id"), pid, o["id"])] = option_texts(o)
    return out


def answer_texts(a, qid, pid, options, path):
    """Quotable texts of one answer object: its picked options and its note."""
    if not isinstance(a, dict):
        raise Malformed("%s holds an answer that is not an object" % path)
    out = []
    if a.get("skipped") is True:
        return out
    picked = []
    if a.get("choice") is not None:
        picked.append(a["choice"])
    if a.get("choices") is not None:
        if not isinstance(a["choices"], list):
            raise Malformed("%s holds a `choices` that is not a list" % path)
        picked.extend(a["choices"])
    for oid in picked:
        if not isinstance(oid, str):
            raise Malformed("%s holds a pick that is not an option id" % path)
        if oid == "other":
            continue
        if (qid, pid, oid) not in options:
            raise Malformed("%s picks %r, which its spec has no option for" % (path, oid))
        out.extend(norm(t) for t in options[(qid, pid, oid)] if isinstance(t, str) and t.strip())
    if a.get("text") is not None:
        if not isinstance(a["text"], str):
            raise Malformed("%s holds a note that is not text" % path)
        if a["text"].strip():
            out.append(norm(a["text"]))
    if a.get("parts") is not None:
        if not isinstance(a["parts"], dict):
            raise Malformed("%s holds `parts` that is not an object" % path)
        for sub, pa in a["parts"].items():
            out.extend(answer_texts(pa, qid, sub, options, path))
    return out


def form_answers(session, cwd, since):
    """Texts of picks and notes in this session's run answers submitted after `since`; raises Malformed."""
    said = []
    if since is None:
        return said
    for folder in run_folders(session, cwd):
        dec = os.path.join(folder, "decisions")
        try:
            names = sorted(n for n in os.listdir(dec) if n.endswith(".answers.json"))
        except OSError:
            continue
        for name in names:
            path = os.path.join(dec, name)
            ans = read_json(path)
            if not isinstance(ans, dict) or not isinstance(ans.get("answers"), dict):
                raise Malformed("%s has no `answers` object" % path)
            when = parse_time(ans.get("submitted"))
            if when is None:
                raise Malformed("%s has no readable `submitted` time" % path)
            if when <= since:
                continue
            stem = re.sub(r"(-form)?$", "", name[: -len(".answers.json")])
            specpath = os.path.join(dec, stem + "-spec.json")
            options = spec_options(read_json(specpath), specpath)
            for qid, a in ans["answers"].items():
                said.extend(answer_texts(a, qid, None, options, path))
    return said


def main():
    try:
        data = json.load(sys.stdin)
        tool_input = data.get("tool_input") or {}
        to = str(tool_input.get("to") or "")
        summary = str(tool_input.get("summary") or "")
        path = data.get("transcript_path") or ""
        session = str(data.get("session_id") or "")
        cwd = str(data.get("cwd") or "")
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

    # The user's latest prompt or answer covers every send before their next one: a fan-out from
    # one instruction to several peers passes for each, not only the first.
    latest = max((n for n, it in enumerate(rows) if is_typed_prompt(it) or is_reply_boundary(it)), default=-1)
    said, said_ever = [], []
    for n, it in enumerate(rows):
        if is_typed_prompt(it):
            words = [norm(it["text"])]
        elif is_reply_boundary(it):
            words = [norm(a) for a in answers(it["text"])]
        else:
            continue
        said_ever.extend(words)
        if n > last or n == latest:
            said.extend(words)

    # Answers of this session's own run: submitted after the session started and after the earlier of
    # its last send and the user's latest prompt.
    if not session:
        session = os.path.splitext(os.path.basename(path))[0]
    start = parse_time(rows[0].get("time")) if rows else None
    prev = None
    if last >= 0:
        prev = parse_time(rows[last].get("time")) or datetime.now(timezone.utc)
        if latest >= 0 and latest < last:
            prev = min(prev, parse_time(rows[latest].get("time")) or prev)
    try:
        # said_ever takes every answer since the session began, so a follow-up to the same peer passes.
        ever = form_answers(session, cwd, start)
        recent = form_answers(session, cwd, max(start, prev) if start and prev else start if last < 0 else None)
    except Malformed as e:
        refuse("a decision answers file of this session's run is malformed: %s." % e)
    said.extend(recent)
    said_ever.extend(ever)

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
    names = [name] if len(name) >= MIN_NAME and re.search(r"[\d_-]", name) else []
    # The user types the end of a name that Claude Code gave ("76e" for site-work-76e). Letters and
    # digits together only: "28" or "work" alone is in prompts for other reasons.
    short = name.rpartition("-")[2]
    if short != name and re.fullmatch(r"(?=.*\d)(?=.*[a-z])[a-z0-9]{3,}", short):
        names.append(short)
    if names:
        named = re.compile(r"(?<![\w-])(?:" + "|".join(map(re.escape, names)) + r")(?![\w-])")
        for q in quotes:
            if any(q in s and named.search(s) for s in said_ever):
                return
    stale = next((q for q in quotes if any(q in s for s in said_ever)), None)
    if stale:
        refuse("the quotation in `summary` is something the user said, but before their latest "
               "prompt.", stale=stale)
    refuse("no quotation in `summary` appears in the user's latest prompt or in anything the user "
           "typed or answered since your previous message to a peer (or since the session began).")

if __name__ == "__main__":
    main()
