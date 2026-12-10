"""Check how pre-commit excludes affect the formatter and linter."""

import contextlib
import io
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import format_files
from format_test_fixtures import FAKE_RUFF, TOP_LEVEL_EXCLUDE_CONFIG

HOOKS_PREFIX = "repos:\n  - repo: r\n    hooks:\n"


class PreCommitExcludeTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.repo = pathlib.Path(scratch.name) / "repo"
        self.repo.mkdir()
        self.bin = pathlib.Path(scratch.name) / "bin"
        self.bin.mkdir()
        self.calls = pathlib.Path(scratch.name) / "ruff-calls.txt"
        ruff = self.bin / "ruff"
        # `ruff check` fails here, so each check that runs is a lint problem.
        ruff.write_text(FAKE_RUFF.format(calls=self.calls).replace("|| exit 0", "|| exit 1"))
        ruff.chmod(0o755)
        patcher = mock.patch.dict(os.environ, {"PATH": str(self.bin)})
        patcher.start()
        self.addCleanup(patcher.stop)

    def write_files(self, *names):
        for name in names:
            (self.repo / name).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / name).write_text("x = 1\n")

    def test_a_file_the_top_level_exclude_matches_is_neither_formatted_nor_linted(self):
        (self.repo / ".pre-commit-config.yaml").write_text(TOP_LEVEL_EXCLUDE_CONFIG)
        (self.repo / "pyproject.toml").write_text("[tool.ruff.format]\nquote-style = 'single'\n")
        names = ["app/migrations/0001_initial.py", "app/models.py", "src/frontend/src/locales/en/messages.ts"]
        self.write_files(*names)

        changed = format_files.run_formatters(str(self.repo), names, include_python=True, configured_only=True)
        problems = format_files.lint_problems(str(self.repo), names)

        self.assertEqual(changed, ["app/models.py"])
        self.assertEqual((self.repo / "app/migrations/0001_initial.py").read_text(), "x = 1\n")
        self.assertEqual(len(problems), 1, problems)
        self.assertNotIn("migrations", self.calls.read_text())
        sorted_files = format_files.sort_files(str(self.repo), names, include_python=True,
                                                  pre_commit=format_files.read_pre_commit_config(str(self.repo)))
        self.assertEqual((sorted_files.web, sorted_files.python), ([], ["app/models.py"]))

    def test_a_file_a_ruff_hooks_own_exclude_matches_is_left_out_of_that_hooks_command(self):
        config = (HOOKS_PREFIX + "      - id: ruff\n        exclude: ^gen/\n      - id: ruff-format\n"
                  "      - id: mypy\n        exclude: ^app/\n")
        for with_config_file in (False, True):
            with self.subTest(with_config_file=with_config_file):
                self.calls.unlink(missing_ok=True)
                (self.repo / ".pre-commit-config.yaml").write_text(config)
                if with_config_file:
                    (self.repo / "ruff.toml").write_text("")
                self.write_files("gen/x.py", "app/y.py")

                format_files.run_formatters(str(self.repo), ["gen/x.py", "app/y.py"], include_python=True)

                self.assertEqual(self.calls.read_text().splitlines(),
                                 ["format --force-exclude gen/x.py app/y.py", "check --fix --force-exclude app/y.py"])

    def test_a_file_only_one_of_two_hooks_of_a_kind_excludes_still_goes_to_the_command(self):
        config = HOOKS_PREFIX + "      - id: ruff\n        exclude: ^gen/\n      - id: ruff-check\n"
        (self.repo / ".pre-commit-config.yaml").write_text(config)
        self.write_files("gen/x.py")

        problems = format_files.lint_problems(str(self.repo), ["gen/x.py"])

        self.assertEqual(len(problems), 1, problems)

    def test_each_exclude_shape_reads_as_its_regex(self):
        shapes = {"exclude: ^gen/": "^gen/",
                  "exclude: '^gen/'  # generated": "^gen/",
                  "exclude: |\n          (?x)^(\n            gen/.* |\n\n            vendor/.*\n          )$":
                      "(?x)^(\n  gen/.* |\n\n  vendor/.*\n)$\n",
                  "exclude: >\n          (?x)^(\n            gen/.* |\n\n            vendor/.*\n          )$\n"
                  "          $":
                      "(?x)^(\n  gen/.* |\n\n  vendor/.*\n)$ $\n",
                  "exclude: >-  # folded\n          ^gen/": "^gen/",
                  "exclude: >\n          ^gen/\n          |^vendor/": "^gen/ |^vendor/\n",
                  "exclude: >\n          ^gen/\n\n          |^vendor/\n\n\n          |^dist/":
                      "^gen/\n|^vendor/\n\n|^dist/\n",
                  "exclude: >\n          ^gen/\n            |^vendor/\n          |^dist/":
                      "^gen/\n  |^vendor/\n|^dist/\n",
                  "exclude: >\n          ^gen/\n        files: ^x/": "^gen/\n"}
        for value, regex in shapes.items():
            with self.subTest(value=value):
                config = HOOKS_PREFIX + f"      - id: ruff\n        {value}\n      - id: ruff-format\n"

                hooks = format_files.parse_ruff_hooks(config)

                self.assertEqual([(hook.hook_id, hook.exclude) for hook in hooks],
                                 [("ruff", regex), ("ruff-format", None)])

    def test_an_exclude_the_parser_cannot_read_excludes_no_file(self):
        for value in ("", "|", ">-", "&anchor ^a/", "[^a/]", "'^a/", "^a(", "|\n          ^a("):
            with self.subTest(value=value):
                config = f"exclude: {value}\n" + HOOKS_PREFIX + f"      - id: ruff\n        exclude: {value}\n"

                parsed = format_files.PreCommitConfig(config, format_files.parse_ruff_hooks(config),
                                                      format_files.top_level_exclude(config))

                self.assertEqual((parsed.exclude, parsed.ruff_hooks[0].exclude), (None, None))
                self.assertFalse(parsed.excludes("a/x.py"))

    def test_an_exclude_the_parser_cannot_read_is_named_on_stderr_with_its_line(self):
        config = "exclude: [^a/]\n" + HOOKS_PREFIX + "      - id: ruff\n        exclude: ^gen/\n"
        stderr = io.StringIO()

        with contextlib.redirect_stderr(stderr):
            top_level = format_files.top_level_exclude(config)
            hooks = format_files.parse_ruff_hooks(config)

        self.assertEqual((top_level, hooks[0].exclude), (None, "^gen/"))
        self.assertEqual(stderr.getvalue(), "format_files: .pre-commit-config.yaml:1: exclude value not read "
                                            "(expected a one-line regex or a | or > block)\n")

    def test_a_hooks_exclude_is_not_the_top_level_exclude(self):
        config = HOOKS_PREFIX + "      - id: ruff\n        exclude: ^gen/\n"

        self.assertIsNone(format_files.top_level_exclude(config))
