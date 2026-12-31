"""One normalized stream over Claude Code transcripts.

Every script that reads ~/.claude/projects/**/*.jsonl goes through here, so the
transcript format is parsed in one place. `transcripts()` finds the files across
every config dir; `items()` turns one file into a flat stream of dicts, one per
content block, in transcript order:

  group       user | assistant | agents | tools | calls | attachments | hooks | thinking
  label       USER, ASSISTANT, AGENT-SPAWN, CALL Bash, TOOL-RESULT Read, ...
  text        the block's text (a tool call's text is its command or path)
  tool        tool name, on calls and results
  tool_use_id links a call to its result
  input       the call's input dict, on calls and on sub-agent/question calls
  delivered   on USER(queued) rows: True once Claude Code has folded the message into the turn
              (or run it at the turn's end), False while it still waits in the queue
  delivered_line  on USER(queued) rows: the transcript line of that delivery (the queue's remove or
              dequeue record), or None while it waits; rows before it were written before the model saw it
              A message enqueued with no text takes text, meta and origin from the user entry that follows
              its dequeue; its text stays "" when there is none.

plus entry-level fields every item carries: session, project, time, cwd, line,
sidechain, meta, origin, api_error, and for user/assistant entries entry_type
("user" or "assistant") and content_kind ("str" when the message content is a
plain string, "list" when it is a block list); assistant entries also carry message_id
and model and usage (the API response's token counts, repeated on every row of one message_id). Callers apply their own predicates
over those fields (what counts as a typed human prompt differs between scripts).

A user or assistant entry with no text, tool call or tool result block
(thinking only, an image only, no content) yields one marker item, group "empty", label "EMPTY",
text "", so a caller counting turns or delimiting them still sees the entry.
Pass want without "empty" to leave markers out.

items(tools={names}) yields only the calls of those tools and their results, and does not
parse a line that can hold neither. items(full=True) cuts nothing; without it a spawn
prompt and an AskUserQuestion are cut at 4000 characters and a SendMessage at 3000.

`agents` holds sub-agent spawns, SendMessage, AskUserQuestion and their results;
`tools` every other tool result; `calls` every other tool call; `attachments` the rule
text a path match loaded (label RULE-LOADED <file>, with path and globs) and the context
a hook added (label HOOK-CONTEXT <hook>, with hook, hook_event and tool_use_id). A caller
gets attachments only by naming the group in want; want=None leaves them out.

`hooks` holds one row per end of turn, label STOP-HOOKS: each Stop hook that ran and its time
in ms, slowest first, in the text and as hooks=[{name, ms}] (ms None where none was recorded),
with prevented=True when a hook kept the turn going. Built only when want names it.

`thinking` holds the assistant's thinking blocks that carry words, and is built only when
want names it. Label NARRATION is a block the API server made from reply text written
between tool calls: a short summary of that text, stored with no text block. Label THINKING
is reasoning. A caller that asks "did the assistant write anything since X" selects
NARRATION; reasoning was never addressed to the user. An entry whose only
block is thinking still yields its EMPTY marker when the group is not named.
"""

import base64
import glob
import json
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from claude_dirs import config_dirs  # noqa: E402

AGENT_TOOLS = ("Agent", "SendMessage", "AskUserQuestion")
HOME_SLUG = os.path.expanduser("~").replace("/", "-") + "-"
TOOL_USE_ID = re.compile(r'"tool_use_id":\s*"([^"]+)"')  # in a raw line; escaped quotes inside a string never match
NOT_TYPED = ("<system-reminder", "<command-", "<local-command", "<task-notification", "[Request interrupted",
             "<agent-message", "<cross-session-message", "<teammate-message", "Another Claude session")


def result_text(x):
    cc = x.get("content")
    if isinstance(cc, list):
        cc = "\n".join(y.get("text", "") for y in cc if y.get("type") == "text")
    return str(cc)


def call_text(inp):
    """The part of a tool call worth reading: its command, path or pattern."""
    for key in ("command", "file_path", "pattern", "url", "query", "skill", "description"):
        if isinstance(inp.get(key), str) and inp[key]:
            return inp[key]
    return json.dumps(inp, ensure_ascii=False)


