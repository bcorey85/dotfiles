"""Checks for format_files.py, the shared autofix formatter runner of the format hook and the review loop.

Formatters are fake executables on PATH; the hook's own tests cover the web tool choice."""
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

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import format_files
import oxlint_ignore
import script_utils

# Found before any test narrows PATH to its fake bin.
REAL_GIT = shutil.which("git")

FAKE_RUFF = """#!/bin/sh
echo "$@" >> {calls}
[ "$1" = format ] || exit 0
shift
for f in "$@"; do echo '# formatted' >> "$f"; done
"""

# A real repo that runs ruff only through astral-sh/ruff-pre-commit: no ruff config file.
TLDR_PRE_COMMIT_CONFIG = """repos:
  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.14.11
    hooks:
      - id: ruff
        files: ^backend/
      - id: ruff-format
        files: ^backend/
  - repo: local
    hooks:
      - id: mypy
        name: mypy
        entry: uv run --directory backend mypy .
        language: system
        types: [python]
        files: ^backend/
        pass_filenames: false
      - id: eslint
        name: eslint
        entry: pnpm --dir frontend lint
        language: system
        files: ^frontend/
        pass_filenames: false
      - id: prettier
        name: prettier
        entry: pnpm --dir frontend format:check
        language: system
        files: ^frontend/
        pass_filenames: false
"""

# The top of a real repo's config: a top-level block-scalar exclude, a ruff config file beside it, and ruff hooks
# with no `files:` of their own.
TOP_LEVEL_EXCLUDE_CONFIG = """# See https://pre-commit.com for more information
exclude: |
    (?x)^(
        src/backend/static/.*|
        src/frontend/src/locales/.* |
        .*/migrations/.* |
        src/frontend/yarn.lock
    )$
repos:
-   repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v6.0.0
    hooks:
    -   id: check-yaml
        exclude: mkdocs.yml
-   repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.15.12
    hooks:
    - id: ruff-format
      args: [--preview]
    - id: ruff-check
      args: [
        --fix,
        --preview
      ]
- repo: https://github.com/codespell-project/codespell
  rev: v2.4.2
  hooks:
  - id: codespell
    exclude: >
      (?x)^(
          docs/docs/stylesheets/.*|
          pyproject.toml |
      )$
"""
HOOKS_PREFIX = "repos:\n  - repo: r\n    hooks:\n"


class RunFormattersTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.repo = pathlib.Path(scratch.name) / "repo"
        self.repo.mkdir()
        self.bin = pathlib.Path(scratch.name) / "bin"
        self.bin.mkdir()
        # Only the fake tools on PATH, so no real formatter runs.
        patcher = mock.patch.dict(os.environ, {"PATH": str(self.bin)})
        patcher.start()
        self.addCleanup(patcher.stop)

    def install_fake_ruff(self):
        """Put a ruff on PATH that logs its arguments to the returned file."""
        calls = self.bin.parent / "ruff-calls.txt"
        ruff = self.bin / "ruff"
        ruff.write_text(FAKE_RUFF.format(calls=calls))
        ruff.chmod(0o755)
        return calls

    def test_pre_commit_ruff_hook_args_are_forwarded(self):
        calls = self.install_fake_ruff()
        (self.repo / ".pre-commit-config.yaml").write_text(TOP_LEVEL_EXCLUDE_CONFIG)
        (self.repo / "a.py").write_text("x = 1\n")

        format_files.run_formatters(str(self.repo), ["a.py"], include_python=True, configured_only=True)

        lines = calls.read_text().splitlines()
        self.assertEqual(lines, ["format --force-exclude --preview a.py",
                                 "check --fix --force-exclude --preview a.py"])

    def test_the_repos_local_oxfmt_runs_in_the_repo_whatever_the_callers_working_directory(self):
        local_bin = self.repo / "node_modules" / ".bin"
        local_bin.mkdir(parents=True)
        oxfmt = local_bin / "oxfmt"
        oxfmt.write_text("#!/bin/sh\nfor f in \"$@\"; do echo '// formatted' >> \"$f\"; done\n")
        oxfmt.chmod(0o755)
        # Like npx, the stand-in finds the tool relative to its own working directory, which must be the repo.
        npx = self.bin / "npx"
        npx.write_text("#!/bin/sh\ntool=\"$1\"\nshift\nexec ./node_modules/.bin/\"$tool\" \"$@\"\n")
        npx.chmod(0o755)
        (self.repo / "src").mkdir()
        (self.repo / "src" / "a.ts").write_text("const a = 1\n")
        elsewhere = pathlib.Path(self.bin).parent
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(elsewhere)

        changed = format_files.run_formatters(str(self.repo), ["src/a.ts"])

        self.assertEqual(changed, ["src/a.ts"])
        self.assertEqual((self.repo / "src" / "a.ts").read_text(), "const a = 1\n// formatted\n")

    def install_recording_web_formatters(self, linters=()):
        """Put a recording npx (the formatters' launcher) and the named linters on PATH. Each logs its arguments to
        the returned file; a linter's line starts with its name."""
        calls = self.bin.parent / "formatter-calls.txt"
        npx = self.bin / "npx"
        npx.write_text(f"#!/bin/sh\necho \"$@\" >> {calls}\n")
        npx.chmod(0o755)
        for name in linters:
            linter = self.bin / name
            linter.write_text(f"#!/bin/sh\necho \"{name} $@\" >> {calls}\n")
            linter.chmod(0o755)
        return calls

    def test_the_loop_path_runs_no_web_formatter_in_a_repo_that_configures_none_and_holds_none(self):
        calls = self.install_recording_web_formatters()
        (self.repo / "a.ts").write_text("const a = 1\n")
        (self.repo / "package.json").write_text('{"name": "shop"}\n')

        format_files.run_formatters(str(self.repo), ["a.ts"], configured_only=True)
        self.assertFalse(calls.exists())

        format_files.run_formatters(str(self.repo), ["a.ts"])
        self.assertIn("prettier --write a.ts", calls.read_text())

    def test_review_skips_turn_end_only_prettier_config(self):
        calls = self.install_recording_web_formatters()
        (self.repo / "prettier.config.mts").write_text("export default {}")
        (self.repo / "a.css").write_text("a {}")
        format_files.run_formatters(str(self.repo), ["a.css"], configured_only=True)
        self.assertFalse(calls.exists())

    def test_the_loop_path_runs_a_web_formatter_the_repo_configures(self):
        configured = {"prettier key in package.json": ("package.json", '{"prettier": {}}', "prettier --write a.ts"),
                      "eslintConfig key in package.json": ("package.json", '{"eslintConfig": {}}', "eslint --fix"),
                      ".prettierrc": (".prettierrc", "{}", "prettier --write a.ts"),
                      ".oxfmtrc.json": (".oxfmtrc.json", "{}", "oxfmt a.ts")}
        (self.repo / "a.ts").write_text("const a = 1\n")
        for name, (file_name, text, expected) in configured.items():
            with self.subTest(name):
                # A configured web linter runs only when it can run.
                calls = self.install_recording_web_formatters(("eslint",))
                calls.unlink(missing_ok=True)
                for stale in ("package.json", ".prettierrc", ".oxfmtrc.json"):
                    (self.repo / stale).unlink(missing_ok=True)
                (self.repo / file_name).write_text(text)

                format_files.run_formatters(str(self.repo), ["a.ts"], configured_only=True)

                self.assertIn(expected, calls.read_text())

    def install_folder_recording_tools(self):
        """Put an npx and an eslint on PATH that log their working directory and arguments to the returned file."""
        calls = self.bin.parent / "folder-calls.txt"
        for name in ("npx", "eslint"):
            tool = self.bin / name
            tool.write_text(f"#!/bin/sh\necho \"$PWD: {name} $@\" >> {calls}\n")
            tool.chmod(0o755)
        return calls

    def write_repo_files(self, files):
        for name, text in files.items():
            target = self.repo / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text)

    def test_web_tools_configured_in_a_subfolder_run_from_it(self):
        calls = self.install_folder_recording_tools()
        self.write_repo_files({"frontend/.prettierrc.json": "{}", "frontend/eslint.config.mjs": "export default []\n",
                               "frontend/src/a.ts": "const a = 1\n", "b.ts": "const b = 1\n"})

        format_files.run_formatters(str(self.repo), ["frontend/src/a.ts", "b.ts"], configured_only=True)

        frontend = (self.repo / "frontend").resolve()
        self.assertEqual(calls.read_text().splitlines(), [
            f"{frontend}: eslint --fix --no-warn-ignored --max-warnings=0 src/a.ts",
            f"{frontend}: npx --yes prettier --write src/a.ts"])

    def test_a_tool_configured_in_a_subfolder_does_not_hide_the_other_tool_of_the_root(self):
        root = self.repo.resolve()
        package = root / "app"
        layouts = {
            "formatter below, linter at the root": (
                "eslint.config.js", "app/.prettierrc",
                [f"{root}: eslint --fix --no-warn-ignored --max-warnings=0 app/a.ts",
                 f"{package}: npx --yes prettier --write a.ts"]),
            "linter below, formatter at the root": (
                "app/eslint.config.js", ".prettierrc",
                [f"{package}: eslint --fix --no-warn-ignored --max-warnings=0 a.ts",
                 f"{root}: npx --yes prettier --write app/a.ts"]),
        }
        calls = self.install_folder_recording_tools()
        for name, (lint_config, format_config, expected) in layouts.items():
            with self.subTest(name):
                self.write_repo_files({lint_config: "{}", format_config: "{}", "app/a.ts": "const a = 1\n"})
                calls.unlink(missing_ok=True)

                format_files.run_formatters(str(self.repo), ["app/a.ts"], configured_only=True)

                self.assertEqual(calls.read_text().splitlines(), expected)
                (self.repo / lint_config).unlink()
                (self.repo / format_config).unlink()

    def test_a_linter_hoisted_to_the_root_node_modules_runs_from_the_configured_subfolder(self):
        calls = self.bin.parent / "hoisted-calls.txt"
        self.write_repo_files({"app/eslint.config.js": "export default []\n", "app/a.ts": "const a = 1\n",
                               "node_modules/.bin/eslint": f"#!/bin/sh\necho \"$PWD: $0 $@\" >> {calls}\n"})
        eslint = self.repo.resolve() / "node_modules" / ".bin" / "eslint"
        eslint.chmod(0o755)
        package = self.repo.resolve() / "app"
        for configured_only in (False, True):
            with self.subTest(configured_only=configured_only):
                calls.unlink(missing_ok=True)

                format_files.run_formatters(str(self.repo), ["app/a.ts"], configured_only=configured_only)

                recorded = calls.read_text() if calls.exists() else ""
                self.assertEqual(recorded, f"{package}: {eslint} --fix --no-warn-ignored --max-warnings=0 a.ts\n")

    def test_a_configured_but_missing_oxlint_does_not_displace_a_configured_eslint(self):
        calls = self.install_recording_web_formatters(("eslint",))
        calls.unlink(missing_ok=True)
        (self.repo / "a.ts").write_text("const a = 1\n")
        (self.repo / ".oxlintrc.json").write_text("{}")
        (self.repo / "eslint.config.js").write_text("export default []\n")

        format_files.run_formatters(str(self.repo), ["a.ts"], configured_only=True)

        recorded = calls.read_text()
        self.assertIn("eslint --fix", recorded)
        self.assertNotIn("oxlint", recorded)

    def test_ruff_runs_only_in_a_repo_that_configures_it(self):
        self.install_fake_ruff()
        (self.repo / "app.py").write_text("x = 1\n")
        unconfigured = {"none": None, "pyproject without a ruff table": ("pyproject.toml", "[tool.black]\n"),
                        "broken pyproject": ("pyproject.toml", "[tool.ruff\n")}
        configured = {"pyproject": ("pyproject.toml", "[tool.ruff]\nline-length = 100\n"),
                      "ruff.toml": ("ruff.toml", ""), ".ruff.toml": (".ruff.toml", "")}
        for name, config in unconfigured.items():
            with self.subTest(name):
                if config:
                    (self.repo / config[0]).write_text(config[1])

                self.assertEqual(format_files.run_formatters(str(self.repo), ["app.py"], include_python=True), [])
        for name, (file_name, text) in configured.items():
            with self.subTest(name):
                for stale in ("pyproject.toml", "ruff.toml", ".ruff.toml"):
                    (self.repo / stale).unlink(missing_ok=True)
                (self.repo / file_name).write_text(text)
                (self.repo / "app.py").write_text("x = 1\n")

                self.assertEqual(format_files.run_formatters(str(self.repo), ["app.py"], include_python=True),
                                 ["app.py"])

    def test_ruff_runs_in_a_repo_whose_only_ruff_setup_is_pre_commit_hooks(self):
        calls = self.install_fake_ruff()
        both_hooks = TLDR_PRE_COMMIT_CONFIG
        check_only = TLDR_PRE_COMMIT_CONFIG.replace("      - id: ruff-format\n        files: ^backend/\n", "")
        other_hooks_only = "repos:\n  - repo: local\n    hooks:\n      - id: mypy\n      - id: ruff-like\n"
        quoted_format_id = "repos:\n  - repo: r\n    hooks:\n      - id: \"ruff-format\"\n"
        ruff_check_only = "repos:\n  - repo: r\n    hooks:\n      - id: ruff-check\n"
        # A trailing comment after the id still names the hook.
        commented_id = "repos:\n  - repo: r\n    hooks:\n      - id: ruff # lint\n"
        # YAML starts a comment only after whitespace, so this id is a different hook.
        hash_without_space = "repos:\n  - repo: r\n    hooks:\n      - id: ruff#x\n"
        # No hook has the id ruff-format, so `ruff format` gets no file and does not run, though the entry text
        # names `ruff format`.
        entry_names_ruff_format = ("repos:\n  - repo: local\n    hooks:\n      - id: ruff\n"
                                   "        entry: ruff format\n")
        cases = {"ruff and ruff-format hooks": (both_hooks, True, True),
                 "ruff hook whose entry names ruff format": (entry_names_ruff_format, True, False),
                 "hash with no space before it": (hash_without_space, False, False),
                 "ruff hook only": (check_only, True, False),
                 "ruff-check hook only": (ruff_check_only, True, False),
                 "quoted ruff-format id": (quoted_format_id, False, True),
                 "ruff id with a trailing comment": (commented_id, True, False),
                 "no ruff hook": (other_hooks_only, False, False)}
        for name, (config, checks, formats) in cases.items():
            with self.subTest(name):
                calls.unlink(missing_ok=True)
                (self.repo / ".pre-commit-config.yaml").write_text(config)
                (self.repo / "backend").mkdir(exist_ok=True)
                (self.repo / "backend" / "app.py").write_text("x = 1\n")

                format_files.run_formatters(str(self.repo), ["backend/app.py"], include_python=True,
                                            configured_only=True)

                recorded = calls.read_text() if calls.exists() else ""
                self.assertEqual("check --fix" in recorded, checks, recorded)
                self.assertEqual("format " in recorded, formats, recorded)

    def write_backend_and_scripts_files(self):
        for name in ("backend/x.py", "scripts/y.py"):
            (self.repo / name).parent.mkdir(exist_ok=True)
            (self.repo / name).write_text("x = 1\n")

    def test_a_pre_commit_only_repo_runs_ruff_on_the_files_its_hooks_match(self):
        self.install_fake_ruff()
        (self.repo / ".pre-commit-config.yaml").write_text(TLDR_PRE_COMMIT_CONFIG)
        self.write_backend_and_scripts_files()

        changed = format_files.run_formatters(str(self.repo), ["backend/x.py", "scripts/y.py"], include_python=True)

        self.assertEqual(changed, ["backend/x.py"])
        self.assertEqual((self.repo / "scripts" / "y.py").read_text(), "x = 1\n")

    def test_a_ruff_config_file_keeps_ruff_on_every_file_despite_the_hook_files_regex(self):
        self.install_fake_ruff()
        (self.repo / ".pre-commit-config.yaml").write_text(TLDR_PRE_COMMIT_CONFIG)
        (self.repo / "ruff.toml").write_text("")
        self.write_backend_and_scripts_files()

        changed = format_files.run_formatters(str(self.repo), ["backend/x.py", "scripts/y.py"], include_python=True)

        self.assertEqual(changed, ["backend/x.py", "scripts/y.py"])

    def test_a_ruff_hook_with_an_invalid_files_regex_means_every_file(self):
        self.install_fake_ruff()
        (self.repo / ".pre-commit-config.yaml").write_text(
            "repos:\n  - repo: r\n    hooks:\n      - id: ruff-format\n        files: ^(backend\n")
        self.write_backend_and_scripts_files()

        changed = format_files.run_formatters(str(self.repo), ["backend/x.py", "scripts/y.py"], include_python=True)

        self.assertEqual(changed, ["backend/x.py", "scripts/y.py"])

    def test_a_files_line_of_a_hook_that_is_not_ruff_is_not_read(self):
        config = "repos:\n  - repo: r\n    hooks:\n      - id: mypy\n        files: '^(x'\n"

        self.assertEqual(format_files.parse_ruff_hooks(config), [])

    def test_ruff_format_and_ruff_check_each_follow_their_own_hooks_files_regex(self):
        calls = self.install_fake_ruff()
        (self.repo / ".pre-commit-config.yaml").write_text(
            "repos:\n  - repo: r\n    hooks:\n      - id: ruff\n        files: ^backend/\n"
            "      - id: ruff-format\n        files: ^scripts/\n")
        self.write_backend_and_scripts_files()

        format_files.run_formatters(str(self.repo), ["backend/x.py", "scripts/y.py"], include_python=True)

        self.assertEqual(calls.read_text().splitlines(),
                         ["format --force-exclude scripts/y.py", "check --fix --force-exclude backend/x.py"])

    def test_a_later_hooks_files_regex_does_not_reach_a_ruff_hook_with_no_files(self):
        config = ("repos:\n  - repo: r\n    hooks:\n      - id: ruff\n  - repo: local\n    hooks:\n"
                  "      - id: eslint\n        files: ^frontend/\n")

        hooks = format_files.parse_ruff_hooks(config)

        self.assertEqual([(hook.hook_id, hook.files) for hook in hooks], [("ruff", None)])

    def test_a_ruff_command_with_no_hook_of_its_kind_runs_on_no_files(self):
        calls = self.install_fake_ruff()
        (self.repo / ".pre-commit-config.yaml").write_text(
            "repos:\n  - repo: r\n    hooks:\n      - id: ruff-format\n        files: ^backend/\n")
        self.write_backend_and_scripts_files()

        format_files.run_formatters(str(self.repo), ["backend/x.py", "scripts/y.py"], include_python=True)

        self.assertEqual(calls.read_text().splitlines(),
                         ["format --force-exclude backend/x.py"])

    def test_files_that_no_hook_regex_matches_start_no_ruff_command(self):
        calls = self.install_fake_ruff()
        (self.repo / ".pre-commit-config.yaml").write_text(TLDR_PRE_COMMIT_CONFIG)
        self.write_backend_and_scripts_files()
        for configured_only in (False, True):
            with self.subTest(configured_only=configured_only):
                changed = format_files.run_formatters(str(self.repo), ["scripts/y.py"], include_python=True,
                                                      configured_only=configured_only)

                self.assertEqual(changed, [])
                self.assertFalse(calls.exists())

    def test_a_ruff_check_hook_files_regex_filters_the_check_command(self):
        calls = self.install_fake_ruff()
        (self.repo / ".pre-commit-config.yaml").write_text(
            "repos:\n  - repo: r\n    hooks:\n      - id: ruff-check\n        files: ^backend/\n")
        self.write_backend_and_scripts_files()

        format_files.run_formatters(str(self.repo), ["backend/x.py", "scripts/y.py"], include_python=True)

        self.assertEqual(calls.read_text().splitlines(), ["check --fix --force-exclude backend/x.py"])

    def test_a_ruff_hook_with_no_files_line_sends_its_command_every_file_beside_a_hook_that_has_one(self):
        calls = self.install_fake_ruff()
        (self.repo / ".pre-commit-config.yaml").write_text(
            "repos:\n  - repo: r\n    hooks:\n      - id: ruff\n        files: ^backend/\n"
            "      - id: ruff-format\n")
        self.write_backend_and_scripts_files()

        format_files.run_formatters(str(self.repo), ["backend/x.py", "scripts/y.py"], include_python=True)

        self.assertEqual(calls.read_text().splitlines(),
                         ["format --force-exclude backend/x.py scripts/y.py",
                          "check --fix --force-exclude backend/x.py"])

    def test_two_hooks_of_one_kind_send_their_command_the_files_of_both_regexes(self):
        calls = self.install_fake_ruff()
        (self.repo / ".pre-commit-config.yaml").write_text(
            "repos:\n  - repo: r\n    hooks:\n      - id: ruff\n        files: ^a/\n"
            "      - id: ruff\n        files: ^b/\n      - id: ruff-format\n")
        for name in ("a/x.py", "b/x.py", "c/x.py"):
            (self.repo / name).parent.mkdir(exist_ok=True)
            (self.repo / name).write_text("x = 1\n")

        format_files.run_formatters(str(self.repo), ["a/x.py", "b/x.py", "c/x.py"], include_python=True)

        self.assertEqual(calls.read_text().splitlines()[1], "check --fix --force-exclude a/x.py b/x.py")

    def test_a_files_line_before_the_id_line_is_not_read_and_the_ruff_hook_matches_every_file(self):
        config = "repos:\n  - repo: r\n    hooks:\n      - files: ^backend/\n        id: ruff\n"

        hooks = format_files.parse_ruff_hooks(config)

        self.assertEqual([(hook.hook_id, hook.files) for hook in hooks], [("ruff", None)])

    def test_a_sibling_hook_that_starts_with_a_name_or_a_top_level_files_key_does_not_reach_a_ruff_hook(self):
        config = ("repos:\n  - repo: r\n    hooks:\n      - id: ruff\n      - name: mypy\n        id: mypy\n"
                  "        files: ^tests/\nfiles: ^src/\n")

        hooks = format_files.parse_ruff_hooks(config)

        self.assertEqual([(hook.hook_id, hook.files) for hook in hooks], [("ruff", None)])

    def test_a_plain_files_value_loses_its_trailing_comment(self):
        for line in ("files: ^backend/", "files: ^backend/  # x"):
            with self.subTest(line=line):
                config = f"repos:\n  - repo: r\n    hooks:\n      - id: ruff\n        {line}\n"

                hooks = format_files.parse_ruff_hooks(config)

                self.assertEqual(hooks[0].files, "^backend/")

    def test_a_quoted_files_value_loses_one_matching_pair_of_quotes(self):
        for value in ("'^backend/'", '"^backend/"', "'^backend/'  # x"):
            with self.subTest(value=value):
                config = f"repos:\n  - repo: r\n    hooks:\n      - id: ruff\n        files: {value}\n"

                hooks = format_files.parse_ruff_hooks(config)

                self.assertEqual(hooks[0].files, "^backend/")

    def test_a_single_quoted_files_value_turns_a_doubled_quote_into_one_quote(self):
        config = "repos:\n  - repo: r\n    hooks:\n      - id: ruff\n        files: 'it''s'\n"

        hooks = format_files.parse_ruff_hooks(config)

        self.assertEqual(hooks[0].files, "it's")

    def test_a_files_value_the_parser_cannot_read_means_every_file(self):
        for value in (">-", ">", "|", "|-", "", "&anchor ^a/", "!!str ^a/", "[^a/]", "{a: b}", "*alias",
                      "# only a comment", "'^a/", "'^a/\"", '"^src/.*\\\\.py$"', '"^a\\\\(b"'):
            with self.subTest(value=value):
                config = f"repos:\n  - repo: r\n    hooks:\n      - id: ruff\n        files: {value}\n"

                hooks = format_files.parse_ruff_hooks(config)

                self.assertEqual([(hook.hook_id, hook.files) for hook in hooks], [("ruff", None)])

    def test_python_files_are_formatted_only_when_asked_and_the_changed_ones_are_returned(self):
        (self.repo / "ruff.toml").write_text("")
        self.install_fake_ruff()
        (self.repo / "app.py").write_text("x = 1\n")

        without = format_files.run_formatters(str(self.repo), ["app.py"])
        with_python = format_files.run_formatters(str(self.repo), ["app.py"], include_python=True)

        self.assertEqual((without, with_python), ([], ["app.py"]))
        self.assertEqual((self.repo / "app.py").read_text(), "x = 1\n# formatted\n")

    def test_the_loop_path_runs_ruff_format_only_in_a_repo_that_shows_it_formats_with_ruff(self):
        self.install_fake_ruff()
        cases = {"lint-only [tool.ruff]": ("pyproject.toml", "[tool.ruff]\nline-length = 100\n", "", False),
                 "ruff.toml without a format table": ("ruff.toml", "line-length = 100\n", "", False),
                 "[tool.ruff.format]": ("pyproject.toml", "[tool.ruff.format]\nquote-style = 'single'\n", "", True),
                 "[format] in ruff.toml": ("ruff.toml", "[format]\nindent-style = 'tab'\n", "", True),
                 "[format] in .ruff.toml": (".ruff.toml", "[format]\nindent-style = 'tab'\n", "", True),
                 "ruff format in the pre-commit config": (".pre-commit-config.yaml", "entry: ruff format\n", "", True),
                 "ruff format in the check command": ("ruff.toml", "", "ruff format --check . && pytest", True)}
        for name, (file_name, text, check_command, formats) in cases.items():
            with self.subTest(name):
                for stale in ("pyproject.toml", "ruff.toml", ".ruff.toml", ".pre-commit-config.yaml"):
                    (self.repo / stale).unlink(missing_ok=True)
                (self.repo / file_name).write_text(text)
                if file_name == ".pre-commit-config.yaml":
                    (self.repo / "ruff.toml").write_text("")
                (self.repo / "app.py").write_text("x = 1\n")

                changed = format_files.run_formatters(str(self.repo), ["app.py"], include_python=True,
                                                      configured_only=True, check_command=check_command)

                self.assertEqual(changed, ["app.py"] if formats else [])

    def install_fake_rustfmt(self):
        """A rustfmt that logs its arguments and appends a line to each .rs file it is given."""
        calls = self.bin.parent / "rustfmt-calls"
        rustfmt = self.bin / "rustfmt"
        rustfmt.write_text(f"""#!/bin/sh
echo "$@" >> {calls}
for f in "$@"; do case "$f" in *.rs) echo '// formatted' >> "$f";; esac; done
""")
        rustfmt.chmod(0o755)
        return calls

    def test_the_loop_path_formats_rust_files_in_a_repo_whose_check_runs_cargo_fmt(self):
        calls = self.install_fake_rustfmt()
        (self.repo / "Cargo.toml").write_text('[package]\nname = "app"\nedition = "2024"\n')
        (self.repo / "src").mkdir()
        (self.repo / "src" / "main.rs").write_text("fn main() {}\n")

        changed = format_files.run_formatters(str(self.repo), ["src/main.rs"], include_python=True,
                                              configured_only=True, check_command="cargo fmt --check && cargo test")

        self.assertEqual(changed, ["src/main.rs"])
        self.assertEqual(calls.read_text(), "--edition 2024 src/main.rs\n")

    def test_rust_files_take_the_edition_their_crate_inherits_from_the_workspace(self):
        calls = self.install_fake_rustfmt()
        (self.repo / "rustfmt.toml").write_text("")
        (self.repo / "Cargo.toml").write_text('[workspace]\nmembers = ["app"]\n[workspace.package]\nedition = "2018"\n')
        (self.repo / "app" / "src").mkdir(parents=True)
        (self.repo / "app" / "Cargo.toml").write_text('[package]\nname = "app"\nedition.workspace = true\n')
        (self.repo / "app" / "src" / "lib.rs").write_text("pub fn f() {}\n")
        (self.repo / "loose.rs").write_text("fn g() {}\n")

        changed = format_files.run_formatters(str(self.repo), ["app/src/lib.rs", "loose.rs"])

        self.assertEqual(sorted(changed), ["app/src/lib.rs", "loose.rs"])
        self.assertEqual(calls.read_text(), "--edition 2018 app/src/lib.rs loose.rs\n")

    def test_rust_files_are_left_alone_in_a_repo_that_shows_no_rustfmt_use(self):
        calls = self.install_fake_rustfmt()
        (self.repo / "Cargo.toml").write_text('[package]\nname = "app"\nedition = "2021"\n')
        (self.repo / "main.rs").write_text("fn main() {}\n")

        changed = format_files.run_formatters(str(self.repo), ["main.rs"], include_python=True, configured_only=True,
                                              check_command="cargo test")

        self.assertEqual(changed, [])
        self.assertFalse(calls.exists())

    def test_a_missing_ruff_a_missing_file_and_a_plan_file_are_skipped_silently(self):
        (self.repo / "ruff.toml").write_text("")
        (self.repo / "docs" / "plans").mkdir(parents=True)
        (self.repo / "docs" / "plans" / "plan.py").write_text("x = 1\n")
        (self.repo / "app.py").write_text("x = 1\n")
        self.install_fake_ruff()

        changed = format_files.run_formatters(str(self.repo), ["gone.py", "docs/plans/plan.py"], include_python=True)
        (self.bin / "ruff").unlink()
        no_ruff = format_files.run_formatters(str(self.repo), ["app.py"], include_python=True)

        self.assertEqual((changed, no_ruff), ([], []))
        self.assertEqual((self.repo / "app.py").read_text(), "x = 1\n")

    def test_prompt_markdown_is_never_formatted_but_other_files_beside_it_are(self):
        calls = self.install_recording_web_formatters()
        prompt_files = ["claude/.claude/agents/x.md", "opencode/.config/opencode/agents/x.md", "sub/CLAUDE.md",
                        "AGENTS.md", "sub/CLAUDE.local.md"]
        for name in [*prompt_files, "claude/.claude/settings.json", "docs/readme.md"]:
            (self.repo / name).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / name).write_text("> quote\nplain line\n")

        format_files.run_formatters(str(self.repo), prompt_files)
        self.assertFalse(calls.exists())

        format_files.run_formatters(str(self.repo), [*prompt_files, "claude/.claude/settings.json", "docs/readme.md"])
        self.assertIn("prettier --write claude/.claude/settings.json docs/readme.md\n", calls.read_text())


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


