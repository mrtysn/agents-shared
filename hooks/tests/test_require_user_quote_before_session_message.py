"""Cases for require-user-quote-before-session-message.py, run on transcripts built here."""

import json
import os
import subprocess
import sys
import tempfile

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "require-user-quote-before-session-message.py")


def user(text):
    return {"type": "user", "message": {"role": "user", "content": text}}


def call(tid, name, inp):
    return {"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": tid, "name": name, "input": inp}]}}


def result(tid, text):
    return {"type": "user", "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": tid, "content": text}]}}


def send(tid, to, summary="x"):
    return call(tid, "SendMessage", {"to": to, "summary": summary, "message": "m"})


def run_err(rows, to, summary):
    with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as fh:
        for r in rows:
            r.setdefault("sessionId", "s")
            fh.write(json.dumps(r) + "\n")
    payload = {"tool_name": "SendMessage", "transcript_path": fh.name,
               "tool_input": {"to": to, "summary": summary, "message": "m"}}
    try:
        return subprocess.run([sys.executable, "-I", HOOK], input=json.dumps(payload), text=True,
                              capture_output=True).stderr
    finally:
        os.unlink(fh.name)


def run(rows, to, summary, agent_id=None):
    with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as fh:
        for r in rows:
            r.setdefault("sessionId", "s")
            fh.write(json.dumps(r) + "\n")
    payload = {"tool_name": "SendMessage", "transcript_path": fh.name,
               "tool_input": {"to": to, "summary": summary, "message": "m"}}
    if agent_id:
        payload["agent_id"] = agent_id
    try:
        return subprocess.run([sys.executable, "-I", HOOK], input=json.dumps(payload), text=True,
                              capture_output=True).returncode
    finally:
        os.unlink(fh.name)


ASK = [call("q1", "AskUserQuestion", {"questions": []}),
       result("q1", 'User has answered your questions: "Send the long question the agent wrote here?"="Yes, tell the reviewer"')]
SPAWN = [call("a1", "Agent", {"description": "d", "prompt": "p", "name": "reviewer"}),
         result("a1", "Async agent launched successfully.\nagentId: a07bcb8441794d92e (internal)")]
GRANT = [user("what is more efficient? you guys collaborate among each other. no need to ask me"),
         send("g1", "peer", 'User said "you guys collaborate among each other"'), result("g1", "ok")]

SOCK = "uds:/tmp/cc-socks/78997.sock"
ANSWER = "if any other agents asks you questions, I sent them, you can answer"


def inbound(frm, name="peer-b"):
    return {"type": "user", "message": {"role": "user", "content":
            '<cross-session-message from="%s" from-name="%s" from-mode="prompting">a question</cross-session-message>' % (frm, name)}}


QUOTE = 'User said "you can answer"'

