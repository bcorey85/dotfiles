"""Checks for lib/suites_on_github.py: the user-level setting that moves the full suite to CI."""
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import suites_on_github

OWN_UID = os.getuid()


class SettingFileCase(unittest.TestCase):
    """A temp folder that plays the setting's top folder, with the variable that forces the setting off dropped."""

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.top = pathlib.Path(scratch.name)
        self.top.chmod(0o755)
        self.path = self.top / "suites-on-github"
        patched = mock.patch.dict(os.environ)
        patched.start()
        self.addCleanup(patched.stop)
        os.environ.pop(suites_on_github.SUITES_ON_GITHUB_OFF, None)

    def source(self, path=None, uid=OWN_UID, top=None):
        return suites_on_github.Source(str(path or self.path), uid, str(top or self.top))

    def plant(self, text, mode=0o644):
        self.path.write_text(text)
        self.path.chmod(mode)


class ReadSettingTest(SettingFileCase):
    def test_a_file_whose_first_line_is_on_turns_the_setting_on(self):
        for text in ("on\n", "on"):
            with self.subTest(text=text):
                self.plant(text)

                setting = suites_on_github.read_setting(self.source())

                self.assertTrue(setting.on)
                self.assertEqual(setting.never_exempt, ())

    def test_each_later_line_is_a_never_exempt_branch_in_lower_case(self):
        self.plant("on\nrelease\nHotfix/X\n")

        setting = suites_on_github.read_setting(self.source())

        self.assertTrue(setting.on)
        self.assertEqual(setting.never_exempt, ("release", "hotfix/x"))

    def test_no_file_gives_off(self):
        self.assertEqual(suites_on_github.read_setting(self.source()), suites_on_github.OFF)

    def test_each_bad_shape_gives_off(self):
        shapes = {
            "empty": "",
            "off word": "off\n",
            "upper case": "ON\n",
            "trailing space": "on \n",
            "leading space": " on\n",
            "carriage return": "on\r\n",
            "blank last line": "on\n\n",
            "blank middle line": "on\nrelease\n\nx\n",
            "branch with a space": "on\nfeat ure\n",
            "other first line": "release\non\n",
        }
        for name, text in shapes.items():
            with self.subTest(name):
                self.plant(text)

                self.assertEqual(suites_on_github.read_setting(self.source()), suites_on_github.OFF)

    def test_a_file_that_is_not_text_gives_off(self):
        self.path.write_bytes(b"on\n\xff\xfe\n")
        self.path.chmod(0o644)

        self.assertEqual(suites_on_github.read_setting(self.source()), suites_on_github.OFF)

    def test_a_folder_in_place_of_the_file_gives_off(self):
        self.path.mkdir()

        self.assertEqual(suites_on_github.read_setting(self.source()), suites_on_github.OFF)


class OwnerModeAndLinkTest(SettingFileCase):
    def assert_off(self, source):
        with mock.patch("sys.stderr"):
            self.assertEqual(suites_on_github.read_setting(source), suites_on_github.OFF)

    def test_a_file_owned_by_another_uid_gives_off(self):
        self.plant("on\n")

        self.assert_off(self.source(uid=OWN_UID + 1))

    def test_a_file_group_or_world_writable_gives_off(self):
        for mode in (0o664, 0o646, 0o666, 0o620, 0o602):
            with self.subTest(mode=oct(mode)):
                self.plant("on\n", mode)

                self.assert_off(self.source())

    def test_a_symlink_to_a_good_file_gives_off(self):
        real = self.top / "real"
        real.write_text("on\n")
        real.chmod(0o644)
        self.path.symlink_to(real)

        self.assert_off(self.source())

    def test_a_parent_folder_that_is_a_symlink_gives_off(self):
        real = self.top / "real"
        real.mkdir()
        (real / "setting").write_text("on\n")
        (real / "setting").chmod(0o644)
        (self.top / "link").symlink_to(real)

        self.assert_off(self.source(path=self.top / "link" / "setting"))

    def test_a_parent_folder_group_or_world_writable_gives_off_up_to_and_including_the_top(self):
        middle = self.top / "a"
        middle.mkdir()
        middle.chmod(0o755)
        nested = middle / "setting"
        nested.write_text("on\n")
        nested.chmod(0o644)
        self.assertTrue(suites_on_github.read_setting(self.source(path=nested)).on, "the unchanged tree is on")
        for folder in (middle, self.top):
            for mode in (0o775, 0o757):
                with self.subTest(folder=folder.name, mode=oct(mode)):
                    folder.chmod(mode)

                    self.assert_off(self.source(path=nested))

                    folder.chmod(0o755)

    def test_a_top_folder_that_is_no_ancestor_of_the_file_gives_off(self):
        self.plant("on\n")

        self.assert_off(self.source(top=self.top / "elsewhere"))

    def test_a_refusal_for_ownership_names_the_setting_on_stderr(self):
        self.plant("on\n")

        with mock.patch("sys.stderr") as stderr:
            suites_on_github.read_setting(self.source(uid=OWN_UID + 1))

        written = "".join(call.args[0] for call in stderr.write.call_args_list)
        self.assertIn("suites-on-github", written)


