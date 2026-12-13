"""Tests for tools/hillclimb_waste.py: the waste moments of a hillclimb run, printed."""

import json
import os
import pathlib
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

from toolkit_paths import TOOLS_DIR

SCRIPT = pathlib.Path(os.environ.get("HILLCLIMB_WASTE_PATH") or TOOLS_DIR / "hillclimb_waste.py")
RUN_ID = "0123456789ab"


def row(kind, second, content):
    return {
        "type": kind,
        "timestamp": f"2026-11-29T10:00:{second:02d}.000Z",
        "requestId": f"r{second}",
        "message": {"role": kind, "content": content},
    }


def call_rows(call_id, second, command="ls", usage=None):
    use = {"type": "tool_use", "id": call_id, "name": "Bash", "input": {"command": command}}
    done = {"type": "tool_result", "tool_use_id": call_id, "content": "same", "is_error": False}
    call_row = row("assistant", second, [use])
    if usage:
        call_row["message"]["usage"] = usage
    return [call_row, row("user", second + 1, [done])]


class HillclimbWasteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.env = {**os.environ, "XDG_CACHE_HOME": str(self.root / "state")}

    def make_run(self, files, since_epoch=None):
        items = [
            {"item": f"t{number}", "kind": "transcript", "path": str(file), "session": "s", "agent_type": "top-level"}
            for number, file in enumerate(files, 1)
        ]
        run_dir = self.root / "state" / "hillclimb-reads" / RUN_ID
        run_dir.mkdir(parents=True)
        run_state = {"items": items, "groups": {}, "since_epoch": since_epoch, "until_epoch": None}
        (run_dir / "run.json").write_text(json.dumps(run_state), encoding="utf-8")

    def run_script(self, run_id, *extra):
        return subprocess.run(
            [sys.executable, str(SCRIPT), run_id, *extra], env=self.env, capture_output=True, text=True, timeout=60
        )

    def test_a_run_prints_both_sections_with_file_rows_times_and_cost(self):
        file = self.root / "work.jsonl"
        reference = {
            "type": "attachment",
            "timestamp": "2026-11-29T10:00:20.000Z",
            "attachment": {"type": "compact_file_reference", "filename": "/a", "displayPath": "a"},
        }
        rows = [
            *call_rows("a", 0),
            *call_rows("b", 2),
            *call_rows("c", 6, command="ls -la /tmp"),
            *call_rows("d", 8, command="ls -la /tmp"),
            reference,
        ]
        file.write_text("".join(json.dumps(each) + "\n" for each in rows), encoding="utf-8")
        self.make_run([file])
        result = self.run_script(RUN_ID)
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        toolkit_at = lines.index("Toolkit and model")
        harness_at = lines.index("Harness")
        toolkit_lines = lines[toolkit_at + 1 : harness_at]
        self.assertIn("Bash: ls -la /tmp", toolkit_lines[0])
        self.assertIn(
            "repeat | work.jsonl | #1,#4 2026-11-29T10:00:00.000Z..2026-11-29T10:00:03.000Z | Bash: ls",
            toolkit_lines[1],
        )
        self.assertIn("compact file reference", lines[harness_at + 1])
        self.assertIn("request: not read", result.stdout)
        self.assertIn("moments: 3 (1 harness-caused)", result.stdout)
        # two calls of '{"command":"ls"}' (16 chars) and a result of "same" (4 chars): 40 chars
        self.assertIn("item ~10 tokens (chars/4), request: not read", toolkit_lines[1])

    def test_two_runs_on_one_run_id_save_each_printed_moment_once(self):
        file = self.root / "work.jsonl"
        reference = {
            "type": "attachment",
            "timestamp": "2026-11-29T10:00:20.000Z",
            "attachment": {"type": "compact_file_reference", "filename": "/a", "displayPath": "a"},
        }
        rows = [
            *call_rows("a", 0),
            *call_rows("b", 2),
            *call_rows("c", 6, command="ls -la /tmp"),
            *call_rows("d", 8, command="ls -la /tmp"),
            reference,
        ]
        file.write_text("".join(json.dumps(each) + "\n" for each in rows), encoding="utf-8")
        self.make_run([file])
        first = self.run_script(RUN_ID)
        second = self.run_script(RUN_ID)
        printed = [line for line in first.stdout.splitlines() if " | " in line]
        self.assertEqual(len(printed), 3)
        moments_file = self.root / "state" / "hillclimb-reads" / RUN_ID / "moments.jsonl"
        saved = [json.loads(line) for line in moments_file.read_text().splitlines()]
        self.assertEqual([row["line"] for row in saved if row["record"] == "mechanical"], printed)
        self.assertEqual(len(saved), 3)
        self.assertEqual(stat.S_IMODE(moments_file.stat().st_mode), 0o600)
        self.assertTrue(first.stdout.endswith("(3 new, 0 already saved)\n"), first.stdout)
        self.assertTrue(second.stdout.endswith("(0 new, 3 already saved)\n"), second.stdout)

    def test_a_moment_with_usage_prints_the_request_input_tokens(self):
        file = self.root / "work.jsonl"
        usage = {"input_tokens": 100, "cache_read_input_tokens": 50}
        rows = [*call_rows("a", 0, usage=usage), *call_rows("b", 2, usage=usage)]
        file.write_text("".join(json.dumps(each) + "\n" for each in rows), encoding="utf-8")
        self.make_run([file])
        result = self.run_script(RUN_ID)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("request 300 input tokens (usage)", result.stdout)

    def test_a_collapse_file_is_a_moment_at_the_first_file_call_that_names_it_under_any_home(self):
        file = self.root / "work.jsonl"
        agent = {"type": "tool_use", "id": "g", "name": "Agent", "input": {"prompt": "edit ~/.claude/scripts/lib/a.py"}}
        read = {
            "type": "tool_use",
            "id": "r",
            "name": "Read",
            "input": {"file_path": "/home/u/dotfiles/claude/.claude/scripts/lib/a.py"},
        }
        rows = [
            row("assistant", 0, [agent]),
            row("assistant", 2, [read]),
            *call_rows("b", 4, command="python3 ~/.claude/scripts/lib/a.py"),
        ]
        file.write_text("".join(json.dumps(each) + "\n" for each in rows), encoding="utf-8")
        self.make_run([file])
        result = self.run_script(RUN_ID, "--collapse-file", "~/.claude/scripts/lib/a.py")
        self.assertEqual(result.returncode, 0, result.stderr)
        collapse_lines = [line for line in result.stdout.splitlines() if line.startswith("collapse |")]
        self.assertEqual(1, len(collapse_lines), result.stdout)
        self.assertIn("work.jsonl | #2,#2 ", collapse_lines[0])
        saved = (self.root / "state" / "hillclimb-reads" / RUN_ID / "moments.jsonl").read_text()
        kinds = [json.loads(line).get("kind") for line in saved.splitlines()]
        self.assertIn("collapse", kinds)

    def test_a_collapse_file_mentioned_in_content_or_a_search_pattern_is_not_a_moment(self):
        file = self.root / "work.jsonl"
        write = {
            "type": "tool_use",
            "id": "w",
            "name": "Write",
            "input": {"file_path": "/repo/doc.md", "content": "see scripts/lib/a.py"},
        }
        grep = {"type": "tool_use", "id": "s", "name": "Grep", "input": {"pattern": "scripts/lib/a.py"}}
        rows = [row("assistant", 0, [write]), row("assistant", 2, [grep])]
        file.write_text("".join(json.dumps(each) + "\n" for each in rows), encoding="utf-8")
        self.make_run([file])
        result = self.run_script(RUN_ID, "--collapse-file", "~/.claude/scripts/lib/a.py")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("collapse |", result.stdout)

    def test_an_unknown_run_exits_one_with_a_message(self):
        result = self.run_script("ffffffffffff")
        self.assertEqual(result.returncode, 1)
        self.assertIn("hillclimb_waste.py:", result.stderr)

    def test_a_missing_transcript_exits_one_and_the_rest_still_prints(self):
        file = self.root / "work.jsonl"
        rows = [*call_rows("a", 0), *call_rows("b", 2)]
        file.write_text("".join(json.dumps(each) + "\n" for each in rows), encoding="utf-8")
        self.make_run([file, self.root / "gone.jsonl"])
        result = self.run_script(RUN_ID)
        self.assertEqual(result.returncode, 1)
        self.assertIn("cannot read gone.jsonl", result.stderr)
        self.assertIn("repeat | work.jsonl", result.stdout)

    def test_a_transcript_written_before_the_window_is_counted_as_not_opened(self):
        file = self.root / "old.jsonl"
        file.write_text(json.dumps(call_rows("a", 0)[0]) + "\n", encoding="utf-8")
        os.utime(file, (1, 1))
        self.make_run([file], since_epoch=1000)
        result = self.run_script(RUN_ID)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("transcripts: 0 read, 1 not opened", result.stdout)

    def test_lines_not_read_are_counted_on_stdout_and_no_line_prints_without_them(self):
        file = self.root / "work.jsonl"
        good = "".join(json.dumps(each) + "\n" for each in call_rows("a", 0))
        file.write_text(good + "garbage\n" + "more garbage\n", encoding="utf-8")
        self.make_run([file])
        result = self.run_script(RUN_ID)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("lines not read: 2", result.stdout.splitlines())
        clean = self.root / "clean.jsonl"
        clean.write_text(good, encoding="utf-8")
        shutil.rmtree(self.root / "state")
        self.make_run([clean])
        result = self.run_script(RUN_ID)
        self.assertNotIn("lines not read", result.stdout)

    def test_steps_not_read_are_counted_on_stdout_and_not_printed(self):
        file = self.root / "work.jsonl"
        rows = call_rows("a", 0, command="echo 'unclosed")
        file.write_text("".join(json.dumps(each) + "\n" for each in rows), encoding="utf-8")
        self.make_run([file])
        result = self.run_script(RUN_ID)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("shell steps not read: 1", result.stdout.splitlines())
        self.assertNotIn("step not read", result.stderr)

    def test_no_steps_not_read_prints_no_line(self):
        file = self.root / "work.jsonl"
        file.write_text(json.dumps(call_rows("a", 0)[0]) + "\n", encoding="utf-8")
        self.make_run([file])
        result = self.run_script(RUN_ID)
        self.assertNotIn("shell steps not read", result.stdout)


if __name__ == "__main__":
    unittest.main()
