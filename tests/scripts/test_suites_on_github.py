"""Checks for lib/suites_on_github.py: the user-level setting that moves the full suite to CI."""

import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import memory_cap_scope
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

    @staticmethod
    def written(stderr):
        return "".join(call.args[0] for call in stderr.write.call_args_list)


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
        for text in (
            "",
            "off\n",
            "ON\n",
            "on \n",
            " on\n",
            "on\r\n",
            "on\n\n",
            "on\nrelease\n\nx\n",
            "on\nfeat ure\n",
            "release\non\n",
            "on\nrelease/*\n",
            "on\n#x\n",
            "on\nrefs/heads/dev\n",
            "on\norigin/dev\n",
            "on\nrelease/\n",
            "on\nrelease//x\n",
            "on\na.lock\n",
            "on\nrelease.lock/x\n",
            "on\nx.\n",
            "on\nHEAD\n",
            "on\nrelease/.x\n",
        ):
            with self.subTest(text=text):
                self.plant(text)

                with mock.patch("sys.stderr") as stderr:
                    self.assertEqual(suites_on_github.read_setting(self.source()), suites_on_github.OFF)

                self.assertEqual(bool(self.written(stderr)), text != "off\n", "only a plain off is silent")

    def test_a_bad_shape_names_the_file_and_the_line_on_stderr(self):
        self.plant("on\nrelease\nfeat ure\n")

        with mock.patch("sys.stderr") as stderr:
            suites_on_github.read_setting(self.source())

        self.assertIn(str(self.path), self.written(stderr))
        self.assertIn("line 3", self.written(stderr))

    def test_a_first_line_that_is_not_on_names_line_one(self):
        self.plant("ON\n")
        with mock.patch("sys.stderr") as stderr:
            suites_on_github.read_setting(self.source())
        self.assertIn("line 1", self.written(stderr))

    def test_a_file_that_is_not_text_gives_off(self):
        self.path.write_bytes(b"on\n\xff\xfe\n")
        self.path.chmod(0o644)

        self.assertEqual(suites_on_github.read_setting(self.source()), suites_on_github.OFF)

    def test_a_folder_in_place_of_the_file_gives_off(self):
        self.path.mkdir()

        with mock.patch("sys.stderr"):
            self.assertEqual(suites_on_github.read_setting(self.source()), suites_on_github.OFF)

    def test_a_fifo_in_place_of_the_file_gives_off_without_opening_it(self):
        os.mkfifo(self.path)
        self.path.chmod(0o644)

        with mock.patch("sys.stderr") as stderr:
            setting = suites_on_github.read_setting(self.source())

        self.assertEqual(setting, suites_on_github.OFF)
        self.assertIn("not a regular file", self.written(stderr))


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

        self.assertIn("suites-on-github", self.written(stderr))


class ForcedOffTest(SettingFileCase):
    def read_with(self, value, source):
        with mock.patch.dict(os.environ):
            os.environ.pop(suites_on_github.SUITES_ON_GITHUB_OFF, None)
            if value is not None:
                os.environ[suites_on_github.SUITES_ON_GITHUB_OFF] = value
            return suites_on_github.read_setting(source)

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
        self.assertEqual(
            toolkit_paths.SETTING_OFF_ENV.items() & os.environ.items(), toolkit_paths.SETTING_OFF_ENV.items()
        )

    def test_the_forced_off_variable_is_the_one_the_owner_reads(self):
        self.assertEqual(toolkit_paths.SETTING_OFF_ENV, {suites_on_github.SUITES_ON_GITHUB_OFF: "1"})