def transcripts(project=None, days=None, mention=None, subagents=False, exclude=(), config_dir_list=None):
    """Yield (path, project, session) for transcripts under every config dir.

    project   substring of the project folder name, without the home prefix
    days      skip files not modified in the last N days
    mention   regex; keep only files whose text matches it anywhere
    subagents also yield each session's sub-agent transcripts
    exclude   session id prefixes to leave out
    """
    cutoff = time.time() - days * 86400 if days else None
    rx = re.compile(mention) if mention else None
    for cfg in config_dir_list if config_dir_list is not None else config_dirs():
        patterns = [f"{cfg}/projects/*/*.jsonl"]
        if subagents:
            patterns.append(f"{cfg}/projects/*/*/subagents/*.jsonl")
        for pattern in patterns:
            for path in sorted(glob.glob(pattern)):
                parts = path.split("/")
                if "subagents" in parts:
                    folder, session = parts[-4], parts[-3]
                else:
                    folder, session = parts[-2], parts[-1][:-6]
                name = folder.removeprefix(HOME_SLUG) or "~"
                if project and project not in name:
                    continue
                if any(session.startswith(x) for x in exclude):
                    continue
                if cutoff and os.path.getmtime(path) < cutoff:
                    continue
                if rx:
                    try:
                        if not rx.search(Path(path).read_text(encoding="utf-8", errors="replace")):
                            continue
                    except OSError:
                        continue
                yield path, name, session


def thinking_label(signature):
    """NARRATION for a thinking block the server made from reply text written between tool
    calls, THINKING for reasoning. The kind is a word in the first 30 bytes of the base64
    signature; a signature that is missing or does not decode is THINKING."""
    try:
        head = base64.b64decode((signature or "")[:40])
    except (ValueError, TypeError):
        return "THINKING"
    return "NARRATION" if b"narration" in head else "THINKING"


def blocks(d, t, c, tool_names, keep, thinking=False, full=False):
    """The content blocks of one user or assistant entry as (group, label, text, extra).

    text is None for a block that exists but whose group is not wanted, so the caller
    can tell an entry with no blocks from one whose blocks were filtered out."""
    if c is None:
        return
    if t == "user":
        if isinstance(c, str):
            label = "USER"
            if d.get("isCompactSummary"):
                label = "COMPACT-SUMMARY"
            elif "<task-notification>" in c:
                label = "NOTIFY"
            elif d.get("isMeta"):
                label = "META"
            yield "user", label, c if keep("user") else None, {}
            return
        for x in c:
            if x.get("type") == "text":
                yield "user", "USER", x["text"] if keep("user") else None, {}
            elif x.get("type") == "tool_result":
                name = tool_names.get(x.get("tool_use_id"))
                group = "agents" if name in AGENT_TOOLS else "tools"
                label = ("RESULT " if group == "agents" else "TOOL-RESULT ") + (name or "?")
                yield group, label, result_text(x) if keep(group) else None, {"tool": name, "tool_use_id": x.get("tool_use_id"), "error": x.get("is_error") is True}
        return
    for x in c:
        if x.get("type") == "text":
            yield "assistant", "ASSISTANT", x["text"] if keep("assistant") else None, {}
        elif x.get("type") == "thinking" and thinking and (x.get("thinking") or "").strip():
            yield "thinking", thinking_label(x.get("signature")), x["thinking"], {}
        elif x.get("type") == "tool_use":
            tool_names[x["id"]] = x["name"]
            inp = x.get("input", {})
            name = x["name"]
            extra = {"tool": name, "tool_use_id": x["id"], "input": inp}
            if name == "Agent":
                yield "agents", "AGENT-SPAWN", f"{inp.get('description')}\n{inp.get('prompt', '')[:None if full else 4000]}", extra
            elif name == "SendMessage":
                yield "agents", "SENDMSG", json.dumps(inp, ensure_ascii=False)[:None if full else 3000], extra
            elif name == "AskUserQuestion":
                yield "agents", "ASK", json.dumps(inp, ensure_ascii=False)[:None if full else 4000], extra
            else:
                yield "calls", "CALL " + name, call_text(inp), extra


