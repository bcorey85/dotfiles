"""Checks for ledger-write and the metrics writers when no ledger is found (PATH, then `${CARGO_HOME:-~/.cargo}/bin`).

Each writer appends its row to the jsonl file its type used before the ledger, with date, schema_version,
repo and session added, and prints one stderr line. With the ledger present the row goes to the ledger
and no file is written, except the review_finding, review_run and review_metrics rows, which always go to
their local file. Every case runs in a temp git repo with HOME set to a temp dir.

Script location: LEDGER_WRITE_SCRIPT, defaulting to ~/.claude/scripts/telemetry/ledger-write.
"""

import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

import fake_ledger
import toolkit_paths

LEDGER_WRITE = pathlib.Path(os.environ.get("LEDGER_WRITE_SCRIPT") or toolkit_paths.TELEMETRY_DIR / "ledger-write")
REVIEW_SKILL_DIR = toolkit_paths.CLAUDE_DIR / "skills" / "review"
SESSION = "session-under-test"
REPO_NAME = "planted-repo"
BRANCH = "planted-branch"
GIT_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com",
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_CONFIG_SYSTEM": "/dev/null",
}

# One case per row type: the writer, its arguments, the file and the fields the appended row must hold.
CASES = {
    "review_finding": (
        REVIEW_SKILL_DIR / "log-review-finding",
        [
            "kind=finding",
            "gate=code-reviewer",
            "disposition=fix",
            "class=bug",
            "iter=1",
            "lane=none",
            "scope=phase",
            "actioned=fixed",
        ],
        "review-findings.jsonl",
        {"kind": "finding", "branch": BRANCH},
    ),
    "review_run": (
        REVIEW_SKILL_DIR / "log-review-finding",
        ["kind=run", "gate=code-reviewer", "n_findings=2", "lane=none"],
        "review-findings.jsonl",
        {"kind": "run", "branch": BRANCH},
    ),
    "review_metrics": (
        REVIEW_SKILL_DIR / "log-review-metrics",
        ["iter=2", "result=PASS WITH WARNINGS"],
        "review-metrics.jsonl",
        {"iter": 2, "branch": BRANCH, "result": "PASS WITH WARNINGS"},
    ),
    "review_escape": (
        toolkit_paths.TELEMETRY_DIR / "log-escape",
        # Every escape also writes a local escape-text row; run_script sends it outside $HOME (ESCAPE_TEXT_FILE), so
        # each case sees one writer file under $HOME.
        ["gate_missed=eng-spec", "stage_found=pr-human", "severity=high", "class=bug", "guard=none",
         "desc=planted gist zq"],
        "review-escapes.jsonl",
        {"class": "bug", "branch": BRANCH},
    ),
    "spec_run": (
        toolkit_paths.TELEMETRY_DIR / "log-spec-run",
        ["slug=my-plan", "verdict=finalized", "criteria=3"],
        "spec-runs.jsonl",
        {"criteria": 3},
    ),
    "scan_run": (
        toolkit_paths.TELEMETRY_DIR / "log-scan",
        ["scan=prohibition", "stage=manual", "exit=0", "candidates=2", "confirmed=1"],
        "scan-runs.jsonl",
        {"candidates": 2},
    ),
}
SWITCHED_WRITERS = ("review_escape", "scan_run", "spec_run", "review_metrics")
# The row types the review writers always send with `--local`: with a ledger present they still reach no ledger.
LOCAL_ROW_TYPES = ("review_finding", "review_run", "review_metrics")