class MayRunLocallyTest(unittest.TestCase):
    """A step runs only on the named conditions; everything else is left out."""

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.repo = pathlib.Path(scratch.name)
        for name in ("tests/test_x.py", "tests/parallel_tests.py", "src/a.test.ts", "pkg/test_p.py"):
            path = self.repo / name
            path.parent.mkdir(exist_ok=True)
            path.write_text("")
        (self.repo / "Makefile").write_text("suite:\n\tbash tests/run.sh\n")

    def assert_runs(self, *commands):
        for command in commands:
            with self.subTest(command=command):
                self.assertTrue(suites_on_github.may_run_locally(command, self.repo), command)

    def assert_left_out(self, *commands):
        for command in commands:
            with self.subTest(command=command):
                self.assertFalse(suites_on_github.may_run_locally(command, self.repo), command)

    def test_a_test_step_that_names_a_present_test_file_runs(self):
        self.assert_runs(
            "pytest tests/test_x.py",
            "pytest -q tests/test_x.py::test_a",
            "npx vitest run src/a.test.ts",
            "pytest tests/test_x.py && ruff check .",
            "cd pkg && pytest test_p.py",
        )

    def test_a_capped_single_test_file_runs_and_a_capped_whole_suite_does_not(self):
        cap = memory_cap_scope.CAPPED_PREFIX
        self.assert_runs(f"{cap} pytest tests/test_x.py", f"{cap} python3 tests/parallel_tests.py test_x.py")
        self.assert_left_out(
            f"{cap} bash tests/run.sh",
            f"{cap} python3 tests/parallel_tests.py",
            f"{cap} pytest",
            f"{cap} bash -e tests/run.sh",
            f"{cap} make suite",
        )

    def test_a_whole_suite_command_is_left_out(self):
        self.assert_left_out(
            "rspec",
            "phpunit",
            "pytest",
            "npm test",
            "bash tests/run.sh",
            "bash -e tests/run.sh",
            "make suite",
            "make test",
            "sh -c 'pytest -q'",
            "bats tests",
            "rspec spec",
            "python -m unittest discover -s tests -p 'test_*.py'",
            "npx jest",
            "dotnet test",
        )

    def test_a_redirect_target_that_expands_is_left_out_and_a_plain_one_runs(self):
        run = "python3 tests/parallel_tests.py test_x.py"
        self.assert_left_out(
            f"{run} > $S/reads.log",
            f"{run} > *.log",
            f"{run} > {{a,b}}.log",
            f"{run} 2> ${{S}}/r.log",
            f'{run} > "$S/x.log"',
            f"{run} > ~/x.log",
        )
        self.assert_runs(f"{run} > x.log", f'{run} > "x.log"', f"{run} > '~/x.log'")

    def test_a_redirect_after_an_and_list_is_read_like_one_on_a_lone_step(self):
        run = "python3 tests/parallel_tests.py test_x.py"
        self.assert_left_out(f"S=/t && {run} > $S/reads.log 2>&1")
        self.assert_runs(f"S=/t && {run} > reads.log 2>&1")

    def test_unreadable_text_is_never_run_locally(self):
        self.assert_left_out('pytest tests/test_x.py "a', "pytest tests/test_x.py f(N)")

    def test_a_test_step_with_no_present_test_file_is_left_out(self):
        self.assert_left_out(
            "pytest tests/test_gone.py",
            "pytest -k foo",
            "python3 -m unittest tests.test_x",
            "go test ./pkg",
            "pytest pkg",
            "cd pkg && pytest tests/test_x.py",
        )

    def test_a_folder_word_beside_the_test_file_is_left_out(self):
        self.assert_left_out(
            "pytest tests/test_x.py tests",
            "pytest tests/test_x.py .",
            "pytest tests/test_x.py pkg/",
            "cd tests && pytest test_x.py ..",
        )

    def test_a_flag_that_leaves_files_out_is_left_out(self):
        for flag in ("--ignore", "--deselect", "--exclude", "--ignore-glob", "--testPathIgnorePatterns"):
            self.assert_left_out(
                f"pytest {flag} tests/test_x.py",
                f"pytest {flag}=tests/test_x.py",
                f"pytest {flag}=a tests/test_x.py",
                f"pytest tests/test_x.py {flag} x",
                f"pytest tests/test_x.py {flag}=x",
            )

    def test_the_repo_runner_runs_only_with_test_file_names(self):
        self.assert_runs(
            "python3 tests/parallel_tests.py test_x.py", "python3 tests/parallel_tests.py -v test_x.py test_y.py"
        )
        self.assert_left_out(
            "python3 tests/parallel_tests.py",
            "python3 tests/parallel_tests.py -v",
            "python3 tests/parallel_tests.py test_x.py scripts",
            "python3 tests/parallel_tests.py all",
        )

    def test_each_named_lint_program_runs_bare_or_through_a_launcher(self):
        for program in (
            "ruff check",
            "ruff check .",
            "eslint .",
            "mypy src",
            "pyright",
            "tsc --noEmit",
            "shellcheck a.sh",
            "cargo clippy",
            "go vet ./...",
            "eslint src/*.ts",
            "ruff check $FILES",
        ):
            self.assert_runs(program, f"npx {program}", f"pnpm exec {program}")

    def test_a_package_manager_or_make_script_is_left_out_lint_and_tests(self):
        for name in ("lint", "typecheck", "type-check", "test", "test -- src/a.test.ts", "test src/a.test.ts"):
            self.assert_left_out(
                f"npm run {name}",
                f"npm {name}",
                f"pnpm {name}",
                f"yarn {name}",
                f"bun {name}",
                f"bun run {name}",
                f"make {name}",
            )

    def test_a_test_step_with_an_assignment_or_env_is_left_out(self):
        cap = memory_cap_scope.CAPPED_PREFIX
        for step in (
            "PYTEST_ADDOPTS=tests pytest",
            "env PYTEST_ADDOPTS=tests pytest",
            "time A=tests pytest",
            f"A=1 {cap} pytest",
            f"{cap} env A=1 pytest",
            f"{cap} -E A=1 pytest",
            "env pytest",
        ):
            self.assert_left_out(f"{step} tests/test_x.py")
        self.assert_left_out("A=1 python3 tests/parallel_tests.py test_x.py")

    def test_only_quiet_verbose_and_exit_first_may_stand_before_the_file(self):
        for flag in ("-q", "-v", "-x", "-q -x"):
            self.assert_runs(f"pytest {flag} tests/test_x.py", f"python3 -m pytest {flag} tests/test_x.py")
        for flag in ("--cov", "--junitxml", "-c", "-p", "--rootdir", "--cov=a", "-n 2", "-k a"):
            self.assert_left_out(f"pytest {flag} tests/test_x.py", f"pytest -q {flag} tests/test_x.py")
        self.assert_left_out(
            "npx jest --config src/a.test.ts",
            "npx vitest run --config src/a.test.ts",
            "npx mocha --require src/a.test.ts",
            "python3 tests/parallel_tests.py --jobs test_x.py",
        )

    def test_a_runner_subcommand_word_counts_as_the_runner(self):
        self.assert_runs(
            "npx vitest run src/a.test.ts",
            "pnpm exec vitest src/a.test.ts",
            "jest src/a.test.ts",
            "python3 -m unittest tests/test_x.py",
            "pytest tests/test_x.py --maxfail 1",
        )
        self.assert_left_out("npx vitest related src/a.test.ts", "xargs pytest tests/test_x.py")

    def test_an_argument_file_word_is_left_out(self):
        self.assert_left_out("pytest tests/test_x.py @args", "pytest @tests/test_x.py")

    def test_any_other_command_is_left_out_lint_included(self):
        self.assert_left_out(
            "make check",
            "npm run check",
            "make suite",
            "npm run build",
            "cargo build",
            "ruff format",
            "go test",
            "cargo test",
            "bash tests/lint.sh x.py",
            "flake8",
            "echo hi",
            "true",
            "npm",
        )

    def test_a_step_that_runs_hides_no_step_that_does_not(self):
        self.assert_left_out(
            "ruff check x.py && rspec",
            "mypy src && phpunit",
            "pytest tests/test_x.py && pytest",
            "pytest tests/test_x.py && bash tests/run.sh",
            "pytest tests/test_x.py && bash -e tests/run.sh",
            "pytest tests/test_x.py && make suite",
            "npx eslint a.ts; bash -e tests/run.sh",
            "pytest tests/test_x.py | rspec",
            "pytest tests/test_x.py; ruff check x.py && rspec",
            "pytest tests/test_x.py\nrspec",
            "(make suite)",
        )

    def test_a_step_that_cannot_be_split_or_read_is_left_out(self):
        self.assert_left_out(
            "pytest tests/test_x.py 'open",
            "ruff check $(pytest)",
            "ruff check `rspec`",
            "pytest tests/test_x.py $ARGS",
            "pytest tests/test_x.py test*",
            "cd $X && pytest tests/test_x.py",
            "pytest tests/test_x.py <<E\n$(bash tests/run.sh)\nE",
            "pytest tests/test_x.py {tests,pkg}",
            "cd $(rspec) && ruff check .",
            "",
        )


