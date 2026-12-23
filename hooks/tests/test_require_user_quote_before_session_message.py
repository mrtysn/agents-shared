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


def inbound(frm, name="peer-b", prefix=""):
    return {"type": "user", "message": {"role": "user", "content": prefix +
            '<cross-session-message from="%s" from-name="%s" from-mode="prompting">a question</cross-session-message>' % (frm, name)}}


PREFIX = "Another Claude session sent a message:\n"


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
    ("one prompt covers a send to a second peer before the user types again",
     [user("tell the session about the CI"), send("s1", "x", 'User said "tell the session about the CI"'), result("s1", "ok")],
     "y", 'User said "tell the session about the CI"', None, 0),
    ("one prompt, three sends to three never-contacted peers, all pass (2026-12-22)",
     [user("please run a review on all of them"),
      send("s1", "peer-a", 'User said "run a review on all of them"'), result("s1", "ok"),
      send("s2", "peer-b", 'User said "run a review on all of them"'), result("s2", "ok")],
     "peer-c", 'User said "run a review on all of them"', None, 0),
    ("the fan-out's first send passes", [user("please run a review on all of them")],
     "peer-a", 'User said "run a review on all of them"', None, 0),
    ("the fan-out's second send passes",
     [user("please run a review on all of them"),
      send("s1", "peer-a", 'User said "run a review on all of them"'), result("s1", "ok")],
     "peer-b", 'User said "run a review on all of them"', None, 0),
    ("a quote from a prompt older than the user's latest prompt does not cover a new first send",
     [user("run a review on all of them"), send("s1", "peer-a", 'User said "run a review on all of them"'), result("s1", "ok"),
      user("what did it find"), send("s2", "peer-b"), result("s2", "ok")],
     "peer-c", 'User said "run a review on all of them"', None, 2),
    ("a prompt typed between the sends ends the fan-out for the older quote",
     [user("run a review on all of them"), send("s1", "peer-a", 'User said "run a review on all of them"'), result("s1", "ok"),
      user("carry on")],
     "peer-b", 'User said "run a review on all of them"', None, 2),
    ("an AskUserQuestion answer covers a send to each of several peers",
     ASK + [send("s1", "peer-a", 'User said "Yes, tell the reviewer"'), result("s1", "ok")],
     "peer-b", 'User said "Yes, tell the reviewer"', None, 0),
    ("a fan-out with no user quote is still refused",
     [user("run a review on all of them"), send("s1", "peer-a", 'User said "run a review on all of them"'), result("s1", "ok")],
     "peer-b", "", None, 2),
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
    ("an instruction quoted to one peer opens another until the user types again",
     [user("tell the session about the CI"), send("s1", "peer", 'User said "tell the session about the CI"'), result("s1", "ok")],
     "other", 'User said "tell the session about the CI"', None, 0),
    ("an instruction quoted to one peer does not open another once the user has typed again",
     [user("tell the session about the CI"), send("s1", "peer", 'User said "tell the session about the CI"'), result("s1", "ok"),
      user("thanks")],
     "other", 'User said "tell the session about the CI"', None, 2),
    ("an instruction naming several peers covers each named peer",
     [user("message the other 3 sessions site-work-28 site-work-50 notebook-61 . and ask what they know"),
      send("s1", "site-work-28", 'User said "message the other 3 sessions"'), result("s1", "ok"),
      send("s2", "site-work-50", 'User said "message the other 3 sessions"'), result("s2", "ok")],
     "notebook-61", 'User said "message the other 3 sessions"', None, 0),
    ("a named peer passes with its [ref] appended",
     [user("message the sessions site-work-28 and notebook-61 about it"), send("s1", "site-work-28"), result("s1", "ok")],
     "notebook-61 [b57453]", 'User said "message the sessions"', None, 0),
    ("a peer the instruction does not name is covered by the latest prompt until the user types again",
     [user("message the sessions site-work-28 and notebook-61 about it"), send("s1", "site-work-28"), result("s1", "ok")],
     "notebook-6", 'User said "message the sessions"', None, 0),
    ("a peer the instruction does not name stays refused once the user has typed again",
     [user("message the sessions site-work-28 and notebook-61 about it"), send("s1", "site-work-28"), result("s1", "ok"),
      user("carry on")],
     "notebook-6", 'User said "message the sessions"', None, 2),
    ("the end of a name, letters and digits together, names the peer",
     [user("send the request to 76e and b10"), send("s1", "site-work-b10"), result("s1", "ok"), user("carry on")],
     "site-work-76e", 'User said "send the request to"', None, 0),
    ("the end of a name inside a longer word does not name the peer",
     [user("send the request about a76e1 to b10"), send("s1", "site-work-b10"), result("s1", "ok"), user("carry on")],
     "site-work-76e", 'User said "send the request"', None, 2),
    ("a bare number at the end of a name does not name the peer",
     [user("send the request about all 281 rows and 280"), send("s1", "x"), result("s1", "ok"), user("carry on")],
     "site-work-280", 'User said "send the request"', None, 2),
    ("a plain word at the end of a name does not name the peer",
     [user("send the request about the work"), send("s1", "x"), result("s1", "ok"), user("carry on")],
     "site-work", 'User said "send the request"', None, 2),
    ("a name in another prompt than the quoted one does not count",
     [user("tell the session about the CI"), send("s1", "x"), result("s1", "ok"), user("what is notebook-61 doing")],
     "notebook-61", 'User said "tell the session about the CI"', None, 2),
    ("a refused send does not open the conversation",
     [user("tell the session about the CI"), send("s1", "peer", 'User said "tell the session about the CI"'),
      result("s1", "PreToolUse:SendMessage hook error: BLOCKED"), send("s2", "other", 'User said "x y z w v u"'), result("s2", "ok"),
      user("carry on")],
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
    ("reply by address to a message the harness prefixed with its header line",
     [user("carry on"), inbound(SOCK, prefix=PREFIX)], SOCK, "", None, 0),
    ("reply by name to a prefixed message",
     [user("carry on"), inbound(SOCK, prefix=PREFIX)], "peer-b", "", None, 0),
    ("a first send to a peer that never wrote stays gated",
     [user("carry on")], "peer-q", "", None, 2),
    ("a sub-agent does not reply to a peer either",
     [user("carry on"), inbound(SOCK)], SOCK, "", "sub-1", 2),
    ("a sub-agent never messages a peer", [user("tell the session about the CI")], "x",
     'User said "tell the session about the CI"', "sub-1", 2),
    ("a sub-agent may hand back to main", [], "main", "", "sub-1", 0),
]