def attachments(a, item):
    """The items of one attachment entry that carry instruction text Claude Code put into the
    session: a rule loaded because a matching file was touched (nested_memory) and the context
    a hook added (hook_additional_context). Every other attachment type yields nothing."""
    kind = a.get("type")
    if kind == "nested_memory":
        c = a.get("content")
        text = c.get("content") if isinstance(c, dict) else c
        yield item("attachments", "RULE-LOADED " + os.path.basename(a.get("path") or "?"), str(text or ""),
                   path=a.get("path"), globs=(c or {}).get("globs") if isinstance(c, dict) else None)
    elif kind == "hook_additional_context":
        c = a.get("content")
        text = "\n".join(str(x) for x in c) if isinstance(c, list) else str(c or "")
        yield item("attachments", "HOOK-CONTEXT " + (a.get("hookName") or "?"), text,
                   hook=a.get("hookName"), hook_event=a.get("hookEvent"), tool_use_id=a.get("toolUseID"))


def hook_name(command):
    """The script a hook command runs: the last hooks/<file> it names, else its first word's file name."""
    named = re.findall(r"hooks/(?:[\w.-]+/)*([\w.-]+)", command)
    return named[-1] if named else os.path.basename((command.split() or ["?"])[0].strip("\"';"))


def stop_hooks(d, item):
    """The row of one stop_hook_summary entry."""
    ran = [{"name": hook_name(h.get("command") or ""), "ms": h.get("durationMs")} for h in d.get("hookInfos") or []]
    ran.sort(key=lambda h: -(h["ms"] or 0))
    text = "\n".join(f"{h['ms']} ms  {h['name']}" if h["ms"] is not None else f"no time  {h['name']}" for h in ran)
    errors = [str(e) for e in d.get("hookErrors") or []]
    yield item("hooks", "STOP-HOOKS", "\n".join([text, *("error: " + e for e in errors)]),
               hooks=ran, prevented=bool(d.get("preventedContinuation")))


def items(path, project="", session=None, want=None, tools=None, full=False):
    """Yield one dict per content block of a transcript, in order.

    want limits the groups built (a set of group names); None builds all.
    tools (tool names) keeps only the calls of those tools and their results.
    full leaves spawn prompts, SendMessage and AskUserQuestion text uncut."""
    session = session or os.path.basename(path)[:-6]
    tool_names = {}  # tool_use_id -> tool name
    queue = None  # enqueue line -> state, replayed on the first queued message
    quoted = [f'"{name}"' for name in tools or ()]
    wanted_ids = set()  # tool_use_id of every call of a named tool seen so far

    def keep(group):
        return want is None or group in want

    with open(path, encoding="utf-8") as fh:
        for line_no, raw in enumerate(fh):
            # A call's line quotes its tool's name and a result's line carries the call's id, so with
            # tools any other line is skipped unparsed.
            if tools and not any(q in raw for q in quoted) and not (
                    '"tool_result"' in raw and not wanted_ids.isdisjoint(TOOL_USE_ID.findall(raw))):
                continue
            try:
                d = json.loads(raw)
            except json.JSONDecodeError:
                continue
            t = d.get("type")
            if tools and t not in ("user", "assistant"):
                continue
            base = {
                "session": session, "project": project, "time": d.get("timestamp", ""), "cwd": d.get("cwd", ""),
                "line": line_no, "sidechain": bool(d.get("isSidechain")), "meta": bool(d.get("isMeta")),
                "origin": (d.get("origin") or {}).get("kind"), "api_error": bool(d.get("isApiErrorMessage")),
            }

            def item(group, label, text, **extra):
                return {**base, "group": group, "label": label, "text": text, **extra}

            if t == "system" and d.get("subtype") == "away_summary" and keep("user"):
                yield item("user", "RECAP", d.get("content", ""))
            if t == "system" and d.get("subtype") == "stop_hook_summary" and want is not None and "hooks" in want:
                yield from stop_hooks(d, item)
            if t == "queue-operation" and d.get("operation") == "enqueue" and keep("user"):
                if queue is None:
                    queue = {e["line"]: e for e in replay_queue(path)}
                # delivered: Claude Code has put this message in front of the model (folded into the
                # running turn, or run at the turn's end). A queued plain message that is not delivered yet
                # has not been seen, so nothing the model did before it can be a failure to answer it.
                # Claude Code records the text of a message queued while it worked only on the
                # `remove` record, so the replay supplies it when the enqueue has none.
                entry = queue.get(line_no) or {}
                yield item("user", "USER(queued)", d.get("content") or entry.get("content", ""),
                           delivered=entry.get("state") in ("removed", "dequeued"),
                           delivered_line=entry.get("delivered_line"),
                           **{k: entry[k] for k in ("meta", "origin") if k in entry})
            if t == "attachment" and want is not None and "attachments" in want:
                yield from attachments(d.get("attachment") or {}, item)
            if t not in ("user", "assistant"):
                continue
            c = (d.get("message") or {}).get("content")
            base["entry_type"] = t
            if t == "assistant":
                # One API response is split over several entries, each repeating the same usage;
                # a caller that sums tokens counts each message_id once.
                base["message_id"] = (d.get("message") or {}).get("id")
                base["usage"] = (d.get("message") or {}).get("usage")
                base["model"] = (d.get("message") or {}).get("model")
            base["content_kind"] = "str" if isinstance(c, str) else "list"
            seen = False
            for group, label, text, extra in blocks(d, t, c, tool_names, keep,
                                                    want is not None and "thinking" in want, full):
                seen = True
                if tools:
                    if extra.get("tool") not in tools:
                        continue
                    wanted_ids.add(extra["tool_use_id"])
                if text is not None and keep(group):
                    yield item(group, label, text, **extra)
            if not seen and not tools and keep("empty"):
                yield item("empty", "EMPTY", "")


