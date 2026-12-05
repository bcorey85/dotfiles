"""Tests for lib/run_rendering.py through tools/hillclimb_reads.py: one transcript at a time, stale files not opened,
the two count lines."""
import contextlib
import io
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest
import weakref
from unittest import mock

from toolkit_paths import LIB_DIR

sys.path.insert(0, str(LIB_DIR))
import test_hillclimb_reads as reads
import transcript_pages
import transcript_time

WINDOW_START = "2026-11-29T09:00:00Z"
STALE_EPOCH = transcript_time.epoch_of_timestamp("2026-11-29T08:00:00Z")
SHARED_BLOCK = "a shared block line\n" * 30
NAMED_STORED = "named.txt"


class RenderSpy:
    """Stands in for transcript_pages.render_transcript: calls the real one and records which earlier renderings are
    still alive when the next render starts."""

    def __init__(self):
        self.refs = []
        self.alive_at_next_render = []
        self.real = transcript_pages.render_transcript

    def __call__(self, *arguments, **keywords):
        self.alive_at_next_render.extend(ref for ref in self.refs if ref() is not None)
        result = self.real(*arguments, **keywords)
        self.refs.append(weakref.ref(result))
        return result


class RunRenderingCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = pathlib.Path(self.tmp.name)
        self.config = root / "config"
        self.state = root / "state"
        self.project = self.config / "projects" / "-proj"
        self.project.mkdir(parents=True)
        self.env = {**os.environ, "CLAUDE_CONFIG_DIR": str(self.config), "XDG_STATE_HOME": str(self.state)}
        self.env.pop(reads.SESSION_ENV, None)

    def write(self, name, rows, mtime=None):
        file = self.project / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        if mtime is not None:
            os.utime(file, (mtime, mtime))
        return file

    def run_script(self, *args):
        return subprocess.run([sys.executable, str(reads.SCRIPT), *args], env=self.env, capture_output=True,
                              text=True, timeout=60)

    def listed(self, *args):
        result = self.run_script("list", *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.split()[1], result.stdout

    def next_page(self, run, group, *extra):
        """The stdout of one in-process `next`, which the caller runs under the patched environment."""
        module = reads.load_script_module()
        parser = module.build_reads_parser()
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            module.cmd_next(parser.parse_args(["next", run, group, *extra]))
        return output.getvalue()

    def in_window_rows(self, text=reads.LONG_LINE):
        return [reads.user_row("hello", "2026-11-29T12:00:00.000Z"),
                reads.assistant_row(text, "2026-11-29T12:00:01.000Z")]


class OneRenderingAtATimeTests(RunRenderingCase):
    def test_no_two_transcript_renderings_are_alive_during_list_and_check(self):
        sessions = [reads.session_id(number) for number in range(1, 7)]
        for number, session in enumerate(sessions, 1):
            rows = [reads.user_row(f"own {number}", reads.stamp_at(0)),
                    reads.assistant_row(SHARED_BLOCK, reads.stamp_at(1))]
            self.write(f"{session}.jsonl", rows)
        spy = RenderSpy()
        module = reads.load_script_module()
        parser = module.build_reads_parser()
        output = io.StringIO()
        with mock.patch.dict(os.environ, self.env), mock.patch.object(transcript_pages, "render_transcript", spy):
            with contextlib.redirect_stdout(output):
                module.cmd_list(parser.parse_args(["list", *sessions]))
            run = output.getvalue().split()[1]
            with contextlib.redirect_stdout(io.StringIO()):
                module.cmd_check(parser.parse_args(["check", run]))
        self.assertGreaterEqual(len(spy.refs), 3 * len(sessions), "two list passes and one check pass")
        self.assertEqual(spy.alive_at_next_render, [])

    def test_next_with_a_quote_renders_one_transcript_at_a_time_and_the_shared_holder_once(self):
        sessions = [reads.session_id(number) for number in range(1, 6)]
        blocks = [f"shared block {number} line\n" * 30 for number in range(4)]
        for number, session in enumerate(sessions, 1):
            rows = [reads.user_row(f"own {number}", reads.stamp_at(0))]
            rows += [reads.assistant_row(block, reads.stamp_at(index + 1)) for index, block in enumerate(blocks)]
            self.write(f"{session}.jsonl", rows)
        run, _text = self.listed(*sessions)
        saved = json.loads((self.state / "hillclimb-reads" / run / "run.json").read_text())
        shared = [entry for entry in saved["items"] if entry["kind"] == "shared block"]
        self.assertEqual(len(shared), len(blocks))
        spy = RenderSpy()
        with mock.patch.dict(os.environ, self.env, clear=True), \
                mock.patch.object(transcript_pages, "render_transcript", spy):
            printed = self.next_page(run, "shared1")
            renders_of_first_call = len(spy.refs)
            block_line = re.search(r"^shared block \d line$", printed, re.MULTILINE).group()
            quote = f"{block_line}\n{block_line}"
            self.assertGreaterEqual(len(quote), 30)
            quoted = self.next_page(run, "shared1", "--quote", quote)
        self.assertNotIn("NEEDS A QUOTE", quoted)
        self.assertLessEqual(renders_of_first_call, 2, "one render to collect the group's texts, one to print")
        self.assertLessEqual(len(spy.refs) - renders_of_first_call, 2)
        self.assertEqual(spy.alive_at_next_render, [])

    def test_next_without_and_with_a_quote_keeps_no_transcript_rendering_alive_in_a_transcript_group(self):
        sessions = [reads.session_id(number) for number in range(1, 4)]
        for session in sessions:
            self.write(f"{session}.jsonl", self.in_window_rows(f"{reads.LONG_LINE} of transcript {session}"))
        run, _text = self.listed(*sessions)
        spy = RenderSpy()
        with mock.patch.dict(os.environ, self.env, clear=True), \
                mock.patch.object(transcript_pages, "render_transcript", spy):
            printed = self.next_page(run, "t1")
            self.assertIn(reads.LONG_LINE, printed)
            quoted = self.next_page(run, "t1", "--quote", reads.LONG_LINE)
        self.assertNotIn("NEEDS A QUOTE", quoted)
        self.assertEqual(spy.alive_at_next_render, [])

    def test_five_transcripts_that_share_a_block_give_one_shared_item_held_by_the_smallest_item_id(self):
        sessions = [reads.session_id(number) for number in (3, 1, 2, 5, 4)]
        for session in sessions:
            rows = [reads.user_row(f"own {session}", reads.stamp_at(0)),
                    reads.assistant_row(SHARED_BLOCK, reads.stamp_at(1))]
            self.write(f"{session}.jsonl", rows)
        run, _text = self.listed(*sessions)
        saved = json.loads((self.state / "hillclimb-reads" / run / "run.json").read_text())
        shared = [entry for entry in saved["items"] if entry["kind"] == "shared block"]
        self.assertEqual(len(shared), 1)
        self.assertEqual(shared[0]["holder"], f"transcript:-proj/{reads.session_id(1)}.jsonl")


class StaleFileTests(RunRenderingCase):
    def test_a_transcript_written_before_the_window_prints_no_page_in_list_or_check(self):
        stale, live = reads.session_id(1), reads.session_id(2)
        self.write(f"{stale}.jsonl", self.in_window_rows(), mtime=STALE_EPOCH)
        self.write(f"{live}.jsonl", self.in_window_rows("a line of the live transcript"))
        run, text = self.listed(stale, live, "--since", WINDOW_START)
        self.assertNotIn(f"{stale}.jsonl", text)
        self.assertIn("transcripts: 1", text)
        checked = self.run_script("check", run)
        self.assertNotIn(f"{stale}.jsonl", checked.stdout)
        self.assertRegex(checked.stdout, r"read 0 of 1 transcripts, 0 of 1 pages")

    def test_a_missing_transcript_stays_gone_and_is_not_in_the_no_row_count(self):
        gone, live = reads.session_id(1), reads.session_id(2)
        self.write(f"{gone}.jsonl", self.in_window_rows())
        self.write(f"{live}.jsonl", self.in_window_rows("a line of the live transcript"))
        run, _text = self.listed(gone, live)
        (self.project / f"{gone}.jsonl").unlink()
        again = self.run_script("list", "--run", run)
        self.assertIn(f"{gone}.jsonl top-level GONE", again.stdout)
        self.assertNotIn("items with no row in the window", again.stdout)
        checked = self.run_script("check", run)
        self.assertIn(f"{gone}.jsonl (top-level): gone from the disk", checked.stdout)

    def test_a_missing_transcript_stays_gone_with_a_window_and_reads_as_no_old_file(self):
        gone, live = reads.session_id(1), reads.session_id(2)
        self.write(f"{gone}.jsonl", self.in_window_rows())
        self.write(f"{live}.jsonl", self.in_window_rows("a line of the live transcript"))
        run, _text = self.listed(gone, live, "--since", WINDOW_START)
        (self.project / f"{gone}.jsonl").unlink()
        again = self.run_script("list", "--run", run)
        self.assertIn(f"{gone}.jsonl top-level GONE", again.stdout)
        self.assertNotIn("no row in the window", again.stdout)
        checked = self.run_script("check", run)
        self.assertIn(f"{gone}.jsonl (top-level): gone from the disk", checked.stdout)
        self.assertNotIn("no row in the window", checked.stdout)

    def test_an_old_unnamed_stored_file_is_no_item_and_an_old_named_one_prints_in_its_row(self):
        session = reads.session_id(1)
        rows = [reads.user_row("hello", "2026-11-29T12:00:00.000Z"),
                reads.result_row(reads.PERSISTED.format(name=NAMED_STORED), "2026-11-29T12:00:01.000Z")]
        self.write(f"{session}.jsonl", rows)
        folder = self.project / session / "tool-results"
        folder.mkdir(parents=True)
        for name in (NAMED_STORED, "old-unnamed.txt", "fresh-unnamed.txt"):
            (folder / name).write_text(reads.LONG_LINE + "\n")
        for name in (NAMED_STORED, "old-unnamed.txt"):
            os.utime(folder / name, (STALE_EPOCH, STALE_EPOCH))
        run, text = self.listed(session, "--since", WINDOW_START)
        self.assertNotIn("old-unnamed.txt", text)
        self.assertIn("fresh-unnamed.txt stored result", text)
        shown = self.run_script("show", run, f"{session}.jsonl", "1")
        self.assertIn(f"[stored result {NAMED_STORED}]\n{reads.LONG_LINE}\n", shown.stdout)


class CountLineTests(RunRenderingCase):
    def test_list_prints_one_count_line_for_items_with_no_row_and_one_for_other_files(self):
        no_row, unopened, live = reads.session_id(1), reads.session_id(2), reads.session_id(3)
        self.write(f"{no_row}.jsonl", [reads.user_row("early", "2026-11-29T10:00:00.000Z")])
        self.write(f"{unopened}.jsonl", self.in_window_rows(), mtime=STALE_EPOCH)
        self.write(f"{live}.jsonl", self.in_window_rows("a line of the live transcript"))
        for name, size in (("a.txt", 5), ("b.txt", 7)):
            file = self.project / no_row / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text("x" * size)
        _run, text = self.listed(no_row, unopened, live, "--since", "2026-11-29T11:00:00Z")
        counts = r"^items with no row in the window: 2 \(1 not opened: last written before it\)$"
        self.assertRegex(text, re.compile(counts, re.MULTILINE))
        self.assertRegex(text, re.compile(r"^files that are not transcripts: 2, 12 bytes$", re.MULTILINE))
        self.assertNotIn("file that is not a transcript", text)
        self.assertNotIn(f"{no_row}.jsonl", text)
        self.assertNotIn(f"{unopened}.jsonl", text)


if __name__ == "__main__":
    unittest.main()