class LedgerWriteTest(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.temp_root = pathlib.Path(temp_dir.name).resolve()
        self.home = self.temp_root / "home"
        self.home.mkdir()
        self.repo = self.temp_root / REPO_NAME
        self.repo.mkdir()
        self.git("init", "-q", "-b", BRANCH)
        (self.repo / "kept.txt").write_text("one\n")
        self.git("add", "kept.txt")
        self.git("commit", "-q", "-m", "base")
        self.ledger_env = fake_ledger.install(self.temp_root)

    def git(self, *args):
        return subprocess.run(
            ["git", *args], cwd=self.repo, env={**os.environ, **GIT_ENV}, check=True, capture_output=True, text=True
        ).stdout.strip()

    def run_script(self, script, args, with_ledger=False, stdin=None, telemetry="1", extra_env=None, home_set=True):
        caller_env = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith(("CLAUDE_", "REVIEW_", "SPEC_RUNS", "SCAN_RUNS", "SKILL_USAGE"))
        }
        env = {
            **caller_env,
            **GIT_ENV,
            "HOME": str(self.home),
            "CARGO_HOME": str(self.home / ".cargo"),
            "CLAUDE_TOOLKIT_TELEMETRY": telemetry,
            "CLAUDE_CODE_SESSION_ID": SESSION,
            **(extra_env or {}),
        }
        if pathlib.Path(script).name == "log-escape":
            env.setdefault("ESCAPE_TEXT_FILE", str(self.escape_text_file()))
        if not home_set:
            del env["HOME"]
        if with_ledger:
            env["PATH"] = self.ledger_env["PATH"]
            env["FAKE_LEDGER_ROWS"] = self.ledger_env["FAKE_LEDGER_ROWS"]
        else:
            env["PATH"] = fake_ledger.path_without_ledger(os.environ["PATH"])
            self.assertIsNone(shutil.which("ledger", path=env["PATH"]))
        return subprocess.run(
            ["bash", str(script), *args], cwd=self.repo, env=env, capture_output=True, text=True, input=stdin
        )

    def escape_text_file(self):
        return self.temp_root / "escape-text-outside-home.jsonl"

    def writer_stderr_lines(self, done):
        """stderr lines with log-escape's escape-text append line left out."""
        side_file = str(self.escape_text_file())
        return [line for line in done.stderr.strip().splitlines() if side_file not in line]

    def logged_rows(self, file_name):
        log_path = self.home / ".claude" / file_name
        return [json.loads(line) for line in log_path.read_text().splitlines()]

    def test_no_ledger_appends_the_completed_row_to_the_type_file_and_prints_one_stderr_line(self):
        for row_type, (script, args, file_name, expected_fields) in CASES.items():
            with self.subTest(row_type=row_type):
                done = self.run_script(script, args)
                self.assertEqual(done.returncode, 0, done.stderr)
                appended_row = self.logged_rows(file_name)[-1]
                for field, value in expected_fields.items():
                    self.assertEqual(appended_row[field], value, field)
                self.assertTrue(appended_row["date"].endswith("Z"), appended_row["date"])
                self.assertEqual((appended_row["repo"], appended_row["session"]), (REPO_NAME, SESSION))
                self.assertIsInstance(appended_row["schema_version"], int)
                stderr_lines = self.writer_stderr_lines(done)
                self.assertEqual(len(stderr_lines), 1, done.stderr)
                log_path = self.home / ".claude" / file_name
                reason = "kept out of the ledger" if row_type in LOCAL_ROW_TYPES else "no ledger found"
                self.assertIn(f"{reason}; row appended to {log_path}", stderr_lines[0])

    def test_with_the_ledger_the_row_goes_to_the_ledger_and_no_file_is_written_except_for_the_local_review_rows(self):
        for row_type, (script, args, file_name, _expected_fields) in CASES.items():
            with self.subTest(row_type=row_type):
                done = self.run_script(script, args, with_ledger=True)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertNotIn("no ledger found", done.stderr)
                if row_type in LOCAL_ROW_TYPES:
                    self.assertEqual(fake_ledger.recorded_rows(self.ledger_env, row_type), [])
                    self.assertTrue((self.home / ".claude" / file_name).exists())
                    continue
                self.assertEqual(len(fake_ledger.recorded_rows(self.ledger_env, row_type)), 1)
                self.assertFalse((self.home / ".claude" / file_name).exists())

    def test_a_ledger_in_the_cargo_bin_folder_gets_the_row_when_path_has_none(self):
        cargo_bin = self.home / ".cargo" / "bin"
        cargo_bin.mkdir(parents=True)
        fake_ledger_binary = shutil.which("ledger", path=self.ledger_env["PATH"])
        shutil.copy2(fake_ledger_binary, cargo_bin / "ledger")
        script, args, file_name, _expected_fields = CASES["review_escape"]

        done = self.run_script(script, args, extra_env={"FAKE_LEDGER_ROWS": self.ledger_env["FAKE_LEDGER_ROWS"]})

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("no ledger found", done.stderr)
        self.assertEqual(len(fake_ledger.recorded_rows(self.ledger_env, "review_escape")), 1)
        self.assertFalse((self.home / ".claude" / file_name).exists())

    def test_a_deferred_review_loop_fix_row_is_logged_only_for_an_open_class_member_or_the_scoped_reviewer(self):
        script, args, _file_name, _expected_fields = CASES["review_finding"]
        deferred_args = [arg for arg in args if not arg.startswith("actioned=")] + ["actioned=deferred"]
        sources = (("class", True), ("scoped", True), ("last-pass", False), ("fix-diff", False), ("round", False),
                   ("", False))
        for source, logged in sources:
            with self.subTest(source=source):
                source_args = [f"source={source}"] if source else []
                done = self.run_script(script, [*deferred_args, *source_args], with_ledger=True)
                self.assertEqual(done.returncode == 0, logged, done.stderr)
                if not logged:
                    self.assertIn("defers only as an open class member", done.stderr)

    def test_telemetry_off_writes_no_file_without_a_ledger(self):
        for row_type in SWITCHED_WRITERS:
            script, args, file_name, _expected_fields = CASES[row_type]
            with self.subTest(row_type=row_type):
                log_path = self.home / ".claude" / file_name
                done = self.run_script(script, args, telemetry="0")
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertFalse(log_path.exists())
                control = self.run_script(script, args, telemetry="1")
                self.assertEqual(control.returncode, 0, control.stderr)
                self.assertTrue(log_path.exists(), "the telemetry=1 control wrote no file")

    def test_each_file_override_receives_the_row_and_the_default_file_gets_nothing(self):
        file_overrides = {
            "review_finding": "REVIEW_FINDINGS_FILE",
            "review_run": "REVIEW_FINDINGS_FILE",
            "review_metrics": "REVIEW_METRICS_FILE",
            "review_escape": "REVIEW_ESCAPES_FILE",
            "spec_run": "SPEC_RUNS_FILE",
            "scan_run": "SCAN_RUNS_FILE",
        }
        for row_type, override_name in file_overrides.items():
            script, args, _file_name, _expected_fields = CASES[row_type]
            with self.subTest(row_type=row_type):
                override_path = self.temp_root / f"{row_type}-override.jsonl"
                done = self.run_script(script, args, extra_env={override_name: str(override_path)})
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(len(override_path.read_text().splitlines()), 1)
                self.assertFalse((self.home / ".claude").exists(), "the row also reached $HOME/.claude")

    def test_review_scope_skill_usage_override_receives_the_row(self):
        override_path = self.temp_root / "skill-usage-override.jsonl"
        done = self.run_script(
            REVIEW_SKILL_DIR / "review-scope",
            ["caller=code", "skill=review"],
            extra_env={"SKILL_USAGE_FILE": str(override_path)},
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(len(override_path.read_text().splitlines()), 1)
        self.assertFalse((self.home / ".claude").exists(), "the row also reached $HOME/.claude")

    def test_an_unset_home_drops_the_row_with_one_stderr_line_and_exits_0(self):
        done = self.run_script(LEDGER_WRITE, ["review_escape"], stdin='{"class":"bug"}', home_set=False)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stderr.strip(), "ledger-write: no ledger found; HOME is unset, row dropped")

    def test_a_failed_append_prints_one_stderr_line_and_exits_0(self):
        script, args, _file_name, _expected_fields = CASES["review_escape"]
        (self.home / ".claude").write_text("a file where the directory should be\n")
        done = self.run_script(script, args)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(len(self.writer_stderr_lines(done)), 1, done.stderr)
        self.assertIn("could not append", done.stderr)
        self.assertIn("row dropped", done.stderr)

    def test_local_path_prints_the_home_file_and_writes_nothing_even_with_a_ledger(self):
        for with_ledger in (False, True):
            with self.subTest(with_ledger=with_ledger):
                done = self.run_script(LEDGER_WRITE, ["--local-path", "escape_text"], with_ledger=with_ledger)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(done.stdout, f"{self.home}/.claude/escape-text.jsonl\n")
                self.assertFalse((self.home / ".claude").exists(), "the verb wrote a file")

    def test_local_path_prints_the_file_override_when_set(self):
        override_path = self.temp_root / "override.jsonl"
        done = self.run_script(
            LEDGER_WRITE, ["--local-path", "escape_text"], extra_env={"ESCAPE_TEXT_FILE": str(override_path)}
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout, f"{override_path}\n")

    def test_local_path_exits_1_with_no_output_for_an_unknown_type_or_an_unset_home(self):
        unknown_type = self.run_script(LEDGER_WRITE, ["--local-path", "bogus"])
        self.assertEqual((unknown_type.returncode, unknown_type.stdout), (1, ""))
        no_home = self.run_script(LEDGER_WRITE, ["--local-path", "escape_text"], home_set=False)
        self.assertEqual((no_home.returncode, no_home.stdout), (1, ""))

    def test_a_call_with_no_type_prints_a_usage_error_and_exits_2(self):
        for args in (["--local-path"], ["--local"], []):
            with self.subTest(args=args):
                done = self.run_script(LEDGER_WRITE, args)
                self.assertEqual(done.returncode, 2, done.stderr)
                self.assertIn("usage: ledger-write", done.stderr)
                self.assertNotIn("unbound", done.stderr)

    def test_ids_the_head_commit_and_the_snapshot_stay_strings_and_other_numbers_are_typed(self):
        row_fields = {
            "finding_id": "12e4567890123456", "run_id": "1234", "head": "1234567", "snapshot": "12e45", "iter": "3"
        }  # fmt: skip
        done = self.run_script(LEDGER_WRITE, ["review_finding"], stdin=json.dumps(row_fields))
        self.assertEqual(done.returncode, 0, done.stderr)
        appended_row = self.logged_rows("review-findings.jsonl")[-1]
        self.assertEqual(appended_row["finding_id"], "12e4567890123456")
        self.assertEqual((appended_row["run_id"], appended_row["head"]), ("1234", "1234567"))
        self.assertEqual(appended_row["snapshot"], "12e45")
        self.assertEqual(appended_row["iter"], 3)

    def test_a_ticket_with_a_leading_zero_stays_a_string(self):
        row_fields = {"ticket": "0123", "iter": "3"}
        done = self.run_script(LEDGER_WRITE, ["review_escape"], stdin=json.dumps(row_fields))
        self.assertEqual(done.returncode, 0, done.stderr)
        appended_row = self.logged_rows("review-escapes.jsonl")[-1]
        self.assertEqual(appended_row["ticket"], "0123")
        self.assertEqual(appended_row["iter"], 3)

    def test_file_commit_branch_and_desc_stay_strings_in_a_review_escape_row(self):
        row_fields = {"file": "123", "commit": "1234e56", "branch": "2026", "desc": "404", "iter": "3"}
        done = self.run_script(LEDGER_WRITE, ["review_escape"], stdin=json.dumps(row_fields))
        self.assertEqual(done.returncode, 0, done.stderr)
        appended_row = self.logged_rows("review-escapes.jsonl")[-1]
        self.assertEqual(appended_row["file"], "123")
        self.assertEqual(appended_row["commit"], "1234e56")
        self.assertEqual(appended_row["branch"], "2026")
        self.assertEqual(appended_row["desc"], "404")
        self.assertEqual(appended_row["iter"], 3)

    def test_local_escape_text_row_types_line_and_keeps_text_fields_as_strings(self):
        row_fields = {
            "desc": "404",
            "line": "12",
            "file": "123",
            "commit": "1234e56",
            "ticket": "77",
            "branch_key": "2026",
        }
        done = self.run_script(LEDGER_WRITE, ["--local", "escape_text"], with_ledger=True, stdin=json.dumps(row_fields))
        self.assertEqual(done.returncode, 0, done.stderr)
        appended_row = self.logged_rows("escape-text.jsonl")[-1]
        self.assertEqual(appended_row["line"], 12)
        self.assertEqual(appended_row["desc"], "404")
        self.assertEqual(appended_row["file"], "123")
        self.assertEqual(appended_row["commit"], "1234e56")
        self.assertEqual(appended_row["ticket"], "77")
        self.assertEqual(appended_row["branch"], "2026")
        self.assertEqual(appended_row["schema_version"], 2)

    def test_numbers_inside_object_values_are_typed_and_dirty_and_a_dash_stay_strings(self):
        row_text = json.dumps(
            {
                "specialists": {"code_reviewer": "2", "name": "x"},
                "fixed_classes": {"bug": "1"},
                "dirty": "1",
                "phase": "-",
            }
        )
        done = self.run_script(LEDGER_WRITE, ["review_metrics"], stdin=row_text)
        self.assertEqual(done.returncode, 0, done.stderr)
        appended_row = self.logged_rows("review-metrics.jsonl")[-1]
        self.assertEqual(appended_row["specialists"], {"code_reviewer": 2, "name": "x"})
        self.assertEqual(appended_row["fixed_classes"], {"bug": 1})
        self.assertEqual((appended_row["dirty"], appended_row["phase"]), ("1", "-"))

    def test_only_the_three_underscore_results_are_spaced(self):
        for sent, stored in (
            ("PASS_WITH_WARNINGS", "PASS WITH WARNINGS"),
            ("NEEDS_CHANGES", "NEEDS CHANGES"),
            ("NOT_DISPATCHED", "NOT DISPATCHED"),
            ("PASS", "PASS"),
            ("some_other_value", "some_other_value"),
        ):
            with self.subTest(sent=sent):
                done = self.run_script(LEDGER_WRITE, ["review_metrics"], stdin=json.dumps({"result": sent}))
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(self.logged_rows("review-metrics.jsonl")[-1]["result"], stored)

    def test_a_spec_run_row_keeps_its_slug_without_a_ledger_and_loses_it_with_one(self):
        script, args, _file_name, _expected_fields = CASES["spec_run"]
        self.run_script(script, args)
        self.assertEqual(self.logged_rows("spec-runs.jsonl")[-1]["slug"], "my-plan")
        self.run_script(script, args, with_ledger=True)
        (spec_run_row,) = fake_ledger.recorded_rows(self.ledger_env, "spec_run")
        self.assertNotIn("slug", json.dumps(spec_run_row))

    def test_review_scope_falls_back_to_the_skill_usage_file_in_the_shape_it_always_held(self):
        done = self.run_script(REVIEW_SKILL_DIR / "review-scope", ["caller=code", "skill=review"])
        self.assertEqual(done.returncode, 0, done.stderr)
        appended_row = self.logged_rows("skill-usage.jsonl")[-1]
        self.assertEqual((appended_row["skill"], appended_row["caller"]), ("review", "code"))
        self.assertEqual((appended_row["repo"], appended_row["session"]), (REPO_NAME, SESSION))
        self.assertEqual(appended_row["via"], "agent")
        self.assertTrue(appended_row["ts"].endswith("Z"), appended_row["ts"])
        self.assertNotIn("date", appended_row)
        self.assertNotIn("schema_version", appended_row)
        writer_lines = [line for line in done.stderr.splitlines() if line.startswith("ledger-write:")]
        self.assertEqual(len(writer_lines), 1, done.stderr)

    def test_help_prints_usage_and_writes_nothing(self):
        for flag in ("--help", "-h"):
            with self.subTest(flag=flag):
                done = self.run_script(LEDGER_WRITE, [flag], with_ledger=True, stdin='{"verdict":"finalized"}')
                self.assertEqual((done.returncode, done.stderr), (0, ""))
                self.assertIn("usage: ledger-write <type>", done.stdout)
                self.assertEqual(fake_ledger.recorded_rows(self.ledger_env), [])

    def test_fallback_writes_locally_and_exits_zero_when_ledger_fails(self):
        failing_cargo = self.temp_root / "failing-cargo"
        (failing_cargo / "bin").mkdir(parents=True)
        failing_ledger = failing_cargo / "bin" / "ledger"
        failing_ledger.write_text("#!/usr/bin/env bash\necho 'database is locked' >&2\nexit 1\n")
        failing_ledger.chmod(0o755)
        extra_env = {"CARGO_HOME": str(failing_cargo)}

        for row_type in ("scan_run", "spec_run"):
            with self.subTest(row_type=row_type):
                script, args, file_name, expected_fields = CASES[row_type]
                done = self.run_script(script, args, extra_env=extra_env)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertIn("ledger write exit 1", done.stderr)
                row = self.logged_rows(file_name)[-1]
                for key, value in expected_fields.items():
                    self.assertEqual(row[key], value)


if __name__ == "__main__":
    unittest.main()