def _queue_key(content):
    # A cross-session message is enqueued with a hop-chain="…" attribute that its remove record
    # leaves out; matched exactly, the message stayed queued and a later dequeue popped it instead
    # of the slash command behind it.
    return re.sub(r' hop-chain="[^"]*"', "", content.strip())


_COMMAND_NAME = re.compile(r"<command-name>(/[^<\s]+)</command-name>")


def replay_queue(path):
    """Replay the transcript's queue records into one entry per message the user queued.

    Claude Code folds a queued plain-text message into the running turn (a `remove` record follows
    its `enqueue` within seconds), but holds a queued slash command until the turn ends (`dequeue`).
    `enqueue` appends, `remove` drops the entry with its content (or, when none matches, the oldest
    entry recorded without content), `dequeue` (which carries no content)
    takes the head, and `popAll` (the user pulled the queue back into the prompt) empties it.
    A `dequeue` carries no content, so one enqueue that never gets a `remove` or `dequeue` shifts
    every later dequeue onto the wrong entry. A user entry carrying `<command-name>/NAME</command-name>`
    after a queued command's enqueue shows that command ran, so it ends the wait whatever the replay says.
    An entry whose text came from the user entry written after its dequeue also has that entry's "meta" and
    "origin", which the USER(queued) row then carries.
    Returns [{"line", "time", "content", "state"}] in enqueue order; line is the 0-based line of the
    enqueue record (the `line` of the reader's USER(queued) row) and state is "queued" (still
    waiting), "removed" (folded into the turn), "dequeued" (run at the turn's end) or "popped".
    """
    entries, waiting = [], []
    bare = None  # a content-less enqueue just dequeued: the next user entry holds its text
    with open(path, encoding="utf-8") as fh:
        for line_no, raw in enumerate(fh):
            if bare is None and '"queue-operation"' not in raw and "<command-name>" not in raw:
                continue
            try:
                d = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if d.get("type") == "user":
                if bare is not None:
                    # A hand-back or cross-session message is enqueued with no text and dequeued at once;
                    # Claude Code then writes it as the next user entry.
                    c = (d.get("message") or {}).get("content")
                    if isinstance(c, list):
                        c = "\n".join(x.get("text", "") for x in c if isinstance(x, dict) and x.get("type") == "text")
                    if isinstance(c, str) and not bare["content"]:
                        bare["content"] = c.strip()
                        # The user entry says who it is from; the queue record does not.
                        bare["meta"] = bool(d.get("isMeta"))
                        bare["origin"] = (d.get("origin") or {}).get("kind")
                    bare = None
                ran = _COMMAND_NAME.search(json.dumps(d.get("message") or {}, ensure_ascii=False))
                if ran:
                    for i, e in enumerate(waiting):
                        if e["content"].split(None, 1)[:1] == [ran.group(1)]:
                            waiting.pop(i)["state"] = "dequeued"
                            break
                continue
            if d.get("type") != "queue-operation":
                # Bookkeeping entries (last-prompt, mode, attachments) can sit between the dequeue and the
                # user entry holding its text; only a reply from the model ends the wait.
                if d.get("type") == "assistant":
                    bare = None
                continue
            op, content = d.get("operation"), d.get("content") or ""
            if op == "enqueue":
                entry = {"line": line_no, "time": d.get("timestamp", ""), "content": content.strip(), "state": "queued"}
                entries.append(entry)
                waiting.append(entry)
            elif op == "popAll":
                for e in waiting:
                    e["state"] = "popped"
                waiting = []
            elif op == "dequeue":
                if waiting:
                    bare = waiting.pop(0)
                    bare["state"] = "dequeued"
                    bare["delivered_line"] = line_no
                    if bare["content"]:
                        bare = None
            elif op == "remove":
                for i, e in enumerate(waiting):
                    if _queue_key(e["content"]) == _queue_key(content):
                        e["delivered_line"] = line_no
                        waiting.pop(i)["state"] = "removed"
                        break
                else:
                    # An enqueue recorded without content can only be matched this way: its remove
                    # carries the text. Left in place it would take a later dequeue meant for a command.
                    for i, e in enumerate(waiting):
                        if not e["content"]:
                            e["content"] = content.strip()
                            e["delivered_line"] = line_no
                            waiting.pop(i)["state"] = "removed"
                            break
    return entries


