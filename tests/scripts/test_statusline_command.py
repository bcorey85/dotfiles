"""Tests for statusline-command.sh: the weekly reading it saves on each render and `--weekly` prints."""

import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from toolkit_paths import CLAUDE_DIR

SCRIPT = pathlib.Path(os.environ.get("STATUSLINE_SCRIPT") or CLAUDE_DIR / "statusline-command.sh")
WORK_FOLDER_NAME = "work"
DAY = 86400
HOUR = 3600
# The render of status_json(resets_at=<past>) with the default percent: the reset time reads 0s, so the bytes are fixed.
EXPECTED_PAST_RESET_RENDER = (
    f"\033[32m➜\033[0m \033[2m[\033[0mOpus\033[2m]\033[0m \033[36m{WORK_FOLDER_NAME}\033[0m\n"
    " \033[2m[\033[0m\033[32m██░░░░░░░░\033[0m 40k\033[2m]\033[0m"
    " \033[2m[wk\033[0m \033[32m63%\033[0m \033[2mresets in\033[0m 0s\033[2m]\033[0m"
)
# Renders the earlier script gave for input that jq reads only up to the bad field: the lines jq printed first still
# set the variables the render uses.
EXPECTED_RENDER_WITH_RATE_LIMITS_STRING = (
    f"\033[32m➜\033[0m \033[2m[\033[0mOpus\033[2m]\033[0m \033[36m{WORK_FOLDER_NAME}\033[0m\n"
    " \033[2m[\033[0m\033[32m██░░░░░░░░\033[0m 40k\033[2m]\033[0m"
)
EXPECTED_RENDER_WITH_CONTEXT_WINDOW_STRING = (
    f"\033[32m➜\033[0m \033[2m[\033[0mOpus\033[2m]\033[0m \033[36m{WORK_FOLDER_NAME}\033[0m\n"
)


class StatuslineWeeklyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.config_dir = self.tmp / "config"
        self.config_dir.mkdir()
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.work = self.tmp / WORK_FOLDER_NAME
        self.work.mkdir()
        self.transcript = self.tmp / "transcript.jsonl"
        self.transcript.write_text("{}\n")
        self.now = int(time.time())
        self.transcript_age = 180
        self.set_transcript_mtime(self.now - self.transcript_age)

    @property
    def state_file(self):
        return self.config_dir / "state" / "usage-limits.json"

    def set_transcript_mtime(self, epoch):
        os.utime(self.transcript, (epoch, epoch))

    def status_json(self, percent=63.4, resets_at=None, transcript="default", weekly=True):
        """The status line's stdin: a weekly window, unless `weekly` is False."""
        if resets_at is None:
            resets_at = self.now + 2 * DAY + 4 * HOUR + 600
        status = {
            "workspace": {"current_dir": str(self.work)},
            "model": {"display_name": "Opus"},
            "context_window": {
                "context_window_size": 200000,
                "used_percentage": 20,
                "total_input_tokens": 40000,
                "total_output_tokens": 0,
            },
        }
        if weekly:
            status["rate_limits"] = {"seven_day": {"used_percentage": percent, "resets_at": resets_at}}
        if transcript == "default":
            transcript = str(self.transcript)
        if transcript is not None:
            status["transcript_path"] = transcript
        return json.dumps(status)

    def run_script(self, *arguments, stdin=""):
        environment = dict(os.environ, HOME=str(self.home), CLAUDE_CONFIG_DIR=str(self.config_dir))
        return subprocess.run(
            ["bash", str(SCRIPT), *arguments], input=stdin, capture_output=True, text=True, env=environment, check=False
        )

    def render(self, **status_fields):
        return self.run_script(stdin=self.status_json(**status_fields))

    def saved(self):
        return json.loads(self.state_file.read_text())

    def write_saved(self, text):
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        self.state_file.write_text(text)

    def folder_snapshot(self):
        return {
            str(path.relative_to(self.config_dir)): path.read_bytes()
            for path in sorted(self.config_dir.rglob("*"))
            if path.is_file()
        }

    def test_a_render_then_weekly_agree_on_the_percent_reset_and_reading_age(self):
        rendered = self.render()
        self.assertEqual(rendered.returncode, 0)
        self.assertIn("63%", rendered.stdout)
        self.assertIn("resets in\033[0m 2d4h", rendered.stdout)

        weekly = self.run_script("--weekly")
        self.assertEqual(weekly.stdout, "weekly: 63% used, resets in 2d4h, reading 3m old\n")
        self.assertEqual(weekly.returncode, 0)

    def test_the_render_bytes_are_the_same_with_a_working_save_and_a_state_path_that_cannot_be_written(self):
        past_reset = self.now - 100
        saving = self.render(resets_at=past_reset)
        self.assertEqual(saving.stdout, EXPECTED_PAST_RESET_RENDER)
        self.assertEqual(saving.stderr, "")
        self.assertEqual(saving.returncode, 0)
        self.assertTrue(self.state_file.is_file())

        shutil.rmtree(self.config_dir / "state")
        (self.config_dir / "state").write_text("a file where the folder must be")
        failing = self.render(resets_at=past_reset)
        self.assertEqual(failing.stdout, EXPECTED_PAST_RESET_RENDER)
        self.assertEqual(failing.stderr, "")
        self.assertEqual(failing.returncode, 0)

    def test_the_saved_json_holds_exactly_the_percent_the_reset_and_the_reading_time(self):
        resets_at = self.now + DAY
        self.render(resets_at=resets_at)
        expected = {
            "rate_limits": {"seven_day": {"used_percentage": 63.4, "resets_at": resets_at}},
            "reading_at": self.now - self.transcript_age,
        }
        self.assertEqual(self.saved(), expected)

    def test_a_reading_that_cannot_be_printed_gives_its_own_line_with_no_percent_and_exit_1(self):
        no_reading = self.run_script("--weekly")

        self.write_saved("not json")
        not_json = self.run_script("--weekly")

        self.write_saved(json.dumps({"rate_limits": {"seven_day": {"resets_at": self.now + DAY}}}))
        missing_fields = self.run_script("--weekly")

        reading = {
            "rate_limits": {"seven_day": {"used_percentage": 63.4, "resets_at": self.now - 10}},
            "reading_at": self.now - 300,
        }
        self.write_saved(json.dumps(reading))
        reset_passed = self.run_script("--weekly")

        outputs = [no_reading.stdout, not_json.stdout, missing_fields.stdout, reset_passed.stdout]
        self.assertEqual(not_json.stdout, missing_fields.stdout)
        self.assertEqual(len(set(outputs)), 3, outputs)
        for result in (no_reading, not_json, missing_fields, reset_passed):
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertNotIn("%", result.stdout)
            self.assertEqual(result.stderr, "")
        self.assertIn("no saved reading", no_reading.stdout)
        self.assertIn("usage-limits.json", not_json.stdout)
        self.assertIn("usage-limits.json", missing_fields.stdout)
        self.assertIn("reading 5m old", reset_passed.stdout)

    def test_a_saved_reading_with_an_oversized_or_leading_zero_time_is_bad(self):
        seven_day = {"used_percentage": 63.4, "resets_at": self.now + DAY}
        cases = {
            "oversized reset": ({**seven_day, "resets_at": 99999999999999999999}, self.now - 300),
            "leading-zero reset": ({**seven_day, "resets_at": "09999999999"}, self.now - 300),
            "oversized reading": (seven_day, 99999999999999999999),
            "leading-zero reading": (seven_day, "0999999999"),
            "leading-zero percent": ({**seven_day, "used_percentage": "063"}, self.now - 300),
        }
        for name, (window, reading_at) in cases.items():
            with self.subTest(case=name):
                self.write_saved(json.dumps({"rate_limits": {"seven_day": window}, "reading_at": reading_at}))
                result = self.run_script("--weekly")
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertNotIn("%", result.stdout)
                self.assertEqual(result.stderr, "")
                self.assertIn("saved reading is bad", result.stdout)

    def test_weekly_leaves_the_config_folder_unchanged(self):
        self.render()
        before = self.folder_snapshot()
        self.run_script("--weekly")
        self.assertEqual(self.folder_snapshot(), before)

    def test_a_lower_percent_in_the_same_window_and_an_earlier_window_keep_the_saved_bytes(self):
        window = self.now + DAY
        self.render(percent=70, resets_at=window)
        kept = self.state_file.read_bytes()

        self.render(percent=50, resets_at=window)
        self.assertEqual(self.state_file.read_bytes(), kept)

        self.render(percent=95, resets_at=window - HOUR)
        self.assertEqual(self.state_file.read_bytes(), kept)

    def test_a_higher_percent_and_a_later_window_with_a_lower_percent_replace_the_saved_reading(self):
        window = self.now + DAY
        self.render(percent=70, resets_at=window)

        self.render(percent=71.5, resets_at=window)
        self.assertEqual(self.saved()["rate_limits"]["seven_day"]["used_percentage"], 71.5)

        self.render(percent=5, resets_at=window + HOUR)
        self.assertEqual(self.saved()["rate_limits"]["seven_day"], {"used_percentage": 5, "resets_at": window + HOUR})

        self.render(percent=100, resets_at=window + 2 * HOUR)
        self.assertEqual(self.saved()["rate_limits"]["seven_day"]["used_percentage"], 100)

        self.render(percent=0, resets_at=window + 3 * HOUR)
        self.assertEqual(self.saved()["rate_limits"]["seven_day"]["used_percentage"], 0)

    def test_the_same_percent_in_the_same_window_is_replaced_only_by_a_newer_reading(self):
        window = self.now + DAY
        self.render(percent=70, resets_at=window)
        first_reading = self.saved()["reading_at"]

        self.set_transcript_mtime(first_reading - 60)
        self.render(percent=70, resets_at=window)
        self.assertEqual(self.saved()["reading_at"], first_reading)

        self.set_transcript_mtime(first_reading)
        self.render(percent=70, resets_at=window)
        self.assertEqual(self.saved()["reading_at"], first_reading)

        self.set_transcript_mtime(first_reading + 60)
        self.render(percent=70, resets_at=window)
        self.assertEqual(self.saved()["reading_at"], first_reading + 60)

    def test_a_bad_saved_file_is_replaced(self):
        parses_but_invalid = (
            '{"rate_limits":{"seven_day":{"used_percentage":99,"resets_at":99999999999999999999}},"reading_at":1}'
        )
        for name, saved_text in (("not json", "not json"), ("parses but invalid", parses_but_invalid)):
            with self.subTest(case=name):
                self.write_saved(saved_text)
                self.render()
                self.assertEqual(self.saved()["rate_limits"]["seven_day"]["used_percentage"], 63.4)

    def test_no_transcript_path_or_a_transcript_that_is_gone_saves_nothing(self):
        rendered = self.render(transcript=None)
        self.assertEqual(rendered.returncode, 0)
        self.assertFalse(self.state_file.exists())

        rendered = self.render(transcript=str(self.tmp / "gone.jsonl"))
        self.assertEqual(rendered.returncode, 0)
        self.assertFalse(self.state_file.exists())

    def test_input_with_no_rate_limits_saves_nothing(self):
        rendered = self.render(weekly=False)
        self.assertEqual(rendered.returncode, 0)
        self.assertFalse(self.state_file.exists())

    def status_json_with_string_field(self, field):
        status = json.loads(self.status_json())
        status[field] = "not an object"
        return json.dumps(status)

    def test_a_render_still_uses_the_fields_jq_printed_before_it_failed_on_a_string_field(self):
        cases = [
            ("rate_limits", EXPECTED_RENDER_WITH_RATE_LIMITS_STRING),
            ("context_window", EXPECTED_RENDER_WITH_CONTEXT_WINDOW_STRING),
        ]
        for field, expected in cases:
            with self.subTest(field=field):
                rendered = self.run_script(stdin=self.status_json_with_string_field(field))
                self.assertEqual(rendered.stdout, expected)
                self.assertEqual(rendered.returncode, 0)

    def test_input_that_jq_fails_on_partway_saves_nothing(self):
        for field in ("rate_limits", "context_window"):
            with self.subTest(field=field):
                self.run_script(stdin=self.status_json_with_string_field(field))
                self.assertFalse(self.state_file.exists())

    def test_input_that_jq_fails_on_only_at_the_last_field_saves_nothing_and_renders_as_usual(self):
        normal = self.render()
        self.state_file.unlink()

        status = json.loads(self.status_json())
        status["reading_at"] = {}
        rendered = self.run_script(stdin=json.dumps(status))
        self.assertFalse(self.state_file.exists())
        self.assertEqual(rendered.stdout, normal.stdout)
        self.assertEqual(rendered.returncode, 0)

    def test_an_array_value_never_runs_as_a_command(self):
        marker = self.tmp / "marker"
        array_value = ["1", "touch", str(marker)]
        fields = (
            "reading_at",
            "transcript_path",
            "workspace.current_dir",
            "model.display_name",
            "rate_limits.seven_day.resets_at",
            "rate_limits.seven_day.used_percentage",
            "context_window.context_window_size",
            "context_window.used_percentage",
            "context_window.total_input_tokens",
            "context_window.total_output_tokens",
            "exceeds_200k_tokens",
            "rate_limits.five_hour.used_percentage",
            "rate_limits.five_hour.resets_at",
        )
        for field in fields:
            with self.subTest(field=field):
                status = json.loads(self.status_json())
                holder = status
                *parents, leaf = field.split(".")
                for parent in parents:
                    holder = holder.setdefault(parent, {})
                holder[leaf] = array_value
                rendered = self.run_script(stdin=json.dumps(status))
                self.assertEqual(rendered.returncode, 0)
                self.assertFalse(marker.exists())

        saved = {
            "rate_limits": {"seven_day": {"used_percentage": 5, "resets_at": self.now + DAY}},
            "reading_at": array_value,
        }
        self.write_saved(json.dumps(saved))
        weekly = self.run_script("--weekly")
        self.assertFalse(marker.exists())
        self.assertEqual(weekly.returncode, 1)

    def test_a_percent_or_reset_time_that_is_not_a_valid_number_is_not_saved(self):
        cases = [
            {"percent": "abc"},
            {"percent": "063"},
            {"percent": 1000},
            {"resets_at": 1796000000.5},
            {"resets_at": 99999999999999999999},
        ]
        for fields in cases:
            with self.subTest(fields=fields):
                rendered = self.render(**fields)
                self.assertEqual(rendered.returncode, 0)
                self.assertFalse(self.state_file.exists())

    def test_a_reset_time_that_is_not_a_whole_number_prints_no_weekly_segment(self):
        for resets_at in (1796000000.5, "2026-12-01T00:00:00Z"):
            with self.subTest(resets_at=resets_at):
                rendered = self.render(resets_at=resets_at)
                self.assertEqual(rendered.stdout, EXPECTED_RENDER_WITH_RATE_LIMITS_STRING)

    def five_hour_status_json(self, resets_at):
        status = json.loads(self.status_json(weekly=False))
        status["rate_limits"] = {"five_hour": {"used_percentage": 40, "resets_at": resets_at}}
        return json.dumps(status)

    def test_a_five_hour_reset_time_that_is_not_a_whole_number_prints_no_five_hour_segment(self):
        for resets_at in (1796000000.5, "2026-12-01T00:00:00Z"):
            with self.subTest(resets_at=resets_at):
                rendered = self.run_script(stdin=self.five_hour_status_json(resets_at))
                self.assertEqual(rendered.stdout, EXPECTED_RENDER_WITH_RATE_LIMITS_STRING)

    def test_a_five_hour_window_prints_its_segment(self):
        rendered = self.run_script(stdin=self.five_hour_status_json(self.now + 2 * HOUR + 600))
        self.assertIn("[5h", rendered.stdout)
        self.assertIn("40%", rendered.stdout)
        self.assertIn("resets in\033[0m 2h", rendered.stdout)


if __name__ == "__main__":
    unittest.main()