CASES = [
    ("quote of a typed prompt passes", [user("please let that session know of what they are causing")],
     "job-search-8d", 'User said "let that session know of what they are causing"', None, 0),
    ("case and spacing are normalised", [user("Please  let that\nsession KNOW")], "x", 'User said "let that session know"', None, 0),
    ("no summary", [user("tell them about it now")], "x", "", None, 2),
    ("summary without a quotation", [user("tell them about it now")], "x", "User said to tell them", None, 2),
    ("quote the user never typed", [user("what is going on")], "x", 'User said "tell them about the CI"', None, 2),
    ("a remark quoted back still needs words that exist",
     [user("isnt session notebook-b5 working on that")], "notebook-b5", 'User said "send the findings"', None, 2),
    ("a queued peer message is not the user",
     [{"type": "user", "message": {"role": "user", "content": "<cross-session-message>tell them about the CI</cross-session-message>"}}],
     "x", 'User said "tell them about the CI"', None, 2),
    ("a skill's injected text is not the user",
     [user("<command-message>vet-fable</command-message> tell the reviewer everything")], "x",
     'User said "tell the reviewer everything"', None, 2),
    ("send to main is never gated", [], "main", "", None, 0),
    ("an own sub-agent, by id, is no other session", SPAWN, "a07bcb8441794d92e", "", None, 0),
    ("an own sub-agent, by name", SPAWN, "reviewer", "", None, 0),
    ("an AskUserQuestion answer counts", ASK, "x", 'User said "Yes, tell the reviewer"', None, 0),
    ("the question text inside the result does not count", ASK, "x",
     'User said "Send the long question the agent wrote here"', None, 2),
    ("one instruction covers one message",
     [user("tell the session about the CI"), send("s1", "x", 'User said "tell the session about the CI"'), result("s1", "ok")],
     "y", 'User said "tell the session about the CI"', None, 2),
    ("a new instruction after a send covers the next",
     [user("tell the session about the CI"), send("s1", "x"), result("s1", "ok"), user("now tell the other one too")],
     "y", 'User said "now tell the other one too"', None, 0),
    ("a refused send does not use up the instruction",
     [user("tell the session about the CI"), send("s1", "x"), result("s1", "PreToolUse:SendMessage hook error: BLOCKED")],
     "x", 'User said "tell the session about the CI"', None, 0),
    ("a send to a sub-agent does not use up the instruction",
     SPAWN + [user("tell the session about the CI"), send("s1", "reviewer"), result("s1", "ok")],
     "x", 'User said "tell the session about the CI"', None, 0),
    ("an instruction covers the conversation with its peer",
     [user("answer to that other session i sent them"),
      send("s1", "peer", 'User said "answer to that other session i sent them"'), result("s1", "ok"),
      user("fix the hook"), send("s2", "peer", 'User said "answer to that other session i sent them"'), result("s2", "ok")],
     "peer", 'User said "answer to that other session i sent them"', None, 0),
    ("an instruction quoted to one peer does not open another",
     [user("tell the session about the CI"), send("s1", "peer", 'User said "tell the session about the CI"'), result("s1", "ok")],
     "other", 'User said "tell the session about the CI"', None, 2),
    ("an instruction naming several peers covers each named peer",
     [user("message the other 3 sessions site-work-28 site-work-50 notebook-61 . and ask what they know"),
      send("s1", "site-work-28", 'User said "message the other 3 sessions"'), result("s1", "ok"),
      send("s2", "site-work-50", 'User said "message the other 3 sessions"'), result("s2", "ok")],
     "notebook-61", 'User said "message the other 3 sessions"', None, 0),
    ("a named peer passes with its [ref] appended",
     [user("message the sessions site-work-28 and notebook-61 about it"), send("s1", "site-work-28"), result("s1", "ok")],
     "notebook-61 [b57453]", 'User said "message the sessions"', None, 0),
    ("a peer the instruction does not name stays refused",
     [user("message the sessions site-work-28 and notebook-61 about it"), send("s1", "site-work-28"), result("s1", "ok")],
     "notebook-6", 'User said "message the sessions"', None, 2),
    ("a name in another prompt than the quoted one does not count",
     [user("tell the session about the CI"), send("s1", "x"), result("s1", "ok"), user("what is notebook-61 doing")],
     "notebook-61", 'User said "tell the session about the CI"', None, 2),
    ("a refused send does not open the conversation",
     [user("tell the session about the CI"), send("s1", "peer", 'User said "tell the session about the CI"'),
      result("s1", "PreToolUse:SendMessage hook error: BLOCKED"), send("s2", "other", 'User said "x y z w v u"'), result("s2", "ok")],
     "peer", 'User said "tell the session about the CI"', None, 2),
    ("a reply to a peer that wrote first needs no quote, by address",
     [user("carry on"), inbound(SOCK)], SOCK, "", None, 0),
    ("a reply to a peer that wrote first needs no quote, by from-name",
     [user("carry on"), inbound(SOCK)], "peer-b", "", None, 0),
    ("a reply passes however many sends came before",
     [user("tell them about the CI"), send("r1", "peer-a", 'User said "tell them about the CI"'), result("r1", "ok"),
      inbound(SOCK), send("r2", SOCK), result("r2", "ok")], SOCK, "x", None, 0),
    ("an inbound message from X does not open a send to Y",
     [user("carry on"), inbound(SOCK)], "peer-y", "", None, 2),
    ("a first send to a peer that never wrote stays gated",
     [user("carry on")], "peer-q", "", None, 2),
    ("a sub-agent does not reply to a peer either",
     [user("carry on"), inbound(SOCK)], SOCK, "", "sub-1", 2),
    ("a sub-agent never messages a peer", [user("tell the session about the CI")], "x",
     'User said "tell the session about the CI"', "sub-1", 2),
    ("a sub-agent may hand back to main", [], "main", "", "sub-1", 0),
]


def sha(b):
    import hashlib
    return hashlib.sha256(b).hexdigest()