SPEC = {"questions": [
    {"id": "gate", "options": [
        {"id": "accept", "label": "Accept it", "consequence": "The gate also reads decisions answers of an active run."},
        {"id": "other2", "label": "Decline it", "consequence": "Nothing changes in the gate."}]},
    {"id": "topic", "parts": [
        {"id": "p1", "options": [{"id": "yes", "label": "Rename the step", "consequence": "The ledger shows the new name."}]}]}]}
POINTS = {"questions": [{"id": "gate", "options": [
    {"id": "accept", "label": "Accept it", "what": "The gate reads the form answers too",
     "impact": {"Ledger": "shows the new name at once", "Peers": "get one message each"}},
    {"id": "other2", "label": "Decline it", "what": "The gate stays as it was",
     "impact": {"Ledger": "keeps the old name for now", "Peers": "hear nothing about it"}}]}]}
T0 = "2026-12-08T03:00:00.000Z"


def form_case(name, quote, answers=None, spec=SPEC, submitted="2026-12-08T07:33:08+03:00", owner="sess-1",
              sent_at=None, want=0, run_active=True, raw_answers=None, send_to_peer=False, typed_at=None):
    """A run folder with one answers file; `owner` is who the run-active marker names."""
    import shutil
    base = tempfile.mkdtemp()
    try:
        dec = os.path.join(base, "repo", ".private", "decisions")
        os.makedirs(dec)
        if run_active:
            with open(os.path.join(base, "repo", ".private", "run-active"), "w") as fh:
                fh.write("session=%s\n2026-12-08\n" % owner)
        with open(os.path.join(dec, "g-spec.json"), "w") as fh:
            if isinstance(spec, str):
                fh.write(spec)
            else:
                json.dump(spec, fh)
        with open(os.path.join(dec, "g-form.answers.json"), "w") as fh:
            if raw_answers is not None:
                fh.write(raw_answers)
            else:
                json.dump({"form": "g-form.html", "submitted": submitted,
                           "answers": answers or {"gate": {"choice": "accept"}}}, fh)
        first = user("carry on")
        first["timestamp"] = T0
        rows = [first]
        if sent_at:
            snd = send("p1", "someone", 'User said "carry on please"')
            snd["timestamp"] = sent_at
            rows += [snd, result("p1", "ok")]
        if send_to_peer:
            snd = send("p2", "peer-q", 'User said "%s"' % quote)
            snd["timestamp"] = sent_at
            rows[-2:] = [snd, result("p2", "ok")]
        if typed_at:
            later = user("thanks")
            later["timestamp"] = typed_at
            rows.append(later)
        tp = os.path.join(base, "t.jsonl")
        with open(tp, "w") as fh:
            for r in rows:
                r.setdefault("sessionId", "sess-1")
                fh.write(json.dumps(r) + "\n")
        payload = {"tool_name": "SendMessage", "transcript_path": tp, "session_id": "sess-1",
                   "cwd": os.path.join(base, "repo", "sub"),
                   "tool_input": {"to": "peer-q", "summary": 'User said "%s"' % quote, "message": "m"}}
        env = dict(os.environ, HOME=os.path.join(base, "home"))
        got = subprocess.run([sys.executable, "-I", HOOK], input=json.dumps(payload), text=True,
                             capture_output=True, env=env).returncode
        return [] if got == want else ["FAIL  %s: want exit %s, got %s" % (name, want, got)]
    finally:
        shutil.rmtree(base)


