"""Tests for lib/transcript_anchors.py: which rows of a transcript are anchors, and why."""

import json
import pathlib
import sys
import tempfile
import unittest

from toolkit_paths import LIB_DIR

sys.path.insert(0, str(LIB_DIR))
import transcript_anchors as anchors
import transcript_pages
import transcript_time
import transcript_waste

STAMP = "2026-11-29T10:00:00.000Z"
EARLY_STAMP = "2026-11-29T08:00:00.000Z"
WINDOW_START = transcript_time.epoch_of_timestamp("2026-11-29T09:00:00.000Z")


def row(kind, **fields):
    return {"type": kind, "timestamp": STAMP, **fields}


def user(content, **fields):
    return row("user", message={"role": "user", "content": content}, **fields)


def call(name, call_id="c1", **tool_input):
    block = {"type": "tool_use", "id": call_id, "name": name, "input": tool_input}
    return row("assistant", message={"role": "assistant", "content": [block]})


def bash(command):
    return call("Bash", command=command)


def result(content, call_id="c1", **fields):
    return user([{"type": "tool_result", "tool_use_id": call_id, "content": content, **fields}])


def hook(**fields):
    return row("attachment", attachment={"type": "hook_success", "exitCode": 0, **fields})


def reads(count):
    return [call("Read", f"r{number}", file_path=f"/x/{number}") for number in range(count)]


class AnchorRowTests(unittest.TestCase):
    def anchors_of(self, rows, window=transcript_pages.OPEN_WINDOW):
        raw = "".join(json.dumps(found) + "\n" for found in rows).encode("utf-8")
        with tempfile.TemporaryDirectory() as folder:
            transcript_path = pathlib.Path(folder) / "s.jsonl"
            transcript_path.write_bytes(raw)
            return anchors.anchor_rows(transcript_path, raw, window)

    def test_each_kind_of_row(self):
        lookups = {number: {anchors.LOOKUP_RUN} for number in range(1, 5)}
        cases = {
            "failed result": ([result("boom", is_error=True)], {1: {anchors.FAILED}}),
            "empty result": ([result("No matches found")], {1: {anchors.EMPTY}}),
            "missing result": ([result("ls: cannot access 'x'")], {1: {anchors.FAILED}}),
            "hook that spoke": ([hook(content="stop that")], {1: {anchors.HOOK}}),
            "quiet hook": ([hook(stdout="{}")], {}),
            "oversized result": (
                [call("Read", file_path="/x"), result("x" * transcript_waste.OVERSIZED_CHARS)],
                {1: {anchors.MECHANICAL}, 2: {anchors.MECHANICAL}},
            ),
            "delegation call and result": (
                [call("Agent"), result("done")],
                {1: {anchors.DELEGATION}, 2: {anchors.DELEGATION}},
            ),
            "write": ([call("Edit", file_path="/x")], {1: {anchors.WRITE}}),
            "commit": ([bash("git commit -m x")], {1: {anchors.WRITE}}),
            "three lookups": (reads(3), {}),
            "four lookups": (reads(4), lookups),
            "inbound": ([row("queue-operation", operation="enqueue")], {1: {anchors.INBOUND}}),
            "human": ([user("hello")], {1: {anchors.HUMAN}}),
            "isMeta user row": ([user("note", isMeta=True)], {}),
            "agy user input": ([row("USER_INPUT", content="hi")], {1: {anchors.HUMAN}}),
            "agy write": ([row("PLANNER_RESPONSE", tool_calls=[{"name": "write_to_file"}])], {1: {anchors.WRITE}}),
        }
        for label, (rows, expected) in cases.items():
            with self.subTest(label):
                self.assertEqual(self.anchors_of(rows), expected)

    def test_a_row_outside_the_window_is_no_anchor(self):
        rows = [{**user("before"), "timestamp": EARLY_STAMP}, user("inside")]
        found = self.anchors_of(rows, transcript_pages.Window(since=WINDOW_START))
        self.assertEqual(found, {2: {anchors.HUMAN}})


class LookupCallTests(unittest.TestCase):
    def test_a_command_that_edits_or_commits_is_no_lookup(self):
        cases = {
            "sed -n 1p f": True,
            "sed -i s/a/b/ f": False,
            "sed --in-place s/a/b/ f": False,
            "sed -ni s/a/b/p f": False,
            "gsed -n 1p f": True,
            "git commit -m x": False,
        }
        for command, expected in cases.items():
            with self.subTest(command):
                self.assertIs(anchors.is_lookup_call("Bash", {"command": command}), expected)


if __name__ == "__main__":
    unittest.main()