def pending_queued_commands(path):
    """The slash commands the user queued that Claude Code has not delivered yet.

    Returns [{"time", "content"}], oldest first (see replay_queue for how the queue is replayed).
    """
    return [{"time": e["time"], "content": e["content"]} for e in replay_queue(path)
            if e["state"] == "queued" and e["content"].startswith("/")]


def is_typed_prompt(it):
    """True for an item that is something a person typed: not injected, not a tool result."""
    return (it["group"] == "user" and it["label"] in ("USER", "USER(queued)") and not it["sidechain"]
            and not it["meta"] and bool(it["text"].strip()) and not it["text"].lstrip().startswith(NOT_TYPED))


# The revision of what counts as a typed prompt (is_typed_prompt, typed_prompt_texts, is_queued_echo).
# A script that prints prompt counts prints this beside them, so a report says which definition made it.
TYPED_PROMPT_TEST = "2026-12-11"
QUEUED_ECHO_SECONDS = 60


def typed_prompt_texts(entry):
    """The texts a person typed in one raw transcript entry, by the rule is_typed_prompt applies to items.

    For a script that reads entries itself (usage-survey.py, find-repeated-user-prompts.py): a user entry's
    string or text blocks, or a message queued while Claude worked; never a sub-agent's entry, injected
    text (isMeta, a compaction summary, a task notification) or text that starts with a NOT_TYPED marker."""
    if entry.get("isSidechain") or entry.get("isMeta"):
        return []
    t = entry.get("type")
    if t == "queue-operation" and entry.get("operation") == "enqueue":
        texts = [entry.get("content", "")]
    elif t == "user":
        content = (entry.get("message") or {}).get("content")
        texts = [text for group, label, text, _ in blocks(entry, "user", content, {}, lambda group: True)
                 if group == "user" and label == "USER"]
    else:
        return []
    return [x for x in texts if isinstance(x, str) and x.strip() and not x.lstrip().startswith(NOT_TYPED)]


def _seconds(stamp):
    try:
        return time.mktime(time.strptime(stamp[:19], "%Y-%m-%dT%H:%M:%S"))
    except (ValueError, TypeError):
        return None


def is_queued_echo(text, stamp, queued):
    """True when a typed prompt repeats one the user queued moments before.

    Claude Code writes a queued message a second time, as a user entry, when it runs it at the turn's
    end; counted with the queue row that is one prompt twice. `queued` maps the stripped text of the
    session's queued prompts to their timestamps: the caller adds each queued prompt to it, and asks
    this of each prompt that came as a user entry."""
    then, now = _seconds(queued.get(text.strip())), _seconds(stamp)
    return then is not None and now is not None and 0 <= now - then <= QUEUED_ECHO_SECONDS


def typed_prompts(rows):
    """One session's items that a person typed, in order, each prompt once (a queued prompt's echo dropped)."""
    queued, out = {}, []
    for it in rows:
        if not is_typed_prompt(it):
            continue
        if it["label"] == "USER(queued)":
            queued[it["text"].strip()] = it["time"]
        elif is_queued_echo(it["text"], it["time"], queued):
            continue
        out.append(it)
    return out