class SkipsCheckTest(unittest.TestCase):
    ON = suites_on_github.Setting(True, ())

    def test_the_setting_off_never_skips(self):
        for in_ci in (False, True):
            self.assertFalse(
                suites_on_github.skips_check(suites_on_github.OFF, in_ci, "pytest", ".", workflow_present=True)
            )

    def test_the_setting_on_skips_any_check_of_a_repo_whose_suite_runs_locally(self):
        for command in ("pytest", "ruff check lib", None):
            with self.subTest(command=command):
                self.assertTrue(suites_on_github.skips_check(self.ON, False, command, ".", workflow_present=True))

    def test_a_repo_whose_suite_runs_in_ci_keeps_a_check_that_is_no_full_suite(self):
        for command in ("mypy src", "ruff check .", None):
            with self.subTest(command=command):
                self.assertFalse(suites_on_github.skips_check(self.ON, True, command, ".", workflow_present=True))

    def test_a_repo_whose_suite_runs_in_ci_skips_a_check_that_is_itself_a_full_suite(self):
        self.assertTrue(suites_on_github.skips_check(self.ON, True, "bash tests/run.sh", ".", workflow_present=True))

    def test_the_setting_on_with_no_workflow_keeps_the_local_check(self):
        self.assertFalse(suites_on_github.skips_check(self.ON, False, "pytest", ".", workflow_present=False))


if __name__ == "__main__":
    unittest.main()
