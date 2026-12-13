"""Tests for tools/moment_price.py: one priced line per moment, from an export file or session transcripts."""

import datetime
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

from toolkit_paths import TOOLS_DIR

SCRIPT = pathlib.Path(os.environ.get("MOMENT_PRICE_PATH") or TOOLS_DIR / "moment_price.py")
FIXTURES = pathlib.Path(__file__).resolve().parent / "fixtures"
RETRO = FIXTURES / "moment_price_retro_session.md"
ORDERS = FIXTURES / "moment_price_retro_session_orders.md"
SESSION_LINE = "# Session 7f3a2c: a title (repo: some-repo)\n"
SINCE = "2026-11-22T14:55:42.777Z"
UNTIL = "2026-11-22T14:58:10.000Z"
LIVE_HEADER = "ts\tmodel\tinput_tokens\tcache_creation_tokens\tcache_read_tokens\toutput_tokens\tduration_ms\n"
FIRST_ROW_TS = "2026-11-22T14:55:50.000Z"
LAST_ROW_TS = "2026-11-22T14:58:00.000Z"
LIVE_ROWS = f"{LIVE_HEADER}{FIRST_ROW_TS}\topus\t100\t50\t1000\t20\t4000\n{LAST_ROW_TS}\topus\t10\t0\t2000\t5\t4000\n"
# A one-block moment: the request row is stamped when the request ended, after the block's own time.
ONE_BLOCK_SESSION = "74021271-80fa-4df9-9ce4-9e067e2847ee"
ONE_BLOCK_SINCE = "2026-11-22T14:55:31.043Z"
ONE_BLOCK_UNTIL = "2026-11-22T14:55:33.322Z"
ONE_BLOCK_ROWS = f"{LIVE_HEADER}2026-11-22T14:55:33.340Z\topus\t7\t3\t900\t40\t4228\n"
QUERY_COLUMNS = "ts, model, input_tokens, cache_creation_tokens, cache_read_tokens, output_tokens, duration_ms"
# Three requests whose blocks sit at 08.841, 11.119 and 11.531, and 15.260; rows are stamped at each request's end.
THREE_REQUEST_SESSION = "830dde5d-1ee4-4874-8eda-2935f0fd379a"
THREE_REQUEST_SINCE = "2026-11-08T23:51:08.841Z"
THREE_REQUEST_UNTIL = "2026-11-08T23:51:15.260Z"
THREE_REQUEST_ROWS = (
    f"{LIVE_HEADER}"
    "2026-11-08T23:51:09.429Z\topus\t1\t0\t100\t10\t800\n"
    "2026-11-08T23:51:11.721Z\topus\t2\t0\t200\t20\t2000\n"
    "2026-11-08T23:51:15.606Z\topus\t4\t0\t400\t40\t1500\n"
)


class MomentPriceTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)
        self.config = self.folder / "config"
        self.env = {**os.environ, "PATH": os.pathsep.join(["/usr/bin", "/bin"]), "CLAUDE_CONFIG_DIR": str(self.config)}

    def run_script(self, *args):
        command = [sys.executable, str(SCRIPT), *map(str, args)]
        return subprocess.run(command, env=self.env, capture_output=True, text=True, timeout=60)

    def export(self, text):
        export_file = self.folder / "export.md"
        export_file.write_text(text)
        return export_file

    def live_args(self, session="7f3a-2c"):
        return ["price", "--session", session, "--since", SINCE, "--until", UNTIL]

    def test_both_real_fixtures_pass_check(self):
        for fixture, count in ((RETRO, 18), (ORDERS, 17)):
            with self.subTest(fixture.name):
                done = self.run_script("check", fixture)

                self.assertEqual((0, f"ok: {count} blocks\n"), (done.returncode, done.stdout))

    def test_a_range_of_opus_blocks_is_priced(self):
        done = self.run_script("price", RETRO, "1-6")

        expected = (
            "blocks 1-6 · 6 calls · 7 min · 167,480 tokens · opus 16,550 fresh / 149,550 cache read / 1,380 output\n"
        )
        self.assertEqual((0, expected), (done.returncode, done.stdout))

    def test_one_block_is_named_by_its_number(self):
        done = self.run_script("price", RETRO, "7")

        expected = (
            "blocks 7-7 · 1 calls · 0 min · 48,400 tokens · sonnet 6,000 fresh / 40,000 cache read / 2,400 output\n"
        )
        self.assertEqual(expected, done.stdout)

    def test_a_user_block_adds_time_but_no_call_or_tokens(self):
        done = self.run_script("price", RETRO, "0-8")

        expected = (
            "blocks 0-8 · 8 calls · 13 min · 264,670 tokens"
            " · opus 16,550 fresh / 149,550 cache read / 1,380 output"
            " · sonnet 6,300 fresh / 88,400 cache read / 2,490 output\n"
        )
        self.assertEqual(expected, done.stdout)

    def test_models_are_ordered_by_total_tokens_largest_first(self):
        text = SESSION_LINE + "## Block 1 · 09:01 · sonnet · 1 / 1 / 1\n## Block 2 · 09:02 · opus · 100 / 100 / 100\n"

        done = self.run_script("price", self.export(text), "1-2")

        expected = (
            "blocks 1-2 · 2 calls · 1 min · 303 tokens · opus 100 fresh / 100 cache read / 100 output"
            " · sonnet 1 fresh / 1 cache read / 1 output\n"
        )
        self.assertEqual(expected, done.stdout)

    def test_models_with_equal_totals_are_ordered_by_name(self):
        text = SESSION_LINE + "## Block 1 · 09:01 · zeta · 1 / 1 / 1\n## Block 2 · 09:02 · alpha · 1 / 1 / 1\n"

        done = self.run_script("price", self.export(text), "1-2")

        expected = (
            "blocks 1-2 · 2 calls · 1 min · 6 tokens · alpha 1 fresh / 1 cache read / 1 output"
            " · zeta 1 fresh / 1 cache read / 1 output\n"
        )
        self.assertEqual(expected, done.stdout)

    def test_json_carries_the_same_totals(self):
        done = self.run_script("price", RETRO, "7-9", "--json")

        price = json.loads(done.stdout)
        self.assertEqual(
            (3, 2, {"sonnet": {"fresh": 8100, "cache_read": 137100, "output": 3690}}),
            (price["calls"], price["minutes"], price["models"]),
        )

    def test_each_bad_shape_stops_with_file_line_and_expected_form(self):
        cases = {
            "bad header": (
                SESSION_LINE + "## Block 1 · 09:01 · opus · 4,200 / 18,000\n",
                "export.md:2",
                "bad block header",
            ),
            "out of order": (
                SESSION_LINE + "## Block 2 · 09:01 · user\n\n## Block 1 · 09:02 · user\n",
                "export.md:4",
                "increasing order",
            ),
            "repeated block number": (
                SESSION_LINE + "## Block 1 · 09:01 · user\n## Block 1 · 09:02 · user\n",
                "export.md:3",
                "increasing order",
            ),
            "empty file": ("", "export.md:1", "missing session line"),
            "unknown heading": (SESSION_LINE + "## Notes\n", "export.md:2", "bad block header"),
            "no session line": ("## Block 1 · 09:01 · user\n", "export.md:1", "expected # Session <id>: <title>"),
            "user with tokens": (
                SESSION_LINE + "## Block 1 · 09:01 · user · 1 / 2 / 3\n",
                "export.md:2",
                "carries no tokens",
            ),
            "assistant without tokens": (SESSION_LINE + "## Block 1 · 09:01 · opus\n", "export.md:2", "without tokens"),
            "hour out of range": (SESSION_LINE + "## Block 1 · 25:00 · user\n", "export.md:2", "bad time"),
            "minute out of range": (SESSION_LINE + "## Block 1 · 09:61 · user\n", "export.md:2", "bad time"),
        }
        for name, (text, where, reason) in cases.items():
            with self.subTest(name):
                done = self.run_script("check", self.export(text))

                self.assertEqual(1, done.returncode)
                self.assertIn(where, done.stderr.replace(str(self.folder) + "/", ""))
                self.assertIn(reason, done.stderr)
                self.assertEqual("", done.stdout)

    def test_a_bad_command_line_exits_2(self):
        cases = {
            "session without since": ["price", "--session", "7f3a-2c"],
            "session with a target": ["price", "--session", "7f3a-2c", "--since", SINCE, "--until", UNTIL, "extra"],
            "export with since": ["price", RETRO, "1-6", "--since", SINCE],
            "two ranges with since": ["price", RETRO, "1-2", "3-4", "--since", SINCE],
            "session with since and no until": ["price", "--session", "7f3a-2c", "--since", SINCE],
            "export with until": ["price", RETRO, "1-6", "--until", UNTIL],
            "price without a range": ["price", RETRO],
            "check with session": ["check", RETRO, "--session", "7f3a-2c"],
            "check with since": ["check", RETRO, "--since", SINCE],
            "check with until": ["check", RETRO, "--until", UNTIL],
            "check with extra args": ["check", RETRO, "extra"],
            "check with json": ["check", RETRO, "--json"],
        }
        for name, args in cases.items():
            with self.subTest(name):
                done = self.run_script(*args)

                self.assertEqual((2, ""), (done.returncode, done.stdout))
                self.assertIn("usage:", done.stderr)

    def test_a_bad_range_text_stops(self):
        cases = {"not a range": ("abc", "expected a block range"), "reversed": ("6-1", "first block is after the last")}
        for name, (range_text, reason) in cases.items():
            with self.subTest(name):
                done = self.run_script("price", RETRO, range_text)

                self.assertEqual((1, ""), (done.returncode, done.stdout))
                self.assertIn(reason, done.stderr)

    def test_a_range_outside_the_file_stops(self):
        done = self.run_script("price", RETRO, "5-40")

        self.assertEqual((1, ""), (done.returncode, done.stdout))
        self.assertIn("block 40 is not in the file", done.stderr)

    def test_a_missing_export_file_stops_with_a_message(self):
        missing = self.folder / "no-such-export.md"

        done = self.run_script("price", missing, "1-2")

        self.assertEqual((1, ""), (done.returncode, done.stdout))
        self.assertIn("cannot read", done.stderr)
        self.assertNotIn("Traceback", done.stderr)

    def test_a_range_whose_first_block_is_missing_stops(self):
        text = SESSION_LINE + "## Block 1 · 09:01 · user\n## Block 3 · 09:02 · user\n"

        done = self.run_script("price", self.export(text), "2-3")

        self.assertEqual((1, ""), (done.returncode, done.stdout))
        self.assertIn("block 2 is not in the file", done.stderr)

    def test_a_range_across_midnight_stops(self):
        text = SESSION_LINE + "## Block 1 · 23:50 · opus · 1 / 2 / 3\n## Block 2 · 00:10 · opus · 1 / 2 / 3\n"

        done = self.run_script("price", self.export(text), "1-2")

        self.assertEqual((1, ""), (done.returncode, done.stdout))
        self.assertIn("across midnight", done.stderr)

    def test_live_rows_are_summed_into_one_line(self):
        self.plant_rows(LIVE_ROWS)

        done = self.run_script(*self.live_args())

        expected = (
            f"{SINCE}..{UNTIL} (whole window) · 2 calls · 2 min · 3,185 tokens"
            " · opus 160 fresh / 3,000 cache read / 25 output\n"
        )
        self.assertEqual((0, expected), (done.returncode, done.stdout))

    def plant_rows(self, rows, session=None):
        """Write a session transcript for each live-window test from TSV rows (ts, model, tokens, duration_ms)."""
        sessions = [session] if session else ["7f3a-2c", ONE_BLOCK_SESSION, THREE_REQUEST_SESSION]
        records = []
        for idx, line in enumerate(rows.splitlines()[1:], start=1):
            if not line.strip():
                continue
            stamp, model, plain_in, cache_cr, cache_rd, out, duration_ms = line.split("\t")
            end_dt = datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
            start_dt = end_dt - datetime.timedelta(milliseconds=int(duration_ms))
            start_iso = start_dt.isoformat(timespec="milliseconds").replace("+00:00", "Z")
            records.append(json.dumps({"type": "user", "timestamp": start_iso}) + "\n")
            usage = {
                "input_tokens": int(plain_in),
                "cache_creation_input_tokens": int(cache_cr),
                "cache_read_input_tokens": int(cache_rd),
                "output_tokens": int(out),
            }
            records.append(
                json.dumps(
                    {
                        "type": "assistant",
                        "timestamp": stamp,
                        "message": {"id": f"msg_{idx}", "model": model, "usage": usage},
                    }
                )
                + "\n"
            )
        project = self.config / "projects" / "some-project"
        project.mkdir(parents=True, exist_ok=True)
        for sid in sessions:
            (project / f"{sid}.jsonl").write_text("".join(records))

    def test_a_bad_timestamp_stops_before_reading_session(self):
        for bad in ("notatime", "2026-13-45T00:00:00Z"):
            with self.subTest(bad):
                done = self.run_script("price", "--session", "7f3a-2c", "--since", bad, "--until", UNTIL)

                self.assertEqual((1, ""), (done.returncode, done.stdout))
                self.assertIn("expected an ISO timestamp", done.stderr)

    def test_live_rows_of_two_models_are_split_and_ordered_by_total_tokens(self):
        rows = (
            f"{LIVE_HEADER}{FIRST_ROW_TS}\tsonnet\t5\t5\t500\t10\t4000\n"
            f"2026-11-22T14:56:00.000Z\topus\t100\t50\t1000\t20\t4000\n"
            f"{LAST_ROW_TS}\topus\t10\t0\t2000\t5\t4000\n"
        )
        self.plant_rows(rows)

        done = self.run_script(*self.live_args())

        expected = (
            f"{SINCE}..{UNTIL} (whole window) · 3 calls · 2 min · 3,705 tokens"
            " · opus 160 fresh / 3,000 cache read / 25 output"
            " · sonnet 10 fresh / 500 cache read / 10 output\n"
        )
        self.assertEqual((0, expected), (done.returncode, done.stdout))

    def test_a_one_block_moment_finds_the_request_row_stamped_after_until(self):
        self.plant_rows(ONE_BLOCK_ROWS)

        done = self.run_script(
            "price", "--session", ONE_BLOCK_SESSION, "--since", ONE_BLOCK_SINCE, "--until", ONE_BLOCK_UNTIL
        )

        expected = (
            f"{ONE_BLOCK_SINCE}..{ONE_BLOCK_UNTIL} (whole window) · 1 calls · 0 min · 950 tokens"
            " · opus 10 fresh / 900 cache read / 40 output\n"
        )
        self.assertEqual((0, expected, ""), (done.returncode, done.stdout, done.stderr))

    def test_every_request_that_overlaps_the_window_is_priced(self):
        self.plant_rows(THREE_REQUEST_ROWS)

        done = self.run_script(
            "price",
            "--session",
            THREE_REQUEST_SESSION,
            "--since",
            THREE_REQUEST_SINCE,
            "--until",
            THREE_REQUEST_UNTIL,
            "--json",
        )

        price = json.loads(done.stdout)
        self.assertEqual((3, 7, 777), (price["calls"], price["models"]["opus"]["fresh"], price["tokens"]))

    def test_a_request_that_started_after_until_is_left_out(self):
        late_row = "2026-11-08T23:51:20.000Z\topus\t1000\t0\t0\t0\t1000\n"
        self.plant_rows(THREE_REQUEST_ROWS + late_row)

        done = self.run_script(
            "price",
            "--session",
            THREE_REQUEST_SESSION,
            "--since",
            THREE_REQUEST_SINCE,
            "--until",
            THREE_REQUEST_UNTIL,
            "--json",
        )

        price = json.loads(done.stdout)
        self.assertEqual(3, price["calls"])

    def test_a_request_that_started_exactly_at_until_is_priced_and_one_millisecond_later_is_not(self):
        on_the_edge = "2026-11-22T14:58:12.000Z\topus\t7\t0\t0\t0\t2000\n"
        just_after = "2026-11-22T14:58:12.001Z\topus\t1000\t0\t0\t0\t2000\n"
        self.plant_rows(LIVE_ROWS + on_the_edge + just_after)

        done = self.run_script(*self.live_args(), "--json")

        price = json.loads(done.stdout)
        self.assertEqual((3, 167), (price["calls"], price["models"]["opus"]["fresh"]))

    def test_live_minutes_are_the_window_not_the_rows(self):
        self.plant_rows(ONE_BLOCK_ROWS)

        done = self.run_script(
            "price",
            "--session",
            ONE_BLOCK_SESSION,
            "--since",
            "2026-11-22T14:55:00.000Z",
            "--until",
            "2026-11-22T14:56:00.000Z",
            "--json",
        )

        self.assertEqual(1, json.loads(done.stdout)["minutes"])

    def test_a_since_after_until_stops_with_a_reason(self):
        done = self.run_script("price", "--session", "7f3a-2c", "--since", UNTIL, "--until", SINCE)

        self.assertEqual((1, ""), (done.returncode, done.stdout))
        self.assertIn("--since is after --until; expected since <= until", done.stderr)

    def test_a_window_whose_only_row_started_after_until_is_a_stop(self):
        self.plant_rows(f"{LIVE_HEADER}2026-11-22T14:58:30.000Z\topus\t1\t0\t0\t0\t1000\n")

        done = self.run_script(*self.live_args())

        self.assertEqual((1, ""), (done.returncode, done.stdout))
        self.assertIn("no transcript calls", done.stderr)

    def test_json_on_the_live_path_carries_the_totals(self):
        self.plant_rows(LIVE_ROWS)

        done = self.run_script(*self.live_args(), "--json")

        price = json.loads(done.stdout)
        self.assertEqual(
            (2, 2, {"opus": {"fresh": 160, "cache_read": 3000, "output": 25}}, 3185),
            (price["calls"], price["minutes"], price["models"], price["tokens"]),
        )

    def test_a_window_with_no_rows_is_a_stop_not_a_zero_line(self):
        self.plant_rows(LIVE_HEADER)

        done = self.run_script(*self.live_args())

        self.assertEqual((1, ""), (done.returncode, done.stdout))
        self.assertIn("no transcript calls", done.stderr)

    def test_session_with_no_transcript_stops(self):
        done = self.run_script(*self.live_args("dead-beef-1234"))

        self.assertEqual((1, ""), (done.returncode, done.stdout))
        self.assertIn("dead-beef-1234", done.stderr)

    def test_a_session_id_that_could_carry_a_quote_is_refused(self):
        done = self.run_script(*self.live_args("x'; drop table t; --"))

        self.assertEqual(1, done.returncode)
        self.assertIn("expected a session id", done.stderr)

    # Several ranges of one moment.

    def window_args(self, *windows):
        args = ["price", "--session", "7f3a-2c"]
        for since, until in windows:
            args += ["--since", since, "--until", until]
        return args

    def priced_json(self, *args):
        done = self.run_script(*args, "--json")
        self.assertEqual(0, done.returncode, done.stderr)
        return json.loads(done.stdout)

    def timed_export(self, *blocks):
        """An export of opus blocks (1 / 2 / 3 tokens each), numbered from 1, at the given HH:MM times."""
        lines = [f"## Block {number} · {clock} · opus · 1 / 2 / 3" for number, clock in enumerate(blocks, start=1)]
        return self.export(SESSION_LINE + "\n".join(lines) + "\n")

    # A window pair on the first row, one on the last, and a row in the gap that no window reaches.
    FIRST_WINDOW = ("2026-11-22T14:55:40.000Z", "2026-11-22T14:56:00.000Z")
    SECOND_WINDOW = ("2026-11-22T14:57:50.000Z", "2026-11-22T14:58:10.000Z")
    GAP_ROW = "2026-11-22T14:56:30.000Z\tsonnet\t1000\t0\t0\t0\t1000\n"

    def test_two_short_block_ranges_far_apart_sum_only_those_two(self):
        done = self.run_script("price", RETRO, "1-2", "16-17")

        expected = (
            "blocks 1-2, 16-17 · 4 calls · 5 min · 130,460 tokens"
            " · opus 6,200 fresh / 79,800 cache read / 1,000 output"
            " · sonnet 400 fresh / 43,000 cache read / 60 output\n"
        )
        self.assertEqual((0, expected), (done.returncode, done.stdout))

    def test_a_comma_list_prints_the_line_of_the_space_list(self):
        pairs = [(("1-2,16-17",), ("1-2", "16-17")), (("1-2,16-17", "5"), ("1-2", "16-17", "5"))]
        for flags in ((), ("--json",)):
            for comma_form, space_form in pairs:
                with self.subTest(f"{comma_form} {flags}"):
                    comma = self.run_script("price", RETRO, *comma_form, *flags)
                    spaced = self.run_script("price", RETRO, *space_form, *flags)

                    self.assertEqual(0, comma.returncode, comma.stderr)
                    self.assertEqual((spaced.returncode, spaced.stdout), (comma.returncode, comma.stdout))

    def test_a_mixed_comma_and_space_list_names_each_range_in_the_label(self):
        done = self.run_script("price", RETRO, "1-2,16-17", "5")

        self.assertEqual(0, done.returncode, done.stderr)
        self.assertTrue(done.stdout.startswith("blocks 1-2, 16-17, 5-5 · "), done.stdout)

    def test_a_bad_part_of_a_comma_list_stops_the_call(self):
        cases = {
            "bad text": ("1-2,abc,16-17", "'abc': expected a block range <first>-<last> or <n>"),
            "empty part": ("1-2,,16-17", "'': expected a block range <first>-<last> or <n>"),
            "space in part": ("1-2, 16-17", "' 16-17': expected a block range <first>-<last> or <n>"),
            "trailing comma": ("1-2,16-17,", "'': expected a block range <first>-<last> or <n>"),
            "reversed": (
                "1-2,17-16",
                "'17-16': the first block is after the last; expected <first>-<last> with first <= last",
            ),
            "missing block": ("1-2,9999-10000", "block 9999 is not in the file (the range 9999-10000)"),
        }
        for name, (listed, named) in cases.items():
            with self.subTest(name):
                done = self.run_script("price", RETRO, listed)

                self.assertEqual((1, ""), (done.returncode, done.stdout))
                self.assertIn(named, done.stderr)
                self.assertNotIn(listed, done.stderr)

    def test_two_short_windows_far_apart_sum_only_those_two(self):
        first_row, last_row = LIVE_ROWS.splitlines(keepends=True)[1:]
        self.plant_rows(LIVE_HEADER + first_row + self.GAP_ROW + last_row)

        done = self.run_script(*self.window_args(self.FIRST_WINDOW, self.SECOND_WINDOW))

        label = (
            f"{self.FIRST_WINDOW[0]}..{self.FIRST_WINDOW[1]}, "
            f"{self.SECOND_WINDOW[0]}..{self.SECOND_WINDOW[1]} (whole window)"
        )
        expected = f"{label} · 2 calls · 1 min · 3,185 tokens · opus 160 fresh / 3,000 cache read / 25 output\n"
        self.assertEqual((0, expected), (done.returncode, done.stdout))

    def test_a_request_that_overlaps_two_disjoint_windows_is_counted_once(self):
        self.plant_rows(f"{LIVE_HEADER}{LAST_ROW_TS}\topus\t10\t0\t0\t0\t150000\n")
        windows = (("2026-11-22T14:55:30.000Z", "2026-11-22T14:55:40.000Z"), self.SECOND_WINDOW)

        price = self.priced_json(*self.window_args(*windows))

        self.assertEqual((1, 10), (price["calls"], price["tokens"]))

    def test_a_request_in_two_overlapping_windows_is_counted_once(self):
        self.plant_rows(LIVE_ROWS)
        windows = (
            ("2026-11-22T14:55:40.000Z", "2026-11-22T14:55:55.000Z"),
            ("2026-11-22T14:55:50.000Z", "2026-11-22T14:56:05.000Z"),
        )

        price = self.priced_json(*self.window_args(*windows))

        self.assertEqual((1, 1170), (price["calls"], price["tokens"]))

    def test_a_request_in_two_touching_windows_is_counted_once(self):
        self.plant_rows(f"{LIVE_HEADER}2026-11-22T14:55:55.000Z\topus\t10\t0\t0\t0\t4000\n")
        windows = (
            ("2026-11-22T14:55:40.000Z", "2026-11-22T14:55:55.000Z"),
            ("2026-11-22T14:55:55.000Z", "2026-11-22T14:56:05.000Z"),
        )

        price = self.priced_json(*self.window_args(*windows))

        self.assertEqual((1, 10, 0), (price["calls"], price["tokens"], price["minutes"]))

    def test_overlapping_block_ranges_count_a_block_once(self):
        one_range = self.priced_json("price", RETRO, "1-4")

        several = self.priced_json("price", RETRO, "1-3", "2-4")

        self.assertEqual("blocks 1-3, 2-4", several["label"])
        self.assertEqual({**one_range, "label": several["label"]}, several)

    def test_identical_ranges_count_once_and_the_label_shows_both(self):
        self.plant_rows(LIVE_ROWS)
        cases = {
            "export": (["price", RETRO, "1-2"], ["price", RETRO, "1-2", "1-2"], "blocks 1-2, 1-2"),
            "live": (
                self.window_args((SINCE, UNTIL)),
                self.window_args((SINCE, UNTIL), (SINCE, UNTIL)),
                f"{SINCE}..{UNTIL}, {SINCE}..{UNTIL} (whole window)",
            ),
        }
        for name, (once, twice, label) in cases.items():
            with self.subTest(name):
                single = self.priced_json(*once)

                doubled = self.priced_json(*twice)

                self.assertEqual(label, doubled["label"])
                self.assertEqual({**single, "label": label}, doubled)

    def test_adjacent_block_ranges_read_fewer_minutes_than_one_range(self):
        export = self.timed_export("09:00", "09:03", "09:06", "09:10")

        split = self.priced_json("price", export, "1-2", "3-4")
        whole = self.priced_json("price", export, "1-4")

        self.assertEqual(
            (whole["tokens"], whole["models"], 10, 7),
            (split["tokens"], split["models"], whole["minutes"], split["minutes"]),
        )

    def test_overlapping_windows_in_any_order_sum_the_same(self):
        self.plant_rows(LIVE_ROWS + "2026-11-22T14:56:45.000Z\topus\t10\t0\t0\t0\t4000\n")
        earlier = ("2026-11-22T14:55:40.000Z", "2026-11-22T14:56:30.000Z")
        later = ("2026-11-22T14:56:00.000Z", "2026-11-22T14:57:00.000Z")
        union = ("2026-11-22T14:55:40.000Z", "2026-11-22T14:57:00.000Z")

        in_order = self.priced_json(*self.window_args(earlier, later))
        reversed_order = self.priced_json(*self.window_args(later, earlier))
        one_window = self.priced_json(*self.window_args(union))

        self.assertEqual(f"{later[0]}..{later[1]}, {earlier[0]}..{earlier[1]} (whole window)", reversed_order["label"])
        self.assertEqual({**in_order, "label": reversed_order["label"]}, reversed_order)
        self.assertEqual(1, in_order["minutes"])
        self.assertEqual(one_window["minutes"], in_order["minutes"])

    def test_minutes_of_several_windows_round_once(self):
        stamps = ["14:55", "14:56", "14:57", "14:58"]
        rows = LIVE_HEADER + "".join(f"2026-11-22T{clock}:10.000Z\topus\t1\t0\t0\t0\t1000\n" for clock in stamps)
        self.plant_rows(rows)
        windows = [(f"2026-11-22T{clock}:00.000Z", f"2026-11-22T{clock}:20.000Z") for clock in stamps]

        price = self.priced_json(*self.window_args(*windows))

        self.assertEqual((4, 1), (price["calls"], price["minutes"]))

    def test_ranges_on_two_days_with_the_same_clock_times_add_their_minutes(self):
        export = self.timed_export("09:00", "09:10", "09:00", "09:10")

        price = self.priced_json("price", export, "1-2", "3-4")

        self.assertEqual((4, 20), (price["calls"], price["minutes"]))

    def test_a_merged_range_across_midnight_stops_the_call(self):
        export = self.timed_export("10:00", "00:05", "10:05", "00:10")

        done = self.run_script("price", export, "1-3", "2-4")

        self.assertEqual((1, ""), (done.returncode, done.stdout))
        self.assertEqual("moment_price price: 1-4: the range runs across midnight; split it at midnight\n", done.stderr)

    def test_a_range_across_midnight_among_overlapping_ranges_names_that_range(self):
        export = self.timed_export("23:50", "00:10", "23:55")

        done = self.run_script("price", export, "1-2", "2-3")

        self.assertEqual((1, ""), (done.returncode, done.stdout))
        self.assertEqual(
            "moment_price price: blocks 1-2: the range runs across midnight; split it at midnight\n", done.stderr
        )

    def test_a_comma_part_across_midnight_stops_the_call(self):
        export = self.timed_export("09:00", "09:05", "23:50", "00:10")

        done = self.run_script("price", export, "1-2,3-4")

        self.assertEqual((1, ""), (done.returncode, done.stdout))
        self.assertIn("blocks 3-4: the range runs across midnight", done.stderr)

    def test_a_bad_range_among_good_ones_stops_the_call(self):
        export = self.timed_export("09:00", "09:05", "23:50", "00:10", "00:20", "00:25")
        cases = {
            "bad text": ("abc", "expected a block range <first>-<last> or <n>"),
            "reversed": ("2-1", "the first block is after the last"),
            "missing block": ("9-10", "block 9 is not in the file (the range 9-10)"),
            "across midnight": ("3-4", "blocks 3-4: the range runs across midnight"),
        }
        positions = {"last": ("1-2", None), "first": (None, "1-2"), "middle": ("1-2", "5-6")}
        for name, (bad, reason) in cases.items():
            for position, (before, after) in positions.items():
                with self.subTest(f"{name} {position}"):
                    ranges = [text for text in (before, bad, after) if text]
                    done = self.run_script("price", export, *ranges)

                    self.assertEqual((1, ""), (done.returncode, done.stdout))
                    self.assertIn(bad, done.stderr)
                    self.assertIn(reason, done.stderr)

    def test_a_bad_window_among_good_ones_stops_before_reading_session(self):
        self.plant_rows(LIVE_ROWS)
        cases = {
            "bad timestamp": ((SINCE, "notatime"), "notatime", "expected an ISO timestamp"),
            "reversed": ((UNTIL, SINCE), f"{UNTIL}..{SINCE}", "--since is after --until"),
        }
        first = self.FIRST_WINDOW
        positions = {
            "last": lambda bad: (first, bad),
            "first": lambda bad: (bad, first),
            "middle": lambda bad: (first, bad, first),
        }
        for name, (bad, label, reason) in cases.items():
            for position, place in positions.items():
                with self.subTest(f"{name} {position}"):
                    done = self.run_script(*self.window_args(*place(bad)))

                    self.assertEqual((1, ""), (done.returncode, done.stdout))
                    self.assertIn(label, done.stderr)
                    self.assertIn(reason, done.stderr)

    def test_a_window_with_no_rows_among_good_ones_stops_the_call(self):
        self.plant_rows(LIVE_ROWS)
        empty_window = ("2026-11-22T10:00:00.000Z", "2026-11-22T10:00:10.000Z")

        done = self.run_script(*self.window_args(self.FIRST_WINDOW, empty_window))

        self.assertEqual((1, ""), (done.returncode, done.stdout))
        self.assertIn(f"{empty_window[0]}..{empty_window[1]}", done.stderr)
        self.assertIn("no transcript calls", done.stderr)
        self.assertNotIn("14:55:40", done.stderr)

    def test_unequal_since_and_until_counts_exit_2(self):
        cases = {"2/1": (2, 1), "1/2": (1, 2), "2/0": (2, 0), "0/2": (0, 2)}
        for name, (since_count, until_count) in cases.items():
            with self.subTest(name):
                args = ["price", "--session", "7f3a-2c"] + ["--since", SINCE] * since_count
                args += ["--until", UNTIL] * until_count

                done = self.run_script(*args)

                self.assertEqual((2, ""), (done.returncode, done.stdout))
                self.assertIn(
                    f"error: price --session <id> --since <ts> --until <ts>, one --until for each --since: "
                    f"got {since_count} --since and {until_count} --until\n",
                    done.stderr,
                )

    def test_a_lone_since_or_until_keeps_its_usage_text(self):
        cases = {"since": ["--since", SINCE], "until": ["--until", UNTIL]}
        for name, flag in cases.items():
            with self.subTest(name):
                done = self.run_script("price", "--session", "7f3a-2c", *flag)

                self.assertEqual((2, ""), (done.returncode, done.stdout))
                self.assertIn("error: price --session <id> --since <ts> --until <ts>\n", done.stderr)

    def test_a_single_pair_with_an_empty_since_or_until_keeps_its_usage_text(self):
        cases = {"empty since": ["--since", "", "--until", UNTIL], "empty until": ["--since", SINCE, "--until", ""]}
        for name, flag in cases.items():
            with self.subTest(name):
                done = self.run_script("price", "--session", "7f3a-2c", *flag)

                self.assertEqual((2, ""), (done.returncode, done.stdout))
                self.assertIn("error: price --session <id> --since <ts> --until <ts>\n", done.stderr)

    def test_an_empty_since_or_until_among_good_ones_exits_2(self):
        cases = {"empty since": ("", UNTIL), "empty until": (SINCE, "")}
        for name, bad in cases.items():
            with self.subTest(name):
                done = self.run_script(*self.window_args(self.FIRST_WINDOW, bad))

                self.assertEqual((2, ""), (done.returncode, done.stdout))

    def test_the_usage_check_comes_before_the_count_check(self):
        session = ["price", "--session", "7f3a-2c"]
        cases = {
            "empty since among two": [*session, "--since", "", "--since", SINCE, "--until", UNTIL],
            "target with unequal counts": [*session, "extra", "--since", SINCE, "--since", SINCE, "--until", UNTIL],
        }
        for name, args in cases.items():
            with self.subTest(name):
                done = self.run_script(*args)

                self.assertEqual((2, ""), (done.returncode, done.stdout))
                self.assertIn("error: price --session <id> --since <ts> --until <ts>\n", done.stderr)
                self.assertNotIn("got ", done.stderr)

    def test_a_bad_timestamp_is_named_before_a_bad_session_id(self):
        done = self.run_script("price", "--session", "zz", "--since", "notatime", "--until", UNTIL)

        self.assertEqual((1, ""), (done.returncode, done.stdout))
        self.assertIn("expected an ISO timestamp", done.stderr)
        self.assertNotIn("expected a session id", done.stderr)

    def test_an_empty_since_or_until_is_ignored_on_an_export_and_a_check(self):
        cases = {
            "price with empty since": ["price", RETRO, "1-6", "--since", ""],
            "check with empty until": ["check", RETRO, "--until", ""],
        }
        for name, args in cases.items():
            with self.subTest(name):
                done = self.run_script(*args)

                self.assertEqual(0, done.returncode, done.stderr)

    def test_a_bad_export_command_line_names_the_export_form(self):
        cases = {
            "export with since": ["price", RETRO, "1-6", "--since", SINCE],
            "two ranges with since": ["price", RETRO, "1-2", "3-4", "--since", SINCE],
            "export with until": ["price", RETRO, "1-6", "--until", UNTIL],
            "price without a range": ["price", RETRO],
        }
        for name, args in cases.items():
            with self.subTest(name):
                done = self.run_script(*args)

                self.assertEqual((2, ""), (done.returncode, done.stdout))
                self.assertIn("error: price <export.md> <first>-<last>\n", done.stderr)

    def test_a_user_only_range_alone_prices_zero_calls(self):
        text = SESSION_LINE + "## Block 1 · 09:00 · opus · 1 / 2 / 3\n## Block 2 · 09:05 · user\n"

        done = self.run_script("price", self.export(text), "2")

        self.assertEqual((0, "blocks 2-2 · 0 calls · 0 min · 0 tokens\n"), (done.returncode, done.stdout))

    def test_a_user_only_range_among_good_ones_adds_no_calls(self):
        text = SESSION_LINE + "## Block 1 · 09:00 · opus · 1 / 2 / 3\n## Block 2 · 09:05 · user\n"

        price = self.priced_json("price", self.export(text), "1", "2")

        self.assertEqual((1, 6), (price["calls"], price["tokens"]))

    def test_ranges_in_any_order_sum_the_same(self):
        in_order = self.priced_json("price", RETRO, "1-2", "16-17")

        reversed_order = self.priced_json("price", RETRO, "16-17", "1-2")

        self.assertEqual("blocks 16-17, 1-2", reversed_order["label"])
        self.assertEqual({**in_order, "label": reversed_order["label"]}, reversed_order)

    def test_json_of_several_ranges_has_the_same_five_keys(self):
        price = self.priced_json("price", RETRO, "1-2", "16-17")

        self.assertEqual(["label", "calls", "minutes", "tokens", "models"], list(price))

    def test_json_of_one_range_keeps_its_text(self):
        done = self.run_script("price", RETRO, "1-2", "--json")

        expected = (
            '{\n  "label": "blocks 1-2",\n  "calls": 2,\n  "minutes": 1,\n  "tokens": 46650,\n'
            '  "models": {\n    "opus": {\n      "fresh": 5100,\n      "cache_read": 40800,\n'
            '      "output": 750\n    }\n  }\n}\n'
        )
        self.assertEqual((0, expected), (done.returncode, done.stdout))

    def test_a_bad_single_range_keeps_its_stderr(self):
        midnight = self.timed_export("23:50", "00:10")
        cases = {
            "not a range": (RETRO, "abc", "moment_price price: 'abc': expected a block range <first>-<last> or <n>\n"),
            "reversed": (
                RETRO,
                "6-1",
                "moment_price price: '6-1': the first block is after the last; "
                "expected <first>-<last> with first <= last\n",
            ),
            "missing block": (
                RETRO,
                "5-40",
                f"moment_price price: {RETRO}: block 40 is not in the file (the range 5-40)\n",
            ),
            "across midnight": (
                midnight,
                "1-2",
                "moment_price price: blocks 1-2: the range runs across midnight; split it at midnight\n",
            ),
        }
        for name, (export, range_text, expected) in cases.items():
            with self.subTest(name):
                done = self.run_script("price", export, range_text)

                self.assertEqual((1, "", expected), (done.returncode, done.stdout, done.stderr))

    def test_one_window_with_no_rows_keeps_its_message(self):
        self.plant_rows(LIVE_HEADER)

        done = self.run_script(*self.live_args())

        expected = f"moment_price price: no transcript calls for session 7f3a-2c in the window {SINCE}..{UNTIL}\n"
        self.assertEqual(expected, done.stderr)

    # A session priced from its transcripts.

    TRANSCRIPT_SESSION = "4eec32e2-1966-42a2-97f9-7fbdb1197ac3"
    AGENT_ID = "a1b2c3d4e5f6a7b8"
    TRANSCRIPT_SINCE = "2026-11-22T14:55:00.000Z"
    TRANSCRIPT_UNTIL = "2026-11-22T14:56:00.000Z"

    @staticmethod
    def transcript_row(kind, clock, message_id=None, model="opus", tokens=(0, 0, 0, 0)):
        row = {"type": kind, "timestamp": f"2026-11-22T14:{clock}.000Z"}
        if kind == "assistant":
            usage = dict(
                zip(
                    ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"),
                    tokens,
                    strict=True,
                )
            )
            row["message"] = {"id": message_id, "model": model, "usage": usage}
        return json.dumps(row) + "\n"

    def plant_transcripts(self):
        """A session file (one message id on two rows, a `<synthetic>` row) and one subagent file."""
        project = self.config / "projects" / "some-project"
        (project / self.TRANSCRIPT_SESSION / "subagents").mkdir(parents=True)
        top_rows = [
            self.transcript_row("user", "55:30"),
            self.transcript_row("assistant", "55:35", "msg_1", tokens=(1, 10, 100, 5)),
            self.transcript_row("assistant", "55:40", "msg_1", tokens=(2, 20, 200, 50)),
            self.transcript_row("assistant", "55:45", "msg_s", model="<synthetic>"),
        ]
        (project / f"{self.TRANSCRIPT_SESSION}.jsonl").write_text("".join(top_rows))
        agent_rows = [
            self.transcript_row("user", "55:41"),
            self.transcript_row("assistant", "55:50", "msg_2", tokens=(4, 0, 400, 40)),
        ]
        agent_file = project / self.TRANSCRIPT_SESSION / "subagents" / f"agent-{self.AGENT_ID}.jsonl"
        agent_file.write_text("".join(agent_rows))

    def test_a_session_is_priced_from_its_transcripts_with_each_call_once(self):
        self.plant_transcripts()

        done = self.run_script(
            "price",
            "--session",
            self.TRANSCRIPT_SESSION,
            "--since",
            self.TRANSCRIPT_SINCE,
            "--until",
            self.TRANSCRIPT_UNTIL,
        )

        expected = (
            f"{self.TRANSCRIPT_SINCE}..{self.TRANSCRIPT_UNTIL} (whole window) · 2 calls · 1 min · 716 tokens"
            " · opus 26 fresh / 600 cache read / 90 output\n"
        )
        self.assertEqual((0, expected, ""), (done.returncode, done.stdout, done.stderr))

    def test_an_agent_id_is_priced_from_its_own_transcript(self):
        self.plant_transcripts()

        done = self.run_script(
            "price", "--session", self.AGENT_ID, "--since", self.TRANSCRIPT_SINCE, "--until", self.TRANSCRIPT_UNTIL
        )

        expected = (
            f"{self.TRANSCRIPT_SINCE}..{self.TRANSCRIPT_UNTIL} (whole window) · 1 calls · 1 min · 444 tokens"
            " · opus 4 fresh / 400 cache read / 40 output\n"
        )
        self.assertEqual((0, expected, ""), (done.returncode, done.stdout, done.stderr))

    def test_rows_and_call_ids_price_only_selected_calls_not_others_in_window(self):
        project = self.config / "projects" / "some-project"
        project.mkdir(parents=True)
        rows = [
            json.dumps(
                {"type": "user", "timestamp": "2026-11-22T14:55:30.000Z", "message": {"role": "user", "content": "hi"}}
            )
            + "\n",
            json.dumps(
                {
                    "type": "assistant",
                    "timestamp": "2026-11-22T14:55:35.000Z",
                    "message": {
                        "id": "msg_wasted",
                        "model": "opus",
                        "usage": {
                            "input_tokens": 10,
                            "cache_creation_input_tokens": 0,
                            "cache_read_input_tokens": 100,
                            "output_tokens": 20,
                        },
                        "content": [{"type": "tool_use", "id": "toolu_wasted", "name": "Bash", "input": {}}],
                    },
                }
            )
            + "\n",
            json.dumps(
                {
                    "type": "user",
                    "timestamp": "2026-11-22T14:55:36.000Z",
                    "message": {
                        "role": "user",
                        "content": [{"type": "tool_result", "tool_use_id": "toolu_wasted", "content": "ok"}],
                    },
                }
            )
            + "\n",
            json.dumps(
                {
                    "type": "assistant",
                    "timestamp": "2026-11-22T14:55:37.000Z",
                    "message": {
                        "id": "msg_other",
                        "model": "opus",
                        "usage": {
                            "input_tokens": 900,
                            "cache_creation_input_tokens": 0,
                            "cache_read_input_tokens": 9000,
                            "output_tokens": 100,
                        },
                        "content": [{"type": "text", "text": "done"}],
                    },
                }
            )
            + "\n",
        ]
        (project / f"{self.TRANSCRIPT_SESSION}.jsonl").write_text("".join(rows))

        by_row = self.priced_json("price", "--session", self.TRANSCRIPT_SESSION, "--rows", "3")
        by_call = self.priced_json("price", "--session", self.TRANSCRIPT_SESSION, "--call", "toolu_wasted")
        self.assertEqual((1, 130, "rows 3"), (by_row["calls"], by_row["tokens"], by_row["label"]))
        self.assertEqual((1, 130, "calls toolu_wasted"), (by_call["calls"], by_call["tokens"], by_call["label"]))

    def test_run_cost_prints_readers_and_main_tokens_by_model(self):
        state = self.folder / "state"
        run_id = "abcdef123456"
        run_dir = state / "hillclimb-reads" / run_id
        run_dir.mkdir(parents=True)
        main_session = self.TRANSCRIPT_SESSION
        print_id = "0123456789abcdef"
        project = self.config / "projects" / "some-project"
        (project / main_session / "subagents").mkdir(parents=True)
        # One call before the run (excluded) and one call during the run (included).
        top_rows = [
            self.transcript_row("assistant", "55:00", "msg_before", model="opus", tokens=(900, 0, 9000, 100)),
            self.transcript_row("assistant", "56:10", "msg_main", model="opus", tokens=(50, 0, 500, 25)),
        ]
        (project / f"{main_session}.jsonl").write_text("".join(top_rows))
        reader_rows = [
            json.dumps(
                {
                    "type": "user",
                    "timestamp": "2026-11-22T14:56:05.000Z",
                    "message": {
                        "role": "user",
                        "content": [
                            {"type": "tool_result", "tool_use_id": "t1", "content": f"=== print {print_id} ==="}
                        ],
                    },
                }
            )
            + "\n",
            self.transcript_row("assistant", "56:08", "msg_reader", model="sonnet", tokens=(20, 0, 200, 10)),
        ]
        (project / main_session / "subagents" / f"agent-{self.AGENT_ID}.jsonl").write_text("".join(reader_rows))
        started = datetime.datetime(2026, 11, 22, 14, 56, 0, tzinfo=datetime.timezone.utc).timestamp()
        (run_dir / "run.json").write_text(
            json.dumps(
                {
                    "run_id": run_id,
                    "scope": {"explicit": [], "current": main_session},
                    "items": [],
                    "groups": {},
                    "started_epoch": started,
                }
            )
        )
        (run_dir / "reads.jsonl").write_text(
            json.dumps(
                {
                    "kind": "print",
                    "item": "x",
                    "page": 1,
                    "hash": "h",
                    "print_id": print_id,
                    "session": main_session,
                }
            )
            + "\n"
        )
        env = {**self.env, "XDG_CACHE_HOME": str(state)}
        done = subprocess.run(
            [sys.executable, str(SCRIPT), "run-cost", run_id], env=env, capture_output=True, text=True, timeout=60
        )
        self.assertEqual(0, done.returncode, done.stderr)
        expected = (
            f"run {run_id} cost · 805 tokens"
            " · readers (1 calls): sonnet 20 fresh / 200 cache read / 10 output"
            " · main (1 calls): opus 50 fresh / 500 cache read / 25 output\n"
        )
        self.assertEqual(expected, done.stdout)

    def test_run_cost_reads_agy_readers_and_main_when_print_session_is_null(self):
        brain = self.folder / "agy-brain"
        main_id = "f98582d6-431f-4729-9c98-ed1043644b55"
        reader_a = "aaaaaaaa-1111-4111-8111-111111111111"
        reader_b = "bbbbbbbb-2222-4222-8222-222222222222"
        started = datetime.datetime(2026, 12, 7, 1, 30, 0, tzinfo=datetime.timezone.utc).timestamp()

        def write_agy(conv_id, rows):
            log = brain / conv_id / ".system_generated" / "logs" / "transcript.jsonl"
            log.parent.mkdir(parents=True, exist_ok=True)
            log.write_text("\n".join(json.dumps(row) for row in rows) + "\n")

        write_agy(
            main_id,
            [
                {
                    "step_index": 0,
                    "type": "PLANNER_RESPONSE",
                    "created_at": "2026-12-07T01:20:00Z",
                    "model": "gemini-4-neon",
                    "input_tokens": 999,
                    "cache_read_tokens": 0,
                    "output_tokens": 1,
                },
                {
                    "step_index": 1,
                    "type": "PLANNER_RESPONSE",
                    "created_at": "2026-12-07T01:30:10Z",
                    "model": "gemini-4-neon",
                    "input_tokens": 100,
                    "cache_read_tokens": 400,
                    "output_tokens": 20,
                    "tool_calls": [
                        {"name": "invoke_subagent", "args": {"Role": '"Reader t1"'}},
                        {"name": "invoke_subagent", "args": {"Role": '"Reader t2"'}},
                    ],
                },
                {
                    "step_index": 2,
                    "type": "GENERIC",
                    "created_at": "2026-12-07T01:30:11Z",
                    "content": f'Created the following subagent: {{"conversationId": "{reader_a}"}}',
                },
                {
                    "step_index": 3,
                    "type": "GENERIC",
                    "created_at": "2026-12-07T01:30:12Z",
                    "content": f'Created the following subagent: {{"conversationId": "{reader_b}"}}',
                },
            ],
        )
        write_agy(
            reader_a,
            [
                {
                    "step_index": 0,
                    "type": "PLANNER_RESPONSE",
                    "created_at": "2026-12-07T01:30:20Z",
                    "model": "gemini-4-hydrogen",
                    "input_tokens": 10,
                    "cache_read_tokens": 100,
                    "output_tokens": 5,
                },
                {
                    "step_index": 1,
                    "type": "GENERIC",
                    "created_at": "2026-12-07T01:30:21Z",
                    "content": "=== page 1 of 2 (print aaaa1111bbbb2222) ===",
                },
            ],
        )
        write_agy(
            reader_b,
            [
                {
                    "step_index": 0,
                    "type": "PLANNER_RESPONSE",
                    "created_at": "2026-12-07T01:30:25Z",
                    "model": "gemini-4-hydrogen",
                    "input_tokens": 20,
                    "cache_read_tokens": 200,
                    "output_tokens": 15,
                },
                {
                    "step_index": 1,
                    "type": "GENERIC",
                    "created_at": "2026-12-07T01:30:26Z",
                    "content": "=== page 2 of 2 (print cccc3333dddd4444) ===",
                },
            ],
        )

        state = self.folder / "state"
        run_id = "abcdef000001"
        run_dir = state / "hillclimb-reads" / run_id
        run_dir.mkdir(parents=True)
        (run_dir / "run.json").write_text(
            json.dumps(
                {
                    "run_id": run_id,
                    "scope": {"explicit": [main_id], "current": None},
                    "items": [],
                    "groups": {},
                    "started_epoch": started,
                }
            )
        )
        (run_dir / "reads.jsonl").write_text(
            "\n".join(
                json.dumps(row)
                for row in (
                    {
                        "kind": "print",
                        "item": "x",
                        "page": 1,
                        "hash": "h1",
                        "print_id": "aaaa1111bbbb2222",
                        "session": None,
                    },
                    {
                        "kind": "print",
                        "item": "x",
                        "page": 2,
                        "hash": "h2",
                        "print_id": "cccc3333dddd4444",
                        "session": None,
                    },
                )
            )
            + "\n"
        )

        env = {**self.env, "XDG_CACHE_HOME": str(state), "AGY_BRAIN_DIR": str(brain)}
        done = subprocess.run(
            [sys.executable, str(SCRIPT), "run-cost", run_id], env=env, capture_output=True, text=True, timeout=60
        )
        self.assertEqual(0, done.returncode, done.stderr)
        expected = (
            f"run {run_id} cost · 870 tokens"
            " · readers (2 calls): gemini-4-hydrogen 30 fresh / 300 cache read / 20 output"
            " · main (1 calls): gemini-4-neon 100 fresh / 400 cache read / 20 output\n"
        )
        self.assertEqual(expected, done.stdout)


if __name__ == "__main__":
    unittest.main()
