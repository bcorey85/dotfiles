"""Linter selection, diagnostics and pre-commit exclusions for format_files.py."""
import contextlib
import io
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import toolkit_paths
from format_files_fixture import HOOKS_PREFIX, TLDR_PRE_COMMIT_CONFIG

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import format_files
import oxlint_ignore
import script_utils

# Found before any test narrows PATH to its fake bin.
REAL_GIT = shutil.which("git")


class PreCommitOnlyLintProblemsTest(unittest.TestCase):
    def test_an_exclude_the_parser_cannot_read_is_named_on_stderr_with_its_line(self):
        config = "exclude: [^a/]\n" + HOOKS_PREFIX + "      - id: ruff\n        exclude: ^gen/\n"
        stderr = io.StringIO()

        with contextlib.redirect_stderr(stderr):
            top_level = format_files.top_level_exclude(config)
            hooks = format_files.parse_ruff_hooks(config)

        self.assertEqual((top_level, hooks[0].exclude), (None, "^gen/"))
        self.assertEqual(stderr.getvalue(), "format_files: .pre-commit-config.yaml:1: exclude value not read "
                                            "(expected a one-line regex or a | or > block)\n")

    def test_a_failing_ruff_check_is_reported_in_a_repo_whose_only_ruff_setup_is_pre_commit_hooks(self):
        with tempfile.TemporaryDirectory() as scratch:
            repo = pathlib.Path(scratch) / "repo"
            fake_bin = pathlib.Path(scratch) / "bin"
            repo.mkdir()
            fake_bin.mkdir()
            ruff = fake_bin / "ruff"
            ruff.write_text("#!/bin/sh\necho 'app.py:1:1: N802 bad name'\nexit 1\n")
            ruff.chmod(0o755)
            (repo / ".pre-commit-config.yaml").write_text(TLDR_PRE_COMMIT_CONFIG)
            (repo / "backend").mkdir()
            (repo / "backend" / "app.py").write_text("x = 1\n")

            with mock.patch.dict(os.environ, {"PATH": str(fake_bin)}):
                problems = format_files.lint_problems(str(repo), ["backend/app.py"])

        self.assertEqual(len(problems), 1, problems)
        command, output = problems[0]
        self.assertTrue(command.startswith("ruff check"), command)
        self.assertIn("N802", output)

    def test_a_file_outside_the_hooks_files_regex_is_not_linted(self):
        with tempfile.TemporaryDirectory() as scratch:
            repo = pathlib.Path(scratch) / "repo"
            fake_bin = pathlib.Path(scratch) / "bin"
            calls = pathlib.Path(scratch) / "calls.txt"
            repo.mkdir()
            fake_bin.mkdir()
            ruff = fake_bin / "ruff"
            ruff.write_text(f"#!/bin/sh\necho \"$@\" >> {calls}\necho 'bad'\nexit 1\n")
            ruff.chmod(0o755)
            (repo / ".pre-commit-config.yaml").write_text(TLDR_PRE_COMMIT_CONFIG)
            (repo / "scripts").mkdir()
            (repo / "scripts" / "y.py").write_text("x = 1\n")

            with mock.patch.dict(os.environ, {"PATH": str(fake_bin)}):
                problems = format_files.lint_problems(str(repo), ["scripts/y.py"])

            self.assertEqual(problems, [])
            self.assertFalse(calls.exists())


class RuffMissingFromPathTest(unittest.TestCase):
    def test_a_configured_ruff_that_is_not_on_path_is_never_run(self):
        with tempfile.TemporaryDirectory() as scratch:
            repo = pathlib.Path(scratch) / "repo"
            empty_bin = pathlib.Path(scratch) / "bin"
            repo.mkdir()
            empty_bin.mkdir()
            (repo / "ruff.toml").write_text('[lint]\nselect = ["N802"]\n')
            (repo / "x.py").write_text("def testCamel():\n    pass\n")

            with mock.patch.dict(os.environ, {"PATH": str(empty_bin)}), \
                    mock.patch.object(script_utils, "run_command") as run_command:
                problems = format_files.lint_problems(str(repo), ["x.py"])

        self.assertEqual(problems, [])
        run_command.assert_not_called()


class WebLintProblemsTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.repo = pathlib.Path(scratch.name) / "repo"
        self.repo.mkdir()
        self.bin = pathlib.Path(scratch.name) / "bin"
        self.bin.mkdir()
        # Only the fake bin: a real oxlint or eslint on the machine's PATH would change the outcome.
        patcher = mock.patch.dict(os.environ, {"PATH": str(self.bin)})
        patcher.start()
        self.addCleanup(patcher.stop)
        (self.repo / "a.ts").write_text("const a = 1\n")

    def install_fake_npx(self, exit_code):
        npx = self.bin / "npx"
        npx.write_text(f"#!/bin/sh\necho \"npx $*\"\nexit {exit_code}\n")
        npx.chmod(0o755)

    def install_linter(self, directory, name, exit_code):
        directory.mkdir(parents=True, exist_ok=True)
        linter = directory / name
        linter.write_text(f"#!/bin/sh\necho \"{name} from {directory.name} $*\"\nexit {exit_code}\n")
        linter.chmod(0o755)

    def install_local_linter(self, name, exit_code):
        self.install_linter(self.repo / "node_modules" / ".bin", name, exit_code)

    def test_oxlint_gets_every_file_when_git_cannot_match_the_ignore_patterns(self):
        (self.repo / ".oxlintrc.json").write_text('{"ignorePatterns": ["a.ts"]}')

        files = format_files.web_lint_files(str(self.repo), "oxlint", ["a.ts", "b.ts"])

        self.assertEqual(files, ["a.ts", "b.ts"])

    def test_oxlint_config_ignore_patterns_fall_back_to_none_for_every_unusable_shape(self):
        config = self.repo / ".oxlintrc.json"
        for text in ("{not json", "[1]", '{"ignorePatterns": "a/"}', '{"ignorePatterns": [3, ""]}', "{}"):
            with self.subTest(text=text):
                config.write_text(text)
                with mock.patch("sys.stderr", new_callable=io.StringIO) as stderr:
                    self.assertEqual(oxlint_ignore.config_ignore_patterns(self.repo), [])
                if text == "{not json":
                    self.assertIn(f"oxlint_ignore: {config} does not parse", stderr.getvalue())
                else:
                    self.assertEqual(stderr.getvalue(), "")
        config.write_text('{"ignorePatterns": ["a/", 3, ""]}')
        self.assertEqual(oxlint_ignore.config_ignore_patterns(self.repo), ["a/"])

    def test_a_failing_installed_oxlint_comes_back_as_a_problem_without_fix(self):
        (self.repo / ".oxlintrc.json").write_text("{}")
        self.install_local_linter("oxlint", 1)

        problems = format_files.lint_problems(str(self.repo), ["a.ts"])

        self.assertEqual(len(problems), 1, problems)
        command, output = problems[0]
        self.assertIn("oxlint", command)
        self.assertNotIn("--fix", command)
        self.assertIn("oxlint from .bin", output)

    def test_a_linter_configured_only_in_a_subfolder_checks_its_files_from_there(self):
        frontend = self.repo / "frontend"
        (frontend / "src").mkdir(parents=True)
        (frontend / "eslint.config.js").write_text("export default []\n")
        (frontend / "src" / "a.ts").write_text("const a = 1\n")
        self.install_local_linter("eslint", 1)

        problems = format_files.lint_problems(str(self.repo), ["frontend/src/a.ts"])

        self.assertEqual(len(problems), 1, problems)
        self.assertEqual(problems[0][1].strip(), "eslint from .bin --no-warn-ignored src/a.ts")

    def test_a_failing_installed_eslint_comes_back_as_a_problem_with_the_check_flags(self):
        (self.repo / "eslint.config.js").write_text("export default []\n")
        self.install_local_linter("eslint", 1)

        problems = format_files.lint_problems(str(self.repo), ["a.ts"])

        self.assertEqual(len(problems), 1, problems)
        command, output = problems[0]
        self.assertNotIn("--fix", command)
        self.assertIn("--no-warn-ignored", output)
        self.assertNotIn("--max-warnings", output)

    def test_a_legacy_eslintrc_repo_gets_no_flat_config_only_flag(self):
        (self.repo / ".eslintrc.json").write_text("{}\n")
        self.install_local_linter("eslint", 1)

        problems = format_files.lint_problems(str(self.repo), ["a.ts"])

        self.assertEqual(len(problems), 1, problems)
        command, output = problems[0]
        self.assertNotIn("--fix", command)
        self.assertEqual(output.strip(), "eslint from .bin a.ts")

    def install_oxlint_with_help(self, help_text):
        """A local oxlint that prints `help_text` for --help, and otherwise logs its arguments and exits 1 unless
        it was given --no-error-on-unmatched-pattern (every named file is one its ignore config leaves out)."""
        calls = self.bin.parent / "oxlint-calls.txt"
        local_bin = self.repo / "node_modules" / ".bin"
        local_bin.mkdir(parents=True)
        oxlint = local_bin / "oxlint"
        oxlint.write_text(f"#!/bin/sh\nif [ \"$1\" = --help ]; then echo '{help_text}'; exit 0; fi\n"
                          f"echo \"$@\" >> {calls}\n"
                          "case \"$*\" in *--no-error-on-unmatched-pattern*) exit 0;; esac\n"
                          "echo 'No files found to lint.'\nexit 1\n")
        oxlint.chmod(0o755)
        return calls

    def test_an_oxlint_whose_ignore_config_leaves_out_every_named_file_is_no_problem(self):
        (self.repo / ".oxlintrc.json").write_text('{"ignorePatterns": ["a.ts"]}')
        calls = self.install_oxlint_with_help("  --no-error-on-unmatched-pattern  Do not exit with an error")

        problems = format_files.lint_problems(str(self.repo), ["a.ts"])

        self.assertEqual(problems, [])
        self.assertEqual(calls.read_text(), "--no-error-on-unmatched-pattern a.ts\n")

    def test_oxlint_help_is_probed_once_per_repo(self):
        self.addCleanup(format_files.OXLINT_FLAG_PROBES.clear)
        format_files.OXLINT_FLAG_PROBES.clear()
        help_output = (0, f"  {format_files.OXLINT_ALLOW_NO_FILES_FLAG}  skip")

        with mock.patch.object(script_utils, "run_command", return_value=help_output) as probe:
            first = format_files.oxlint_ignore_flags(["oxlint"], str(self.repo))
            second = format_files.oxlint_ignore_flags(["oxlint"], str(self.repo))

        self.assertEqual(first, [format_files.OXLINT_ALLOW_NO_FILES_FLAG])
        self.assertEqual(second, first)
        self.assertEqual(probe.call_count, 1)

    def test_a_failed_oxlint_help_probe_is_not_cached(self):
        self.addCleanup(format_files.OXLINT_FLAG_PROBES.clear)
        format_files.OXLINT_FLAG_PROBES.clear()
        key = (("oxlint",), str(self.repo))
        results = [(script_utils.TIMEOUT_EXIT_CODE, ""), (0, f"  {format_files.OXLINT_ALLOW_NO_FILES_FLAG}  skip")]

        with mock.patch.object(script_utils, "run_command", side_effect=results) as probe:
            first = format_files.oxlint_ignore_flags(["oxlint"], str(self.repo))
            cached_after_first = key in format_files.OXLINT_FLAG_PROBES
            second = format_files.oxlint_ignore_flags(["oxlint"], str(self.repo))

        self.assertEqual(first, [], "a timed-out probe finds no flag")
        self.assertFalse(cached_after_first, "a failed probe must not be cached")
        self.assertEqual(second, [format_files.OXLINT_ALLOW_NO_FILES_FLAG])
        self.assertIn(key, format_files.OXLINT_FLAG_PROBES)
        self.assertEqual(probe.call_count, 2)

    def test_an_oxlint_without_the_unmatched_pattern_flag_is_run_without_it(self):
        (self.repo / ".oxlintrc.json").write_text("{}")
        calls = self.install_oxlint_with_help("  --fix  Fix as many issues as possible")

        format_files.lint_problems(str(self.repo), ["a.ts"])

        self.assertEqual(calls.read_text(), "a.ts\n")

    def make_repo_a_git_work_tree(self):
        """Puts git on the fake PATH and makes the repo a git work tree, so the oxlint ignore sources are matched."""
        (self.bin / "git").symlink_to(REAL_GIT)
        subprocess.run([REAL_GIT, "init", "--quiet", str(self.repo)], check=True)

    def install_oxlint_that_lints_every_named_file(self):
        """A local oxlint that has no unmatched-pattern flag, logs its arguments and fails on any file it is given:
        a release that lints a named file its ignore config leaves out."""
        return self.install_oxlint_with_help("  --fix  Fix as many issues as possible")

    def test_a_file_under_a_folder_the_eslintignore_names_is_not_given_to_oxlint(self):
        self.make_repo_a_git_work_tree()
        (self.repo / ".oxlintrc.json").write_text("{}")
        (self.repo / ".eslintignore").write_text("# generated code\ngen/\n")
        (self.repo / "gen" / "deep").mkdir(parents=True)
        (self.repo / "gen" / "deep" / "b.ts").write_text("const b = 1\n")
        calls = self.install_oxlint_that_lints_every_named_file()

        problems = format_files.lint_problems(str(self.repo), ["gen/deep/b.ts"])

        self.assertEqual(problems, [])
        self.assertFalse(calls.exists())

    def test_a_file_the_oxlint_config_ignore_patterns_name_is_not_given_to_oxlint(self):
        self.make_repo_a_git_work_tree()
        (self.repo / ".oxlintrc.json").write_text(
            '{\n  // generated clients\n  "ignorePatterns": ["gen/**", "**/*.gen.ts",],\n}\n')
        (self.repo / "gen").mkdir()
        (self.repo / "gen" / "b.ts").write_text("const b = 1\n")
        (self.repo / "c.gen.ts").write_text("const c = 1\n")
        calls = self.install_oxlint_that_lints_every_named_file()

        problems = format_files.lint_problems(str(self.repo), ["gen/b.ts", "a.ts", "c.gen.ts"])

        self.assertEqual(calls.read_text(), "a.ts\n")
        self.assertEqual(len(problems), 1, problems)

    def test_a_tracked_file_the_ignore_sources_name_is_not_given_to_oxlint(self):
        self.make_repo_a_git_work_tree()
        (self.repo / ".oxlintrc.json").write_text('{"ignorePatterns": ["a.ts"]}')
        subprocess.run([REAL_GIT, "-C", str(self.repo), "add", "a.ts"], check=True)
        calls = self.install_oxlint_that_lints_every_named_file()

        self.assertEqual(format_files.lint_problems(str(self.repo), ["a.ts"]), [])
        self.assertFalse(calls.exists())

    def test_the_fix_pass_gives_oxlint_no_file_its_ignore_sources_name(self):
        self.make_repo_a_git_work_tree()
        (self.repo / ".oxlintrc.json").write_text("{}")
        (self.repo / ".eslintignore").write_text("gen/\n")
        (self.repo / "gen").mkdir()
        (self.repo / "gen" / "b.ts").write_text("const b = 1\n")
        calls = self.install_oxlint_that_lints_every_named_file()

        format_files.run_formatters(str(self.repo), ["gen/b.ts"], configured_only=True)
        self.assertFalse(calls.exists())

        format_files.run_formatters(str(self.repo), ["gen/b.ts", "a.ts"], configured_only=True)
        self.assertEqual(calls.read_text(), "--fix a.ts\n")

    def test_a_passing_oxlint_has_no_problems(self):
        (self.repo / ".oxlintrc.json").write_text("{}")
        self.install_local_linter("oxlint", 0)

        self.assertEqual(format_files.lint_problems(str(self.repo), ["a.ts"]), [])

    def test_the_fix_pass_runs_an_installed_oxlint_the_repo_does_not_configure_but_the_check_does_not(self):
        oxlint_calls = self.bin.parent / "oxlint-local-calls.txt"
        local_bin = self.repo / "node_modules" / ".bin"
        local_bin.mkdir(parents=True)
        oxlint = local_bin / "oxlint"
        oxlint.write_text(f"#!/bin/sh\necho \"$@\" >> {oxlint_calls}\nexit 1\n")
        oxlint.chmod(0o755)
        (self.repo / "a.ts").write_text("const a = 1\n")

        format_files.run_formatters(str(self.repo), ["a.ts"], configured_only=True)

        self.assertIn("--fix a.ts", oxlint_calls.read_text())
        oxlint_calls.unlink()
        self.assertEqual(format_files.lint_problems(str(self.repo), ["a.ts"]), [])
        self.assertFalse(oxlint_calls.exists())

    def test_a_linter_installed_but_not_configured_is_not_run(self):
        self.install_local_linter("oxlint", 1)
        self.install_local_linter("eslint", 2)

        self.assertEqual(format_files.lint_problems(str(self.repo), ["a.ts"]), [])

    def test_a_path_installed_oxlint_runs_from_path_not_through_npx(self):
        (self.repo / ".oxlintrc.json").write_text("{}")
        self.install_linter(self.bin, "oxlint", 1)
        self.install_fake_npx(1)

        problems = format_files.lint_problems(str(self.repo), ["a.ts"])

        self.assertEqual(len(problems), 1, problems)
        command, output = problems[0]
        self.assertNotIn("npx", command)
        self.assertIn("oxlint from bin", output)
        self.assertNotIn("npx", output)

    def test_a_path_installed_oxlint_is_fixed_from_path_without_npx(self):
        (self.repo / ".oxlintrc.json").write_text("{}")
        npx_calls = self.bin.parent / "npx-calls.txt"
        npx = self.bin / "npx"
        npx.write_text(f"#!/bin/sh\necho \"$@\" >> {npx_calls}\n")
        npx.chmod(0o755)
        oxlint_calls = self.bin.parent / "oxlint-calls.txt"
        oxlint = self.bin / "oxlint"
        oxlint.write_text(f"#!/bin/sh\necho \"$@\" >> {oxlint_calls}\n")
        oxlint.chmod(0o755)

        format_files.run_formatters(str(self.repo), ["a.ts"], configured_only=True)

        self.assertIn("--fix a.ts", oxlint_calls.read_text())
        self.assertFalse(npx_calls.exists())

    def test_an_installed_eslint_runs_when_oxlint_is_configured_but_missing(self):
        (self.repo / ".oxlintrc.json").write_text("{}")
        (self.repo / "eslint.config.js").write_text("export default []\n")
        self.install_local_linter("eslint", 1)

        problems = format_files.lint_problems(str(self.repo), ["a.ts"])

        self.assertEqual(len(problems), 1, problems)
        self.assertIn("eslint", problems[0][0])

    def test_a_configured_but_not_installed_oxlint_is_not_run(self):
        (self.repo / ".oxlintrc.json").write_text("{}")
        self.install_fake_npx(1)

        self.assertEqual(format_files.lint_problems(str(self.repo), ["a.ts"]), [])

    def test_a_missing_or_plan_file_is_never_linted(self):
        (self.repo / ".oxlintrc.json").write_text("{}")
        self.install_local_linter("oxlint", 1)
        (self.repo / "docs" / "plans").mkdir(parents=True)
        (self.repo / "docs" / "plans" / "p.ts").write_text("const p = 1\n")

        problems = format_files.lint_problems(str(self.repo), ["gone.ts", "docs/plans/p.ts"])

        self.assertEqual(problems, [])

    def test_a_missing_program_is_no_lint_problem(self):
        self.assertEqual(format_files.lint_command_problem(["no-such-binary"], str(self.repo)), [])

    def test_a_timed_out_linter_is_a_lint_problem(self):
        timed_out = (script_utils.TIMEOUT_EXIT_CODE, "x")
        with mock.patch.object(script_utils, "run_command", return_value=timed_out) as run_command:
            self.assertEqual(format_files.lint_command_problem(["ruff", "check"], str(self.repo)),
                             [("ruff check", "x")])
        run_command.assert_called_once_with(["ruff", "check"], str(self.repo),
                                            timeout=format_files.LINT_TIMEOUT_SECONDS)


if __name__ == "__main__":
    unittest.main()
