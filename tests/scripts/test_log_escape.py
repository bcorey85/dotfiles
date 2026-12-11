"""Checks for log-escape: it appends one review_escape row and one escape-text row to the local files.

Every case runs in a temp git repo with HOME set to a temp dir and the row files in it, so nothing reaches a
real log.

Script location: LOG_ESCAPE_SCRIPT, defaulting to ~/.claude/scripts/telemetry/log-escape.
"""
import json
import os
import pathlib
import re
import subprocess
import tempfile
import unittest

import row_files
import toolkit_paths

SCRIPT = pathlib.Path(os.environ.get("LOG_ESCAPE_SCRIPT") or toolkit_paths.TELEMETRY_DIR / "log-escape")

GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.com", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}

PLANTED_BRANCH = "planted-branch-zq"
VALID_ARGS = ["gate_missed=review", "stage_found=pr-human", "severity=high", "class=bug", "guard=none",
              "miss_reason=overlooked", "desc=planted gist zq", "file=src/planted_zq.py"]
PROMPT_DIRS = ("skills", "agents", "commands")
TEMPLATE_PAIR = re.compile(r'(\w+)=("[^"]*"|<[^>]*>|[^\s`)]+)')
# A placeholder with no options of its own (`<...>`, `<comment gist>`) takes this value for its key.
PLACEHOLDER_VALUES = {"stage_found": "cc", "gate_missed": "review", "class": "bug", "severity": "low",
                      "level": "nit", "rule_id": "core:M3", "lane": "code", "guard": "none",
                      "miss_reason": "overlooked", "line": "1"}
MISS_REASONS = ("out-of-scope", "needs-other-file", "needs-runtime", "plan-gap", "seen-dismissed", "rule-absent",
                "overlooked", "unknown")