def add_next_user(rows):
    """Set next_user on every row: the next typed prompt later in the same session, or None.

    rows must be one session's items in order."""
    nxt = None
    for it in reversed(rows):
        it["next_user"] = nxt
        if is_typed_prompt(it):
            nxt = it["text"]
    return rows


def is_reply_boundary(it):
    """True for an item that ends the assistant's turn from the user's side: a typed prompt, or the
    answer to an AskUserQuestion call (the user's choice, typed text, or rejection). A question a
    PreToolUse hook refused never reached the user, so its result is not a reply."""
    return is_typed_prompt(it) or (it["label"] == "RESULT AskUserQuestion" and not it["sidechain"]
                                   and not it["text"].lstrip().startswith("PreToolUse:"))


def since_last_user(rows):
    """The rows after the last user reply in one session's items, in order.

    A reply is a typed prompt or an AskUserQuestion answer (see is_reply_boundary), so the
    result is what the assistant has done since the user last spoke. rows must have been
    built with the user and agents groups, or the boundary is not visible. With no reply at
    all, every row is returned."""
    last = max((n for n, it in enumerate(rows) if is_reply_boundary(it)), default=-1)
    return rows[last + 1:]


def command_run(it):
    """The name of the slash command a user row records, without its slash and plugin prefix; else None.

    A queued command counts when it runs (Claude Code then writes it as a user entry), not while it waits."""
    if it["group"] != "user" or it["sidechain"] or it["label"] != "USER":
        return None
    if not it["text"].lstrip().startswith("<command-"):
        return None
    ran = _COMMAND_NAME.search(it["text"])
    return ran.group(1)[1:].rsplit(":", 1)[-1] if ran else None


def skill_runs(rows, name):
    """One session's rows that belong to a run of the skill NAME, each with run = 1, 2, ...

    A run starts at its slash command, or at the Skill call that loads it, and ends before the next thing
    the user types: a prompt or another command. /compact does not end it, nor does an injected message
    (a hook, a heartbeat, an agent's report) or the answer to a question the run asked. A skill
    loaded again inside its own run does not start another. rows must hold the user and calls groups."""
    typed = {id(it) for it in typed_prompts(rows)}
    kept, runs, running = [], 0, False
    for it in rows:
        ran = command_run(it)
        if ran == name:
            runs, running = runs + 1, True
        elif id(it) in typed or (ran and ran != "compact"):
            running = False
        elif not running and it["label"] == "CALL Skill" and not it["sidechain"]:
            if str((it.get("input") or {}).get("skill", "")).rsplit(":", 1)[-1] == name:
                runs, running = runs + 1, True
        if running:
            kept.append({**it, "run": runs})
    return kept


_TOOL_REFUSAL = re.compile(r"\s*(?:Pre|Post)ToolUse:\S+ hook error: ")


def refusing_hook(it):
    """The script that refused, for a row that records a hook's refusal ("?" when it names none); else None.

    A refused tool call is its error result; a refused end of turn is the feedback Claude Code injects."""
    if it["group"] in ("tools", "agents") and it.get("error") and _TOOL_REFUSAL.match(it["text"]):
        said = it["text"][_TOOL_REFUSAL.match(it["text"]).end():]
        if said.startswith("["):  # [the hook's command]: its words
            named = re.findall(r"hooks/(?:[\w.-]+/)*([\w.-]+\.\w+)", said.split("]: ", 1)[0])
            return named[-1] if named else "?"
        named = re.match(r"([\w.-]+) refused ", said)  # a JSON denial holds its reason only
        return named[1] if named else "?"
    if it["group"] == "user" and it["meta"] and it["text"].lstrip().startswith("Stop hook feedback"):
        return "Stop"
    return None


def clip_input(value, limit):
    """Copy of a tool input with every string value cut to limit characters."""
    if isinstance(value, str):
        return value if len(value) <= limit else value[:limit] + f"...[{len(value) - limit} more]"
    if isinstance(value, dict):
        return {k: clip_input(v, limit) for k, v in value.items()}
    if isinstance(value, list):
        return [clip_input(v, limit) for v in value]
    return value
