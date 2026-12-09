"""Failure-class fixture suite for review/review_driver.py.

Each test reproduces a failure class that lowers planted-bug recall against live /review.
"""

import importlib.util
import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from toolkit_paths import CLAUDE_DIR, LIB_DIR, REVIEW_DIR, TOOLS_DIR

sys.path.insert(0, str(LIB_DIR))
import fake_gh
import full_check_receipt
import receipt_repo
import review_credit
import row_files
import worktree_snapshot

sys.path.insert(0, str(REVIEW_DIR))
import round_cap_coverage

SCRIPT = os.environ.get("REVIEW_DRIVER_SCRIPT", str(REVIEW_DIR / "review_driver.py"))
CORE = Path(SCRIPT).with_name("review_core.py")

PROSE_CLAUDE = """#!/bin/sh
printf '%s' '{"result": "I looked at the diff and it seems fine overall."}'
"""

COMMENT_FINDING_CLAUDE = """#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
prompt = args[args.index("-p") + 1]
if "--json-schema" in args:
    finding = {"file": "app.py", "line": 2, "severity": "fix", "title": "Stale comment",
               "detail": "The comment says add subtracts b; that claim does not hold.",
               "level": "should-fix", "rule_id": "core:S1", "class": "docs"}
    print(json.dumps({"structured_output": {"findings": [finding]}}))
else:
    with open(os.environ["CODER_PROMPT_FILE"], "w", encoding="utf-8") as handle:
        handle.write(prompt)
    print(json.dumps({"result": "Edited the comment."}))
"""

MUST_FIX_THEN_FIX_CLAUDE = """#!/usr/bin/env python3
import json, sys
args = sys.argv[1:]
if "--json-schema" in args:
    finding = {"file": "app.py", "line": 2, "severity": "fix", "title": "Wrong operator",
               "detail": "total subtracts b; add must add it.", "level": "must-fix", "rule_id": "core:M3",
               "class": "bug"}
    smell = {"file": "app.py", "line": 3, "severity": "fix", "title": "Needless temporary",
             "detail": "second only renames b; use b directly.", "level": "should-fix", "rule_id": "core:S1",
             "class": "smell"}
    print(json.dumps({"structured_output": {"findings": [finding, smell]}}))
else:
    with open("app.py", "w", encoding="utf-8") as handle:
        handle.write("def add(a, b):\\n    first = a\\n    second = b\\n    total = first + second\\n"
                     "    return total\\n")
    print(json.dumps({"result": "Fixed the operator."}))
"""

ARGV_RECORDING_CLAUDE = """#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
with open(os.environ["ARGV_LOG"], "a", encoding="utf-8") as handle:
    handle.write(json.dumps(args) + "\\n")
if "--json-schema" not in args:
    print(json.dumps({"result": "done"}))
    sys.exit(0)
print(json.dumps({"structured_output": {"findings": []}}))
"""

SCRIPTED_CLAUDE = """#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
if "--json-schema" not in args:
    print(json.dumps({"result": os.environ.get("FAKE_CODER_REPLY", "done")}))
    sys.exit(0)
print(json.dumps({"structured_output": {"findings": json.loads(os.environ.get("FAKE_FINDINGS", "[]"))}}))
"""

VERDICT_CLAUDE = """#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
if "--json-schema" not in args:
    print(json.dumps({"result": "done"}))
    sys.exit(0)
if "not_applicable" in args[args.index("--json-schema") + 1]:
    print(json.dumps({"structured_output": json.loads(os.environ["FAKE_VERDICT"])}))
    sys.exit(0)
print(json.dumps({"structured_output": {"findings": json.loads(os.environ.get("FAKE_FINDINGS", "[]"))}}))
"""

RULING_CLAUDE = """#!/usr/bin/env python3
import json, os, re, sys
args = sys.argv[1:]
if "--json-schema" not in args:
    print(json.dumps({"result": "done"}))
    sys.exit(0)
if "rulings" in args[args.index("--json-schema") + 1]:
    prompt = args[args.index("-p") + 1]
    with open(os.environ["RULER_MARKER"], "w", encoding="utf-8") as handle:
        handle.write("ruler ran")
    ask_ids = re.findall(r"\\[([^\\]]+)\\]", prompt)
    rulings = [{"id": ask_id, "decision": "reject", "reason": "fine"} for ask_id in ask_ids]
    print(json.dumps({"structured_output": {"rulings": rulings}}))
    sys.exit(0)
print(json.dumps({"structured_output": {"findings": json.loads(os.environ["FAKE_FINDINGS"])}}))
"""

OWNER_MOVE_CLAUDE = """#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
repo = os.environ["FAKE_REPO"]
if "--json-schema" in args:
    finding = {"file": "app.py", "line": 1, "severity": "fix", "title": "Helper in the wrong module",
               "detail": "Move add into its owner module lib/helpers.py and import it from there.",
               "level": "should-fix", "rule_id": "core:S4", "class": "smell"}
    print(json.dumps({"structured_output": {"findings": [finding]}}))
    sys.exit(0)
with open(os.path.join(repo, "lib", "helpers.py"), "w", encoding="utf-8") as handle:
    handle.write("def add(a, b):\\n    return a - b\\n")
with open(os.path.join(repo, "app.py"), "w", encoding="utf-8") as handle:
    handle.write("from lib.helpers import add\\n")
print(json.dumps({"result": "Moved add."}))
"""