class LogEscapeTest(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.temp_root = pathlib.Path(temp_dir.name).resolve()
        self.home = self.temp_root / "home"
        (self.home / ".claude").mkdir(parents=True)
        self.row_env = row_files.install(self.temp_root)
        self.repo = self.temp_root / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", PLANTED_BRANCH)
        (self.repo / "kept.txt").write_text("one\n")
        self.git("add", "kept.txt")
        self.git("commit", "-q", "-m", "base")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, env={**os.environ, **GIT_ENV}, check=True,
                              capture_output=True, text=True).stdout.strip()

    def environment(self, **extra):
        caller_env = {key: value for key, value in os.environ.items()
                     if key not in ("CLAUDE_TOOLKIT_TELEMETRY", "CLAUDE_CODE_SESSION_ID")}
        return {**caller_env, **GIT_ENV, **self.row_env, "HOME": str(self.home),
                "CLAUDE_TOOLKIT_TELEMETRY": "1", **extra}

    def run_escape(self, *args, env=None):
        return subprocess.run(["bash", str(SCRIPT), *args], cwd=self.repo, env=env or self.environment(),
                              capture_output=True, text=True)

    def escape_rows(self):
        return row_files.file_rows(self.row_env, "REVIEW_ESCAPES_FILE")

    def text_file(self):
        return pathlib.Path(self.row_env["ESCAPE_TEXT_FILE"])

    def text_rows(self):
        return row_files.file_rows(self.row_env, "ESCAPE_TEXT_FILE")

    def test_writes_review_escape_and_one_stderr_line_per_file(self):
        done = self.run_escape(*VALID_ARGS, "line=7", "lane=code")
        self.assertEqual((done.returncode, done.stdout), (0, ""))
        self.assertEqual(len(done.stderr.splitlines()), 2, done.stderr)
        self.assertIn("escape-text.jsonl", done.stderr)
        self.assertIn("review-escapes.jsonl", done.stderr)
        rows = self.escape_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["gate_missed"], "review")
        self.assertEqual(rows[0]["line"], 7)
        self.assertEqual((rows[0]["repo"], rows[0]["schema_version"]), ("repo", 2))

    def test_drops_desc_and_scan_flagged(self):
        done = self.run_escape(*VALID_ARGS, "desc=planted description zq", "scan_flagged=1")
        self.assertEqual(done.returncode, 0, done.stderr)
        row = self.escape_rows()[0]
        self.assertNotIn("desc", row)
        self.assertNotIn("scan_flagged", row)

    def test_level_and_rule_id_reach_the_row_and_the_text_row(self):
        done = self.run_escape(*VALID_ARGS, "level=must-fix", "rule_id=core:M3")
        self.assertEqual(done.returncode, 0, done.stderr)
        for row in (self.escape_rows()[0], self.text_rows()[0]):
            self.assertEqual((row["level"], row["rule_id"]), ("must-fix", "core:M3"))

    def test_a_level_or_rule_id_off_the_ladder_is_refused_and_writes_no_row(self):
        for bad in ("level=high", "rule_id=core:X9"):
            with self.subTest(bad=bad):
                done = self.run_escape(*VALID_ARGS, bad)
                self.assertEqual(done.returncode, 1)
                self.assertIn(bad.split("=")[0], done.stderr)
        self.assertEqual(self.escape_rows(), [])

    def test_stores_file_and_branch_raw(self):
        done = self.run_escape(*VALID_ARGS, "file=src/planted_widget_zq.rs", "branch=caller-branch")
        self.assertEqual(done.returncode, 0, done.stderr)
        row = self.escape_rows()[0]
        self.assertEqual(row["file"], "src/planted_widget_zq.rs")
        self.assertEqual(row["branch"], "caller-branch")
        self.assertNotIn("path_key", row)
        self.assertNotIn("branch_key", row)

    def test_seeds_head_and_branch_from_git(self):
        done = self.run_escape(*VALID_ARGS)
        self.assertEqual(done.returncode, 0, done.stderr)
        row = self.escape_rows()[0]
        self.assertEqual(row["head"], self.git("rev-parse", "HEAD"))
        self.assertEqual(row["branch"], PLANTED_BRANCH)

    def test_caller_branch_wins(self):
        done = self.run_escape(*VALID_ARGS, "branch=caller-branch")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.escape_rows()[0]["branch"], "caller-branch")

    def test_an_empty_line_is_refused_and_writes_no_row(self):
        done = self.run_escape(*VALID_ARGS, "line=")
        self.assertEqual(done.returncode, 1)
        self.assertIn("refusing to log: line= is not a whole number.", done.stderr)
        self.assertEqual(self.escape_rows(), [])

    def test_a_line_with_a_trailing_newline_is_refused_and_writes_no_row(self):
        done = self.run_escape(*VALID_ARGS, "line=12\n")
        self.assertEqual(done.returncode, 1)
        self.assertIn("line=12\\n is not a whole number.", done.stderr)
        self.assertEqual(self.escape_rows(), [])

    def test_space_in_a_non_free_value_is_refused(self):
        done = self.run_escape(*VALID_ARGS, "lane=two words")
        self.assertEqual(done.returncode, 1)
        self.assertIn("refusing to log: lane= contains a space: 'two words'", done.stderr)
        self.assertEqual(self.escape_rows(), [])

    def test_pairs_in_one_unsplit_argument_are_folded_one_by_one(self):
        # zsh does not split an unquoted variable: C="gate_missed=review severity=high"; log-escape $C
        # sends one argument.
        done = self.run_escape("gate_missed=review stage_found=pr-human  severity=high", "class=bug", "guard=none",
                               "miss_reason=unknown", "desc=gist", "file=src/a.py")
        self.assertEqual(done.returncode, 0, done.stderr)
        row = self.escape_rows()[0]
        self.assertEqual((row["gate_missed"], row["stage_found"], row["severity"]), ("review", "pr-human", "high"))

    def test_a_spaced_value_with_a_bare_word_after_a_pair_is_refused(self):
        done = self.run_escape(*VALID_ARGS, "lane=code line=7 extra")
        self.assertEqual(done.returncode, 1)
        self.assertIn("refusing to log: lane= contains a space", done.stderr)
        self.assertEqual(self.escape_rows(), [])

    def test_file_with_a_swallowed_pair_is_refused(self):
        swallowing = ("a.py lane=code", "a.py\tlane=code", "a.py\nb.py", "a.py\rb.py")
        for path in swallowing:
            with self.subTest(path=path):
                done = self.run_escape(*VALID_ARGS, f"file={path}")
                self.assertEqual(done.returncode, 1)
                self.assertIn("refusing to log: file= holds a line break or whitespace then a name=", done.stderr)
                self.assertIn("Quote each key=value separately", done.stderr)
        self.assertEqual(self.escape_rows(), [])
        done = self.run_escape(*VALID_ARGS, "file=src/my dir/a b.py")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.escape_rows()[0]["file"], "src/my dir/a b.py")

    def test_desc_with_spaces_is_accepted_and_kept_out_of_the_escape_row(self):
        done = self.run_escape(*VALID_ARGS, "desc=free text, with spaces")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("desc", self.escape_rows()[0])

    def test_desc_row_lands_in_the_text_file_and_not_in_the_escape_row(self):
        done = self.run_escape(*VALID_ARGS, "desc=planted text zq", "file=src/a b.py", "ticket=T-1",
                               "scan_flagged=1", "repo=evil", "date=x", "session=evil", "schema_version=9",
                               env=self.environment(CLAUDE_CODE_SESSION_ID="sess-1"))
        self.assertEqual(done.returncode, 0, done.stderr)
        (row,) = self.text_rows()
        self.assertNotIn("scan_flagged", row)
        self.assertEqual(row["desc"], "planted text zq")
        self.assertEqual(row["file"], "src/a b.py")
        self.assertEqual(row["branch"], PLANTED_BRANCH)
        self.assertEqual((row["ticket"], row["session"], row["schema_version"]), ("T-1", "sess-1", 2))
        self.assertEqual(row["repo"], "repo")
        self.assertRegex(row["date"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertNotIn("ts", row)
        self.assertNotIn("desc", self.escape_rows()[0])

    def test_number_like_desc_and_file_stay_strings_in_the_text_file(self):
        cases = (("404", "123", "1234e56", "2026", "0123"),
                 ("nan", "1e400", "1234e57", "1.10", "007"),
                 ("42", "7", "99", "3", "5"))
        for desc, file_path, commit, branch, ticket in cases:
            done = self.run_escape(*VALID_ARGS, f"desc={desc}", f"file={file_path}",
                                   f"commit={commit}", f"branch={branch}", f"ticket={ticket}")
            self.assertEqual(done.returncode, 0, done.stderr)
        rows = self.text_rows()
        self.assertEqual([row["desc"] for row in rows], ["404", "nan", "42"])
        self.assertEqual([row["file"] for row in rows], ["123", "1e400", "7"])
        self.assertEqual([row["commit"] for row in rows], ["1234e56", "1234e57", "99"])
        self.assertEqual([row["branch"] for row in rows], ["2026", "1.10", "3"])
        self.assertEqual([row["ticket"] for row in rows], ["0123", "007", "5"])

    def test_a_text_write_prints_one_stderr_line_naming_the_text_file(self):
        done = self.run_escape(*VALID_ARGS, "desc=noted zq")
        self.assertEqual(done.returncode, 0, done.stderr)
        text_lines = [line for line in done.stderr.splitlines() if str(self.text_file()) in line]
        self.assertEqual(len(text_lines), 1, done.stderr)

    def test_text_rows_append(self):
        for desc in ("a", "b"):
            done = self.run_escape(*VALID_ARGS, f"desc={desc}")
            self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual([row["desc"] for row in self.text_rows()], ["a", "b"])

    def test_rows_default_to_the_claude_folder_under_home(self):
        env = self.environment()
        for variable in row_files.ROW_FILES:
            del env[variable]
        done = self.run_escape(*VALID_ARGS, "desc=default zq", env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        text_rows = [json.loads(line) for line in (self.home / ".claude/escape-text.jsonl").read_text().splitlines()]
        self.assertEqual([row["desc"] for row in text_rows], ["default zq"])
        self.assertTrue((self.home / ".claude/review-escapes.jsonl").is_file())

    def test_every_stage_keeps_its_desc_in_the_text_row(self):
        stages = ("cc", "walkthrough", "pr-human", "peer-review", "prod", "other",
                  "pr-bot", "plan-review", "phase-gate", "refactor", "verify", "q-verify")
        args = [arg for arg in VALID_ARGS if not arg.startswith(("stage_found=", "desc="))]
        for stage in stages:
            done = self.run_escape(*args, f"stage_found={stage}", f"desc=from-{stage}")
            self.assertEqual(done.returncode, 0, done.stderr)
        rows = self.text_rows()
        self.assertEqual([row["stage_found"] for row in rows], list(stages))
        self.assertEqual([row.get("desc") for row in rows], [f"from-{stage}" for stage in stages])
        self.assertEqual({row["miss_reason"] for row in rows}, {"overlooked"})

    def test_a_row_with_no_desc_is_refused_and_writes_nothing(self):
        for missing in ([], ["desc=   "]):
            with self.subTest(missing=missing):
                args = [arg for arg in VALID_ARGS if not arg.startswith("desc=")]
                done = self.run_escape(*args, *missing)
                self.assertEqual(done.returncode, 1)
                self.assertIn("desc= is required", done.stderr)
        self.assertEqual(self.escape_rows(), [])
        self.assertFalse(self.text_file().exists())

    def test_a_row_with_no_file_is_refused_outside_the_plan_gate(self):
        args = [arg for arg in VALID_ARGS if not arg.startswith("file=")]
        done = self.run_escape(*args)
        self.assertEqual(done.returncode, 1)
        self.assertIn("file= is required", done.stderr)
        self.assertEqual(self.escape_rows(), [])

    def test_an_eng_spec_row_needs_no_file(self):
        args = [arg for arg in VALID_ARGS
                if not arg.startswith(("miss_reason=", "gate_missed=", "stage_found=", "file="))]
        done = self.run_escape(*args, "gate_missed=eng-spec", "stage_found=plan-review")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual([row["desc"] for row in self.text_rows()], ["planted gist zq"])

    def test_a_refused_call_with_desc_writes_no_text_row(self):
        bad_enum_args = [arg for arg in VALID_ARGS if not arg.startswith("miss_reason=")]
        done = self.run_escape(*bad_enum_args, "miss_reason=not-a-reason", "desc=refused text zq")
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertFalse(self.text_file().exists())

    def test_text_row_is_not_written_when_telemetry_is_off_or_on_check(self):
        off = self.run_escape(*VALID_ARGS, "desc=x", env=self.environment(CLAUDE_TOOLKIT_TELEMETRY="0"))
        self.assertEqual(off.returncode, 0, off.stderr)
        check = self.run_escape("--check", *VALID_ARGS, "desc=x")
        self.assertEqual(check.returncode, 0, check.stderr)
        self.assertFalse(self.text_file().exists())

    def test_an_unwritable_text_file_still_logs_the_escape_row_and_exits_0(self):
        blocker = self.temp_root / "blocker"
        blocker.write_text("a file, not a folder\n")
        env = self.environment(ESCAPE_TEXT_FILE=str(blocker / "escape-text.jsonl"))
        done = self.run_escape(*VALID_ARGS, "desc=x", env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("could not append escape_text row", done.stderr)
        self.assertEqual(len(self.escape_rows()), 1)

    def test_an_unwritable_escape_file_exits_0_and_still_logs_the_text_row(self):
        blocker = self.temp_root / "blocker"
        blocker.write_text("a file, not a folder\n")
        env = self.environment(REVIEW_ESCAPES_FILE=str(blocker / "review-escapes.jsonl"))
        done = self.run_escape(*VALID_ARGS, "desc=x", env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("could not append review_escape row", done.stderr)
        self.assertEqual(len(self.text_rows()), 1)

    def test_missing_guard_is_refused_with_the_ratchet_pointer(self):
        args = [argument for argument in VALID_ARGS if argument != "guard=none"]
        done = self.run_escape(*args)
        self.assertEqual(done.returncode, 1)
        self.assertIn("refusing to log: guard= is required.", done.stderr)
        self.assertIn("escape-ratchet.md", done.stderr)
        self.assertEqual(self.escape_rows(), [])

    def test_each_miss_reason_is_stored_as_plain_text(self):
        for label in MISS_REASONS:
            with self.subTest(label=label):
                args = [argument for argument in VALID_ARGS if not argument.startswith("miss_reason=")]
                done = self.run_escape(*args, f"miss_reason={label}")
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(self.escape_rows()[-1]["miss_reason"], label)

    def test_a_missing_miss_reason_is_refused_with_the_ratchet_pointer(self):
        args = [argument for argument in VALID_ARGS if not argument.startswith("miss_reason=")]
        done = self.run_escape(*args)
        self.assertEqual(done.returncode, 1)
        self.assertIn("refusing to log: miss_reason=", done.stderr)
        self.assertIn("escape-ratchet.md", done.stderr)
        self.assertEqual(self.escape_rows(), [])

    def test_an_eng_spec_escape_needs_no_miss_reason_and_stores_none(self):
        args = [argument for argument in VALID_ARGS
                if not argument.startswith(("miss_reason=", "gate_missed=", "stage_found="))]
        done = self.run_escape(*args, "gate_missed=eng-spec", "stage_found=plan-review")
        self.assertEqual(done.returncode, 0, done.stderr)
        (row,) = self.escape_rows()
        self.assertNotIn("miss_reason", row)
        self.assertEqual(row["gate_missed"], "eng-spec")

    def test_an_eng_spec_escape_with_an_empty_miss_reason_stores_none(self):
        args = [argument for argument in VALID_ARGS
                if not argument.startswith(("miss_reason=", "gate_missed="))]
        done = self.run_escape(*args, "gate_missed=eng-spec", "miss_reason=")
        self.assertEqual(done.returncode, 0, done.stderr)
        (row,) = self.escape_rows()
        self.assertNotIn("miss_reason", row)

    def test_an_eng_spec_escape_still_validates_a_given_miss_reason(self):
        args = [argument for argument in VALID_ARGS
                if not argument.startswith(("miss_reason=", "gate_missed="))]
        refused = self.run_escape(*args, "gate_missed=eng-spec", "miss_reason=vibes")
        self.assertEqual(refused.returncode, 1)
        self.assertIn("refusing to log: miss_reason=", refused.stderr)
        self.assertEqual(self.escape_rows(), [])
        accepted = self.run_escape(*args, "gate_missed=eng-spec", "miss_reason=plan-gap")
        self.assertEqual(accepted.returncode, 0, accepted.stderr)
        self.assertEqual(self.escape_rows()[-1]["miss_reason"], "plan-gap")

    def test_only_the_eng_spec_gate_may_omit_miss_reason(self):
        for gate in ("plan", "eng-spec-x"):
            with self.subTest(gate=gate):
                args = [argument for argument in VALID_ARGS
                        if not argument.startswith(("miss_reason=", "gate_missed=", "stage_found="))]
                done = self.run_escape(*args, f"gate_missed={gate}", "stage_found=plan-review")
                self.assertEqual(done.returncode, 1)
                self.assertIn("refusing to log: miss_reason=", done.stderr)
        self.assertEqual(self.escape_rows(), [])

    def test_a_miss_reason_outside_the_list_is_refused(self):
        for label in ("vibes", "plan", "plan-gap,unknown", ""):
            with self.subTest(label=label):
                args = [argument for argument in VALID_ARGS if not argument.startswith("miss_reason=")]
                done = self.run_escape(*args, f"miss_reason={label}")
                self.assertEqual(done.returncode, 1)
                self.assertIn("refusing to log: miss_reason=", done.stderr)
        self.assertEqual(self.escape_rows(), [])

    def test_a_stage_found_outside_the_list_is_refused_and_writes_no_row(self):
        for stage in ("pr-humna", "walk-through", "Other"):
            with self.subTest(stage=stage):
                args = [argument for argument in VALID_ARGS if not argument.startswith("stage_found=")]
                done = self.run_escape(*args, f"stage_found={stage}", "desc=the-catch")
                self.assertEqual(done.returncode, 1)
                self.assertIn(f"refusing to log: stage_found='{stage}'", done.stderr)
        self.assertEqual(self.escape_rows(), [])
        self.assertEqual(self.text_rows(), [])

    def test_check_refuses_a_stage_found_outside_the_list(self):
        args = [argument for argument in VALID_ARGS if not argument.startswith("stage_found=")]
        done = self.run_escape("--check", *args, "stage_found=pr-humna", "desc=x")
        self.assertEqual(done.returncode, 1)
        self.assertIn("refusing to log: stage_found='pr-humna'", done.stderr)
        self.assertFalse(self.text_file().exists())

    def test_unknown_class_is_stored_as_given(self):
        args = [argument.replace("class=bug", "class=nonsense") for argument in VALID_ARGS]
        done = self.run_escape(*args)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.escape_rows()[0]["class"], "nonsense")

    def test_unknown_guard_is_stored_as_given(self):
        args = [argument.replace("guard=none", "guard=vibes") for argument in VALID_ARGS]
        done = self.run_escape(*args)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.escape_rows()[0]["guard"], "vibes")

    def test_check_writes_nothing(self):
        done = self.run_escape("--check", *VALID_ARGS)
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual(self.escape_rows(), [])

    def test_telemetry_off_writes_nothing(self):
        done = self.run_escape(*VALID_ARGS, env=self.environment(CLAUDE_TOOLKIT_TELEMETRY="0"))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout, "not logged: toolkit telemetry is off\n")
        self.assertEqual(self.escape_rows(), [])

    def test_each_required_field_is_refused_before_any_write(self):
        for field in ("gate_missed", "stage_found", "class"):
            with self.subTest(field=field):
                args = [argument for argument in VALID_ARGS if not argument.startswith(f"{field}=")]
                done = self.run_escape(*args)
                self.assertEqual(done.returncode, 1)
                self.assertIn(f"refusing to log: {field}= is required.", done.stderr)
        self.assertEqual(self.escape_rows(), [])
        self.assertFalse(self.text_file().exists())

    def test_help_prints_usage_and_writes_nothing(self):
        for flag in ("--help", "-h"):
            with self.subTest(flag=flag):
                done = self.run_escape(flag)
                self.assertEqual((done.returncode, done.stderr), (0, ""))
                self.assertIn("usage: log-escape [--check] key=value", done.stdout)
                self.assertEqual(self.escape_rows(), [])

    def test_every_prompt_template_passes_check(self):
        templates = prompt_templates()
        self.assertTrue(templates)
        for source, line in templates:
            with self.subTest(source=source, line=line):
                done = self.run_escape("--check", *template_args(line))
                self.assertEqual(done.returncode, 0, done.stderr)

    def test_retract_marks_row_withdrawn(self):
        logged = self.run_escape(*VALID_ARGS)
        self.assertEqual(logged.returncode, 0, logged.stderr)
        self.assertEqual(len(self.escape_rows()), 1)
        retracted = self.run_escape("--retract", "desc=planted gist zq", "reason=user reversed triage")
        self.assertEqual(retracted.returncode, 0, retracted.stderr)
        rows = self.escape_rows()
        self.assertEqual(len(rows), 2)
        marker = rows[-1]
        self.assertEqual(marker.get("withdrawn"), 1)
        self.assertEqual(marker.get("reason"), "user reversed triage")
        self.assertEqual(marker.get("retract_of"), rows[0].get("date"))
        text_rows = row_files.file_rows(self.row_env, "ESCAPE_TEXT_FILE")
        self.assertEqual(text_rows[-1].get("withdrawn"), 1)
        self.assertEqual(text_rows[-1].get("retract_of"), text_rows[0].get("date"))

    def test_retract_without_match_is_refused(self):
        refused = self.run_escape("--retract", "desc=never logged zq", "reason=wrong row")
        self.assertEqual(refused.returncode, 1)
        self.assertIn("refusing to retract", refused.stderr)

    def test_second_retract_is_refused(self):
        self.assertEqual(self.run_escape(*VALID_ARGS).returncode, 0)
        first = self.run_escape("--retract", "desc=planted gist zq", "reason=one")
        self.assertEqual(first.returncode, 0, first.stderr)
        second = self.run_escape("--retract", "desc=planted gist zq", "reason=two")
        self.assertEqual(second.returncode, 1)
        self.assertIn("already withdrawn", second.stderr)


def prompt_templates():
    """Each (file, line) in the prompt files that shows a log-escape call with its fields."""
    templates = []
    for prompt_dir in PROMPT_DIRS:
        for prompt_file in sorted((toolkit_paths.CLAUDE_DIR / prompt_dir).rglob("*.md")):
            for line in prompt_file.read_text().splitlines():
                if "log-escape" in line and "stage_found=" in line:
                    templates.append((prompt_file.name, line))
    return templates


def template_args(line):
    """The template's key=value pairs, each placeholder filled with its first option or a known valid value."""
    args = []
    for key, raw_value in TEMPLATE_PAIR.findall(line):
        value = raw_value.strip('"')
        if value.startswith("<") and value.endswith(">"):
            first_option = value[1:-1].split("|")[0]
            has_options = "|" in value and first_option != "..."
            value = first_option if has_options else PLACEHOLDER_VALUES.get(key, "x")
        args.append(f"{key}={value}")
    return args


if __name__ == "__main__":
    unittest.main()