FORM_CASE_COUNT = 17


def form_cases():
    c = "The gate also reads decisions answers of an active run"
    out = []
    out += form_case("a picked option's consequence is quotable", c)
    out += form_case("a picked option's label is quotable", "Accept it")
    out += form_case("a picked option's what is quotable", "The gate reads the form answers too", spec=POINTS)
    out += form_case("a picked option's impact answer is quotable", "shows the new name at once", spec=POINTS)
    out += form_case("an impact answer is quotable with its point", "Ledger: shows the new name at once", spec=POINTS)
    out += form_case("an unpicked option's impact is not quotable", "hear nothing about it", spec=POINTS, want=2)
    out += form_case("an option not picked is not quotable", "Nothing changes in the gate", want=2)
    out += form_case("a typed note is quotable", "I am usually alone",
                     answers={"gate": {"choice": "accept", "text": "I am usually alone, or two"}})
    out += form_case("a pick inside a topic's parts is quotable", "The ledger shows the new name",
                     answers={"topic": {"parts": {"p1": {"choice": "yes"}}, "text": "x"}})
    out += form_case("a note on a topic is quotable", "keep it short please",
                     answers={"topic": {"parts": {"p1": {"choice": None}}, "text": "keep it short please"}})
    out += form_case("another session's run counts for nothing", c, owner="sess-2", want=2)
    out += form_case("no run, as before", c, run_active=False, want=2)
    out += form_case("an answer older than the previous send but newer than the user's latest prompt passes (fan-out)", c,
                     sent_at="2026-12-08T05:00:00.000Z")
    out += form_case("an answer older than the user's latest prompt is refused", c, sent_at="2026-12-08T05:00:00.000Z",
                     typed_at="2026-12-08T06:00:00.000Z", want=2)
    out += form_case("a follow-up to the same peer quoting the same pick passes", c, sent_at="2026-12-08T05:00:00.000Z",
                     send_to_peer=True)
    out += form_case("an answer older than the session start is refused", c, submitted="2026-12-08T01:00:00+00:00", want=2)
    out += form_case("an answer newer than the previous send passes", c, sent_at="2026-12-08T03:30:00.000Z")
    out += form_case("an unreadable submit time refuses", c, submitted="yesterday", want=2)
    out += form_case("a malformed answers file refuses", c, raw_answers="{not json", want=2)
    out += form_case("a malformed spec refuses", c, spec="[1,", want=2)
    out += form_case("a pick the spec lacks refuses", c, answers={"gate": {"choice": "ghost"}}, want=2)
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
    print("\n%d cases, %d failed" % (len(CASES) + 3 + FORM_CASE_COUNT, failed))
    sys.exit(1 if failed else 0)


main()
