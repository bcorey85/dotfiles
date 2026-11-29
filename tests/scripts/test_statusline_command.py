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
    " \033[2m[wk\033[0m \033[32m63%\033[0m \033[2mresets in\033[0m 0s\033[2m]\033[0m")
# Renders the earlier script gave for input that jq reads only up to the bad field: the lines jq printed first still
# set the variables the render uses.
EXPECTED_RENDER_WITH_RATE_LIMITS_STRING = (
    f"\033[32m➜\033[0m \033[2m[\033[0mOpus\033[2m]\033[0m \033[36m{WORK_FOLDER_NAME}\033[0m\n"
    " \033[2m[\033[0m\033[32m██░░░░░░░░\033[0m 40k\033[2m]\033[0m")
EXPECTED_RENDER_WITH_CONTEXT_WINDOW_STRING = (
    f"\033[32m➜\033[0m \033[2m[\033[0mOpus\033[2m]\033[0m \033[36m{WORK_FOLDER_NAME}\033[0m\n")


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
            "context_window": {"context_window_size": 200000, "used_percentage": 20,
                               "total_input_tokens": 40000, "total_output_tokens": 0},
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
        return subprocess.run(["bash", str(SCRIPT), *arguments], input=stdin, capture_output=True, text=True,
                              env=environment, check=False)

    def render(self, **status_fields):
        return self.run_script(stdin=self.status_json(**status_fields))

    def saved(self):
        return json.loads(self.state_file.read_text())

    def write_saved(self, text):
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        self.state_file.write_text(text)

    def folder_snapshot(self):
        return {str(path.relative_to(self.config_dir)): path.read_bytes()
                for path in sorted(self.config_dir.rglob("*")) if path.is_file()}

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
        expected = {"rate_limits": {"seven_day": {"used_percentage": 63.4, "resets_at": resets_at}},
                    "reading_at": self.now - self.transcript_age}
        self.assertEqual(self.saved(), expected)

    def test_a_reading_that_cannot_be_printed_gives_its_own_line_with_no_percent_and_exit_1(self):
        no_reading = self.run_script("--weekly")

        self.write_saved("not json")
        not_json = self.run_script("--weekly")

        self.write_saved(json.dumps({"rate_limits": {"seven_day": {"resets_at": self.now + DAY}}}))
        missing_fields = self.run_script("--weekly")

        reading = {"rate_limits": {"seven_day": {"used_percentage": 63.4, "resets_at": self.now - 10}},
                   "reading_at": self.now - 300}
        self.write_saved(json.dumps(reading))
        reset_passed = self.run_script("--weekly")

        outputs = [no_reading.stdout, not_json.stdout, missing_fields.stdout, reset_passed.stdout]
        self.assertEqual(not_json.stdout, missing_fields.stdout)
        self.assertEqual(len(set(outputs)), 3, outputs)
        for result in (no_reading, not_json, missing_fields, reset_passed):
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertNotIn("%", result.stdout)
        self.assertIn("no saved reading", no_reading.stdout)
        self.assertIn("usage-limits.json", not_json.stdout)
        self.assertIn("usage-limits.json", missing_fields.stdout)
        self.assertIn("reading 5m old", reset_passed.stdout)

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
        self.assertEqual(self.saved()["rate_limits"]["seven_day"],
                         {"used_percentage": 5, "resets_at": window + HOUR})

    def test_the_same_percent_in_the_same_window_is_replaced_only_by_a_newer_reading(self):
        window = self.now + DAY
        self.render(percent=70, resets_at=window)
        first_reading = self.saved()["reading_at"]

        self.set_transcript_mtime(first_reading - 60)
        self.render(percent=70, resets_at=window)
        self.assertEqual(self.saved()["reading_at"], first_reading)

        self.set_transcript_mtime(first_reading + 60)
        self.render(percent=70, resets_at=window)
        self.assertEqual(self.saved()["reading_at"], first_reading + 60)

    def test_a_bad_saved_file_is_replaced(self):
        self.write_saved("not json")
        self.render()
        self.assertEqual(self.saved()["rate_limits"]["seven_day"]["used_percentage"], 63.4)

    def test_no_transcript_path_or_a_transcript_that_is_gone_saves_nothing(self):
        self.render(transcript=None)
        self.assertFalse(self.state_file.exists())

        self.render(transcript=str(self.tmp / "gone.jsonl"))
        self.assertFalse(self.state_file.exists())

    def test_input_with_no_rate_limits_saves_nothing(self):
        self.render(weekly=False)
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


if __name__ == "__main__":
    unittest.main()