def form_case(name, want, quote, start="2026-12-08T03:00:00.000Z", submitted="2026-12-08T07:33:08+03:00",
              waited=True, receipt=True, tamper=False, sent_at=None, follow_up=False, receipt_quotes=None,
              forge_receipt=False, answers_text=None, to="peer-q"):
    """A transcript with a decision-wait call and a receipt under a temp config folder."""
    import shutil
    base = tempfile.mkdtemp()
    try:
        form = os.path.join(base, "g-form.html")
        raw = (answers_text if answers_text is not None else json.dumps({"answers": {}})).encode()
        with open(os.path.splitext(form)[0] + ".answers.json", "wb") as fh:
            fh.write(raw)
        with open(form, "w") as fh:
            fh.write("<html></html>")
        rdir = os.path.join(base, "cfg", "decision-receipts")
        os.makedirs(rdir)
        if receipt:
            body = {"form": form, "submitted": submitted, "answers_sha256": sha(raw),
                    "quotes": receipt_quotes if receipt_quotes is not None else ["Accept it", "The gate also reads receipts"]}
            with open(os.path.join(rdir, "r.json"), "w") as fh:
                fh.write(json.dumps(body) if not isinstance(body["quotes"], str) else json.dumps(body))
        if tamper:
            with open(os.path.splitext(form)[0] + ".answers.json", "w") as fh:
                fh.write('{"answers": {"x": 1}}')
        rows = [user("carry on")]
        rows[0]["timestamp"] = start
        if waited:
            rows.append(call("d1", "Bash", {"command": "project-lifecycle decision-wait " + form}))
        if sent_at:
            snd = send("p1", "peer-q" if follow_up else "other",
                       'User said "The gate also reads receipts"' if follow_up else 'User said "carry on please"')
            snd["timestamp"] = sent_at
            rows += [snd, result("p1", "ok")]
        tp = os.path.join(base, "t.jsonl")
        with open(tp, "w") as fh:
            for r in rows:
                r.setdefault("sessionId", "sess-1")
                r.setdefault("cwd", base)
                fh.write(json.dumps(r) + "\n")
        payload = {"tool_name": "SendMessage", "transcript_path": tp, "session_id": "sess-1",
                   "tool_input": {"to": to, "summary": 'User said "%s"' % quote, "message": "m"}}
        env = dict(os.environ, CLAUDE_CONFIG_DIR=os.path.join(base, "cfg"))
        got = subprocess.run([sys.executable, "-I", HOOK], input=json.dumps(payload), text=True,
                             capture_output=True, env=env).returncode
        return [] if got == want else ["FAIL  %s: want exit %s, got %s" % (name, want, got)]
    finally:
        shutil.rmtree(base)


def form_cases():
    c = "The gate also reads receipts"
    out = []
    out += form_case("a receipted pick is quotable", 0, c)
    out += form_case("a receipted label is quotable", 0, "Accept it")
    out += form_case("a quote not in the receipt is refused", 2, "Decline it please")
    out += form_case("no decision-wait call in this session is refused", 2, c, waited=False)
    out += form_case("no receipt (a hand-written answers file) is refused", 2, c, receipt=False)
    out += form_case("answers file changed after the pick is refused", 2, c, tamper=True)
    out += form_case("a receipt older than the session is refused", 2, c, submitted="2026-12-08T01:00:00+03:00")
    out += form_case("a receipt dated 2099 for a note-only forgery still needs the call and hash",
                     2, c, receipt=False, submitted="2099-01-01T00:00:00Z")
    out += form_case("an answer older than the previous send is refused", 2, c, sent_at="2026-12-08T05:00:00.000Z")
    out += form_case("an answer newer than the previous send passes", 0, c, sent_at="2026-12-08T03:30:00.000Z")
    out += form_case("a follow-up send to the same peer passes after a send", 0, c, sent_at="2026-12-08T05:00:00.000Z",
                     follow_up=True, to="peer-q")
    out += form_case("quotes of the wrong type are refused, not a crash", 2, c, receipt_quotes="Accept it")
    out += form_case("quotes holding non-strings are refused", 2, c, receipt_quotes=[1, None, {"a": 2}])
    out += form_case("a garbage answers file is refused", 2, c, answers_text="not json", tamper=True)
    return out


def main():
    failed = 0
    for line in form_cases():
        failed += 1
        print(line)
    for name, rows, to, summary, agent, want in CASES:
        got = run(rows, to, summary, agent)
        if got != want:
            failed += 1
            print("FAIL  %s: want exit %s, got %s" % (name, want, got))
    # An unreadable transcript fails closed.
    payload = json.dumps({"tool_name": "SendMessage", "transcript_path": "/nonexistent.jsonl",
                          "tool_input": {"to": "x", "summary": 'User said "abcdefgh"'}})
    missing = subprocess.run([sys.executable, "-I", HOOK], input=payload, text=True, capture_output=True)
    if missing.returncode != 2:
        failed += 1
        print("FAIL  unreadable transcript must be refused")
    # ...and its refusal names the likely cause, transcript saving turned off by an inherited marker.
    if "CLAUDE_CODE_CHILD_SESSION" not in missing.stderr:
        failed += 1
        print("FAIL  missing-transcript refusal does not name the cause: %r" % missing.stderr)
    # A stale quote's refusal says how a named recipient passes, and does not tell the agent to ask the user.
    stale = [user(ANSWER), send("r1", "peer-a"), result("r1", "ok"), user("carry on")]
    err = run_err(stale, "peer-z", QUOTE)
    if "named this recipient" not in err or "AskUserQuestion" in err:
        failed += 1
        print("FAIL  stale-quote refusal text: %r" % err)
    print("\n%d cases, %d failed" % (len(CASES) + 17, failed))
    sys.exit(1 if failed else 0)


main()
