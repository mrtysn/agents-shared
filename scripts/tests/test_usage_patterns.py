#!/usr/bin/env python3
"""usage-survey.py counts a prompt that carries a pasted image and sums up how questions were
answered; find-repeated-user-prompts.py finds the short prompts typed again and again.

Fake transcripts in a temp dir; nothing in ~/.claude is read.
Run: python3 scripts/tests/test_usage_patterns.py
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent
SURVEY = SCRIPTS / "usage-survey.py"


def user(ts, content):
    return {"type": "user", "timestamp": ts, "message": {"content": content}}


def ask(ts, call_id, *questions):
    return {"type": "assistant", "timestamp": ts, "message": {"content": [
        {"type": "tool_use", "id": call_id, "name": "AskUserQuestion", "input": {"questions": [
            {"question": q, "header": "h", "multiSelect": multi,
             "options": [{"label": label, "description": "d"} for label in labels]}
            for q, multi, labels in questions]}}]}}


def answer(ts, call_id, text):
    return user(ts, [{"type": "tool_result", "tool_use_id": call_id, "content": text}])


class SurveyPatterns(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = Path(self.tmp.name) / "claude"
        path = self.cfg / "projects" / "-Users-x-dev-alpha" / "aaaa.jsonl"
        path.parent.mkdir(parents=True)
        colours = ["Red (Recommended)", "Green", "Blue"]
        entries = [
            user("2026-11-01T10:00:00Z", "fix the header"),
            user("2026-11-01T10:01:00Z", [{"type": "text", "text": "[Image #1] why is this cut off"},
                                          {"type": "image", "source": {"type": "base64", "data": ""}}]),
            ask("2026-11-01T10:02:00Z", "c1", ("Which colour?", False, colours), ("Which sizes?", True, ["S", "M", "L"])),
            answer("2026-11-01T10:02:30Z", "c1",
                   'User has answered your questions: "Which colour?"="Green", "Which sizes?"="S, L". '
                   "You can now continue with the user's answers in mind."),
            ask("2026-11-01T10:03:00Z", "c2", ("Which colour?", False, colours)),
            answer("2026-11-01T10:03:30Z", "c2",
                   'User has answered your questions: "Which colour?"="none of them, use the brand purple". '
                   "You can now continue with the user's answers in mind."),
            ask("2026-11-01T10:04:00Z", "c3", ("Which colour?", False, colours)),
            answer("2026-11-01T10:04:30Z", "c3", "The user doesn't want to proceed with this tool use. "
                                                 "The tool use was rejected."),
            ask("2026-11-01T10:05:00Z", "c4", ("Which colour?", False, colours)),
            answer("2026-11-01T10:05:30Z", "c4",
                   'User has answered your questions: "Which colour?"="Red (Recommended)". '
                   "You can now continue with the user's answers in mind."),
        ]
        path.write_text("".join(json.dumps(e) + "\n" for e in entries))

    def tearDown(self):
        self.tmp.cleanup()

    def survey(self, *args):
        env = dict(os.environ, HOME=self.tmp.name)
        return subprocess.run([sys.executable, str(SURVEY), "--config-dir", str(self.cfg), *args],
                              capture_output=True, text=True, env=env, check=True).stdout

    def test_prompt_with_a_pasted_image_is_a_typed_prompt(self):
        out = json.loads(self.survey("--json", "--no-index"))
        self.assertEqual(out["typed_prompts"], 2)
        self.assertEqual(out["typed_with_image"], 1)

    def test_ask_answers_counts_each_shape_and_the_pick_position(self):
        counts = {}
        for line in self.survey("--ask-answers").splitlines():
            parts = line.split()
            if len(parts) >= 3 and parts[-1].endswith("%"):
                counts[" ".join(parts[:-2])] = int(parts[-2])
        self.assertEqual(counts, {
            "picked one option": 2, "picked in a multi-select": 1, "typed their own answer": 1,
            "rejected (dialog dismissed)": 1, "option 1": 1, "option 2": 1})


class OneTypedPromptTest(unittest.TestCase):
    """usage-survey.py counts by the shared test in transcript_items.py: injected text is no prompt,
    a slash command is counted beside the prompts, and a queued prompt is one prompt, not two."""

    ENTRIES = [
        user("2026-11-01T10:00:00Z", "fix the header"),
        dict(user("2026-11-01T10:00:10Z", "Base directory for this skill: /x\n\nlong skill body"), isMeta=True),
        user("2026-11-01T10:00:20Z", "<command-name>/outstanding</command-name><command-message>outstanding</command-message>"),
        user("2026-11-01T10:00:30Z", "[Request interrupted by user]"),
        dict(user("2026-11-01T10:00:40Z", "This session is being continued from a previous one."), isCompactSummary=True),
        user("2026-11-01T10:00:50Z", "<task-notification>done</task-notification>"),
        {"type": "queue-operation", "operation": "enqueue", "timestamp": "2026-11-01T10:01:00Z", "content": "also check the footer"},
        user("2026-11-01T10:01:05Z", "also check the footer"),
        dict(user("2026-11-01T10:01:10Z", "a sub-agent's brief"), isSidechain=True),
    ]

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = Path(self.tmp.name) / "claude"
        self.path = self.cfg / "projects" / "-Users-x-dev-alpha" / "aaaa.jsonl"
        self.path.parent.mkdir(parents=True)
        self.path.write_text("".join(json.dumps(e) + "\n" for e in self.ENTRIES))

    def tearDown(self):
        self.tmp.cleanup()

    def test_survey_counts_only_what_a_person_typed(self):
        env = dict(os.environ, HOME=self.tmp.name)
        out = json.loads(subprocess.run(
            [sys.executable, str(SURVEY), "--config-dir", str(self.cfg), "--json", "--no-index"],
            capture_output=True, text=True, env=env, check=True).stdout)
        self.assertEqual(out["typed_prompts"], 2)          # the first prompt and the queued one, once
        self.assertEqual(out["slash"], {"/outstanding": 1} if "/outstanding" in out["slash"] else {"outstanding": 1})

    def test_entry_test_and_item_test_agree(self):
        sys.path.insert(0, str(SCRIPTS))
        import transcript_items as ti
        by_entry = [t for e in self.ENTRIES for t in ti.typed_prompt_texts(e)]
        rows = list(ti.items(str(self.path), want={"user"}))
        self.assertEqual(by_entry, [it["text"] for it in rows if ti.is_typed_prompt(it)])
        self.assertEqual([it["text"] for it in ti.typed_prompts(rows)], ["fix the header", "also check the footer"])


class RepeatedShortPrompts(unittest.TestCase):
    def test_counts_after_normalising_and_drops_long_and_rare_prompts(self):
        spec = importlib.util.spec_from_file_location("frup", SCRIPTS / "find-repeated-user-prompts.py")
        frup = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(frup)
        texts = ["Say it simpler", "say it simpler.", "[Image #2] say it simpler", "[Image #1]", "[Image #1]",
                 "[Image #1]", "done", "done", "one two three four five six seven", "one two three four five six seven",
                 "one two three four five six seven"]
        self.assertEqual(frup.repeated_short(texts, max_words=6, min_count=3), [("say it simpler", 3)])


if __name__ == "__main__":
    unittest.main()
