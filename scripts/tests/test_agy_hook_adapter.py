#!/usr/bin/env python3
"""Tests for scripts/agy-hook-adapter.py: agy input in, a stand-in hook, agy answer out."""
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest

ADAPTER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "agy-hook-adapter.py")


class AdapterTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.seen = os.path.join(self.tmp.name, "seen.json")

    def tearDown(self):
        self.tmp.cleanup()

    def hook(self, body):
        """A hook that saves its stdin to seen.json, then runs BODY (zsh)."""
        path = os.path.join(self.tmp.name, "hook.zsh")
        with open(path, "w") as fh:
            fh.write(f"#!/bin/zsh\ncat > {self.seen}\n{body}\n")
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
        return path

    def run_adapter(self, event, payload, hook):
        proc = subprocess.run([sys.executable, ADAPTER, event, hook], input=json.dumps(payload),
                              capture_output=True, text=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def seen_input(self):
        with open(self.seen) as fh:
            return json.load(fh)

    def test_shell_call_is_mapped_to_claude_bash(self):
        hook = self.hook("exit 0")
        out = self.run_adapter("PreToolUse", {"conversationId": "c1", "cwd": self.tmp.name,
                               "toolCall": {"name": "run_command", "args": {"CommandLine": "ls"}}}, hook)
        self.assertEqual(out, {"decision": "allow"})
        seen = self.seen_input()
        self.assertEqual(seen["tool_name"], "Bash")
        self.assertEqual(seen["tool_input"]["command"], "ls")
        self.assertEqual(seen["session_id"], "c1")
        self.assertEqual(seen["hook_event_name"], "PreToolUse")

    def test_exit_2_denies_with_stderr_as_reason(self):
        hook = self.hook("print -u2 'no relative rm'; exit 2")
        out = self.run_adapter("PreToolUse", {"cwd": self.tmp.name,
                               "toolCall": {"name": "run_command", "args": {"command": "rm x"}}}, hook)
        self.assertEqual(out, {"decision": "deny", "reason": "no relative rm"})

    def test_json_deny_and_ask(self):
        deny = self.hook("""print '{"hookSpecificOutput":{"permissionDecision":"deny","permissionDecisionReason":"r"}}'""")
        out = self.run_adapter("PreToolUse", {"cwd": self.tmp.name,
                               "toolCall": {"name": "edit_file", "args": {"TargetFile": "/a"}}}, deny)
        self.assertEqual(out, {"decision": "deny", "reason": "r"})
        self.assertEqual(self.seen_input()["tool_input"]["file_path"], "/a")
        ask = self.hook("""print '{"hookSpecificOutput":{"permissionDecision":"ask"}}'""")
        out = self.run_adapter("PreToolUse", {"cwd": self.tmp.name,
                               "toolCall": {"name": "write_file", "args": {"path": "/b"}}}, ask)
        self.assertEqual(out["decision"], "ask")

    def test_shell_call_with_no_command_is_denied_without_running_the_hook(self):
        hook = self.hook("exit 0")
        out = self.run_adapter("PreToolUse", {"cwd": self.tmp.name,
                               "toolCall": {"name": "run_command", "args": {"unknown": "rm x"}}}, hook)
        self.assertEqual(out["decision"], "deny")
        self.assertIn("unknown", out["reason"])
        self.assertFalse(os.path.exists(self.seen))

    def test_a_missing_shell_guard_denies(self):
        out = self.run_adapter("PreToolUse", {"cwd": self.tmp.name,
                               "toolCall": {"name": "run_command", "args": {"command": "ls"}}},
                               os.path.join(self.tmp.name, "nope.sh"))
        self.assertEqual(out["decision"], "deny")

    def test_a_crashing_hook_allows(self):
        hook = self.hook("exit 1")
        out = self.run_adapter("PreToolUse", {"cwd": self.tmp.name,
                               "toolCall": {"name": "read_file", "args": {"AbsolutePath": "/c"}}}, hook)
        self.assertEqual(out, {"decision": "allow"})

    def test_stop_block_becomes_continue(self):
        hook = self.hook("""print '{"decision":"block","reason":"finish the job"}'""")
        out = self.run_adapter("Stop", {"cwd": self.tmp.name}, hook)
        self.assertEqual(out, {"decision": "continue", "reason": "finish the job"})
        quiet = self.hook("exit 0")
        self.assertEqual(self.run_adapter("Stop", {"cwd": self.tmp.name}, quiet), {})

    def test_session_start_context_is_injected(self):
        hook = self.hook("""print '{"hookSpecificOutput":{"hookEventName":"SessionStart","additionalContext":"be calm"}}'""")
        out = self.run_adapter("SessionStart", {"cwd": self.tmp.name}, hook)
        self.assertEqual(out, {"injectSteps": [{"systemMessage": "be calm"}]})


if __name__ == "__main__":
    unittest.main()
