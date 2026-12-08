#!/usr/bin/env python3
# DESC: PreToolUse hook on Write, Edit and Bash — refuses an agent's writes to decision-form answers files and receipts
"""Refuse an agent's writes to `*.answers.json` and to `decision-receipts/`.

Those files are the user's answers to a decision form, written by `project-lifecycle decision-wait`
when the user submits in the browser. A message-gate (`require-user-quote-before-session-message.py`)
quotes a receipt as the user's words, so an agent that writes either file puts words in the user's mouth.
A form opened from disk shows its answers as JSON for the user to paste: the agent reads them from the
paste and never writes them into a file. Reading is not refused.

Bash is judged by shape: a command that names one of the paths and holds a write (a redirect, tee, cp,
mv, rm, ln, touch, sed -i, truncate, or code that opens or dumps a file). Fails closed on unreadable input.
"""
import json
import re
import sys

PATHS = re.compile(r"\.answers\.json|decision-receipts")
WRITE = re.compile(r"(?<![<\w-])>>?(?![&=>])|\b(tee|cp|mv|rm|ln|touch|truncate|install|rsync|dd)\b|sed\s+-[a-z]*i|"
                   r"open\s*\(|write_text|write_bytes|json\.dump|\bwrite\b|os\.(replace|rename|remove|unlink)|shutil|unlink")


def refuse(what):
    print("BLOCKED: %s.\n\n"
          "A decision form's `*.answers.json` and `decision-receipts/` hold what the user submitted in the\n"
          "browser through `project-lifecycle decision-wait`; an agent writing them forges the user's words.\n"
          "To get answers, run `decision-wait FORM` and let the user submit. JSON the user pasted from a\n"
          "form opened from disk is read from the paste, never written into a file." % what, file=sys.stderr)
    sys.exit(2)


def main():
    try:
        data = json.load(sys.stdin)
        name, inp = data.get("tool_name"), data.get("tool_input") or {}
        if not isinstance(inp, dict):
            raise ValueError
    except (ValueError, AttributeError):
        refuse("the hook could not read its input")
    if name in ("Write", "Edit", "NotebookEdit"):
        path = str(inp.get("file_path") or inp.get("notebook_path") or "")
        if PATHS.search(path):
            refuse("the call writes " + path)
    elif name == "Bash":
        cmd = str(inp.get("command") or "")
        if PATHS.search(cmd) and WRITE.search(cmd):
            refuse("the command writes an answers file or receipt")


try:
    main()
except SystemExit:
    raise
except Exception:
    refuse("the hook failed")