def driver_module():
    sys.path.insert(0, str(Path(SCRIPT).parent))
    spec = importlib.util.spec_from_file_location("review_driver_under_test", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def graded(finding):
    """The finding with the level, rule_id and class the findings schema requires."""
    grade = {"level": "should-fix", "rule_id": "core:S4", "class": "bug"}
    return {**grade, **finding}


class ReviewDriverFailureClassesTest(unittest.TestCase):
    def make_repo(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        repo = os.path.join(tmp.name, "repo")
        os.makedirs(repo)
        subprocess.run(["git", "-C", repo, "init", "-q"], check=True)
        subprocess.run(["git", "-C", repo, "config", "user.email", "test@example.com"], check=True)
        subprocess.run(["git", "-C", repo, "config", "user.name", "Test"], check=True)
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a + b\n")
        subprocess.run(["git", "-C", repo, "add", "."], check=True)
        subprocess.run(["git", "-C", repo, "commit", "-q", "-m", "init"], check=True)
        subprocess.run(["git", "-C", repo, "update-ref", "refs/remotes/origin/master", "HEAD"], check=True)
        return tmp.name, repo

    def test_prose_reviewer_reply_fails_the_step_and_is_not_recorded_clean(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        bin_dir = os.path.join(root, "bin")
        fake = os.path.join(bin_dir, "claude")
        write_text(fake, PROSE_CLAUDE)
        os.chmod(fake, 0o755)
        state = os.path.join(root, "state.json")
        env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}

        proc = subprocess.run(
            [
                sys.executable,
                SCRIPT,
                "--harness",
                "claude",
                "--repo",
                repo,
                "--state",
                state,
                "--agents-dir",
                os.path.join(root, "agents"),
            ],
            capture_output=True,
            text=True,
            env=env,
        )

        self.assertNotEqual(proc.returncode, 0)
        with open(state, encoding="utf-8") as handle:
            saved = json.load(handle)
        self.assertEqual(saved["phase"], "review")

    def test_every_reviewer_call_starts_claude_with_no_mcp_servers_and_no_skills(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        bin_dir = os.path.join(root, "bin")
        fake = os.path.join(bin_dir, "claude")
        write_text(fake, ARGV_RECORDING_CLAUDE)
        os.chmod(fake, 0o755)
        argv_log = os.path.join(root, "argv.jsonl")
        env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "ARGV_LOG": argv_log}

        subprocess.run(
            [sys.executable, SCRIPT, "--harness", "claude", "--repo", repo, "--max-rounds", "1",
             "--state", os.path.join(root, "state.json"), "--agents-dir", os.path.join(root, "agents")],
            capture_output=True,
            text=True,
            env=env,
        )

        with open(argv_log, encoding="utf-8") as handle:
            calls = [json.loads(line) for line in handle]
        reviewer_calls = [args for args in calls if "--json-schema" in args]
        self.assertTrue(reviewer_calls)
        for args in reviewer_calls:
            self.assertIn("--strict-mcp-config", args)
            self.assertEqual(json.loads(args[args.index("--mcp-config") + 1]), {"mcpServers": {}})
            self.assertIn("--disable-slash-commands", args)

    def run_driver_with_failing_claude(self, stdout):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        bin_dir = os.path.join(root, "bin")
        fake = os.path.join(bin_dir, "claude")
        write_text(fake, f"#!/bin/sh\nprintf '%s' {shlex.quote(stdout)}\nexit 1\n")
        os.chmod(fake, 0o755)
        env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}

        return subprocess.run(
            [sys.executable, SCRIPT, "--harness", "claude", "--repo", repo,
             "--state", os.path.join(root, "state.json"), "--agents-dir", os.path.join(root, "agents")],
            capture_output=True,
            text=True,
            env=env,
        )

    def test_failed_claude_call_shows_the_errors_and_result_from_its_stdout_json(self):
        proc = self.run_driver_with_failing_claude(json.dumps({"errors": ["boom-error"], "result": "boom-result"}))

        self.assertNotEqual(proc.returncode, 0)
        output = proc.stdout + proc.stderr
        self.assertIn("boom-error", output)
        self.assertIn("boom-result", output)

    def test_failed_claude_call_shows_stdout_that_is_not_json(self):
        proc = self.run_driver_with_failing_claude("boom-plain-text")

        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("boom-plain-text", proc.stdout + proc.stderr)

    def test_every_fix_prompt_carries_the_comment_rule(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    # subtracts b\n    return a + b\n")
        bin_dir = os.path.join(root, "bin")
        fake = os.path.join(bin_dir, "claude")
        write_text(fake, COMMENT_FINDING_CLAUDE)
        os.chmod(fake, 0o755)
        prompt_file = os.path.join(root, "coder-prompt.txt")
        env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "CODER_PROMPT_FILE": prompt_file}

        subprocess.run(
            [sys.executable, SCRIPT, "--harness", "claude", "--repo", repo, "--max-rounds", "1",
             "--state", os.path.join(root, "state.json"), "--agents-dir", os.path.join(root, "agents")],
            capture_output=True,
            text=True,
            env=env,
        )

        with open(prompt_file, encoding="utf-8") as handle:
            self.assertIn(driver_module().review_loop_plan.COMMENT_FINDING_RULE, handle.read())

    def test_the_check_fix_brief_names_the_whole_check_log_after_a_long_tail(self):
        driver = driver_module()
        root, repo = self.make_repo()
        log_file = os.path.join(root, "state.json.check.log")
        action = {"action": "fix_checks", "round": 1, "files": ["app.py"],
                  "check": {"tail": "x" * 1000, "log": log_file}}
        with mock.patch.object(driver, "invoke_harness", return_value="done") as harness_call, \
                mock.patch.object(driver, "format_review_files"), \
                mock.patch.object(driver, "run_core", return_value=(0, {"next": {}})):
            driver.run_fix_step("claude", repo, action, {"agents_dir": os.path.join(root, "agents")}, root,
                                os.path.join(root, "state.json"))

        prompt = harness_call.call_args.args[2]
        self.assertIn(log_file, prompt)

    def test_loop_ending_with_an_open_finding_records_no_review_credit(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    # subtracts b\n    return a + b\n")
        bin_dir = os.path.join(root, "bin")
        fake = os.path.join(bin_dir, "claude")
        write_text(fake, COMMENT_FINDING_CLAUDE)
        os.chmod(fake, 0o755)
        home = os.path.join(root, "home")
        env = {
            **os.environ,
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            "CODER_PROMPT_FILE": os.path.join(root, "coder-prompt.txt"),
            "HOME": home,
            "CLAUDE_CODE_SESSION_ID": "credit-test",
        }

        proc = subprocess.run(
            [sys.executable, SCRIPT, "--harness", "claude", "--repo", repo, "--max-rounds", "1",
             "--state", os.path.join(root, "state.json"), "--agents-dir", os.path.join(root, "agents")],
            capture_output=True,
            text=True,
            env=env,
        )

        result = json.loads(proc.stdout)
        self.assertTrue(result["open"])
        self.assertFalse(os.path.exists(os.path.join(home, ".claude", "state", "review-gate")))

    def scripted_env(self, root, **extra):
        bin_dir = os.path.join(root, "bin")
        fake = os.path.join(bin_dir, "claude")
        write_text(fake, SCRIPTED_CLAUDE)
        os.chmod(fake, 0o755)
        return {
            **os.environ,
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            "HOME": os.path.join(root, "home"),
            "CLAUDE_CODE_SESSION_ID": "driver-test",
            **extra,
        }

    def run_driver(self, root, repo, env, *extra_args):
        return subprocess.run(
            [sys.executable, SCRIPT, "--harness", "claude", "--repo", repo, "--state", os.path.join(root, "state.json"),
             "--agents-dir", os.path.join(root, "agents"), *extra_args],
            capture_output=True,
            text=True,
            env=env,
        )

    def test_clean_end_records_review_credit_the_push_check_reads(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        env = self.scripted_env(root, FAKE_FINDINGS="[]")
        receipt_repo.plant_receipt(repo)

        proc = self.run_driver(root, repo, env)

        self.assertEqual(json.loads(proc.stdout)["credit"], "recorded")
        with mock.patch.dict(os.environ, {"HOME": env["HOME"]}):
            checked = review_credit.check_credit(repo, target=None)
        self.assertEqual(checked.status, review_credit.CREDIT_MATCHED)
        self.assertEqual(checked.record["by"], "driver-test")

    def test_resume_after_the_tree_moved_past_a_credited_run_starts_a_new_review_of_the_moved_tree(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        env = self.scripted_env(root, FAKE_FINDINGS="[]")
        receipt_repo.plant_receipt(repo)
        self.assertEqual(json.loads(self.run_driver(root, repo, env).stdout)["credit"], "recorded")
        os.makedirs(os.path.join(repo, "docs", "changes"))
        write_text(os.path.join(repo, "docs", "changes", "note.md"), "A note.\n")
        noted = self.run_driver(root, repo, env, "--resume")
        self.assertEqual(noted.returncode, 0, noted.stderr)
        self.assertEqual(json.loads(noted.stdout)["credit"], "recorded")
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a * b\n")

        proc = self.run_driver(root, repo, env, "--resume")

        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("starting a new run", proc.stderr)
        with open(os.path.join(root, "state.json"), encoding="utf-8") as handle:
            state = json.load(handle)
        self.assertEqual(state["review_tree"], worktree_snapshot.work_tree_tree(repo))
        self.assertNotEqual(json.loads(proc.stdout)["credit"], "recorded")

    def test_resume_with_findings_over_a_credited_unmoved_done_run_starts_a_new_run_that_takes_them(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        env = self.scripted_env(root, FAKE_FINDINGS="[]")
        receipt_repo.plant_receipt(repo)
        self.assertEqual(json.loads(self.run_driver(root, repo, env).stdout)["credit"], "recorded")
        seeded = graded({"file": "app.py", "line": 1, "severity": "fix", "title": "Seeded credited finding",
                         "detail": "Carried in by the resume."})
        findings_file = os.path.join(root, "resume-findings.json")
        write_text(findings_file, json.dumps({"findings": [seeded]}))

        proc = self.run_driver(root, repo, env, "--resume", "--findings", findings_file)

        self.assertIn("new findings were given", proc.stderr)
        with open(os.path.join(root, "state.json"), encoding="utf-8") as handle:
            state = json.load(handle)
        self.assertIn("Seeded credited finding", [item["title"] for item in state["findings"]])

    def test_resume_with_a_findings_file_holding_nothing_new_continues_a_credited_unmoved_done_run(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        env = self.scripted_env(root, FAKE_FINDINGS="[]")
        receipt_repo.plant_receipt(repo)
        self.assertEqual(json.loads(self.run_driver(root, repo, env).stdout)["credit"], "recorded")
        findings_file = os.path.join(root, "resume-findings.json")
        write_text(findings_file, json.dumps({"findings": []}))

        proc = self.run_driver(root, repo, env, "--resume", "--findings", findings_file)

        self.assertNotIn("starting a new run", proc.stderr)

    def test_resume_over_a_done_run_with_no_credit_starts_a_new_run_that_takes_the_resume_findings(self):
        root, repo = self.make_repo()
        git = ["git", "-C", repo]
        second = self.commit_file(repo, "second.py", "VALUE = 2\n", "second")
        subprocess.run([*git, "update-ref", "refs/remotes/origin/master", second], check=True)
        env = self.scripted_env(root, FAKE_FINDINGS="[]")
        first = json.loads(self.run_driver(root, repo, env).stdout)
        self.assertEqual(first["reason"], "empty_diff")
        self.commit_file(repo, "third.py", "VALUE = 3\n", "third")
        seeded = graded({"file": "app.py", "line": 1, "severity": "fix", "title": "Seeded resume finding",
                         "detail": "Carried in by the resume."})
        findings_file = os.path.join(root, "resume-findings.json")
        write_text(findings_file, json.dumps({"findings": [seeded]}))

        proc = self.run_driver(root, repo, env, "--resume", "--findings", findings_file)

        self.assertIn("starting a new run", proc.stderr)
        with open(os.path.join(root, "state.json"), encoding="utf-8") as handle:
            state = json.load(handle)
        self.assertEqual(state["base_commit"], second)
        self.assertIn("third.py", state["diff"]["files"])
        self.assertNotEqual(json.loads(proc.stdout)["reason"], "empty_diff")
        self.assertIn("Seeded resume finding", [item["title"] for item in state["findings"]])

    def test_resume_over_a_done_run_with_no_credit_and_no_findings_starts_a_new_run_of_the_new_commit(self):
        root, repo = self.make_repo()
        second = self.commit_file(repo, "second.py", "VALUE = 2\n", "second")
        subprocess.run(["git", "-C", repo, "update-ref", "refs/remotes/origin/master", second], check=True)
        env = self.scripted_env(root, FAKE_FINDINGS="[]")
        first = json.loads(self.run_driver(root, repo, env).stdout)
        self.assertEqual(first["reason"], "empty_diff")
        self.commit_file(repo, "third.py", "VALUE = 3\n", "third")

        proc = self.run_driver(root, repo, env, "--resume")

        self.assertIn("starting a new run", proc.stderr)
        with open(os.path.join(root, "state.json"), encoding="utf-8") as handle:
            state = json.load(handle)
        self.assertIn("third.py", state["diff"]["files"])

    def test_a_review_measured_from_head_gives_the_merge_gate_no_branch_credit(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a * b\n")
        subprocess.run(["git", "-C", repo, "commit", "-q", "-a", "-m", "unreviewed"], check=True)
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        env = self.scripted_env(root, FAKE_FINDINGS="[]")
        receipt_repo.plant_receipt(repo)
        self.assertEqual(json.loads(self.run_driver(root, repo, env, "--base", "HEAD").stdout)["credit"], "recorded")
        subprocess.run(["git", "-C", repo, "commit", "-q", "-a", "-m", "reviewed"], check=True)

        sys.path.insert(0, str(TOOLS_DIR))
        import merge_gate
        with mock.patch.dict(os.environ, {"HOME": env["HOME"]}):
            credit = merge_gate.read_branch_credit(repo)
        head = subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"], check=True, capture_output=True,
                              text=True).stdout.strip()
        checked = merge_gate.check_verify_branch(credit, head, repo, "origin/master", head)
        self.assertEqual(len(checked.details), 1)
        self.assertIn("does not contain", checked.details[0])

    def test_clean_end_with_no_passed_full_check_records_no_credit(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        env = self.scripted_env(root, FAKE_FINDINGS="[]")

        proc = self.run_driver(root, repo, env)

        result = json.loads(proc.stdout)
        self.assertEqual(result["reason"], "no_actionable_findings")
        self.assertNotEqual(result["credit"], "recorded")
        with mock.patch.dict(os.environ, {"HOME": env["HOME"]}):
            checked = review_credit.check_credit(repo, target=None)
        self.assertEqual(checked.status, review_credit.CREDIT_NO_RECORD)

    def test_an_agy_review_with_no_session_id_records_credit_by_the_driver(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        env = self.scripted_env(root, FAKE_FINDINGS="[]", REVIEW_GATE_DIR=os.path.join(root, "gate"))
        env.pop("CLAUDE_CODE_SESSION_ID")
        agy = os.path.join(root, "bin", "agy")
        write_text(agy, SCRIPTED_CLAUDE)
        os.chmod(agy, 0o755)
        receipt_repo.plant_receipt(repo)

        proc = subprocess.run(
            [sys.executable, SCRIPT, "--harness", "agy", "--repo", repo, "--state", os.path.join(root, "state.json"),
             "--agents-dir", os.path.join(root, "agents")],
            capture_output=True, text=True, env=env,
        )

        self.assertEqual(json.loads(proc.stdout)["credit"], "recorded")
        with open(os.path.join(root, "gate", "credits.json"), encoding="utf-8") as handle:
            rows = [row for group in json.load(handle).values() for row in group]
        self.assertEqual([row["by"] for row in rows], ["review-driver/agy"])

    def credit_refusal_with_ci_runs(self, runs, criteria_run=True):
        """credit_refusal for a clean loop end whose full check deferred to CI, with `runs` as the gh run list."""
        _, repo = self.make_repo()
        receipt_repo.plant_receipt(repo, result="not run (CI)")
        head = subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"], check=True, capture_output=True,
                              text=True).stdout.strip()
        entries = [fake_gh.run_list_entry(1, conclusion=conclusion, sha=head) for conclusion in runs]
        fake_gh.patch_path(self, stdout=json.dumps(entries))
        action = {"action": "done", "blocker": None, "open": [], "reason": "no_actionable_findings"}
        return driver_module().credit_refusal(action, repo, criteria_run)

    def test_a_check_deferred_to_ci_earns_no_credit_while_a_run_on_the_tree_failed(self):
        refusal = self.credit_refusal_with_ci_runs(["failure"])
        self.assertIn("the full check defers to CI", refusal)

    def test_a_check_deferred_to_ci_earns_credit_when_the_runs_on_the_tree_are_green(self):
        self.assertIsNone(self.credit_refusal_with_ci_runs(["success"]))

    def test_a_check_deferred_to_ci_earns_credit_without_criteria_and_is_refused_with_them(self):
        self.assertIsNone(self.credit_refusal_with_ci_runs([], criteria_run=False))
        refusal = self.credit_refusal_with_ci_runs([], criteria_run=True)
        self.assertIn("the full check defers to CI", refusal)

    def test_a_ticket_only_criteria_target_stops_the_launch_with_exit_2_before_any_run(self):
        root, repo = self.make_repo()
        marker = os.path.join(root, "claude-called")
        env = self.scripted_env(root, FAKE_FINDINGS="[]")
        write_text(os.path.join(root, "bin", "claude"), f"#!/bin/sh\ntouch {shlex.quote(marker)}\n")
        os.chmod(os.path.join(root, "bin", "claude"), 0o755)

        proc = self.run_driver(root, repo, env, "--criteria", "LED-77")

        self.assertEqual(proc.returncode, 2)
        self.assertIn("queue_ticket.py", proc.stderr)
        self.assertIn("<issue>", proc.stderr)
        self.assertFalse(os.path.exists(os.path.join(root, "state.json")))
        self.assertFalse(os.path.exists(marker))

    def fake_full_check(self, root, repo, skipped_by_setting=False):
        """A --check command that writes the receipt full_check.py writes, with no receipt planted beforehand."""
        script = os.path.join(root, "fake_full_check.py")
        result = "not run (skipped by the suites-on-GitHub setting)" if skipped_by_setting else "passed"
        write_text(
            script,
            "import sys\n"
            f"sys.path.insert(0, {str(LIB_DIR)!r})\n"
            "import full_check_receipt\n"
            f"repo = {repo!r}\n"
            "run_id = full_check_receipt.write_started_row(repo, 'make test', 'make test')\n"
            "tree = full_check_receipt.current_tree(repo)\n"
            f"full_check_receipt.write_finished_row(repo, run_id, {result!r}, 0, False, False, True, tree, '',"
            f" skipped={skipped_by_setting!r}, skipped_by={'setting' if skipped_by_setting else ''!r})\n",
        )
        return f"python3 {script}"

    def test_zero_findings_end_runs_the_check_and_records_credit_without_a_planted_receipt(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        env = self.scripted_env(root, FAKE_FINDINGS="[]")

        proc = self.run_driver(root, repo, env, "--check", self.fake_full_check(root, repo))

        result = json.loads(proc.stdout)
        self.assertEqual(result["reason"], "no_actionable_findings")
        self.assertEqual(result["credit"], "recorded")

    def test_full_check_flag_saves_a_check_command_with_the_folded_base_plan_and_phase(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "docs", "plan.md"), "# Plan\n\n## Phase 1: One\n")
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        env = self.scripted_env(root, FAKE_FINDINGS="[]")
        base = subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"], check=True, capture_output=True,
                              text=True).stdout.strip()

        self.run_driver(root, repo, env, "--full-check", "--base", "HEAD", "--plan", "docs/plan.md", "--phase", "1")

        with open(os.path.join(root, "state.json"), encoding="utf-8") as handle:
            words = shlex.split(json.load(handle)["check_cmd"])
        self.assertEqual(Path(words[1]).name, "full_check.py")
        self.assertEqual(words[words.index("--base") + 1], base)
        self.assertEqual(words[words.index("--plan") + 1], "docs/plan.md")
        self.assertEqual(words[words.index("--phase") + 1], "1")

    def test_zero_findings_end_records_credit_when_the_setting_skipped_the_check(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        env = self.scripted_env(root, FAKE_FINDINGS="[]")
        check = self.fake_full_check(root, repo, skipped_by_setting=True)

        proc = self.run_driver(root, repo, env, "--check", check)

        self.assertEqual(json.loads(proc.stdout)["credit"], "recorded")

    def round_capped_setting_skipped_repo(self):
        """(root, repo) of a loop that hit its round cap on a check the suites-on-GitHub setting skipped."""
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        state = os.path.join(root, "state.json")
        subprocess.run([sys.executable, str(CORE), "start", "--repo", repo, "--base", "HEAD", "--state", state,
                        "--max-rounds", "1"], check=True, capture_output=True)
        findings = os.path.join(root, "findings.json")
        finding = graded({"file": "app.py", "line": 2, "severity": "fix", "title": "Wrong op", "detail": "+"})
        write_text(findings, json.dumps({"findings": [finding]}))
        subprocess.run([sys.executable, str(CORE), "record", "--state", state, "--in", findings], check=True,
                       capture_output=True)
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a + b  # ok\n")
        subprocess.run([sys.executable, str(CORE), "verify", "--state", state], check=True, capture_output=True)
        run_id = full_check_receipt.write_started_row(repo, "make test", "make test")
        tree = full_check_receipt.current_tree(repo)
        full_check_receipt.write_finished_row(repo, run_id, "not run (skipped by the suites-on-GitHub setting)", 0,
                                              False, False, True, tree, "", skipped=True, skipped_by="setting")
        return root, repo

    def test_round_cap_on_a_setting_skipped_check_is_credited_only_once_a_suite_run_covers_the_tree(self):
        root, repo = self.round_capped_setting_skipped_repo()
        env = self.scripted_env(root)
        write_text(os.path.join(root, "bin", "gh"), "#!/bin/sh\necho 'no GitHub here' >&2\nexit 1\n")
        os.chmod(os.path.join(root, "bin", "gh"), 0o755)

        refused = json.loads(self.run_driver(root, repo, env, "--resume").stdout)

        self.assertEqual(refused["reason"], "max_rounds_reached")
        self.assertIn("--resume", refused["credit"])
        suite_receipt = str(Path(SCRIPT).resolve().parents[1] / "tools" / "suite_receipt.py")
        suite_tree = subprocess.run([sys.executable, suite_receipt, "tree", repo], check=True, capture_output=True,
                                    text=True).stdout.strip()
        summary = os.path.join(root, "summary.json")
        write_text(summary, json.dumps({"tests": 3, "failed_files": []}))
        subprocess.run([sys.executable, suite_receipt, "record", repo, "--tree", suite_tree, "--exit", "0",
                        "--scope", "full", "--summary", summary], check=True, capture_output=True)

        credited = json.loads(self.run_driver(root, repo, env, "--resume").stdout)

        self.assertEqual(credited["credit"], "recorded")
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a * b\n")

        moved = self.run_driver(root, repo, env, "--resume")

        self.assertEqual(moved.returncode, 0, moved.stderr)
        self.assertIn("starting a new run", moved.stderr)

    def test_round_cap_is_credited_on_a_ci_gate_check_and_refused_on_a_check_that_found_nothing_to_run(self):
        root, repo = self.round_capped_setting_skipped_repo()
        env = self.scripted_env(root)
        tree = full_check_receipt.current_tree(repo)
        cases = (("not run (no check found; the coder's scoped tests stand)", False, False),
                 ("not run (CI gate: https://example.test/runs/7)", True, True))
        for result, ci_gate, credited in cases:
            with self.subTest(result=result):
                run_id = full_check_receipt.write_started_row(repo, None, None)
                full_check_receipt.write_finished_row(repo, run_id, result, 0, False, ci_gate, True, tree, "",
                                                      ci_gate=ci_gate)

                ended = json.loads(self.run_driver(root, repo, env, "--resume").stdout)

                self.assertEqual(ended["reason"], "max_rounds_reached")
                self.assertIs(ended["credit"] == "recorded", credited)

    def test_round_cap_on_a_setting_skipped_check_is_credited_when_a_green_github_run_covers_head(self):
        root, repo = self.round_capped_setting_skipped_repo()
        subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qam",
                        "the fix"], check=True, capture_output=True)
        head = subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"], check=True, capture_output=True,
                              text=True).stdout.strip()
        listed = [{"databaseId": 42, "headSha": head, "event": "push", "status": "completed",
                   "conclusion": "success", "url": "https://example.test/runs/42"}]
        viewed = {"status": "completed", "conclusion": "success", "headSha": head}
        env = self.scripted_env(root)
        write_text(os.path.join(root, "bin", "gh"),
                   f"#!/bin/sh\ncase \"$2\" in\n  list) echo '{json.dumps(listed)}' ;;\n"
                   f"  view) echo '{json.dumps(viewed)}' ;;\n  *) exit 1 ;;\nesac\n")
        os.chmod(os.path.join(root, "bin", "gh"), 0o755)

        credited = json.loads(self.run_driver(root, repo, env, "--resume").stdout)

        self.assertEqual(credited["credit"], "recorded")

    def test_round_cap_on_a_passed_check_is_refused_once_the_tree_moved_past_it(self):
        _, repo = self.make_repo()
        receipt_repo.plant_receipt(repo)
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a * b\n")

        self.assertIsNotNone(round_cap_coverage.round_cap_coverage_problem(repo))

    def round_cap_problem_with_ci_runs(self, runs):
        """round_cap_coverage_problem for a check deferred to CI, with `runs` as the gh run list."""
        _, repo = self.make_repo()
        receipt_repo.plant_receipt(repo, result="not run (CI)")
        head = subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"], check=True, capture_output=True,
                              text=True).stdout.strip()
        entries = [fake_gh.run_list_entry(1, conclusion=conclusion, sha=head) for conclusion in runs]
        fake_gh.patch_path(self, stdout=json.dumps(entries))
        return round_cap_coverage.round_cap_coverage_problem(repo)

    def test_round_cap_on_a_check_deferred_to_ci_is_refused_while_a_run_on_the_tree_failed(self):
        problem = self.round_cap_problem_with_ci_runs(["failure"])
        self.assertEqual(problem, round_cap_coverage.NO_PASSED_CHECK)

    def test_round_cap_on_a_check_deferred_to_ci_is_covered_when_the_runs_on_the_tree_are_green(self):
        self.assertIsNone(self.round_cap_problem_with_ci_runs(["success"]))

    def test_coder_skipping_every_finding_ends_credited_with_a_passed_check(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        finding = graded({"file": "app.py", "line": 2, "severity": "fix", "title": "Wrong op", "detail": "?"})
        env = self.scripted_env(
            root, FAKE_FINDINGS=json.dumps([finding]), FAKE_CODER_REPLY="SKIPPED 1: false positive"
        )
        receipt_repo.plant_receipt(repo)

        result = json.loads(self.run_driver(root, repo, env).stdout)

        self.assertEqual(result["reason"], "all_fixes_skipped")
        self.assertEqual(len(result["skipped"]), 1)
        self.assertEqual(result["credit"], "recorded")

    def test_a_lane_run_writes_graded_finding_run_and_metrics_rows_to_the_local_files(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"),
                   "def add(a, b):\n    first = a\n    second = b\n    total = first - second\n    return total\n")
        write_text(os.path.join(repo, "test_app.py"),
                   "from app import add\n\n\ndef test_add():\n    assert add(1, 2)\n")
        row_env = row_files.install(root)
        env = self.scripted_env(root, CLAUDE_TOOLKIT_TELEMETRY="1", **row_env)
        write_text(os.path.join(root, "bin", "claude"), MUST_FIX_THEN_FIX_CLAUDE)
        os.chmod(os.path.join(root, "bin", "claude"), 0o755)

        proc = self.run_driver(root, repo, env, "--lane", "code", "--scope", "phase", "--phase", "1",
                               "--max-rounds", "1")

        self.assertEqual(proc.returncode, 0, proc.stderr)
        finding_rows = row_files.local_rows(env, "review_finding")
        self.assertEqual(len({row["finding_id"] for row in finding_rows}), 2)
        must_fix_rows = [row for row in finding_rows if row["rule_id"] == "core:M3"]
        should_fix_rows = [row for row in finding_rows if row["rule_id"] == "core:S1"]
        self.assertEqual([row["actioned"] for row in must_fix_rows], ["none", "fixed"])
        self.assertEqual([row["actioned"] for row in should_fix_rows], ["none", "fixed"])
        for row in must_fix_rows:
            self.assertEqual((row["level"], row["class"], row["blocker"]), ("must-fix", "bug", "yes"))
        for row in should_fix_rows:
            self.assertEqual((row["level"], row["class"], row["blocker"]), ("should-fix", "smell", "no"))
        run_rows = row_files.local_rows(env, "review_run")
        self.assertEqual(len(run_rows), 1)
        run = run_rows[0]
        self.assertEqual((run["gate"], run["n_findings"], run["result"], run["source"]),
                         ("test-reviewer", 2, "NEEDS CHANGES", "round"))
        self.assertEqual((run["lane"], run["scope"], run["phase"]), ("code", "phase", 1))
        metrics_rows = row_files.local_rows(env, "review_metrics")
        self.assertEqual(len(metrics_rows), 1)
        metrics = metrics_rows[0]
        self.assertEqual((metrics["fix"], metrics["fixed"], metrics["blocker"], metrics["level_must_fix"],
                          metrics["level_should_fix"], metrics["level_nit"], metrics["result"],
                          metrics["test_intent_ran"]), (2, 2, 1, 1, 1, 0, "NEEDS CHANGES", 0))

    def test_a_fix_in_an_untouched_module_the_finding_names_is_kept(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "lib", "helpers.py"), "def sub(a, b):\n    return a - b\n")
        subprocess.run(["git", "-C", repo, "add", "."], check=True)
        subprocess.run(["git", "-C", repo, "commit", "-q", "-m", "helpers"], check=True)
        subprocess.run(["git", "-C", repo, "update-ref", "refs/remotes/origin/master", "HEAD"], check=True)
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        env = self.scripted_env(root, FAKE_REPO=repo)
        write_text(os.path.join(root, "bin", "claude"), OWNER_MOVE_CLAUDE)

        result = json.loads(self.run_driver(root, repo, env, "--max-rounds", "1").stdout)

        self.assertNotEqual(result["reason"], "stray_files")
        with open(os.path.join(repo, "lib", "helpers.py"), encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "def add(a, b):\n    return a - b\n")
        with open(os.path.join(repo, "app.py"), encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "from lib.helpers import add\n")

    def test_base_flag_reviews_the_commits_since_that_ref(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "second.py"), "VALUE = 2\n")
        subprocess.run(["git", "-C", repo, "add", "."], check=True)
        subprocess.run(["git", "-C", repo, "commit", "-q", "-m", "second"], check=True)
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        env = self.scripted_env(root, FAKE_FINDINGS="[]")

        self.run_driver(root, repo, env, "--base", "HEAD~1")

        with open(os.path.join(root, "state.json"), encoding="utf-8") as handle:
            state = json.load(handle)
        rev_parse = subprocess.run(["git", "-C", repo, "rev-parse", "HEAD~1"], capture_output=True, text=True)
        parent = rev_parse.stdout.strip()
        self.assertEqual(state["base_commit"], parent)
        self.assertIn("second.py", state["diff"]["files"])

    def test_no_base_on_a_clean_tree_reviews_the_whole_branch_from_its_merge_base_with_the_default_branch(self):
        root, repo = self.make_repo()
        git = ["git", "-C", repo]
        reviewed_base = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        env = self.scripted_env(root, FAKE_FINDINGS="[]")
        receipt_repo.plant_receipt(repo)
        first = json.loads(self.run_driver(root, repo, env).stdout)
        self.assertEqual(first["credit"], "recorded")
        write_text(os.path.join(repo, "second.py"), "VALUE = 2\n")
        subprocess.run([*git, "add", "."], check=True)
        subprocess.run([*git, "commit", "-q", "-m", "second"], check=True)
        head = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()

        self.run_driver(root, repo, env, "--state", os.path.join(root, "second-state.json"))

        with open(os.path.join(root, "second-state.json"), encoding="utf-8") as handle:
            state = json.load(handle)
        self.assertNotEqual(state["base_commit"], head)
        self.assertEqual(state["base_commit"], reviewed_base)
        self.assertIn("second.py", state["diff"]["files"])

    def test_after_a_conflicted_merge_of_master_the_default_base_is_the_branch_merge_base(self):
        root, repo = self.make_repo()
        git = ["git", "-C", repo]
        first = subprocess.run([*git, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
        subprocess.run([*git, "checkout", "-q", "-b", "feature"], check=True)
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a * b\n")
        subprocess.run([*git, "commit", "-q", "-a", "-m", "feature change"], check=True)
        env = self.scripted_env(root, FAKE_FINDINGS="[]")
        with mock.patch.dict(os.environ, {"HOME": env["HOME"]}):
            self.assertIsNotNone(review_credit.write_credit(repo, target="HEAD"))
            subprocess.run([*git, "checkout", "-q", "-b", "upstream", first], check=True)
            write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
            subprocess.run([*git, "commit", "-q", "-a", "-m", "master change"], check=True)
            subprocess.run([*git, "update-ref", "refs/remotes/origin/master", "HEAD"], check=True)
            subprocess.run([*git, "checkout", "-q", "feature"], check=True)
            merged = subprocess.run([*git, "merge", "-q", "--no-edit", "origin/master"], capture_output=True)
            self.assertNotEqual(merged.returncode, 0)
            write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a % b\n")
            subprocess.run([*git, "commit", "-q", "-a", "-m", "resolve the conflict"], check=True)
            merge_base = subprocess.run([*git, "merge-base", "origin/master", "HEAD"], check=True,
                                        capture_output=True, text=True).stdout.strip()
            driver = driver_module()
            self.assertEqual(review_credit.check_credit(repo).status, review_credit.CREDIT_CHANGED)
            resolved = driver.resolved_base(repo, merge_base).used

        proc = self.run_driver(root, repo, env)

        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("cannot be folded", proc.stderr)
        with open(os.path.join(root, "state.json"), encoding="utf-8") as handle:
            started = json.load(handle)["base_commit"]

        # The fold writes a new commit on each call, so its sha varies with the commit time. Compare what the
        # review measures from: the base tree and the files that differ from HEAD.
        def tree_of(commit):
            return subprocess.run([*git, "rev-parse", f"{commit}^{{tree}}"], check=True, capture_output=True,
                                  text=True).stdout

        def changed_since(commit):
            return subprocess.run([*git, "diff", "--name-only", commit], check=True, capture_output=True,
                                  text=True).stdout

        self.assertEqual(tree_of(started), tree_of(resolved))
        self.assertEqual(changed_since(started), changed_since(resolved))

    def test_no_base_on_a_branch_with_no_credit_reviews_its_commits_and_the_uncommitted_work(self):
        root, repo = self.make_repo()
        git = ["git", "-C", repo]
        first = subprocess.run([*git, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
        write_text(os.path.join(repo, "second.py"), "VALUE = 2\n")
        subprocess.run([*git, "add", "."], check=True)
        subprocess.run([*git, "commit", "-q", "-m", "second"], check=True)
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        env = self.scripted_env(root, FAKE_FINDINGS="[]")

        proc = self.run_driver(root, repo, env)

        with open(os.path.join(root, "state.json"), encoding="utf-8") as handle:
            state = json.load(handle)
        self.assertEqual(state["base_commit"], first)
        self.assertIn("second.py", state["diff"]["files"])
        self.assertIn("app.py", state["diff"]["files"])
        self.assertNotEqual(json.loads(proc.stdout)["reason"], "empty_diff")

    def test_no_base_after_a_credited_review_reviews_only_the_commits_since_the_reviewed_commit(self):
        root, repo = self.make_repo()
        git = ["git", "-C", repo]
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        env = self.scripted_env(root, FAKE_FINDINGS="[]")
        receipt_repo.plant_receipt(repo)
        self.assertEqual(json.loads(self.run_driver(root, repo, env).stdout)["credit"], "recorded")
        subprocess.run([*git, "commit", "-q", "-a", "-m", "reviewed"], check=True)
        reviewed = subprocess.run([*git, "rev-parse", "HEAD"], check=True, capture_output=True,
                                  text=True).stdout.strip()
        write_text(os.path.join(repo, "second.py"), "VALUE = 2\n")
        subprocess.run([*git, "add", "."], check=True)
        subprocess.run([*git, "commit", "-q", "-m", "second"], check=True)
        head = subprocess.run([*git, "rev-parse", "HEAD"], check=True, capture_output=True,
                              text=True).stdout.strip()
        receipt_repo.plant_receipt(repo)

        proc = self.run_driver(root, repo, env, "--state", os.path.join(root, "second-state.json"))

        self.assertEqual(json.loads(proc.stdout)["credit"], "recorded")
        with open(os.path.join(root, "second-state.json"), encoding="utf-8") as handle:
            state = json.load(handle)
        self.assertEqual(state["base_commit"], reviewed)
        self.assertEqual(state["diff"]["files"], ["second.py"])

        sys.path.insert(0, str(TOOLS_DIR))
        import merge_gate
        with mock.patch.dict(os.environ, {"HOME": env["HOME"]}):
            credit = merge_gate.read_branch_credit(repo)
            matched = review_credit.check_credit(repo)
        checked = merge_gate.check_verify_branch(credit, head, repo, "origin/master", head)
        self.assertEqual(len(checked.details), 1)
        self.assertIn("does not contain", checked.details[0])
        self.assertEqual(matched.status, review_credit.CREDIT_MATCHED)

    def commit_file(self, repo, name, text, message):
        git = ["git", "-C", repo]
        write_text(os.path.join(repo, name), text)
        subprocess.run([*git, "add", "."], check=True)
        subprocess.run([*git, "commit", "-q", "-m", message], check=True)
        return subprocess.run([*git, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()

    def credited_run_then_commit(self, root, repo, env, name, text, message):
        """Edits the tree, runs the driver to a recorded credit on it, then commits it; returns the commit sha."""
        write_text(os.path.join(repo, name), text)
        receipt_repo.plant_receipt(repo)
        self.assertEqual(json.loads(self.run_driver(root, repo, env).stdout)["credit"], "recorded")
        return self.commit_file(repo, name, text, message)

    def state_of_run(self, root, repo, env, state_name):
        state_path = os.path.join(root, state_name)
        self.run_driver(root, repo, env, "--state", state_path)
        with open(state_path, encoding="utf-8") as handle:
            return json.load(handle)

    def test_no_base_after_two_credited_reviews_measures_from_the_newest_reviewed_commit(self):
        root, repo = self.make_repo()
        env = self.scripted_env(root, FAKE_FINDINGS="[]")
        self.credited_run_then_commit(root, repo, env, "app.py", "def add(a, b):\n    return a - b\n", "first")
        second = self.credited_run_then_commit(root, repo, env, "second.py", "VALUE = 2\n", "second")
        self.commit_file(repo, "third.py", "VALUE = 3\n", "third")

        state = self.state_of_run(root, repo, env, "third-state.json")

        self.assertEqual(state["base_commit"], second)
        self.assertEqual(state["diff"]["files"], ["third.py"])

    def test_no_base_after_a_clean_merge_of_master_leaves_the_merged_and_reviewed_files_out_of_the_diff(self):
        root, repo = self.make_repo()
        git = ["git", "-C", repo]
        first = subprocess.run([*git, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
        env = self.scripted_env(root, FAKE_FINDINGS="[]")
        subprocess.run([*git, "checkout", "-q", "-b", "feature"], check=True)
        self.credited_run_then_commit(root, repo, env, "app.py", "def add(a, b):\n    return a - b\n", "reviewed")
        subprocess.run([*git, "checkout", "-q", "-b", "upstream", first], check=True)
        self.commit_file(repo, "master_only.py", "VALUE = 9\n", "master change")
        subprocess.run([*git, "update-ref", "refs/remotes/origin/master", "HEAD"], check=True)
        subprocess.run([*git, "checkout", "-q", "feature"], check=True)
        subprocess.run([*git, "merge", "-q", "--no-edit", "origin/master"], check=True)
        self.commit_file(repo, "after.py", "VALUE = 4\n", "after the merge")

        state = self.state_of_run(root, repo, env, "merged-state.json")

        self.assertEqual(state["diff"]["files"], ["after.py"])

    def test_no_base_on_committed_work_records_credit_measured_from_the_branch_merge_base(self):
        root, repo = self.make_repo()
        git = ["git", "-C", repo]
        first = subprocess.run([*git, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
        self.commit_file(repo, "second.py", "VALUE = 2\n", "second")
        env = self.scripted_env(root, FAKE_FINDINGS="[]")
        receipt_repo.plant_receipt(repo)

        proc = self.run_driver(root, repo, env)

        self.assertEqual(json.loads(proc.stdout)["credit"], "recorded")
        with mock.patch.dict(os.environ, {"HOME": env["HOME"]}):
            rows = review_credit.credit_rows(repo)
        self.assertEqual([row["merge_base"] for row in rows], [first])

    def test_review_skill_runs_the_driver_with_its_flags_and_maps_base(self):
        skill = (CLAUDE_DIR / "skills" / "review" / "SKILL.md").read_text(encoding="utf-8")
        run_lines = [line for line in skill.splitlines() if "review/review_driver.py" in line]
        self.assertEqual(len(run_lines), 1)
        words = run_lines[0].split()
        self.assertIn("--harness", words)
        self.assertEqual(words[words.index("--harness") + 1], "claude")
        self.assertEqual(words[words.index("--max-rounds") + 1], "2")
        self.assertIn("--rule-asks", words)
        self.assertIn("`base=<ref>`: `--base <ref>`", skill)

    def test_plan_outside_the_repo_exits_2(self):
        root, repo = self.make_repo()
        outside = os.path.join(root, "plan.md")
        write_text(outside, "# Plan\n")
        env = self.scripted_env(root, FAKE_FINDINGS="[]")

        proc = self.run_driver(root, repo, env, "--plan", outside)

        self.assertEqual(proc.returncode, 2)

    def test_model_comes_from_the_agent_file_and_review_model_overrides_it(self):
        root, _ = self.make_repo()
        agents_dir = os.path.join(root, "agents")
        write_text(os.path.join(agents_dir, "code-reviewer.md"), "---\nname: code-reviewer\nmodel: sonnet\n---\nBody\n")
        driver = driver_module()
        opts = {"agents_dir": agents_dir}
        self.assertEqual(driver.model_for_role("code-reviewer", opts), "sonnet")
        self.assertEqual(driver.model_for_role("code-reviewer", {**opts, "review_model": "opus"}), "opus")

    def test_ask_pauses_the_driver_and_a_rejected_ask_resumes_to_done(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        ask = graded({"file": "app.py", "line": 1, "severity": "ask", "title": "Floats?", "detail": "?"})
        env = self.scripted_env(root, FAKE_FINDINGS=json.dumps([ask]))

        paused = json.loads(self.run_driver(root, repo, env).stdout)

        self.assertEqual(paused["action"], "ask")
        self.assertEqual(len(paused["asks"]), 1)
        self.assertNotEqual(paused.get("credit"), "recorded")
        ask_id = paused["asks"][0]["id"]
        state_path = os.path.join(root, "state.json")
        subprocess.run([sys.executable, str(CORE), "rule", "--state", state_path, "--id", ask_id,
                        "--decision", "reject"], check=True, capture_output=True)

        resumed = json.loads(self.run_driver(root, repo, env, "--resume").stdout)

        self.assertEqual(resumed["action"], "done")
        self.assertEqual([item["id"] for item in resumed["rejected"]], [ask_id])
        with open(state_path, encoding="utf-8") as handle:
            findings = json.load(handle)["findings"]
        self.assertEqual([(item["id"], item["round"]) for item in findings], [(ask_id, 1)])

    def test_rejecting_the_last_ask_runs_the_check_on_resume_not_in_the_rule_call_and_records_credit(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        ask = graded({"file": "app.py", "line": 1, "severity": "ask", "title": "Floats?", "detail": "?"})
        env = self.scripted_env(root, FAKE_FINDINGS=json.dumps([ask]))
        check = self.fake_full_check(root, repo)
        paused = json.loads(self.run_driver(root, repo, env, "--check", check).stdout)
        state_path = os.path.join(root, "state.json")
        subprocess.run([sys.executable, str(CORE), "rule", "--state", state_path, "--id", paused["asks"][0]["id"],
                        "--decision", "reject"], check=True, capture_output=True)

        self.assertIsNotNone(full_check_receipt.receipt_problem(repo, accepts_skipped=True))
        resumed = json.loads(self.run_driver(root, repo, env, "--check", check, "--resume").stdout)

        self.assertEqual(resumed["reason"], "all_asks_rejected")
        self.assertEqual(resumed["credit"], "recorded")

    def test_resuming_after_the_last_ask_is_rejected_keeps_the_ruled_run_when_findings_are_passed_again(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        ask = graded({"file": "app.py", "line": 1, "severity": "ask", "title": "Floats?", "detail": "?"})
        env = self.scripted_env(root, FAKE_FINDINGS=json.dumps([ask]))
        check = self.fake_full_check(root, repo)
        findings_file = os.path.join(root, "fix-findings.json")
        write_text(findings_file, json.dumps({"findings": [ask]}))
        paused = json.loads(self.run_driver(root, repo, env, "--check", check, "--findings", findings_file).stdout)
        state_path = os.path.join(root, "state.json")
        subprocess.run([sys.executable, str(CORE), "rule", "--state", state_path, "--id", paused["asks"][0]["id"],
                        "--decision", "reject"], check=True, capture_output=True)

        resumed = json.loads(self.run_driver(root, repo, env, "--check", check, "--findings", findings_file,
                                             "--resume").stdout)

        self.assertEqual(resumed["reason"], "all_asks_rejected")
        self.assertEqual(resumed["credit"], "recorded")

    def test_a_second_resume_over_a_finished_all_asks_rejected_run_starts_a_new_run_for_changed_findings(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        ask = graded({"file": "app.py", "line": 1, "severity": "ask", "title": "Floats?", "detail": "?"})
        env = self.scripted_env(root, FAKE_FINDINGS=json.dumps([ask]))
        check = self.fake_full_check(root, repo)
        findings_file = os.path.join(root, "fix-findings.json")
        write_text(findings_file, json.dumps({"findings": [ask]}))
        paused = json.loads(self.run_driver(root, repo, env, "--check", check, "--findings", findings_file).stdout)
        state_path = os.path.join(root, "state.json")
        subprocess.run([sys.executable, str(CORE), "rule", "--state", state_path, "--id", paused["asks"][0]["id"],
                        "--decision", "reject"], check=True, capture_output=True)
        first = json.loads(self.run_driver(root, repo, env, "--check", check, "--findings", findings_file,
                                           "--resume").stdout)
        self.assertEqual(first["credit"], "recorded")
        newer = graded({"file": "app.py", "line": 2, "severity": "ask", "title": "Overflow?", "detail": "?"})
        write_text(findings_file, json.dumps({"findings": [newer]}))

        second = self.run_driver(root, repo, env, "--check", check, "--findings", findings_file, "--resume")

        self.assertIn("starting a new run", second.stderr)

    def test_rule_asks_hands_a_protected_file_ask_to_the_user_and_never_to_the_ruler(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "CLAUDE.md"), "# Rules\n")
        ask = graded({"file": "CLAUDE.md", "line": 1, "severity": "ask", "title": "Reword rule?", "detail": "?"})
        marker = os.path.join(root, "ruler-marker")
        env = self.scripted_env(root, FAKE_FINDINGS=json.dumps([ask]), RULER_MARKER=marker)
        fake = os.path.join(root, "bin", "claude")
        write_text(fake, RULING_CLAUDE)
        os.chmod(fake, 0o755)

        paused = json.loads(self.run_driver(root, repo, env, "--rule-asks").stdout)

        self.assertEqual(paused["action"], "ask")
        self.assertEqual([item["file"] for item in paused["asks"]], ["CLAUDE.md"])
        self.assertFalse(os.path.exists(marker))

    def test_a_verdict_reply_missing_a_label_logs_a_missing_gap_and_a_needs_changes_run_row(self):
        root, repo = self.make_repo()
        ticket = os.path.join(repo, "docs", "plans", "T-1-thing", "00-ticket.md")
        write_text(ticket, "# T-1: Thing\n\n## Acceptance\n\n- First thing works\n- Second thing works\n")
        subprocess.run(["git", "-C", repo, "add", "."], check=True)
        subprocess.run(["git", "-C", repo, "commit", "-q", "-m", "ticket"], check=True)
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        verdict = {"rows": [{"item": "Ticket #1: First thing works", "verdict": "done", "file": "app.py", "line": 2,
                             "evidence": "app.py:2"}]}
        row_env = row_files.install(root)
        env = self.scripted_env(root, FAKE_VERDICT=json.dumps(verdict), CLAUDE_TOOLKIT_TELEMETRY="1", **row_env)
        write_text(os.path.join(root, "bin", "claude"), VERDICT_CLAUDE)
        os.chmod(os.path.join(root, "bin", "claude"), 0o755)
        receipt_repo.plant_receipt(repo)

        proc = self.run_driver(root, repo, env, "--criteria", os.path.dirname(ticket))

        result = json.loads(proc.stdout)
        criteria = result["criteria"]
        self.assertEqual(criteria["result"], "NEEDS CHANGES")
        self.assertIsNone(criteria["error"])
        self.assertEqual([row["item"] for row in criteria["gaps"]], ["Ticket #2"])
        self.assertEqual(criteria["gaps"][0]["evidence"], "not verdicted by plan-verifier")
        self.assertEqual(result["credit"], "recorded")
        rows = row_files.local_rows(row_env)
        run = [row for row in rows if row["_type"] == "review_run" and row["gate"] == "plan-verifier"]
        self.assertEqual([(row["result"], row["n_findings"]) for row in run], [("NEEDS CHANGES", 1)])
        self.assertEqual([row["class"] for row in rows if row["_type"] != "review_run"], ["plan-drift"])

    def run_criteria_driver(self, **fake_replies):
        """(process, logged rows) of one --criteria run on a two-criterion ticket."""
        root, repo = self.make_repo()
        ticket = os.path.join(repo, "docs", "plans", "T-1-thing", "00-ticket.md")
        write_text(ticket, "# T-1: Thing\n\n## Acceptance\n\n- First thing works\n")
        subprocess.run(["git", "-C", repo, "add", "."], check=True)
        subprocess.run(["git", "-C", repo, "commit", "-q", "-m", "ticket"], check=True)
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        row_env = row_files.install(root)
        env = self.scripted_env(root, CLAUDE_TOOLKIT_TELEMETRY="1", **fake_replies, **row_env)
        write_text(os.path.join(root, "bin", "claude"), VERDICT_CLAUDE)
        os.chmod(os.path.join(root, "bin", "claude"), 0o755)

        proc = self.run_driver(root, repo, env, "--criteria", os.path.dirname(ticket))

        rows = row_files.local_rows(row_env)
        return proc, [row for row in rows if row.get("gate") == "plan-verifier"]

    def test_a_malformed_verdict_reply_sets_the_criteria_error_and_logs_nothing(self):
        proc, verifier_run_rows = self.run_criteria_driver(FAKE_VERDICT='{"rows": []}')

        self.assertEqual(proc.returncode, 0, proc.stderr)
        criteria = json.loads(proc.stdout)["criteria"]
        self.assertTrue(criteria["error"])
        self.assertFalse(criteria["logged"])
        self.assertEqual(verifier_run_rows, [])

    def test_a_loop_that_ends_on_ask_skips_the_criteria_stage(self):
        ask = graded({"file": "app.py", "line": 1, "severity": "ask", "title": "Floats?", "detail": "?"})

        proc, verifier_run_rows = self.run_criteria_driver(FAKE_FINDINGS=json.dumps([ask]))

        self.assertEqual(proc.returncode, 0, proc.stderr)
        result = json.loads(proc.stdout)
        self.assertEqual(result["action"], "ask")
        self.assertEqual(result["criteria"]["skipped"], "the loop ended ask")
        self.assertIsNone(result["criteria"]["error"])
        self.assertEqual(verifier_run_rows, [])


if __name__ == "__main__":
    unittest.main()