class ForcedOffTest(SettingFileCase):
    def read_with(self, value, source):
        with mock.patch.dict(os.environ):
            os.environ.pop(suites_on_github.SUITES_ON_GITHUB_OFF, None)
            if value is not None:
                os.environ[suites_on_github.SUITES_ON_GITHUB_OFF] = value
            return suites_on_github.read_setting(source)

    def test_the_variable_name_is_the_one_the_plan_names(self):
        self.assertEqual(suites_on_github.SUITES_ON_GITHUB_OFF, "SUITES_ON_GITHUB_OFF")

    def test_no_value_of_the_variable_turns_the_setting_on_with_no_file_or_an_off_file(self):
        for file_text in (None, "off\n"):
            if file_text is not None:
                self.plant(file_text)
            for value in (None, "", "1", "0", "off", "false", "on", "no"):
                with self.subTest(file=file_text, value=value):
                    self.assertFalse(self.read_with(value, self.source()).on)

    def test_a_non_empty_value_forces_off_before_the_file_is_read(self):
        self.plant("on\n")
        for value in ("1", "0", "anything", " "):
            with self.subTest(value=value):
                self.assertEqual(self.read_with(value, self.source()), suites_on_github.OFF)

    def test_unset_and_empty_leave_a_good_file_on(self):
        self.plant("on\n")
        for value in (None, ""):
            with self.subTest(value=value):
                self.assertTrue(self.read_with(value, self.source()).on)


class TestEnvironmentTest(unittest.TestCase):
    def test_the_test_environment_is_forced_off_from_the_one_place_that_names_it(self):
        self.assertEqual(toolkit_paths.SETTING_OFF_ENV, {suites_on_github.SUITES_ON_GITHUB_OFF: "1"})
        self.assertEqual(toolkit_paths.SETTING_OFF_ENV.items() & os.environ.items(),
                         toolkit_paths.SETTING_OFF_ENV.items())


class WholeSuiteTest(unittest.TestCase):
    def test_a_command_that_runs_a_whole_suite_is_one(self):
        for command in ("bash tests/run.sh", "pytest", "npm test", "make check && pytest"):
            with self.subTest(command=command):
                self.assertTrue(suites_on_github.runs_whole_suite(command, "."), command)

    def test_a_targeted_test_and_a_non_test_command_are_not(self):
        for command in ("pytest tests/test_a.py", "python3 tests/parallel_tests.py test_a.py", "ruff check src",
                        "echo hi"):
            with self.subTest(command=command):
                self.assertFalse(suites_on_github.runs_whole_suite(command, "."), command)


class SkipsCheckTest(unittest.TestCase):
    ON = suites_on_github.Setting(True, ())

    def test_the_setting_off_never_skips(self):
        for in_ci in (False, True):
            self.assertFalse(suites_on_github.skips_check(suites_on_github.OFF, in_ci, "pytest", "."))

    def test_the_setting_on_skips_any_check_of_a_repo_whose_suite_runs_locally(self):
        for command in ("pytest", "make lint", None):
            with self.subTest(command=command):
                self.assertTrue(suites_on_github.skips_check(self.ON, False, command, "."))

    def test_a_repo_whose_suite_runs_in_ci_keeps_a_check_that_is_no_full_suite(self):
        for command in ("make lint", "ruff check .", None):
            with self.subTest(command=command):
                self.assertFalse(suites_on_github.skips_check(self.ON, True, command, "."))

    def test_a_repo_whose_suite_runs_in_ci_skips_a_check_that_is_itself_a_full_suite(self):
        self.assertTrue(suites_on_github.skips_check(self.ON, True, "bash tests/run.sh", "."))


if __name__ == "__main__":
    unittest.main()