@unittest.skipUnless(shutil.which("ruff"), "ruff is not on PATH")
class LintProblemsTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.repo = pathlib.Path(scratch.name)
        (self.repo / "tests").mkdir()

    def write_test_file(self, text):
        (self.repo / "tests" / "test_x.py").write_text(text)

    def configure_ruff(self):
        (self.repo / "ruff.toml").write_text('[lint]\nselect = ["N802"]\n')

    def test_an_unfixable_violation_in_a_test_file_comes_back_with_the_linter_output(self):
        self.configure_ruff()
        self.write_test_file("def testCamel():\n    pass\n")

        problems = format_files.lint_problems(str(self.repo), ["tests/test_x.py"])

        self.assertEqual(len(problems), 1, problems)
        command, output = problems[0]
        self.assertTrue(command.startswith("ruff check"), command)
        self.assertIn("tests/test_x.py", output)

    def test_a_repo_with_no_ruff_config_has_no_problems(self):
        self.write_test_file("def testCamel():\n    pass\n")

        problems = format_files.lint_problems(str(self.repo), ["tests/test_x.py"])

        self.assertEqual(problems, [])

    def test_a_clean_file_has_no_problems(self):
        self.configure_ruff()
        self.write_test_file("def test_snake():\n    pass\n")

        problems = format_files.lint_problems(str(self.repo), ["tests/test_x.py"])

        self.assertEqual(problems, [])

    def test_a_file_the_ruff_config_excludes_is_not_linted_when_named(self):
        (self.repo / "ruff.toml").write_text('extend-exclude = ["gen"]\n[lint]\nselect = ["N802"]\n')
        (self.repo / "gen").mkdir()
        (self.repo / "gen" / "x.py").write_text("def testCamel():\n    pass\n")

        problems = format_files.lint_problems(str(self.repo), ["gen/x.py"])

        self.assertEqual(problems, [])


class PreCommitOnlyLintProblemsTest(unittest.TestCase):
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
