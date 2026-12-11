"""Failure-class fixture suite for review/review_core.py.

Each test reproduces a real failure class mined from review_loop_script.py and review_fix.py fix commits.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from toolkit_paths import CODE_DIR, LIB_DIR, REVIEW_DIR

sys.path.insert(0, str(CODE_DIR))
sys.path.insert(0, str(LIB_DIR))
sys.path.insert(0, str(REVIEW_DIR))
import review_core
import review_loop_plan
import review_row_vocab
import stray_guard

SCRIPT = os.environ.get("REVIEW_CORE_SCRIPT", str(REVIEW_DIR / "review_core.py"))


def run_core(*args):
    proc = subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True)
    payload = json.loads(proc.stdout) if proc.stdout.strip() else None
    return proc.returncode, payload, proc.stderr


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


GRADES = {"advisory": ("nit", "core:N", "other")}
DEFAULT_GRADE = ("should-fix", "core:S4", "bug")


def graded(finding):
    level, rule_id, finding_class = GRADES.get(finding["severity"], DEFAULT_GRADE)
    return {"level": level, "rule_id": rule_id, "class": finding_class, **finding}


IMPORTS_APP = f"{sys.executable} -B -c 'import app'"


def write_findings(path, findings):
    write_text(path, json.dumps({"findings": [graded(finding) for finding in findings]}))


class ReviewCoreFailureClassesTest(unittest.TestCase):
    def make_repo(self, extra_files=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        repo = os.path.join(tmp.name, "repo")
        os.makedirs(repo)
        subprocess.run(["git", "-C", repo, "init", "-q"], check=True)
        subprocess.run(["git", "-C", repo, "config", "user.email", "test@example.com"], check=True)
        subprocess.run(["git", "-C", repo, "config", "user.name", "Test"], check=True)
        files = {"app.py": "def add(a, b):\n    return a + b\n", "other.py": "VALUE = 1\n"}
        if extra_files:
            files.update(extra_files)
        for rel_path, content in files.items():
            write_text(os.path.join(repo, rel_path), content)
        subprocess.run(["git", "-C", repo, "add", "."], check=True)
        subprocess.run(["git", "-C", repo, "commit", "-q", "-m", "init"], check=True)
        return tmp.name, repo

    def test_clean_tree_stops_with_empty_diff(self):
        root, repo = self.make_repo()
        state = os.path.join(root, "state.json")
        rc, out, _ = run_core("start", "--repo", repo, "--base", "HEAD", "--state", state)
        self.assertEqual(rc, 0)
        self.assertEqual(out["next"]["action"], "done")
        self.assertEqual(out["next"]["reason"], "empty_diff")

    def test_absent_file_finding_dropped(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        state = os.path.join(root, "state.json")
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state)
        fpath = os.path.join(root, "f.json")
        write_findings(
            fpath, [{"file": "ghost.py", "line": 1, "severity": "fix", "title": "Missing", "detail": "No file"}]
        )
        rc, rec, _ = run_core("record", "--state", state, "--in", fpath)
        self.assertEqual(rc, 0)
        self.assertEqual(rec["dropped_missing_files"], ["ghost.py"])
        self.assertEqual(rec["next"]["action"], "done")

    def test_no_change_fix_pass_not_marked_fixed(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        state = os.path.join(root, "state.json")
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state)
        fpath = os.path.join(root, "f.json")
        write_findings(fpath, [{"file": "app.py", "line": 2, "severity": "fix", "title": "Wrong op", "detail": "+"}])
        run_core("record", "--state", state, "--in", fpath)
        rc, ver, _ = run_core("verify", "--state", state)
        self.assertEqual(rc, 0)
        self.assertFalse(ver["changed_since_review"])
        self.assertEqual(ver["next"]["reason"], "no_code_change")
        self.assertEqual(len(ver["next"]["fixed"]), 0)
        self.assertEqual(len(ver["next"]["open"]), 1)

    def test_self_committed_fix_counts_as_fix_against_base_commit(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        state = os.path.join(root, "state.json")
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state)
        fpath = os.path.join(root, "f.json")
        write_findings(fpath, [{"file": "app.py", "line": 2, "severity": "fix", "title": "Wrong op", "detail": "+"}])
        run_core("record", "--state", state, "--in", fpath)
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a + b  # committed fix\n")
        subprocess.run(["git", "-C", repo, "add", "app.py"], check=True)
        subprocess.run(["git", "-C", repo, "commit", "-q", "-m", "fix add"], check=True)
        rc, ver, _ = run_core("verify", "--state", state)
        self.assertEqual(rc, 0)
        self.assertTrue(ver["changed_since_review"])
        self.assertEqual(ver["next"]["action"], "review")
        self.assertEqual(ver["next"]["round"], 2)

    def test_resume_preserves_round_notes_and_unanswered_ask(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        state = os.path.join(root, "state.json")
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state, "--notes", "keep ints only")
        fpath = os.path.join(root, "f.json")
        write_findings(fpath, [{"file": "app.py", "line": 1, "severity": "ask", "title": "Floats?", "detail": "?"}])
        run_core("record", "--state", state, "--in", fpath)
        with open(state, encoding="utf-8") as handle:
            saved = json.load(handle)
        self.assertEqual(saved["round"], 1)
        self.assertEqual([item["status"] for item in saved["findings"]], ["ask"])
        self.assertEqual(saved["notes"], "keep ints only")

    def test_a_rejected_ask_can_be_overturned_by_accepting_it(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        state = os.path.join(root, "state.json")
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state)
        ask_item = {"file": "app.py", "line": 1, "severity": "ask", "title": "Floats?", "detail": "?"}
        fpath = os.path.join(root, "f.json")
        write_findings(fpath, [ask_item])
        _, rec, _ = run_core("record", "--state", state, "--in", fpath)
        ask_id = rec["next"]["asks"][0]["id"]
        _, ruled, _ = run_core("rule", "--state", state, "--id", ask_id, "--ruling", "reject", "--reason", "no")
        self.assertEqual(ruled["next"]["action"], "done")
        _, overturned, _ = run_core("rule", "--state", state, "--id", ask_id, "--ruling", "accept", "--reason", "ok")
        self.assertEqual(overturned["next"]["action"], "fix")
        self.assertEqual(overturned["next"]["fixes"][0]["id"], ask_id)

    def test_outside_scope_edit_reverted_and_deleted_untracked_restored(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        untracked = os.path.join(repo, "notes.tmp")
        write_text(untracked, "keep me\n")
        state = os.path.join(root, "state.json")
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state)
        fpath = os.path.join(root, "f.json")
        write_findings(fpath, [{"file": "app.py", "line": 2, "severity": "fix", "title": "Wrong op", "detail": "+"}])
        run_core("record", "--state", state, "--in", fpath)

        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a + b  # ok\n")
        write_text(os.path.join(repo, "other.py"), "VALUE = 999\n")
        os.remove(untracked)

        rc, ver, _ = run_core("verify", "--state", state)
        self.assertEqual(rc, 0)
        self.assertEqual(ver["reverted_outside_scope"], ["other.py"])
        self.assertEqual(ver["restored_untracked"], ["notes.tmp"])
        self.assertEqual(ver["next"]["reason"], "stray_files")
        with open(os.path.join(repo, "app.py"), encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "def add(a, b):\n    return a - b\n")
        with open(os.path.join(repo, "other.py"), encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "VALUE = 1\n")
        with open(untracked, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "keep me\n")

    def test_base_merged_during_run_is_not_put_back(self):
        root, repo = self.make_repo()

        def git(*args):
            subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True)

        git("switch", "-q", "-c", "lane")
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        git("commit", "-qam", "lane")
        git("switch", "-q", "-")
        write_text(os.path.join(repo, "other.py"), "VALUE = 2\n")
        git("commit", "-qam", "base")
        git("switch", "-q", "lane")
        state = os.path.join(root, "state.json")
        untracked = os.path.join(repo, "notes.tmp")
        write_text(untracked, "keep me\n")
        run_core("start", "--repo", repo, "--base", "HEAD~1", "--state", state)
        fpath = os.path.join(root, "f.json")
        write_findings(fpath, [{"file": "app.py", "line": 2, "severity": "fix", "title": "Wrong op", "detail": "+"}])
        run_core("record", "--state", state, "--in", fpath)
        git("merge", "-q", "--no-edit", "-")
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a + b\n")
        os.remove(untracked)

        _, ver, _ = run_core("verify", "--state", state)

        self.assertEqual(ver["next"]["reason"], stray_guard.HEAD_MOVED)
        self.assertEqual(ver["restored_untracked"], [])
        status = subprocess.run(["git", "-C", repo, "status", "--short"], capture_output=True, text=True, check=True)
        self.assertEqual(status.stdout, " M app.py\n")

    def test_protected_file_passed_by_shell_downgrades_fix_to_ask(self):
        root, repo = self.make_repo(extra_files={"CLAUDE.md": "# rules\n"})
        write_text(os.path.join(repo, "CLAUDE.md"), "# rules\nline 2\n")
        state = os.path.join(root, "state.json")
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state, "--protected-files", "CLAUDE.md")
        fpath = os.path.join(root, "f.json")
        write_findings(fpath, [{"file": "CLAUDE.md", "line": 2, "severity": "fix", "title": "Tweak", "detail": "edit"}])
        rc, rec, _ = run_core("record", "--state", state, "--in", fpath)
        self.assertEqual(rc, 0)
        self.assertEqual(rec["next"]["action"], "ask")
        self.assertEqual([ask["file"] for ask in rec["next"]["asks"]], ["CLAUDE.md"])
        self.assertNotIn("fixes", rec["next"])

    def test_fix_that_reverts_entire_change_stops_with_fix_removed_change(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        state = os.path.join(root, "state.json")
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state)
        fpath = os.path.join(root, "f.json")
        write_findings(fpath, [{"file": "app.py", "line": 2, "severity": "fix", "title": "Wrong op", "detail": "+"}])
        run_core("record", "--state", state, "--in", fpath)
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a + b\n")
        rc, ver, _ = run_core("verify", "--state", state)
        self.assertEqual(rc, 0)
        self.assertEqual(ver["next"]["action"], "done")
        self.assertEqual(ver["next"]["reason"], "fix_removed_change")

    def test_failing_check_blocks_done_then_a_passing_one_starts_round_two(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        state = os.path.join(root, "state.json")
        run_core(
            "start",
            "--repo",
            repo,
            "--base",
            "HEAD",
            "--state",
            state,
            "--check",
            "python3 -c 'import app; assert app.add(2, 3) == 5'",
        )
        f1 = os.path.join(root, "f1.json")
        write_findings(f1, [{"file": "app.py", "line": 2, "severity": "fix", "title": "Wrong op", "detail": "+"}])
        run_core("record", "--state", state, "--in", f1)

        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a * b\n")
        rc, bad_ver, _ = run_core("verify", "--state", state)
        self.assertEqual(rc, 1)
        self.assertEqual(bad_ver["next"]["action"], "fix_checks")

        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a + b  # ok\n")
        rc, good_ver, _ = run_core("verify", "--state", state)
        self.assertEqual(rc, 0)
        self.assertEqual(good_ver["next"]["action"], "review")
        self.assertEqual(good_ver["next"]["round"], 2)

    def test_check_the_fixer_cannot_pass_stops_with_the_check_named(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        state = os.path.join(root, "state.json")
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state, "--check", "exit 3")
        f1 = os.path.join(root, "f1.json")
        write_findings(f1, [{"file": "app.py", "line": 2, "severity": "fix", "title": "Wrong op", "detail": "+"}])
        run_core("record", "--state", state, "--in", f1)

        actions = []
        for attempt in range(6):
            write_text(os.path.join(repo, "app.py"), f"def add(a, b):\n    return a + b  # try {attempt}\n")
            _, ver, _ = run_core("verify", "--state", state)
            actions.append(ver["next"]["action"])
            if ver["next"]["action"] == "done":
                break

        self.assertEqual(actions[-1], "done")
        self.assertLess(len(actions), 6)
        self.assertEqual(ver["next"]["reason"], "check_still_failing")
        self.assertEqual(ver["next"]["failed_check"]["cmd"], "exit 3")

    def test_wide_check_output_reaches_the_fixer_and_a_stopped_run_keeps_its_fixes(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        state = os.path.join(root, "state.json")
        check = "echo src/failing_file.ts; python3 -c \"print('x' * 3000)\"; exit 1"
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state, "--check", check)
        f1 = os.path.join(root, "f1.json")
        write_findings(f1, [{"file": "app.py", "line": 2, "severity": "fix", "title": "Wrong op", "detail": "+"}])
        run_core("record", "--state", state, "--in", f1)
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a + b\n")

        _, ver, _ = run_core("verify", "--state", state)
        self.assertEqual(ver["next"]["action"], "fix_checks")
        self.assertNotIn("src/failing_file.ts", ver["next"]["check"]["tail"])
        self.assertIn("src/failing_file.ts", Path(ver["next"]["check"]["log"]).read_text())
        while ver["next"]["action"] != "done":
            _, ver, _ = run_core("verify", "--state", state)

        self.assertEqual(ver["next"]["reason"], "check_still_failing")
        self.assertEqual(ver["next"]["open"], [])
        self.assertEqual([item["title"] for item in ver["next"]["fixed"]], ["Wrong op"])

    def test_a_check_stop_with_no_edit_leaves_the_finding_open(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        state = os.path.join(root, "state.json")
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state, "--check", "exit 3")
        f1 = os.path.join(root, "f1.json")
        write_findings(f1, [{"file": "app.py", "line": 2, "severity": "fix", "title": "Wrong op", "detail": "+"}])
        run_core("record", "--state", state, "--in", f1)

        _, ver, _ = run_core("verify", "--state", state)
        while ver["next"]["action"] != "done":
            _, ver, _ = run_core("verify", "--state", state)

        self.assertEqual(ver["next"]["reason"], "check_still_failing")
        self.assertEqual([item["title"] for item in ver["next"]["open"]], ["Wrong op"])
        self.assertEqual(ver["next"]["fixed"], [])

    def test_a_check_stop_reports_a_skipped_finding_as_skipped(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        state = os.path.join(root, "state.json")
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state, "--check", "exit 3")
        f1 = os.path.join(root, "f1.json")
        write_findings(f1, [
            {"file": "app.py", "line": 2, "severity": "fix", "title": "Wrong op", "detail": "+"},
            {"file": "app.py", "line": 1, "severity": "fix", "title": "No types", "detail": "?"},
        ])
        _, rec, _ = run_core("record", "--state", state, "--in", f1)
        ids = {item["title"]: item["id"] for item in rec["next"]["fixes"]}
        skips = os.path.join(root, "skipped.json")
        write_text(skips, json.dumps({"skipped": {ids["No types"]: "SKIPPED 2: false positive"}}))
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a + b  # ok\n")

        _, ver, _ = run_core("verify", "--state", state, "--skipped", skips)
        while ver["next"]["action"] != "done":
            _, ver, _ = run_core("verify", "--state", state)

        self.assertEqual(ver["next"]["reason"], "check_still_failing")
        self.assertEqual([item["title"] for item in ver["next"]["fixed"]], ["Wrong op"])
        self.assertEqual([item["title"] for item in ver["next"]["skipped"]], ["No types"])

    def test_fix_pass_test_file_for_its_finding_is_kept_and_joins_the_scope(self):
        root, repo = self.make_repo({"tests/test_app.py": "def test_add():\n    pass\n"})
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        state = os.path.join(root, "state.json")
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state, "--check", "true")
        fpath = os.path.join(root, "f.json")
        write_findings(fpath, [{"file": "app.py", "line": 2, "severity": "fix", "title": "Wrong op", "detail": "+"}])
        run_core("record", "--state", state, "--in", fpath)

        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a + b\n")
        write_text(os.path.join(repo, "tests/test_new.py"), "def test_sum():\n    pass\n")
        grown = "def test_add():\n    pass\n\n\ndef test_more():\n    pass\n"
        write_text(os.path.join(repo, "tests/test_app.py"), grown)

        _, ver, _ = run_core("verify", "--state", state)

        self.assertNotEqual(ver["next"].get("reason"), "stray_files")
        self.assertEqual(ver["reverted_outside_scope"], [])
        self.assertEqual(ver["kept_grown_files"], ["tests/test_app.py", "tests/test_new.py"])
        self.assertTrue(os.path.exists(os.path.join(repo, "tests/test_new.py")))
        with open(state, encoding="utf-8") as handle:
            scope = json.load(handle)["scope_files"]
        self.assertIn("tests/test_new.py", scope)
        self.assertIn("tests/test_app.py", scope)

    def test_fix_pass_that_deletes_lines_of_an_existing_test_file_is_put_back(self):
        original = "def test_add():\n    assert add(1, 1) == 2\n"
        root, repo = self.make_repo({"tests/test_app.py": original})
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        state = os.path.join(root, "state.json")
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state, "--check", "true")
        fpath = os.path.join(root, "f.json")
        write_findings(fpath, [{"file": "app.py", "line": 2, "severity": "fix", "title": "Wrong op", "detail": "+"}])
        run_core("record", "--state", state, "--in", fpath)

        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a + b\n")
        write_text(os.path.join(repo, "tests/test_app.py"), "def test_add():\n    pass\n")

        _, ver, _ = run_core("verify", "--state", state)

        self.assertEqual(ver["reverted_outside_scope"], ["tests/test_app.py"])
        with open(os.path.join(repo, "tests/test_app.py"), encoding="utf-8") as handle:
            self.assertEqual(handle.read(), original)
        with open(state, encoding="utf-8") as handle:
            scope = json.load(handle)["scope_files"]
        self.assertNotIn("tests/test_app.py", scope)

    def test_fix_pass_that_deletes_an_empty_test_file_has_it_put_back(self):
        root, repo = self.make_repo({"tests/__init__.py": ""})
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        state = os.path.join(root, "state.json")
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state, "--check", "true")
        fpath = os.path.join(root, "f.json")
        write_findings(fpath, [{"file": "app.py", "line": 2, "severity": "fix", "title": "Wrong op", "detail": "+"}])
        run_core("record", "--state", state, "--in", fpath)

        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a + b\n")
        os.remove(os.path.join(repo, "tests/__init__.py"))

        _, ver, _ = run_core("verify", "--state", state)

        self.assertEqual(ver["reverted_outside_scope"], ["tests/__init__.py"])
        self.assertTrue(os.path.exists(os.path.join(repo, "tests/__init__.py")))

    def test_put_back_stray_takes_the_in_scope_edits_that_call_it_along(self):
        root, repo = self.make_repo()
        broken = "def add(a, b):\n    return a - b\n"
        write_text(os.path.join(repo, "app.py"), broken)
        state = os.path.join(root, "state.json")
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state, "--check", IMPORTS_APP)
        fpath = os.path.join(root, "f.json")
        write_findings(fpath, [{"file": "app.py", "line": 2, "severity": "fix", "title": "Wrong op", "detail": "+"}])
        run_core("record", "--state", state, "--in", fpath)

        write_text(os.path.join(repo, "app.py"), "from other import plus\n\ndef add(a, b):\n    return plus(a, b)\n")
        write_text(os.path.join(repo, "other.py"), "def plus(a, b):\n    return a + b\n")
        write_text(os.path.join(repo, "moved.py"), "def plus(a, b):\n    return a + b\n")

        _, ver, _ = run_core("verify", "--state", state)

        self.assertEqual(ver["next"]["reason"], "stray_files")
        self.assertEqual(ver["reverted_outside_scope"], ["other.py"])
        with open(os.path.join(repo, "app.py"), encoding="utf-8") as handle:
            self.assertEqual(handle.read(), broken)
        self.assertFalse(os.path.exists(os.path.join(repo, "moved.py")))
        self.assertEqual([item["status"] for item in ver["next"]["open"]], ["fix"])
        self.assertEqual(ver["put_back_pass"], ["app.py", "moved.py", "other.py"])
        with open(f"{state}.round1-put-back.diff", encoding="utf-8") as handle:
            undone = handle.read()
        self.assertIn("b/app.py", undone)
        self.assertIn("b/other.py", undone)

    def test_stray_put_back_keeps_the_in_scope_fix_when_the_check_passes_without_it(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        state = os.path.join(root, "state.json")
        check = f"{sys.executable} -B -c 'import app; assert app.add(1, 1) == 2'"
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state, "--check", check)
        fpath = os.path.join(root, "f.json")
        write_findings(fpath, [{"file": "app.py", "line": 2, "severity": "fix", "title": "Wrong op", "detail": "+"}])
        run_core("record", "--state", state, "--in", fpath)

        fixed = "def add(a, b):\n    return b + a\n"
        write_text(os.path.join(repo, "app.py"), fixed)
        write_text(os.path.join(repo, "other.py"), "VALUE: int = 1\n")

        rc, ver, _ = run_core("verify", "--state", state)

        self.assertEqual(rc, 0)
        self.assertEqual(ver["reverted_outside_scope"], ["other.py"])
        self.assertEqual(ver["next"]["action"], "review")
        with open(os.path.join(repo, "app.py"), encoding="utf-8") as handle:
            self.assertEqual(handle.read(), fixed)
        with open(os.path.join(repo, "other.py"), encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "VALUE = 1\n")
        with open(ver["stray_put_back_diff"], encoding="utf-8") as handle:
            self.assertIn("+VALUE: int = 1", handle.read())

    def test_stray_put_back_takes_the_whole_pass_when_the_full_check_was_skipped(self):
        root, repo = self.make_repo()
        broken = "def add(a, b):\n    return a - b\n"
        write_text(os.path.join(repo, "app.py"), broken)
        check_script = os.path.join(root, "skipped_check.py")
        write_text(
            check_script,
            "import sys\n"
            f"sys.path.insert(0, {str(LIB_DIR)!r})\n"
            "import full_check_receipt\n"
            "repo = sys.argv[1]\n"
            "run_id = full_check_receipt.write_started_row(repo, 'make test', 'make test')\n"
            "tree = full_check_receipt.current_tree(repo)\n"
            "full_check_receipt.write_finished_row(repo, run_id, 'not run', 0, False, False, True, tree, '',"
            " skipped=True)\n",
        )
        state = os.path.join(root, "state.json")
        check = f"{sys.executable} -B {check_script} {repo}"
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state, "--check", check)
        fpath = os.path.join(root, "f.json")
        write_findings(fpath, [{"file": "app.py", "line": 2, "severity": "fix", "title": "Wrong op", "detail": "+"}])
        run_core("record", "--state", state, "--in", fpath)

        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a + b\n")
        write_text(os.path.join(repo, "other.py"), "VALUE: int = 1\n")

        _, ver, _ = run_core("verify", "--state", state)

        self.assertEqual(ver["next"]["reason"], "stray_files")
        with open(os.path.join(repo, "app.py"), encoding="utf-8") as handle:
            self.assertEqual(handle.read(), broken)

    def verify_stray_pass_under_full_check(self, runs_tests):
        """Verifies a fix of app.py with a stray edit of other.py, under a check that writes the receipt of a passing
        full check whose one step has `runs_tests`."""
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        check_script = os.path.join(root, "passing_check.py")
        write_text(
            check_script,
            "import sys\n"
            f"sys.path.insert(0, {str(LIB_DIR)!r})\n"
            "import full_check_receipt\n"
            "repo = sys.argv[1]\n"
            "run_id = full_check_receipt.write_started_row(repo, 'make check', 'make check')\n"
            f"full_check_receipt.write_step_row(repo, run_id, 0, 'make check', {runs_tests}, 'whole')\n"
            "tree = full_check_receipt.current_tree(repo)\n"
            "full_check_receipt.write_finished_row(repo, run_id, 'passed', 0, False, False, True, tree, '')\n",
        )
        state = os.path.join(root, "state.json")
        check = f"{sys.executable} -B {check_script} {repo}"
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state, "--check", check)
        fpath = os.path.join(root, "f.json")
        write_findings(fpath, [{"file": "app.py", "line": 2, "severity": "fix", "title": "Wrong op", "detail": "+"}])
        run_core("record", "--state", state, "--in", fpath)

        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a + b  # fix\n")
        write_text(os.path.join(repo, "other.py"), "VALUE: int = 1\n")

        _, ver, _ = run_core("verify", "--state", state)
        return repo, ver

    def test_stray_put_back_keeps_the_fix_when_the_full_check_ran_tests(self):
        repo, _ver = self.verify_stray_pass_under_full_check(runs_tests=True)

        self.assertEqual(Path(repo, "app.py").read_text(), "def add(a, b):\n    return a + b  # fix\n")
        self.assertEqual(Path(repo, "other.py").read_text(), "VALUE = 1\n")

    def test_stray_put_back_takes_the_whole_pass_when_the_full_check_ran_no_test(self):
        repo, ver = self.verify_stray_pass_under_full_check(runs_tests=False)

        self.assertEqual(ver["next"]["reason"], "stray_files")
        self.assertEqual(Path(repo, "app.py").read_text(), "def add(a, b):\n    return a - b\n")

    def test_fix_pass_that_removes_a_transaction_is_put_back_and_stops(self):
        root, repo = self.make_repo()
        guarded = (
            "from django.db import transaction\n\nfrom ledger import write_entry\n\n\n"
            "def save_order(order):\n    with transaction.atomic():\n        write_entry(order)\n"
        )
        write_text(os.path.join(repo, "app.py"), guarded)
        state = os.path.join(root, "state.json")
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state, "--check", "true")
        fpath = os.path.join(root, "f.json")
        finding = {"file": "app.py", "line": 7, "severity": "fix", "title": "[smell] transaction.atomic() is redundant",
                   "detail": "It wraps a single INSERT."}
        write_findings(fpath, [finding])
        run_core("record", "--state", state, "--in", fpath)

        unguarded = "from ledger import write_entry\n\n\ndef save_order(order):\n    write_entry(order)\n"
        write_text(os.path.join(repo, "app.py"), unguarded)

        _, ver, _ = run_core("verify", "--state", state)

        self.assertEqual(ver["next"]["reason"], "fix_removed_guard")
        with open(os.path.join(repo, "app.py"), encoding="utf-8") as handle:
            self.assertEqual(handle.read(), guarded)
        self.assertEqual([item["status"] for item in ver["next"]["open"]], ["fix"])

    def test_removed_guard_beside_a_stray_puts_back_the_whole_pass_without_running_the_check(self):
        root, repo = self.make_repo()
        guarded = "def save(order):\n    with transaction.atomic():\n        put(order)\n"
        write_text(os.path.join(repo, "app.py"), guarded)
        state = os.path.join(root, "state.json")
        check_marker = os.path.join(root, "check-ran")
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state, "--check", f"touch {check_marker}")
        fpath = os.path.join(root, "f.json")
        write_findings(fpath, [{"file": "app.py", "line": 2, "severity": "fix", "title": "Redundant", "detail": "x"}])
        run_core("record", "--state", state, "--in", fpath)

        write_text(os.path.join(repo, "app.py"), "def save(order):\n    put(order)\n")
        write_text(os.path.join(repo, "other.py"), "VALUE: int = 1\n")

        _, ver, _ = run_core("verify", "--state", state)

        self.assertEqual(ver["next"]["reason"], "fix_removed_guard")
        self.assertFalse(os.path.exists(check_marker))
        with open(f"{state}.round1-put-back.diff", encoding="utf-8") as handle:
            self.assertIn("+VALUE: int = 1", handle.read())

    def test_guard_moved_into_a_stray_file_puts_back_the_whole_pass(self):
        root, repo = self.make_repo()
        guarded = "def save(order):\n    with transaction.atomic():\n        put(order)\n"
        write_text(os.path.join(repo, "app.py"), guarded)
        state = os.path.join(root, "state.json")
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state, "--check", "true")
        fpath = os.path.join(root, "f.json")
        write_findings(fpath, [{"file": "app.py", "line": 2, "severity": "fix", "title": "Move it", "detail": "x"}])
        run_core("record", "--state", state, "--in", fpath)

        write_text(os.path.join(repo, "app.py"), "def save(order):\n    put(order)\n")
        write_text(os.path.join(repo, "other.py"), guarded)

        _, ver, _ = run_core("verify", "--state", state)

        self.assertEqual(ver["next"]["reason"], "fix_removed_guard")
        self.assertIsNone(ver["check"])
        self.assertEqual(Path(repo, "app.py").read_text(), guarded)

    def test_comment_naming_the_removed_transaction_does_not_pass_the_gate(self):
        root, repo = self.make_repo()
        guarded = "def save(order):\n    with transaction.atomic():\n        put(order)\n"
        write_text(os.path.join(repo, "app.py"), guarded)
        state = os.path.join(root, "state.json")
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state, "--check", "true")
        fpath = os.path.join(root, "f.json")
        write_findings(fpath, [{"file": "app.py", "line": 2, "severity": "fix", "title": "Redundant", "detail": "x"}])
        run_core("record", "--state", state, "--in", fpath)

        write_text(os.path.join(repo, "app.py"), "def save(order):\n    # No atomic block is needed.\n    put(order)\n")

        _, ver, _ = run_core("verify", "--state", state)

        self.assertEqual(ver["next"]["reason"], "fix_removed_guard")

    def test_fix_pass_that_rewrites_a_transaction_passes_the_gate(self):
        root, repo = self.make_repo()
        guarded = "def save(order):\n    with transaction.atomic():\n        put(order)\n"
        write_text(os.path.join(repo, "app.py"), guarded)
        state = os.path.join(root, "state.json")
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state, "--check", "true")
        fpath = os.path.join(root, "f.json")
        write_findings(fpath, [{"file": "app.py", "line": 2, "severity": "fix", "title": "Wrong db", "detail": "x"}])
        run_core("record", "--state", state, "--in", fpath)

        rewritten = 'def save(order):\n    with transaction.atomic(using="ledger"):\n        put(order)\n'
        write_text(os.path.join(repo, "app.py"), rewritten)

        _, ver, _ = run_core("verify", "--state", state)

        self.assertNotEqual(ver["next"].get("reason"), "fix_removed_guard")
        with open(os.path.join(repo, "app.py"), encoding="utf-8") as handle:
            self.assertEqual(handle.read(), rewritten)

    def test_fix_pass_that_deletes_a_comment_naming_a_row_lock_passes_the_gate(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.ts"), "// select ... for update below\nexport const rows = load();\n")
        state = os.path.join(root, "state.json")
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state, "--check", "true")
        fpath = os.path.join(root, "f.json")
        write_findings(fpath, [{"file": "app.ts", "line": 1, "severity": "fix", "title": "Stale", "detail": "x"}])
        run_core("record", "--state", state, "--in", fpath)

        write_text(os.path.join(repo, "app.ts"), "export const rows = load();\n")

        _, ver, _ = run_core("verify", "--state", state)

        self.assertNotEqual(ver["next"].get("reason"), "fix_removed_guard")

    def test_sqlalchemy_row_lock_and_go_transaction_are_guard_words(self):
        for line in ("stmt = select(User).with_for_update()", "tx, err := db.BeginTx(ctx, nil)"):
            with self.subTest(line=line):
                self.assertTrue(stray_guard.guard_words(line))

    def test_put_back_pass_unstages_a_move_the_pass_staged(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        state = os.path.join(root, "state.json")
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state, "--check", "false")
        fpath = os.path.join(root, "f.json")
        write_findings(fpath, [{"file": "app.py", "line": 2, "severity": "fix", "title": "Wrong op", "detail": "+"}])
        run_core("record", "--state", state, "--in", fpath)

        subprocess.run(["git", "-C", repo, "mv", "other.py", "moved.py"], check=True)
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a + b\n")

        _, ver, _ = run_core("verify", "--state", state)

        self.assertEqual(ver["next"]["reason"], "stray_files")
        staged = subprocess.run(
            ["git", "-C", repo, "diff", "--cached", "--name-only"], capture_output=True, text=True, check=True
        )
        self.assertEqual(staged.stdout, "")
        self.assertTrue(os.path.exists(os.path.join(repo, "other.py")))
        self.assertFalse(os.path.exists(os.path.join(repo, "moved.py")))

    def test_round_one_fix_outside_the_diff_survives_round_two(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        state = os.path.join(root, "state.json")
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state)
        f1 = os.path.join(root, "f1.json")
        write_findings(f1, [{"file": "other.py", "line": 1, "severity": "fix", "title": "Bad value", "detail": "?"}])
        run_core("record", "--state", state, "--in", f1)
        write_text(os.path.join(repo, "other.py"), "VALUE = 2\n")
        _, ver1, _ = run_core("verify", "--state", state)
        self.assertEqual(ver1["next"]["action"], "review")

        f2 = os.path.join(root, "f2.json")
        write_findings(f2, [{"file": "app.py", "line": 2, "severity": "fix", "title": "Wrong op", "detail": "+"}])
        run_core("record", "--state", state, "--in", f2)
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a + b\n")
        _, ver2, _ = run_core("verify", "--state", state)

        self.assertNotEqual(ver2["next"].get("reason"), "stray_files")
        self.assertEqual(ver2["reverted_outside_scope"], [])
        with open(os.path.join(repo, "other.py"), encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "VALUE = 2\n")

    def test_check_that_cannot_run_stops_with_a_blocker_and_sends_no_fix_pass(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        check_script = os.path.join(root, "fake_check.py")
        write_text(
            check_script,
            "import sys\n"
            f"sys.path.insert(0, {str(LIB_DIR)!r})\n"
            "import full_check_receipt\n"
            "repo = sys.argv[1]\n"
            "run_id = full_check_receipt.write_started_row(repo, 'make test', 'make test')\n"
            "tree = full_check_receipt.current_tree(repo)\n"
            "full_check_receipt.write_finished_row(repo, run_id, 'setup fault (exit 1)', 1, False, False, False,"
            " tree, '')\n"
            "sys.exit(1)\n",
        )
        state = os.path.join(root, "state.json")
        check = f"python3 {check_script} {repo}"
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state, "--check", check)
        f1 = os.path.join(root, "f1.json")
        write_findings(f1, [{"file": "app.py", "line": 2, "severity": "fix", "title": "Wrong op", "detail": "+"}])
        run_core("record", "--state", state, "--in", f1)
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a + b  # fix\n")

        rc, ver, _ = run_core("verify", "--state", state)

        self.assertEqual(rc, 1)
        self.assertEqual(ver["next"]["action"], "done")
        self.assertEqual(ver["next"]["reason"], "check_setup_fault")
        self.assertIn("setup fault", ver["next"]["blocker"])

    def test_new_file_the_fix_creates_stays(self):
        root, repo = self.make_repo()
        new_file = os.path.join(repo, "feature.py")
        write_text(new_file, "def double(x):\n    return x + 1\n")
        state = os.path.join(root, "state.json")
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state)
        fpath = os.path.join(root, "f.json")
        write_findings(
            fpath, [{"file": "feature.py", "line": 2, "severity": "fix", "title": "Wrong op", "detail": "x * 2"}]
        )
        run_core("record", "--state", state, "--in", fpath)

        write_text(new_file, "from helpers import twice\n\ndef double(x):\n    return twice(x)\n")
        helper = os.path.join(repo, "helpers.py")
        write_text(helper, "def twice(x):\n    return x * 2\n")

        rc, ver, _ = run_core("verify", "--state", state)
        self.assertEqual(rc, 0)
        self.assertTrue(ver["changed_since_review"])
        self.assertEqual(ver["reverted_outside_scope"], [])
        self.assertTrue(os.path.exists(helper))
        self.assertEqual(ver["next"]["action"], "review")
        self.assertEqual(ver["next"]["round"], 2)

    def test_round_one_ask_does_not_hold_back_the_fixes(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        state = os.path.join(root, "state.json")
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state)
        fpath = os.path.join(root, "f.json")
        write_findings(
            fpath,
            [
                {"file": "app.py", "line": 2, "severity": "fix", "title": "Wrong op", "detail": "+"},
                {"file": "app.py", "line": 1, "severity": "ask", "title": "Floats?", "detail": "?"},
            ],
        )
        _, rec, _ = run_core("record", "--state", state, "--in", fpath)
        self.assertEqual(rec["next"]["action"], "fix")

        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a + b  # ok\n")
        _, ver, _ = run_core("verify", "--state", state)
        self.assertEqual(ver["next"]["action"], "review")
        self.assertEqual(ver["next"]["round"], 2)

    def capped_loop_with_open_ask(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        state = os.path.join(root, "state.json")
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state, "--max-rounds", "1")
        fpath = os.path.join(root, "f.json")
        write_findings(
            fpath,
            [
                {"file": "app.py", "line": 2, "severity": "fix", "title": "Wrong op", "detail": "+"},
                {"file": "app.py", "line": 1, "severity": "ask", "title": "Floats?", "detail": "?"},
            ],
        )
        run_core("record", "--state", state, "--in", fpath)
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a + b  # ok\n")
        _, ver, _ = run_core("verify", "--state", state)
        self.assertEqual(ver["next"]["action"], "ask")
        with open(state, encoding="utf-8") as handle:
            findings = json.load(handle)["findings"]
        ask_id = next(item["id"] for item in findings if item["title"] == "Floats?")
        return state, ask_id

    def test_reject_after_round_cap_keeps_the_cap_reason(self):
        state, ask_id = self.capped_loop_with_open_ask()
        _, ruled, _ = run_core("rule", "--state", state, "--id", ask_id, "--ruling", "reject", "--reason", "no")
        self.assertEqual(ruled["next"]["action"], "done")
        self.assertEqual(ruled["next"]["reason"], "max_rounds_reached")

    def test_accept_after_round_cap_applies_the_fix_and_keeps_the_cap_reason(self):
        state, ask_id = self.capped_loop_with_open_ask()
        _, ruled, _ = run_core("rule", "--state", state, "--id", ask_id, "--ruling", "accept", "--reason", "yes")
        self.assertEqual(ruled["next"]["action"], "fix")
        self.assertEqual(ruled["next"]["fixes"][0]["id"], ask_id)
        with open(state, encoding="utf-8") as handle:
            repo = json.load(handle)["repo"]
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a + b  # floats ok\n")
        _, ver, _ = run_core("verify", "--state", state)
        self.assertEqual(ver["next"]["action"], "done")
        self.assertEqual(ver["next"]["reason"], "max_rounds_reached")

    def test_accept_after_a_non_cap_stop_does_not_reopen_a_fix_pass(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        state = os.path.join(root, "state.json")
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state, "--check", "false")
        fpath = os.path.join(root, "f.json")
        write_findings(
            fpath,
            [
                {"file": "app.py", "line": 2, "severity": "fix", "title": "Wrong op", "detail": "+"},
                {"file": "app.py", "line": 1, "severity": "ask", "title": "Floats?", "detail": "?"},
            ],
        )
        run_core("record", "--state", state, "--in", fpath)
        for attempt in range(3):
            write_text(os.path.join(repo, "app.py"), f"def add(a, b):\n    return a - b  # try {attempt}\n")
            _, ver, _ = run_core("verify", "--state", state)
        self.assertEqual(ver["next"]["action"], "ask")
        with open(state, encoding="utf-8") as handle:
            findings = json.load(handle)["findings"]
        ask_id = next(item["id"] for item in findings if item["title"] == "Floats?")
        _, ruled, _ = run_core("rule", "--state", state, "--id", ask_id, "--ruling", "accept", "--reason", "yes")
        self.assertEqual(ruled["next"]["action"], "done")
        self.assertEqual(ruled["next"]["reason"], "check_still_failing")

    def test_skipped_accepted_ask_after_the_cap_still_ends_max_rounds_reached(self):
        state, ask_id = self.capped_loop_with_open_ask()
        run_core("rule", "--state", state, "--id", ask_id, "--ruling", "accept", "--reason", "yes")
        skips = os.path.join(os.path.dirname(state), "skips.json")
        write_text(skips, json.dumps({"skipped": {ask_id: "SKIPPED: not needed"}}))
        _, ver, _ = run_core("verify", "--state", state, "--skipped", skips)
        self.assertEqual(ver["next"]["action"], "done")
        self.assertEqual(ver["next"]["reason"], "max_rounds_reached")

    def record_two_fixes(self, check=None):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        state = os.path.join(root, "state.json")
        args = ["start", "--repo", repo, "--base", "HEAD", "--state", state]
        if check:
            args += ["--check", check]
        run_core(*args)
        fpath = os.path.join(root, "f.json")
        write_findings(
            fpath,
            [
                {"file": "app.py", "line": 2, "severity": "fix", "title": "Wrong op", "detail": "+"},
                {"file": "app.py", "line": 1, "severity": "fix", "title": "Name", "detail": "rename"},
            ],
        )
        run_core("record", "--state", state, "--in", fpath)
        with open(state, encoding="utf-8") as handle:
            ids = {item["title"]: item["id"] for item in json.load(handle)["findings"]}
        return root, repo, state, ids

    def finding_by_title(self, state, title):
        with open(state, encoding="utf-8") as handle:
            return next(item for item in json.load(handle)["findings"] if item["title"] == title)

    def test_skip_survives_a_failing_check_then_passing_verify(self):
        root, repo, state, ids = self.record_two_fixes(check="python3 -c 'import app; assert app.add(2, 3) == 5'")
        skips = os.path.join(root, "skips.json")
        write_text(skips, json.dumps({"skipped": {ids["Name"]: "SKIPPED: keep name"}}))
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a * b\n")
        rc, _, _ = run_core("verify", "--state", state, "--skipped", skips)
        self.assertEqual(rc, 1)
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a + b  # ok\n")
        rc, _, _ = run_core("verify", "--state", state)
        self.assertEqual(rc, 0)
        skipped = self.finding_by_title(state, "Name")
        self.assertEqual(skipped["status"], "skipped")
        self.assertEqual(skipped["skip_reason"], "SKIPPED: keep name")
        self.assertEqual(self.finding_by_title(state, "Wrong op")["status"], "fixed")

    def test_skip_reason_kept_when_the_coder_changes_nothing(self):
        root, _, state, ids = self.record_two_fixes()
        skips = os.path.join(root, "skips.json")
        write_text(skips, json.dumps({"skipped": {ids["Name"]: "SKIPPED: keep name"}}))
        _, ver, _ = run_core("verify", "--state", state, "--skipped", skips)
        self.assertEqual(ver["next"]["reason"], "no_code_change")
        skipped = self.finding_by_title(state, "Name")
        self.assertEqual(skipped["status"], "skipped")
        self.assertEqual(skipped["skip_reason"], "SKIPPED: keep name")
        self.assertEqual(self.finding_by_title(state, "Wrong op")["status"], "fix")

    def start_reviewers(self, root, repo):
        state = os.path.join(root, "state.json")
        _, out, _ = run_core("start", "--repo", repo, "--base", "HEAD", "--state", state)
        return out["next"]["reviewers"]

    def test_phase_scope_runs_the_test_reviewer_alone(self):
        summary = {"files": ["app.py", "tests/test_app.py"], "added_lines": 1, "new_files": []}
        reviewers = review_core.select_reviewers(summary, round_num=1, scope=review_row_vocab.SCOPE_PHASE)
        self.assertEqual(reviewers, ["test-reviewer"])

    def test_later_round_keeps_the_docs_reviewer(self):
        summary = {"files": ["app.py"], "added_lines": 1, "new_files": []}
        reviewers = review_core.select_reviewers(summary, round_num=2)
        self.assertEqual(reviewers, ["code-reviewer", "docs-reviewer"])

    def test_small_change_goes_to_the_code_reviewer_alone(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        self.assertEqual(self.start_reviewers(root, repo), ["code-reviewer", "docs-reviewer"])

    def test_multi_file_change_of_enough_lines_splits_into_two_backend_lens_reviewers(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a + b\n" + "# note\n" * 6)
        write_text(os.path.join(repo, "other.py"), "VALUE = 1\n" + "# note\n" * 6)
        self.assertEqual(
            self.start_reviewers(root, repo),
            ["code-reviewer@backend-state", "code-reviewer@backend-inputs", "docs-reviewer"],
        )

    def test_multi_file_change_with_a_ui_file_splits_into_two_ui_lens_reviewers(self):
        committed = {"src/App.tsx": "export const A = 1;\n", "src/Button.tsx": "export const B = 2;\n", "README.md": ""}
        root, repo = self.make_repo(committed)
        write_text(os.path.join(repo, "src", "App.tsx"), "export const A = 1;\n" + "// note\n" * 6)
        write_text(os.path.join(repo, "src", "Button.tsx"), "export const B = 2;\n" + "// note\n" * 6)
        write_text(os.path.join(repo, "README.md"), "# Notes\n")
        self.assertEqual(
            self.start_reviewers(root, repo), ["code-reviewer@ui-state", "code-reviewer@ui-inputs", "docs-reviewer"]
        )

    def test_mixed_ui_and_backend_change_gives_each_file_its_own_kind_lens(self):
        root, repo = self.make_repo({"src/App.tsx": "export const A = 1;\n"})
        write_text(os.path.join(repo, "src", "App.tsx"), "export const A = 1;\n" + "// note\n" * 6)
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a + b\n" + "# note\n" * 6)
        state = os.path.join(root, "state.json")
        _, out, _ = run_core("start", "--repo", repo, "--base", "HEAD", "--state", state)
        lenses = out["next"]["lenses"]
        self.assertEqual(sorted(lenses), ["code-reviewer@mixed-inputs", "code-reviewer@mixed-state"])
        state_lens = lenses["code-reviewer@mixed-state"]
        self.assertIn(f"On src/App.tsx: {review_loop_plan.LENS_A}", state_lens)
        self.assertIn(f"On every other file: {review_loop_plan.BACKEND_LENS_A}", state_lens)
        inputs_lens = lenses["code-reviewer@mixed-inputs"]
        self.assertIn(f"On src/App.tsx: {review_loop_plan.LENS_B}", inputs_lens)
        self.assertIn(f"On every other file: {review_loop_plan.BACKEND_LENS_B}", inputs_lens)

    def test_mostly_ui_mixed_change_names_the_backend_file_with_the_backend_lens(self):
        committed = {"src/App.tsx": "export const A = 1;\n", "src/Button.tsx": "export const B = 2;\n"}
        root, repo = self.make_repo(committed)
        write_text(os.path.join(repo, "src", "App.tsx"), "export const A = 1;\n" + "// note\n" * 6)
        write_text(os.path.join(repo, "src", "Button.tsx"), "export const B = 2;\n" + "// note\n" * 6)
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a + b\n" + "# note\n" * 6)
        state = os.path.join(root, "state.json")
        _, out, _ = run_core("start", "--repo", repo, "--base", "HEAD", "--state", state)
        lenses = out["next"]["lenses"]
        state_lens = lenses["code-reviewer@mixed-state"]
        self.assertIn(f"On app.py: {review_loop_plan.BACKEND_LENS_A}", state_lens)
        self.assertIn(f"On every other file: {review_loop_plan.LENS_A}", state_lens)
        inputs_lens = lenses["code-reviewer@mixed-inputs"]
        self.assertIn(f"On app.py: {review_loop_plan.BACKEND_LENS_B}", inputs_lens)
        self.assertIn(f"On every other file: {review_loop_plan.LENS_B}", inputs_lens)
        for ui_path in committed:
            self.assertNotIn(ui_path, state_lens + inputs_lens)

    def test_changed_test_file_adds_the_test_reviewer(self):
        root, repo = self.make_repo({"tests/test_app.py": "def test_add():\n    pass\n"})
        write_text(os.path.join(repo, "tests", "test_app.py"), "def test_add():\n    assert True\n")
        self.assertEqual(self.start_reviewers(root, repo), ["code-reviewer", "docs-reviewer", "test-reviewer"])

    def test_change_of_forty_added_lines_adds_the_smell_reviewer(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a + b\n" + "# note\n" * 40)
        self.assertEqual(self.start_reviewers(root, repo), ["code-reviewer", "docs-reviewer", "smell-reviewer"])

    def test_new_file_adds_the_smell_reviewer_whatever_its_size(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "fresh.py"), "VALUE = 2\n")
        self.assertEqual(self.start_reviewers(root, repo), ["code-reviewer", "docs-reviewer", "smell-reviewer"])

    def test_renamed_file_reads_as_the_plain_new_path_in_the_diff_summary(self):
        root, repo = self.make_repo()
        subprocess.run(["git", "-C", repo, "mv", "other.py", "renamed.py"], check=True)
        state = os.path.join(root, "state.json")
        _, out, _ = run_core("start", "--repo", repo, "--base", "HEAD", "--state", state)
        self.assertIn("renamed.py", out["diff"]["files"])
        self.assertIn("other.py", out["diff"]["files"])
        self.assertNotIn("other.py => renamed.py", out["diff"]["files"])



class ReviewerBriefPlanPathTest(unittest.TestCase):
    def test_an_absolute_plan_path_briefs_the_same_as_its_repo_relative_form(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        repo = os.path.join(tmp.name, "repo")
        plan_dir = os.path.join(repo, "docs", "plans", "p1")
        write_text(os.path.join(plan_dir, "spec.md"), "# Spec\n\n## Phase 1: Build\n\nDo it.\n")
        write_text(os.path.join(plan_dir, "03-decisions.md"), "# Decisions\n")
        write_text(os.path.join(plan_dir, "acceptance-criteria.md"), "# AC\n")
        relative = "docs/plans/p1/spec.md"
        absolute = os.path.join(plan_dir, "spec.md")
        header = {"phase": "1"}
        self.assertEqual(
            review_loop_plan.reviewer_brief({**header, "plan": relative}, "HANDOFF", repo),
            review_loop_plan.reviewer_brief({**header, "plan": absolute}, "HANDOFF", repo))
        self.assertEqual(
            review_loop_plan.fix_plan_lines(repo, relative, "1"),
            review_loop_plan.fix_plan_lines(repo, absolute, "1"))

if __name__ == "__main__":
    unittest.main()
