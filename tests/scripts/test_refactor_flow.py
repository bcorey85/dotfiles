import importlib.machinery
import importlib.util
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import fake_jscpd
import row_files
import toolkit_paths

SCRIPT = pathlib.Path(
    os.environ.get("REFACTOR_FLOW_PATH")
    or toolkit_paths.CLAUDE_DIR / "skills" / "refactor" / "scripts" / "refactor_flow.py"
)
REAL_CLAUDE_DIR = os.environ.get("REFACTOR_CLAUDE_DIR") or str(toolkit_paths.CLAUDE_DIR)
REAL_SCRIPTS_DIR = pathlib.Path(REAL_CLAUDE_DIR) / "scripts"
BRANCH_BASE = os.environ.get("BRANCH_BASE_SCRIPT") or str(REAL_SCRIPTS_DIR / "tools" / "branch-base")
LOG_REVIEW_FINDING = pathlib.Path(REAL_CLAUDE_DIR) / "skills" / "review" / "log-review-finding"

GIT_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com",
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_CONFIG_SYSTEM": "/dev/null",
}

# The duplicate a real jscpd 5.4.3 JSON report holds for src/a.js and "src/sub dir/b copy.js": names are
# relative to the target, and one name has a space.
JSCPD_REAL = [fake_jscpd.duplicate(("a.js", 1, 48), ("sub dir/b copy.js", 1, 48), "javascript")]


def load_script_module():
    loader = importlib.machinery.SourceFileLoader("refactor_flow_under_test", str(SCRIPT))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


class RefactorFlowTest(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.temp_root = pathlib.Path(temp_dir.name)
        self.home = self.temp_root / "home"
        self.row_env = row_files.install(self.temp_root)
        self.escapes = pathlib.Path(self.row_env["REVIEW_ESCAPES_FILE"])
        (self.home / ".claude").mkdir(parents=True)
        self.repo = self.make_repo("myrepo")

    def make_repo(self, name):
        repo = self.temp_root / name
        repo.mkdir()
        self.git("init", "-q", "-b", "main", cwd=repo)
        (repo / "README.md").write_text("hello\n")
        self.git("add", "-A", cwd=repo)
        self.git("commit", "-q", "-m", "init", cwd=repo)
        return repo

    def git(self, *args, cwd=None):
        env = {**os.environ, **GIT_ENV}
        return subprocess.run(
            ["git", *args], cwd=cwd or self.repo, env=env, check=True, capture_output=True, text=True
        ).stdout

    def write(self, rel, body):
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)

    def write_bytes(self, rel, body):
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)

    def commit_all(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def branch_with(self, files):
        self.git("checkout", "-q", "-b", "feature")
        for rel, body in files.items():
            self.write(rel, body)
        self.commit_all("work")

    def flow(self, *args, extra_env=None, cwd=None):
        env = {
            **os.environ,
            **GIT_ENV,
            "HOME": str(self.home),
            "CLAUDE_TOOLKIT_TELEMETRY": "1",
            "REFACTOR_CLAUDE_DIR": REAL_CLAUDE_DIR,
            "BRANCH_BASE_SCRIPT": BRANCH_BASE,
            "REVIEW_ESCAPES_FILE": str(self.escapes),
            # No test reaches the real jscpd (npx) unless it names a stub.
            "REFACTOR_JSCPD_CMD": "/nonexistent-jscpd",
            **self.row_env,
            **(extra_env or {}),
        }
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args], cwd=cwd or self.repo, env=env, capture_output=True, text=True
        )

    def last_line(self, done):
        return [line for line in done.stdout.splitlines() if line.strip()][-1]

    def run_row(self, done):
        """The one `Run row:` line a prep verb printed."""
        self.assertEqual(done.returncode, 0, done.stderr)
        rows = [line for line in done.stdout.splitlines() if line.startswith("Run row: ")]
        self.assertEqual(len(rows), 1, done.stdout)
        return rows[0]

    def diff_loc(self, done):
        return self.run_row(done).rsplit("diff_loc=", 1)[1]

    def growth_args(self, prep):
        """The --merge-base and --before-tree arguments of the growth check a simplify-prep run printed."""
        lines = [line for line in prep.stdout.splitlines() if line.startswith("Growth check")]
        self.assertEqual(len(lines), 1, prep.stdout)
        command = "python3 ~/.claude/skills/refactor/scripts/refactor_flow.py simplify-growth "
        self.assertTrue(lines[0].startswith(f"Growth check after the fixes: {command}"), lines[0])
        words = lines[0].split()
        merge_base = words[words.index("--merge-base") + 1]
        before_tree = words[words.index("--before-tree") + 1]
        return ["--merge-base", merge_base, "--before-tree", before_tree]

    # ------------------------------------------------------------ branch-prep
    def test_branch_prep_lists_files_sweep_and_prompt(self):
        self.branch_with({"a.py": "x = 1\n# TODO fix\n# if x:\nprint('hi')\n", "b.py": "y = 2\n"})
        done = self.flow("branch-prep")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("- a.py", done.stdout)
        self.assertIn("- b.py", done.stdout)
        self.assertIn("a.py:2 [marker] # TODO fix", done.stdout)
        self.assertIn("a.py:3 [commented-out code]", done.stdout)
        self.assertIn("a.py:4 [marker] print('hi')", done.stdout)
        merge_base = self.git("merge-base", "main", "HEAD").strip()
        self.assertIn(f"`git diff {merge_base}`", done.stdout)
        self.assertIn("cross-phase smells", done.stdout)
        self.assertEqual(self.last_line(done)[:5], "NEXT:")

    def test_branch_prep_hands_the_plan_structure_and_deviations_to_the_smell_reviewer(self):
        # The shape of real /code plans: Changes Required entries with **File**: lines, and a Plan Deviations
        # section that records a re-export the plan kept on purpose.
        plan = (
            "# Plan\n\n## Phase Status\n\n- [x] Phase 1: package\n\n## Phase 1: package\n\n"
            "### Changes Required:\n\n#### 1. Re-exports\n\n**File**: `pkg/__init__.py`\n\n"
            "Re-export `parse` and `render` from the package root.\n\n"
            "## Plan Deviations\n\n- 2026-10-30, Phase 1: keep the `render` re-export though one caller "
            "uses it. Owner: the user.\n"
        )
        self.branch_with({"pkg/__init__.py": "from .core import parse, render\n", "docs/plans/T-1-pkg/spec.md": plan})
        done = self.flow("branch-prep")
        self.assertEqual(done.returncode, 0, done.stderr)
        prompt = done.stdout.split("## smell-reviewer dispatch prompt", 1)[1].split("\nNEXT:", 1)[0]
        self.assertIn("## Plan-required structure (`docs/plans/T-1-pkg/spec.md`)", prompt)
        self.assertIn("- pkg/__init__.py", prompt)
        self.assertIn("keep the `render` re-export though one caller uses it", prompt)
        self.assertIn("`### Ask` with the `[plan-structure]` tag, never under `### Fix`", prompt)

    def test_branch_prep_without_a_plan_on_the_branch_prints_no_plan_section(self):
        self.branch_with({"a.py": "x = 1\n"})
        done = self.flow("branch-prep")
        self.assertNotIn("Plan-required structure", done.stdout)
        self.assertNotIn("[plan-structure]` tag", done.stdout)

    def test_branch_prep_says_plan_structure_not_read_when_plans_dir_is_git_ignored(self):
        self.branch_with({".gitignore": "docs/plans/\n", "a.py": "x = 1\n"})
        done = self.flow("branch-prep")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Plan structure was not read", done.stdout)

    def test_branch_prep_next_names_test_audit_and_the_nothing_found_case(self):
        self.branch_with({"a.py": "x = 1\n"})
        done = self.flow("branch-prep")
        next_text = self.last_line(done)
        self.assertIn("test audit", next_text)
        self.assertIn("Nothing found", next_text)
        self.assertNotIn("--input", next_text)

    def test_every_prep_run_row_is_accepted_by_the_writer(self):
        self.branch_with({"mod/a.py": "x = 1\n"})
        env = {
            **os.environ,
            **GIT_ENV,
            "HOME": str(self.home),
            "CLAUDE_TOOLKIT_TELEMETRY": "1",
            "REVIEW_ESCAPES_FILE": str(self.escapes),
            **self.row_env,
        }
        cases = (
            (("branch-prep",), "branch-exit", "smell-reviewer"),
            (("audit-prep", "mod", "--jscpd-timeout", "1"), "standalone", "smell-reviewer"),
            (("simplify-prep", "mod"), "standalone", "complexity-reviewer"),
        )
        for verb, scope, gate in cases:
            with self.subTest(verb=verb[0]):
                row = self.run_row(self.flow(*verb))
                self.assertTrue(row.startswith("Run row: ~/.claude/skills/review/log-review-finding "), row)
                row_pairs = row.split()[3:]
                self.assertIn(f"scope={scope}", row_pairs)
                self.assertIn(f"gate={gate}", row_pairs)
                command = [
                    "bash",
                    str(LOG_REVIEW_FINDING),
                    "--check",
                    *row_pairs,
                    "lane=code",
                    "n_findings=0",
                    "result=PASS",
                ]
                checked = subprocess.run(command, cwd=self.repo, env=env, capture_output=True, text=True)
                self.assertEqual(checked.returncode, 0, checked.stderr)

    def test_the_log_and_handoff_verbs_are_gone(self):
        for verb in ("log", "handoff"):
            with self.subTest(verb=verb):
                done = self.flow(verb, "--input", "x.json")
                self.assertEqual(done.returncode, 2, done.stderr)
                self.assertIn("invalid choice", done.stderr)

    def test_branch_prep_lists_the_changed_files_once_inside_the_prompt(self):
        self.branch_with({"a.py": "x = 1\n", "b.py": "y = 2\n"})
        done = self.flow("branch-prep")
        self.assertEqual(done.stdout.count("- a.py"), 1)
        self.assertIn("Changed files (2);", done.stdout)
        prompt = done.stdout.split("dispatch prompt", 1)[1]
        self.assertIn("- a.py", prompt)
        self.assertIn("- b.py", prompt)

    def pushed_feature_branch(self, files):
        origin = self.temp_root / "origin.git"
        self.git("init", "-q", "--bare", "-b", "main", str(origin), cwd=self.temp_root)
        self.git("remote", "add", "origin", str(origin))
        self.git("push", "-q", "-u", "origin", "main")
        self.git("remote", "set-head", "origin", "main")
        self.branch_with(files)
        self.git("push", "-q", "-u", "origin", "feature")

    def test_branch_prep_pushed_feature_branch_uses_the_default_branch_not_its_own_remote_copy(self):
        self.pushed_feature_branch({"a.py": "x = 1\n", "b.py": "y = 2\n"})
        done = self.flow("branch-prep")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("base `origin/main`", done.stdout)
        self.assertNotIn("diff is empty", done.stdout)
        self.assertIn("- a.py", done.stdout)
        self.assertIn("- b.py", done.stdout)
        named = self.flow("branch-prep", "--head", "feature")
        self.assertIn("base `origin/main`", named.stdout)
        self.assertIn("- b.py", named.stdout)

    def test_branch_prep_run_row_counts_the_whole_pushed_branch(self):
        self.pushed_feature_branch({"a.py": "x = 1\ny = 2\n"})
        done = self.flow("branch-prep")
        self.assertEqual(self.diff_loc(done), "2")

    def test_branch_prep_run_row_counts_added_and_deleted_lines_of_the_named_head(self):
        self.write("a.py", "a = 1\nb = 2\nc = 3\n")
        self.commit_all("base")
        self.branch_with({"a.py": "a = 1\nd = 4\n"})
        self.git("checkout", "-q", "main")
        done = self.flow("branch-prep", "--head", "feature")
        self.assertEqual(self.diff_loc(done), "3")

    def test_refactor_flow_is_at_most_1000_lines(self):
        self.assertLessEqual(len(SCRIPT.read_text().splitlines()), 1000)

    def test_branch_prep_with_no_base_passes_the_helper_stop_line_through(self):
        self.git("branch", "-m", "main", "work")
        self.git("checkout", "-q", "-b", "other")
        self.write("a.py", "x = 1\n")
        self.commit_all("work")
        done = self.flow("branch-prep")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("STOP: no base found for other", done.stdout)
        self.assertEqual(self.last_line(done)[:5], "STOP:")

    def track_origin(self):
        origin = self.temp_root / "own-origin.git"
        self.git("init", "-q", "--bare", "-b", "main", str(origin), cwd=self.temp_root)
        self.git("remote", "add", "origin", str(origin))
        self.git("push", "-q", "-u", "origin", "main")

    def test_branch_prep_on_a_tracking_default_branch_lists_the_unpushed_commits(self):
        self.track_origin()
        in_sync = self.flow("branch-prep")
        self.assertEqual(in_sync.returncode, 0, in_sync.stderr)
        self.assertIn("diff is empty", in_sync.stdout)
        self.assertEqual(self.last_line(in_sync)[:5], "STOP:")

        self.write("a.py", "x = 1\n")
        self.commit_all("unpushed")
        ahead = self.flow("branch-prep")
        self.assertIn("base `origin/main` from own-upstream", ahead.stdout)
        self.assertIn("- a.py", ahead.stdout)
        self.assertEqual(self.last_line(ahead)[:5], "NEXT:")

    def test_audit_prep_run_row_matches_the_target_literally_not_as_a_glob(self):
        self.write("mod/[ab].py", "a\nb\nc\n")
        self.write("mod/a.py", "1\n2\n3\n4\n5\n6\n7\n8\n9\n10\n")
        self.git("add", "-A")
        done = self.flow("audit-prep", "mod/[ab].py", "--jscpd-timeout", "1")
        self.assertEqual(self.diff_loc(done), "3")

    def test_simplify_prep_run_row_counts_the_lines_of_untracked_files(self):
        self.write("mod/b.py", "y = 1\nz = 2\n")
        done = self.flow("simplify-prep", "mod")
        self.assertEqual(self.diff_loc(done), "2")

    def test_audit_prep_run_row_ignores_diff_relative_config(self):
        config = self.temp_root / "gitconfig"
        config.write_text("[diff]\n\trelative = true\n")
        self.write("pkg/mod/a.py", "a\nb\nc\nd\n")
        self.write("top/b.py", "x\ny\n")
        self.git("add", "-A")
        done = self.flow(
            "audit-prep",
            "../top",
            "--jscpd-timeout",
            "1",
            cwd=self.repo / "pkg",
            extra_env={"GIT_CONFIG_GLOBAL": str(config)},
        )
        self.assertEqual(self.diff_loc(done), "2")

    def test_audit_prep_run_row_counts_untracked_files_outside_the_cwd(self):
        self.write("pkg/mod/a.py", "a\nb\n")
        self.write("top/u.py", "x\ny\nz\n")
        done = self.flow("audit-prep", "../top", "--jscpd-timeout", "1", cwd=self.repo / "pkg")
        self.assertEqual(self.diff_loc(done), "3")

    def test_simplify_prep_run_row_adds_tracked_and_untracked_lines_of_one_target(self):
        self.write("mod/a.py", "a = 1\n")
        self.git("add", "mod/a.py")
        self.write("mod/b.py", "y = 1\nz = 2\n")
        done = self.flow("simplify-prep", "mod")
        self.assertEqual(self.diff_loc(done), "3")

    def test_branch_prep_in_a_repo_with_no_commits_says_head_is_unborn(self):
        unborn = self.temp_root / "unborn"
        unborn.mkdir()
        self.git("init", "-q", "-b", "main", cwd=unborn)
        done = self.flow("branch-prep", cwd=unborn)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("unborn", done.stdout)
        self.assertEqual(self.last_line(done)[:5], "STOP:")
        named = self.flow("branch-prep", "--head", "main", cwd=unborn)
        self.assertEqual(named.returncode, 1)
        self.assertIn("not a commit", named.stderr)

    def test_binary_paths_lists_only_binary_files_and_a_renamed_one_under_its_new_path(self):
        module = load_script_module()
        numstat_text = "-\t-\tlogo.png\x00-\t-\t\x00old.bin\x00new.bin\x003\t0\ttext.py\x002\t1\t\x00a.py\x00b.py\x00"

        self.assertEqual({"logo.png", "new.bin"}, module.binary_paths(numstat_text))

    def test_binary_paths_skips_a_malformed_row_without_raising(self):
        module = load_script_module()
        numstat_text = "garbage\x00-\t-\tlogo.png\x001\t2\t\x00old.py"

        self.assertEqual({"logo.png"}, module.binary_paths(numstat_text))

    def test_branch_prep_reports_a_failing_base_helper(self):
        broken = self.temp_root / "broken-base"
        broken.write_text("#!/usr/bin/env bash\necho boom >&2\nexit 2\n")
        done = self.flow("branch-prep", extra_env={"BRANCH_BASE_SCRIPT": str(broken)})
        self.assertEqual(done.returncode, 1)
        self.assertIn("boom", done.stderr)

    def test_branch_prep_survives_diff_relative_config_from_a_subdirectory(self):
        config = self.temp_root / "gitconfig"
        config.write_text("[diff]\n\trelative = true\n")
        self.branch_with({"pkg/a.py": "# TODO here\n", "top.py": "t = 1\n"})
        done = self.flow("branch-prep", cwd=self.repo / "pkg", extra_env={"GIT_CONFIG_GLOBAL": str(config)})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("- top.py", done.stdout)
        self.assertIn("- pkg/a.py", done.stdout)

    def test_branch_prep_covers_committed_uncommitted_and_untracked_files(self):
        self.branch_with({"committed.py": "x = 1\n"})
        self.write("README.md", "hello\n# TODO edited\n")
        self.write("new/fresh.py", "y = 2\nprint('new')\n")
        self.write("new/blob.bin", "\0binary")
        merge_base = self.git("merge-base", "main", "HEAD").strip()
        done = self.flow("branch-prep")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("- committed.py\n", done.stdout)
        self.assertIn("- README.md\n", done.stdout)
        self.assertIn("- new/fresh.py (untracked)\n", done.stdout)
        self.assertIn("- new/blob.bin (untracked, binary)\n", done.stdout)
        self.assertIn("Changed files (4);", done.stdout)
        self.assertIn("README.md:2 [marker] # TODO edited", done.stdout)
        self.assertIn("new/fresh.py:2 [marker] print('new')", done.stdout)
        self.assertIn(f"`git diff {merge_base}`", done.stdout)
        after_bound = done.stdout.split("review bound", 1)[1]
        bound_line = after_bound.split("\n", 1)[0]
        self.assertIn("untracked", bound_line)
        self.assertNotIn("main...HEAD", done.stdout)

    def test_branch_prep_reads_an_untracked_plan_from_the_work_tree(self):
        plan = (
            "# Plan\n\n## Phase 1: package\n\n### Changes Required:\n\n#### 1. Re-exports\n\n"
            "**File**: `pkg/__init__.py`\n\nRe-export `parse`.\n"
        )
        self.branch_with({"pkg/__init__.py": "from .core import parse\n"})
        self.write("docs/plans/T-1-pkg/spec.md", plan)
        done = self.flow("branch-prep")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("## Plan-required structure (`docs/plans/T-1-pkg/spec.md`)", done.stdout)

    @unittest.skipIf(os.geteuid() == 0, "root reads a mode-000 file")
    def test_branch_prep_names_an_unreadable_untracked_plan(self):
        self.branch_with({"pkg/__init__.py": "x = 1\n"})
        plan_path = "docs/plans/T-1-pkg/spec.md"
        self.write(plan_path, "# Plan\n")
        (self.repo / plan_path).chmod(0)
        self.addCleanup((self.repo / plan_path).chmod, 0o644)
        done = self.flow("branch-prep")
        self.assertNotEqual(done.returncode, 0)
        self.assertNotIn("Traceback", done.stderr)
        self.assertIn(plan_path, done.stderr)

    def test_branch_prep_lists_unreadable_and_non_text_untracked_files_as_binary(self):
        self.git("checkout", "-q", "-b", "feature")
        self.write("locked.py", "x = 1\n")
        (self.repo / "locked.py").chmod(0)
        self.addCleanup((self.repo / "locked.py").chmod, 0o644)
        self.write_bytes("latin.txt", b"caf\xe9\n")
        (self.repo / "link.py").symlink_to("latin.txt")
        self.write("plain.txt", "text\n")
        (self.repo / "text_link.py").symlink_to("plain.txt")
        done = self.flow("branch-prep")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("- latin.txt (untracked, binary)", done.stdout)
        self.assertIn("- link.py (untracked, symlink)", done.stdout)
        self.assertIn("- text_link.py (untracked, symlink)", done.stdout)
        if os.geteuid() != 0:
            self.assertIn("- locked.py (untracked, binary)", done.stdout)

    def test_branch_prep_labels_an_untracked_nested_repo_as_not_a_file(self):
        self.git("checkout", "-q", "-b", "feature")
        nested = self.repo / "nested"
        nested.mkdir()
        subprocess.run(["git", "init", "-q", str(nested)], check=True)
        self.write("nested/inner.py", "x = 1\n")
        done = self.flow("branch-prep")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("- nested/ (untracked, not a file)", done.stdout)

    def test_branch_prep_keeps_the_last_line_of_an_untracked_file_without_a_trailing_newline(self):
        self.git("checkout", "-q", "-b", "feature")
        self.write("tail.py", "a = 1\n# TODO last")
        done = self.flow("branch-prep")
        self.assertIn("tail.py:2 [marker] # TODO last", done.stdout)

    def test_branch_prep_only_untracked_files_is_not_an_empty_diff(self):
        self.git("checkout", "-q", "-b", "feature")
        self.write("new.py", "# TODO later\n")
        done = self.flow("branch-prep")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("STOP: tell the user the branch diff is empty", done.stdout)
        self.assertIn("- new.py (untracked)", done.stdout)
        self.assertIn("new.py:1 [marker]", done.stdout)

    def test_branch_prep_with_head_ignores_the_work_tree(self):
        self.branch_with({"committed.py": "x = 1\n"})
        self.write("loose.py", "z = 3\n")
        done = self.flow("branch-prep", "--head", "feature")
        self.assertNotIn("loose.py", done.stdout)
        self.assertIn("`git diff main...feature`", done.stdout)

    # ------------------------------------------------- branch-prep census
    def test_branch_prep_prints_the_single_caller_census(self):
        source = (
            "def wrapper(value):\n    return helper(value)\n\n\n"
            "def helper(value):\n    return value + 1\n\n\n"
            "print(wrapper(1))\n"
        )
        self.branch_with({"mod.py": source})
        done = self.flow("branch-prep")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("\nSingle-caller census (", done.stdout)
        self.assertNotIn("## Single-caller census", done.stdout)
        self.assertIn("mod.py:1 single-caller-forwarder `wrapper`", done.stdout)

    def test_branch_prep_says_none_when_the_branch_adds_no_forwarder(self):
        self.branch_with({"mod.py": "x = 1\n"})
        done = self.flow("branch-prep")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("judge each entry):\nnone", done.stdout)

    def test_branch_prep_with_head_says_the_census_reads_only_the_work_tree(self):
        self.branch_with({"mod.py": "x = 1\n"})
        done = self.flow("branch-prep", "--head", "feature")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("The census reads only the work tree", done.stdout)

    # ----------------------------------------------- branch-prep clone pairs
    def clone_stub(self, pairs, exit_code=0):
        """A jscpd stand-in that writes a JSON report of `pairs` (two (name, start, end) sites each) into its
        --output folder and records its argv and cwd."""
        duplicates = [fake_jscpd.duplicate(first, second) for first, second in pairs]
        return {"REFACTOR_JSCPD_CMD": fake_jscpd.stub_command(self.temp_root, duplicates, exit_code)}

    def branch_with_old_sibling(self, line_count=6, edit=lambda body: body.replace("line 5", "edited 5")):
        """Main holds old_a.py and old_b.py of `line_count` lines; the branch rewrites old_a.py with `edit(body)`."""
        body = "".join(f"line {number}\n" for number in range(1, line_count + 1))
        self.write("old_a.py", body)
        self.write("old_b.py", body)
        self.commit_all("siblings")
        self.git("checkout", "-q", "-b", "feature")
        self.write("old_a.py", edit(body))
        self.commit_all("edit")

    def test_branch_prep_lists_a_clone_pair_that_touches_a_changed_line(self):
        self.branch_with_old_sibling()
        env = self.clone_stub([(("old_a.py", 4, 6), ("old_b.py", 4, 6))])
        done = self.flow("branch-prep", extra_env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("- 1 clone pair(s) on changed lines; 1 listed", done.stdout)
        prompt = done.stdout.split("dispatch prompt", 1)[1]
        self.assertIn("Candidate clone pairs (jscpd):", prompt)
        self.assertIn("- old_a.py [4 - 6]", prompt)
        self.assertIn("- old_b.py [4 - 6]", prompt)
        call = (self.temp_root / "jscpd_call.txt").read_text()
        self.assertIn("--min-tokens 40", call)
        self.assertEqual(call.splitlines()[1], str(self.repo.resolve()))

    def test_branch_prep_drops_a_clone_pair_on_unchanged_lines(self):
        self.branch_with_old_sibling()
        env = self.clone_stub([(("old_a.py", 1, 3), ("old_b.py", 1, 3))])
        done = self.flow("branch-prep", extra_env=env)
        self.assertIn("- jscpd found no clone pair on changed lines", done.stdout)
        self.assertNotIn("Candidate clone pairs", done.stdout)

    def test_branch_prep_keeps_a_pair_whose_other_site_is_a_file_the_branch_did_not_touch(self):
        self.write("lib/shared.py", "def helper():\n    return 1\n")
        self.commit_all("shared")
        self.branch_with({"tool/helper.py": "def helper():\n    return 1\n"})
        env = self.clone_stub([(("tool/helper.py", 1, 2), ("lib/shared.py", 1, 2))])
        done = self.flow("branch-prep", extra_env=env)
        self.assertIn("- tool/helper.py [1 - 2]", done.stdout)
        self.assertIn("- lib/shared.py [1 - 2]", done.stdout)

    def test_branch_prep_counts_every_line_of_an_untracked_file_as_changed(self):
        self.write("lib/shared.py", "def helper():\n    return 1\n")
        self.commit_all("shared")
        self.git("checkout", "-q", "-b", "feature")
        self.write("tool/new.py", "def helper():\n    return 1\n")
        env = self.clone_stub([(("tool/new.py", 1, 2), ("lib/shared.py", 1, 2))])
        done = self.flow("branch-prep", extra_env=env)
        self.assertIn("- 1 clone pair(s) on changed lines", done.stdout)
        self.assertIn("- tool/new.py [1 - 2]", done.stdout)

    def test_branch_prep_survives_a_failing_detector(self):
        self.branch_with({"a.py": "x = 1\n"})
        env = self.clone_stub([], exit_code=3)
        done = self.flow("branch-prep", extra_env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("- no mechanical detection — agent prior-art search only", done.stdout)
        self.assertEqual(self.last_line(done)[:5], "NEXT:")

    # ----------------------------------------------- branch-prep shape clones
    SHAPE_FIND = (
        "def find_by_key(items, wanted):\n    if not items:\n        return None\n"
        "    for item in items:\n        if item.id == wanted:\n            return item\n    return None\n"
    )
    SHAPE_COPY = (
        "def get_node_from_plan(plan_nodes, node_id):\n    if not plan_nodes:\n        return None\n"
        "    for node in plan_nodes:\n        if node.key == node_id:\n            return node\n"
        "    return None\n"
    )

    def test_branch_prep_lists_a_renamed_copy_of_an_existing_function(self):
        self.write("lib/finders.py", self.SHAPE_FIND)
        self.commit_all("finders")
        self.branch_with({"plan/nodes.py": self.SHAPE_COPY})
        done = self.flow("branch-prep")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("- 1 renamed-copy and 0 near-match pair(s) on changed functions", done.stdout)
        prompt = done.stdout.split("dispatch prompt", 1)[1]
        self.assertIn(
            "plan/nodes.py:1-7 get_node_from_plan(plan_nodes, node_id) ~ lib/finders.py:1-7 find_by_key(items, wanted)",
            prompt,
        )
        self.assertLess(prompt.index("Candidate shape clones"), prompt.index("NEXT:"))

    def test_branch_prep_with_head_skips_shape_clones_and_says_so(self):
        self.write("lib/finders.py", self.SHAPE_FIND)
        self.commit_all("finders")
        self.branch_with({"plan/nodes.py": self.SHAPE_COPY})
        done = self.flow("branch-prep", "--head", "feature")
        self.assertIn("- shape clones: clone detection reads the work tree only; skipped with --head", done.stdout)
        self.assertNotIn("Candidate shape clones", done.stdout)

    def test_branch_prep_with_head_skips_clone_detection_and_says_so(self):
        self.branch_with({"a.py": "x = 1\n"})
        env = self.clone_stub([(("a.py", 1, 1), ("b.py", 1, 1))])
        done = self.flow("branch-prep", "--head", "feature", extra_env=env)
        self.assertIn("clone detection reads the work tree only", done.stdout)
        self.assertFalse((self.temp_root / "jscpd_call.txt").exists())

    def test_branch_prep_cuts_the_clone_list_at_the_cap(self):
        self.write("lib/shared.py", "x = 1\n")
        self.commit_all("shared")
        self.branch_with({"new.py": "x = 1\n"})
        pairs = [(("new.py", 1, 1), ("lib/shared.py", 1, 1)) for _ in range(45)]
        done = self.flow("branch-prep", extra_env=self.clone_stub(pairs))
        self.assertIn("45 clone pair(s) on changed lines; 40 listed", done.stdout)
        self.assertIn("5 more pair(s) not listed", done.stdout)
        prompt = done.stdout.split("dispatch prompt", 1)[1]
        self.assertEqual(prompt.count("Clone found"), 40)

    def test_branch_prep_says_so_when_the_jscpd_report_does_not_parse(self):
        self.branch_with({"a.py": "x = 1\n"})
        stub_dir = self.temp_root / "misshapen"
        stub_dir.mkdir()
        command = fake_jscpd.stub_command(stub_dir, [], report_text='{"duplicates": [{"format": "python"}]}')
        done = self.flow("branch-prep", extra_env={"REFACTOR_JSCPD_CMD": command})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("- jscpd output did not parse: ", done.stdout)
        self.assertIn("jscpd-report.json", done.stdout)
        self.assertNotIn("found no clone pair", done.stdout)

    def test_branch_prep_drops_prose_format_pairs(self):
        self.branch_with_old_sibling()
        duplicates = [
            fake_jscpd.duplicate(("old_a.py", 4, 6), ("old_b.py", 4, 6), clone_format)
            for clone_format in ("markdown", "text", "txt")
        ]
        command = fake_jscpd.stub_command(self.temp_root, duplicates)
        done = self.flow("branch-prep", extra_env={"REFACTOR_JSCPD_CMD": command})
        self.assertIn("- jscpd found no clone pair on changed lines", done.stdout)

    def test_branch_prep_counts_a_pair_whose_only_changed_line_is_the_last_or_first_line(self):
        self.branch_with_old_sibling(line_count=8)
        for first, last in ((3, 5), (5, 7)):
            with self.subTest(first=first, last=last):
                env = self.clone_stub([(("old_a.py", first, last), ("old_b.py", first, last))])
                done = self.flow("branch-prep", extra_env=env)
                self.assertIn("- 1 clone pair(s) on changed lines", done.stdout)

    def test_branch_prep_reads_a_second_hunk_and_ignores_deleted_lines(self):
        self.branch_with_old_sibling(
            line_count=20, edit=lambda body: body.replace("line 2\n", "").replace("line 18", "edited 18")
        )
        cases = [
            ("on the second hunk", (17, 19), "- 1 clone pair(s)"),
            ("on a deletion only", (1, 1), "found no clone pair"),
        ]
        for label, (first, last), expected in cases:
            with self.subTest(label):
                env = self.clone_stub([(("old_a.py", first, last), ("old_b.py", first, last))])
                done = self.flow("branch-prep", extra_env=env)
                self.assertIn(expected, done.stdout)

    def test_branch_prep_empty_diff_stops(self):
        self.git("checkout", "-q", "-b", "feature")
        done = self.flow("branch-prep")
        self.assertEqual(done.returncode, 0)
        self.assertIn("is empty and no file is untracked", done.stdout)
        self.assertIn("STOP:", done.stdout)
        self.assertNotIn("dispatch prompt", done.stdout)

    def test_branch_prep_empty_diff_with_head_keeps_the_old_message(self):
        self.git("checkout", "-q", "-b", "feature")
        self.write("loose.py", "z = 3\n")
        done = self.flow("branch-prep", "--head", "feature")
        self.assertIn("main...feature` is empty (base", done.stdout)
        self.assertNotIn("untracked", done.stdout)
        self.assertIn("STOP: tell the user the branch diff is empty", done.stdout)

    def test_branch_prep_falls_back_to_master(self):
        self.git("branch", "-m", "main", "master")
        self.branch_with({"a.py": "x = 1\n"})
        done = self.flow("branch-prep")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("base `master`", done.stdout)

    def test_branch_prep_head_ref_leaves_checkout_alone(self):
        self.branch_with({"a.py": "x = 1\n"})
        self.git("checkout", "-q", "main")
        done = self.flow("branch-prep", "--head", "feature")
        self.assertIn("- a.py", done.stdout)
        self.assertEqual(self.git("branch", "--show-current").strip(), "main")

    def test_branch_prep_fails_loud_outside_repo_and_on_bad_ref(self):
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        done = self.flow("branch-prep", cwd=outside.name)
        self.assertEqual(done.returncode, 1)
        self.assertIn("not inside a git repository", done.stderr)
        bad = self.flow("branch-prep", "--head", "nope")
        self.assertEqual(bad.returncode, 1)
        self.assertIn("nope", bad.stderr)

    def test_branch_prep_marker_in_filename_header_is_not_a_match(self):
        self.branch_with({"TODO_notes.txt": "plain\n"})
        done = self.flow("branch-prep")
        self.assertIn("(0 match(es))", done.stdout)

    def test_branch_prep_added_line_that_looks_like_a_file_header_is_still_swept(self):
        self.branch_with({"a.py": "++ TODO in the added text\n"})
        done = self.flow("branch-prep")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("a.py:1 [marker]", done.stdout)

    def test_branch_prep_non_ascii_and_spaced_paths_are_listed_and_swept(self):
        self.branch_with({"café.py": "# TODO accent\n", "a b.py": "# TODO space\n"})
        done = self.flow("branch-prep")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("- café.py", done.stdout)
        self.assertIn("- a b.py", done.stdout)
        self.assertIn("café.py:1 [marker]", done.stdout)
        self.assertIn("a b.py:1 [marker]", done.stdout)

    def test_branch_prep_sweeps_paths_git_c_quotes_even_with_quote_path_off(self):
        self.branch_with(
            {
                'q"uote.py': "# TODO quote\n",
                "back\\slash.py": "# TODO slash\n",
                "tab\tname.py": "# TODO tab\n",
                "plain.py": "# TODO plain\n",
            }
        )
        done = self.flow("branch-prep")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn('q"uote.py:1 [marker]', done.stdout)
        self.assertIn("back\\slash.py:1 [marker]", done.stdout)
        self.assertIn("tab\tname.py:1 [marker]", done.stdout)
        self.assertIn("(4 match(es))", done.stdout)

    def test_branch_prep_sweep_flags_a_marker_word_and_never_an_identifier_that_holds_one(self):
        flagged = [
            "print(x)",
            "pprint(x)",
            "pprint.pprint(x)",
            "# TODO fix",
            "# FIXME",
            "# XXX",
            "# HACK: no",
            "# TODOs",
            "console.log(x)",
            "console.debug(x)",
            "debugger;",
            "binding.pry",
        ]
        unflagged = [
            "tree_fingerprint(x)",
            "context_fingerprint(x)",
            "self.print(x)",
            "TODOS_DIR = 1",
            "MY_TODO = 1",
            "FIXMES = 1",
            "XXXL = 1",
            "HACKATHON = 1",
            "myconsole.log(x)",
            "console.logger(x)",
            "mydebugger = 1",
            "debuggers = 1",
            "binding.pryer = 1",
        ]
        lines = [f"v{number} = 0  {text}" for number, text in enumerate([*flagged, *unflagged], 1)]
        self.branch_with({"a.py": "\n".join(lines) + "\n"})
        done = self.flow("branch-prep")
        self.assertEqual(done.returncode, 0, done.stderr)
        marked = set(re.findall(r"a\.py:(\d+) \[marker\]", done.stdout))
        self.assertEqual(marked, {str(number) for number in range(1, len(flagged) + 1)})

    def test_branch_prep_sweep_ignores_a_marker_inside_a_string_and_keeps_a_bare_statement(self):
        body = (
            'message = "call print(x) later"\n'
            'other = "TODO in a string"\n'
            'doc = """\nprint(x)\nTODO inside\n"""\n'
            "print(value)\n"
            'name = "ok"  # TODO real\n'
        )
        self.branch_with({"a.py": body})
        done = self.flow("branch-prep")
        self.assertEqual(done.returncode, 0, done.stderr)
        marked = set(re.findall(r"a\.py:(\d+) \[marker\]", done.stdout))
        self.assertEqual(marked, {"7", "8"})

    def test_branch_prep_sweep_skips_print_in_a_cli_script_but_keeps_todo_and_library_prints(self):
        cli = (
            "import argparse\n\ndef main():\n    print('report')\n    # TODO tidy\n\n"
            "if __name__ == '__main__':\n    main()\n"
        )
        self.branch_with({"cli.py": cli, "lib.py": "def f():\n    print('debug')\n"})
        done = self.flow("branch-prep")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("cli.py:4 [marker]", done.stdout)
        self.assertIn("cli.py:5 [marker]", done.stdout)
        self.assertIn("lib.py:2 [marker]", done.stdout)

    def test_branch_prep_sweep_silences_print_for_each_cli_trigger_alone_and_not_for_lookalikes(self):
        cases = [
            ("import argparse\n", True),
            ("from argparse import ArgumentParser\n", True),
            ("def main():\n    pass\n", True),
            ("async def main():\n    pass\n", True),
            ("if __name__ == '__main__':\n    pass\n", True),
            ("def main_helper():\n    pass\n", False),
            ("class A:\n    def main(self):\n        pass\n", False),
            ("def f():\n    import argparse\n", False),
            ("if True:\n    if __name__ == '__main__':\n        pass\n", False),
        ]
        files = {f"c{index}.py": header + "print('x')\n" for index, (header, _silenced) in enumerate(cases)}
        self.branch_with(files)
        done = self.flow("branch-prep")
        self.assertEqual(done.returncode, 0, done.stderr)
        for index, (header, silenced) in enumerate(cases):
            with self.subTest(header=header):
                reported = re.search(rf"c{index}\.py:\d+ \[marker\] print", done.stdout) is not None
                self.assertEqual(reported, not silenced, done.stdout)

    def test_branch_prep_sweep_never_silences_print_in_a_non_python_file(self):
        self.branch_with({"a.js": "import argparse\nprint(x)\n"})
        done = self.flow("branch-prep")
        self.assertIn("a.js:2 [marker]", done.stdout)

    def test_branch_prep_sweep_ignores_a_cli_fixture_string_and_string_data_comments(self):
        body = 'FIXTURE = """\nif __name__ == "__main__":\n# import os\n"""\nprint("debug")\n'
        self.branch_with({"t.py": body})
        done = self.flow("branch-prep")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("t.py:5 [marker]", done.stdout)
        self.assertNotIn("commented-out code", done.stdout)

    def test_branch_prep_sweep_ignores_markers_in_an_untracked_file_string_data(self):
        self.branch_with({"a.py": "x = 1\n"})
        self.write("u.py", 's = "print(x)"\ndoc = """\nTODO\n# import os\n"""\n')
        done = self.flow("branch-prep")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Mechanical sweep (0 match(es))", done.stdout)
        self.assertNotIn("u.py:", done.stdout.split("Mechanical sweep", 1)[-1])

    def test_branch_prep_sweep_survives_a_dangling_symlink_and_a_gitlink(self):
        self.git("checkout", "-q", "-b", "feature")
        (self.repo / "dangling").symlink_to("TODO-missing-target")
        self.git("update-index", "--add", "--cacheinfo", "160000," + "a" * 40 + ",sub")
        self.commit_all("links")
        for head_args in ([], ["--head", "feature"]):
            with self.subTest(head_args=head_args):
                done = self.flow("branch-prep", *head_args)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertIn("dangling:1 [marker] TODO-missing-target", done.stdout)

    def test_branch_prep_sweep_survives_a_symlink_to_a_directory(self):
        self.git("checkout", "-q", "-b", "feature")
        (self.repo / "TODO-dir").mkdir()
        self.write("TODO-dir/f.py", "x = 1\n")
        (self.repo / "linked").symlink_to("TODO-dir")
        self.commit_all("dir link")
        done = self.flow("branch-prep")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("linked:1 [marker] TODO-dir", done.stdout)

    def test_post_image_reader_raises_on_an_unreadable_work_tree_file(self):
        # Called directly: `git diff` itself fails first on an unreadable file, so the flow never reaches the reader.
        self.write("a.py", "# TODO tidy\n")
        unreadable = self.repo / "a.py"
        unreadable.chmod(0)
        self.addCleanup(unreadable.chmod, 0o644)
        if os.access(unreadable, os.R_OK):
            self.skipTest("file permissions do not stop this user from reading")
        module = load_script_module()
        read_post_image = module.post_image_reader(str(self.repo), None)
        with self.assertRaisesRegex(module.RefactorFlowError, "cannot read .*a.py for the sweep"):
            read_post_image("a.py")

    def test_post_image_reader_in_head_mode_raises_for_a_path_missing_at_head(self):
        self.branch_with({"a.py": "# TODO tidy\n"})
        module = load_script_module()
        previous_directory = os.getcwd()
        self.addCleanup(os.chdir, previous_directory)
        os.chdir(self.repo)
        read_post_image = module.post_image_reader(str(self.repo), "feature")
        with self.assertRaises(module.RefactorFlowError) as raised:
            read_post_image("missing.py")
        self.assertIn("feature:missing.py", str(raised.exception))

    def test_branch_prep_stops_when_the_file_read_differs_from_the_diff(self):
        self.git("config", "filter.swap.clean", "tr y x")
        self.git("config", "filter.swap.smudge", "tr x y")
        self.git("checkout", "-q", "-b", "feature")
        self.write(".gitattributes", "*.py filter=swap\n")
        self.write("a.py", "# TODO fix\n")
        self.commit_all("work")
        (self.repo / "a.py").unlink()
        self.git("checkout", "--", "a.py")
        done = self.flow("branch-prep")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("the sweep cannot trust the file it read: a.py:1 differs", done.stderr)

    def test_branch_prep_head_mode_reads_the_post_image_at_head(self):
        self.branch_with({"a.py": "s = 'print(x)'\nprint(y)\n"})
        self.write("a.py", "unrelated = 1\n")
        done = self.flow("branch-prep", "--head", "feature")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("a.py:1 [marker]", done.stdout)
        self.assertIn("a.py:2 [marker]", done.stdout)

    def test_branch_prep_sweeps_a_whole_line_that_holds_a_form_feed_or_lone_carriage_return(self):
        self.branch_with({"a.py": "page = 1\x0c# TODO after the feed\nkept = 2\rprint('after the return')\n"})
        done = self.flow("branch-prep")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("a.py:1 [marker] page = 1\x0c# TODO after the feed", done.stdout)
        # The flow's stdout is read in text mode, which turns the carriage return into a newline.
        self.assertIn("a.py:2 [marker] kept = 2\nprint('after the return')", done.stdout)

    def test_branch_prep_survives_user_git_config(self):
        config = self.temp_root / "gitconfig"
        config.write_text(
            "[diff]\n\tnoprefix = true\n\texternal = /bin/false\n[core]\n\tquotePath = true\n"
            '[color]\n\tui = always\n[diff "one"]\n\ttextconv = /bin/echo\n'
        )
        self.branch_with({"café.py": "# TODO accent\n", "a.py": "# TODO plain\n", ".gitattributes": "*.py diff=one\n"})
        done = self.flow("branch-prep", extra_env={"GIT_CONFIG_GLOBAL": str(config)})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("(2 match(es))", done.stdout)
        self.assertIn("café.py:1 [marker]", done.stdout)

    def test_branch_prep_labels_deleted_renamed_and_binary_files(self):
        self.write("old.py", "old = 1\n")
        self.commit_all("add old")
        self.git("checkout", "-q", "-b", "feature")
        self.git("rm", "-q", "old.py")
        self.git("mv", "README.md", "NOTES.md")
        self.write_bytes("blob.dat", b"\x00\x01\n\n\n")
        self.commit_all("work")
        done = self.flow("branch-prep")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("- old.py (deleted)", done.stdout)
        self.assertIn("- NOTES.md (renamed from README.md)", done.stdout)
        self.assertIn("- blob.dat (binary)", done.stdout)

    def test_branch_prep_orphan_branch_stops_with_no_shared_history(self):
        self.git("checkout", "-q", "--orphan", "lone")
        self.write("a.py", "x = 1\n")
        self.commit_all("lone")
        done = self.flow("branch-prep")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("STOP:", done.stdout)
        self.assertIn("share no history", done.stdout)
        self.assertIn("--base", done.stdout)

    def test_branch_prep_stale_local_main_does_not_pull_teammate_code_into_scope(self):
        origin = self.temp_root / "origin.git"
        self.git("init", "-q", "--bare", "-b", "main", str(origin), cwd=self.temp_root)
        self.git("remote", "add", "origin", str(origin))
        self.git("push", "-q", "-u", "origin", "main")
        self.git("remote", "set-head", "origin", "main")
        mate = self.temp_root / "mate"
        self.git("clone", "-q", str(origin), str(mate), cwd=self.temp_root)
        (mate / "teammate.py").write_text("t = 1\n")
        self.git("add", "-A", cwd=mate)
        self.git("commit", "-q", "-m", "teammate", cwd=mate)
        self.git("push", "-q", "origin", "main", cwd=mate)
        self.branch_with({"a.py": "x = 1\n"})
        self.git("fetch", "-q", "origin")
        self.git("merge", "-q", "--no-edit", "origin/main")
        done = self.flow("branch-prep")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("base `origin/main`", done.stdout)
        self.assertIn("- a.py", done.stdout)
        self.assertNotIn("teammate.py", done.stdout)

    def test_branch_prep_upstream_beats_main(self):
        self.git("branch", "develop")
        self.git("checkout", "-q", "develop")
        self.write("dev.py", "d = 1\n")
        self.commit_all("develop work")
        self.git("checkout", "-q", "-b", "feature")
        self.git("branch", "--set-upstream-to=develop")
        self.write("a.py", "x = 1\n")
        self.commit_all("work")
        done = self.flow("branch-prep")
        self.assertIn("base `develop` from upstream", done.stdout)
        self.assertNotIn("dev.py", done.stdout)

    def test_branch_prep_from_subdirectory_lists_root_relative_paths(self):
        self.branch_with({"pkg/a.py": "# TODO here\n"})
        done = self.flow("branch-prep", cwd=self.repo / "pkg")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("- pkg/a.py", done.stdout)
        self.assertIn("pkg/a.py:1 [marker]", done.stdout)

    # -------------------------------------------------------------- audit-prep
    def test_audit_prep_lists_real_jscpd_clones_inside_the_prompt_with_target_prefixed_paths(self):
        self.write("src/a.js", "x = 1\n")
        self.write("src/sub dir/b copy.js", "x = 1\n")
        self.git("add", "-A")
        command = fake_jscpd.stub_command(self.temp_root, JSCPD_REAL)
        done = self.flow("audit-prep", "src", extra_env={"REFACTOR_JSCPD_CMD": command})
        self.assertEqual(done.returncode, 0, done.stderr)
        prompt = done.stdout.split("dispatch prompt", 1)[1]
        self.assertIn("Clone found (javascript)", prompt)
        self.assertIn("- src/a.js [1 - 48]", prompt)
        self.assertIn("- src/sub dir/b copy.js [1 - 48]", prompt)
        self.assertNotIn("jscpd output above", done.stdout)
        self.assertIn("anti-churn line", prompt)
        self.assertEqual(self.last_line(done)[:5], "NEXT:")

    def test_audit_prep_detector_failure_is_a_note_not_a_stop(self):
        self.write("src/a.py", "x = 1\n")
        self.git("add", "-A")
        failing = self.temp_root / "fail_stub.py"
        failing.write_text("import sys\nsys.exit(3)\n")
        done = self.flow("audit-prep", "src", extra_env={"REFACTOR_JSCPD_CMD": f"{sys.executable} {failing}"})
        self.assertEqual(done.returncode, 0)
        self.assertIn("no mechanical detection — agent prior-art search only", done.stdout)
        self.assertNotIn("anti-churn line", done.stdout)

    def test_audit_prep_says_jscpd_found_no_clone_pairs(self):
        self.write("src/a.py", "x = 1\n")
        self.git("add", "-A")
        command = fake_jscpd.stub_command(self.temp_root, [])
        done = self.flow("audit-prep", "src", extra_env={"REFACTOR_JSCPD_CMD": command})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("- jscpd ran and found no clone pairs", done.stdout)

    def test_audit_prep_reports_a_misshapen_report_as_not_parsed(self):
        self.write("src/a.py", "x = 1\n")
        self.git("add", "-A")
        command = fake_jscpd.stub_command(self.temp_root, [], report_text='{"duplicates": 5}')
        done = self.flow("audit-prep", "src", extra_env={"REFACTOR_JSCPD_CMD": command})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("jscpd output did not parse", done.stdout)
        self.assertNotIn("found no clone pairs", done.stdout)

    def test_audit_prep_cuts_the_clone_list_at_a_pair_boundary_and_counts_the_rest(self):
        self.write("src/a.js", "x = 1\n")
        self.git("add", "-A")
        duplicates = [fake_jscpd.duplicate((f"a{i}.js", 1, 5), (f"b{i}.js", 1, 5), "javascript") for i in range(55)]
        command = fake_jscpd.stub_command(self.temp_root, duplicates)
        done = self.flow("audit-prep", "src", extra_env={"REFACTOR_JSCPD_CMD": command})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("55 clone pair(s); 40 listed", done.stdout)
        self.assertEqual(done.stdout.count("Clone found"), 40)
        self.assertEqual(done.stdout.count("- src/a"), 40)
        self.assertEqual(done.stdout.count("- src/b"), 40)
        self.assertIn("15 more pair(s) not listed", done.stdout)

    def test_audit_prep_splits_the_detector_command_like_a_shell(self):
        self.write("src/a.js", "x = 1\n")
        self.git("add", "-A")
        spaced_dir = self.temp_root / "dir with space"
        spaced_dir.mkdir()
        command = fake_jscpd.stub_command(spaced_dir, JSCPD_REAL)
        done = self.flow("audit-prep", "src", extra_env={"REFACTOR_JSCPD_CMD": command})
        self.assertIn("1 clone pair(s)", done.stdout)

    def test_audit_prep_untracked_target_stops(self):
        done = self.flow("audit-prep", "nothing-here")
        self.assertEqual(done.returncode, 0)
        self.assertIn("STOP:", done.stdout)

    # ----------------------------------------------------------- simplify-prep
    def test_simplify_prep_splits_over_25_files(self):
        for index in range(30):
            self.write(f"mod/f{index:02d}.py", "x = 1\n")
        self.git("add", "-A")
        first = self.flow("simplify-prep", "mod")
        self.assertIn("slice 1 of 2 (25 files)", first.stdout)
        self.assertIn("mod/f00.py", first.stdout)
        self.assertNotIn("mod/f29.py", first.stdout)
        second = self.flow("simplify-prep", "mod", "--slice", "2")
        self.assertIn("mod/f29.py", second.stdout)
        self.assertNotIn("mod/f00.py", second.stdout)
        out_of_range = self.flow("simplify-prep", "mod", "--slice", "3")
        self.assertEqual(out_of_range.returncode, 1)

    def test_simplify_prep_lists_tracked_and_untracked_files_of_a_target(self):
        self.write("mod/a.py", "x = 1\n")
        self.git("add", "-A")
        self.write("mod/b.py", "y = 2\n")
        done = self.flow("simplify-prep", "mod")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("- mod/a.py", done.stdout)
        self.assertIn("- mod/b.py", done.stdout)

    def test_simplify_prep_lists_a_tracked_file_changed_in_the_work_tree_once(self):
        self.write("mod/a.py", "x = 1\n")
        self.git("add", "-A")
        self.write("mod/a.py", "x = 2\n")
        done = self.flow("simplify-prep", "mod")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.count("- mod/a.py"), 1)

    def test_simplify_prep_leaves_ignored_files_out(self):
        self.write(".gitignore", "*.log\n")
        self.write("mod/x.log", "noise\n")
        self.write("mod/a.py", "x = 1\n")
        done = self.flow("simplify-prep", "mod")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("mod/x.log", done.stdout)

    def test_simplify_prep_on_only_untracked_files_does_not_stop(self):
        self.write("mod/b.py", "y = 2\n")
        done = self.flow("simplify-prep", "mod")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("STOP:", done.stdout)
        self.assertIn("- mod/b.py", done.stdout)

    def test_simplify_prep_small_target_has_no_split_and_prompt_has_oracle(self):
        self.write("mod/a.py", "x = 1\n")
        self.git("add", "-A")
        done = self.flow("simplify-prep", "mod")
        self.assertNotIn("split into", done.stdout)
        self.assertIn("oracle and magnitude floor", done.stdout)
        self.assertIn("do NOT read the files", done.stdout)

    # ------------------------------------------------ simplify: branch diff and --diff bound
    def simplify_prep_with_base(self, *prep_args):
        done = self.flow("simplify-prep", *prep_args)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done

    def test_simplify_growth_stops_naming_the_files_that_grew_when_the_fix_adds_lines(self):
        self.branch_with({"mod/a.py": "x = 1\n", "mod/b.py": "y = 1\n"})
        prep = self.simplify_prep_with_base("mod")
        self.assertIn("Branch diff at prep", prep.stdout)
        self.write("mod/a.py", "x = 1\nx2 = 2\nx3 = 3\n")
        self.write("mod/c.py", "z = 1\n")
        done = self.flow("simplify-growth", *self.growth_args(prep))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("- at prep: 2 file(s) changed, 2 insertion(s)(+), 0 deletion(s)(-)", done.stdout)
        self.assertIn("- now:     3 file(s) changed, 5 insertion(s)(+), 0 deletion(s)(-)", done.stdout)
        last = self.last_line(done)
        self.assertTrue(last.startswith("STOP:"), done.stdout)
        self.assertIn("2 to 5", last)
        self.assertIn("mod/a.py (+2)", last)
        self.assertIn("mod/c.py (+1)", last)
        self.assertNotIn("mod/b.py", last)

    def test_simplify_growth_counts_work_uncommitted_at_prep_as_already_there(self):
        self.branch_with({"mod/a.py": "x = 1\n"})
        self.write("mod/a.py", "x = 1\nx2 = 2\n")
        self.write("mod/b.py", "y = 1\n")
        prep = self.simplify_prep_with_base("mod")
        done = self.flow("simplify-growth", *self.growth_args(prep))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("- at prep: 2 file(s) changed, 3 insertion(s)(+)", done.stdout)
        self.assertTrue(self.last_line(done).startswith("NEXT:"), done.stdout)

    def test_simplify_growth_stop_on_a_grown_diff_still_carries_the_review_step(self):
        self.branch_with({"mod/a.py": "x = 1\n"})
        prep = self.simplify_prep_with_base("mod")
        self.write("mod/a.py", "x = 1\nx2 = 2\nx3 = 3\n")
        done = self.flow("simplify-growth", *self.growth_args(prep))
        self.assertEqual(done.returncode, 0, done.stderr)
        last = self.last_line(done)
        self.assertTrue(last.startswith("STOP:"), done.stdout)
        self.assertIn("/review", last)

    def test_simplify_growth_passes_when_the_fix_deletes_lines(self):
        self.branch_with({"mod/a.py": "x = 1\nx2 = 2\nx3 = 3\n", "mod/b.py": "y = 1\n"})
        prep = self.simplify_prep_with_base("mod")
        self.write("mod/a.py", "x = 1\n")
        done = self.flow("simplify-growth", *self.growth_args(prep))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("- at prep: 2 file(s) changed, 4 insertion(s)(+)", done.stdout)
        self.assertIn("- now:     2 file(s) changed, 2 insertion(s)(+)", done.stdout)
        self.assertTrue(self.last_line(done).startswith("NEXT:"), done.stdout)

    def test_simplify_growth_passes_when_the_fix_moves_a_body_into_a_new_file(self):
        body = "".join(f"value_number_{number} = compute_the_value({number})\n" for number in range(30))
        self.write("mod/a.py", body)
        self.commit_all("base")
        self.branch_with({"mod/b.py": "y = 1\n"})
        prep = self.simplify_prep_with_base("mod")
        self.write("mod/moved.py", body)
        self.write("mod/a.py", "")
        done = self.flow("simplify-growth", *self.growth_args(prep))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(self.last_line(done).startswith("NEXT:"), done.stdout)

    def test_simplify_growth_passes_when_the_fix_swaps_one_added_line_for_another(self):
        self.branch_with({"mod/a.py": "x = 1\nx2 = 2\n"})
        prep = self.simplify_prep_with_base("mod")
        self.write("mod/a.py", "x = 1\nx3 = 3\n")
        done = self.flow("simplify-growth", *self.growth_args(prep))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("- at prep: 1 file(s) changed, 2 insertion(s)(+)", done.stdout)
        self.assertIn("- now:     1 file(s) changed, 2 insertion(s)(+)", done.stdout)
        self.assertTrue(self.last_line(done).startswith("NEXT:"), done.stdout)

    def test_simplify_growth_with_a_before_tree_git_does_not_hold_exits_1_and_says_to_re_run_the_prep(self):
        self.branch_with({"mod/a.py": "x = 1\n"})
        merge_base = self.git("merge-base", "main", "HEAD").strip()
        done = self.flow("simplify-growth", "--merge-base", merge_base, "--before-tree", "0" * 40)
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertIn("re-run simplify-prep", done.stderr)

    def test_simplify_growth_with_a_merge_base_that_is_not_a_commit_exits_1(self):
        self.branch_with({"mod/a.py": "x = 1\n"})
        prep = self.simplify_prep_with_base("mod")
        before_tree = self.growth_args(prep)[3]
        done = self.flow("simplify-growth", "--merge-base", "0" * 40, "--before-tree", before_tree)
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertIn("is not a commit", done.stderr)

    def test_simplify_prep_diff_bounds_the_prompt_to_added_lines(self):
        self.write("mod/a.py", "a = 1\nb = 2\nc = 3\nd = 4\ne = 5\n")
        self.write("mod/z.py", "z = 1\nz2 = 2\nz3 = 3\n")
        self.commit_all("base")
        self.git("checkout", "-q", "-b", "feature")
        self.write("mod/a.py", "a = 1\nB = 2\nc = 3\nd = 4\nE = 5\nf = 6\n")
        self.write("mod/z.py", "z = 1\nz3 = 3\n")
        self.commit_all("edit")
        done = self.flow("simplify-prep", "mod", "--diff", "main")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("diff-scoped", done.stdout)
        self.assertNotIn("Pre-existing shape IS the target", done.stdout)
        self.assertIn("- mod/a.py (added lines: 2, 5-6)", done.stdout)
        self.assertNotIn("mod/z.py", done.stdout)
        self.assertIn("added lines since `main`", done.stdout)

    def test_simplify_prep_diff_lists_only_files_with_added_lines_and_whole_untracked_files(self):
        self.write("mod/a.py", "a = 1\n")
        self.commit_all("untouched by the branch")
        self.branch_with({"mod/b.py": "b = 1\nb2 = 2\nb3 = 3\n", "mod/c.py": "c = 1\n"})
        self.write("mod/d.py", "d = 1\n")
        done = self.flow("simplify-prep", "mod", "--diff", "main")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("- mod/b.py (added lines: 1-3)", done.stdout)
        self.assertIn("- mod/c.py (added lines: 1)", done.stdout)
        self.assertIn("- mod/d.py (added lines: untracked, whole file)", done.stdout)
        self.assertNotIn("- mod/a.py", done.stdout)

    def test_simplify_prep_diff_stops_when_no_file_of_the_target_changed(self):
        self.branch_with({"mod/a.py": "a = 1\n"})
        self.write("quiet/q.py", "q = 1\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "base")
        done = self.flow("simplify-prep", "quiet", "--diff", "HEAD")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("STOP: `quiet` holds no file with a line added since `HEAD`", done.stdout)
        self.assertNotIn("dispatch prompt", done.stdout)

    def unrelated_commit(self):
        """Commit on an orphan branch, then return to main: `lone` shares no history with HEAD."""
        self.git("checkout", "-q", "--orphan", "lone")
        self.write("lone.py", "x = 1\n")
        self.commit_all("lone")
        self.git("checkout", "-q", "main")

    def test_simplify_prep_diff_names_its_own_flag_when_the_ref_shares_no_history(self):
        self.write("mod/a.py", "a = 1\n")
        self.unrelated_commit()
        done = self.flow("simplify-prep", "mod", "--diff", "lone")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("STOP: lone and HEAD share no history", done.stdout)
        self.assertNotIn("--base", done.stdout)

    def test_simplify_prep_diff_skips_untracked_binary_files_and_symlinks(self):
        self.write("mod/a.py", "a = 1\n")
        self.commit_all("base")
        self.branch_with({"mod/b.py": "b = 1\n"})
        self.write_bytes("mod/bin.py", b"\x00\x01\x02")
        (self.repo / "mod" / "link.py").symlink_to("b.py")
        done = self.flow("simplify-prep", "mod", "--diff", "main")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("- mod/b.py (added lines: 1)", done.stdout)
        self.assertNotIn("mod/bin.py", done.stdout)
        self.assertNotIn("mod/link.py", done.stdout)

    def test_simplify_growth_leaves_an_untracked_binary_out_of_the_now_count(self):
        self.branch_with({"mod/a.py": "a = 1\n"})
        prep = self.simplify_prep_with_base("mod")
        self.write_bytes("mod/bin.py", b"\x00\x01\x02")
        done = self.flow("simplify-growth", *self.growth_args(prep))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("- now:     1 file(s) changed, 1 insertion(s)(+)", done.stdout)
        self.assertTrue(self.last_line(done).startswith("NEXT:"), done.stdout)

    def test_simplify_prep_diff_lists_an_uncommitted_edit_of_a_tracked_file(self):
        self.write("mod/a.py", "a = 1\nb = 2\nc = 3\nd = 4\ne = 5\nf = 6\ng = 7\nh = 8\n")
        self.commit_all("base")
        self.git("checkout", "-q", "-b", "feature")
        self.write("mod/a.py", "a = 1\nb = 2\nc = 3\nd = 4\ne = 5\nf = 6\nG = 7\nh = 8\n")
        done = self.flow("simplify-prep", "mod", "--diff", "main")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("- mod/a.py (added lines: 7)", done.stdout)

    def test_simplify_prep_diff_lists_the_files_of_two_targets(self):
        self.write("other/o.py", "o = 1\n")
        self.commit_all("base")
        self.branch_with({"mod/a.py": "a = 1\n", "other/o.py": "o = 1\no2 = 2\n"})
        done = self.flow("simplify-prep", "mod", "other", "--diff", "main")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("- mod/a.py (added lines: 1)", done.stdout)
        self.assertIn("- other/o.py (added lines: 2)", done.stdout)

    def test_simplify_prep_diff_stops_naming_the_target_with_no_added_lines_among_two(self):
        # Pins current behavior: one quiet target stops the whole prep.
        self.write("other/o.py", "o = 1\n")
        self.commit_all("base")
        self.branch_with({"mod/a.py": "a = 1\n"})
        done = self.flow("simplify-prep", "mod", "other", "--diff", "main")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("STOP: `other` holds no file with a line added since `main`", done.stdout)

    def test_simplify_prep_diff_keeps_a_file_under_a_folder_named_b(self):
        self.write("b/z.py", "z = 1\n")
        self.commit_all("base")
        self.branch_with({"b/m.py": "m = 1\n"})
        done = self.flow("simplify-prep", "b", "--diff", "main")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("- b/m.py (added lines: 1)", done.stdout)

    def test_simplify_prep_without_a_base_still_prints_the_prompt_and_no_growth_check(self):
        self.write("mod/a.py", "a = 1\n")
        done = self.flow("simplify-prep", "mod")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Branch diff: not recorded", done.stdout)
        self.assertIn("no base found", done.stdout)
        self.assertNotIn("Growth check", done.stdout)
        self.assertIn("dispatch prompt", done.stdout)

    def test_simplify_prep_without_diff_survives_a_base_that_cannot_be_read(self):
        self.git("checkout", "-q", "--orphan", "lone")
        self.git("rm", "-rfq", "--cached", ".")
        self.write("mod/a.py", "a = 1\n")
        done = self.flow("simplify-prep", "mod")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Branch diff: not recorded", done.stdout)
        self.assertIn("dispatch prompt", done.stdout)

    def test_simplify_prep_diff_from_a_subfolder_matches_files_outside_the_cwd(self):
        self.branch_with({"mod/a.py": "a = 1\n", "sub/s.py": "s = 1\n"})
        done = self.flow("simplify-prep", "../mod", "--diff", "main", cwd=self.repo / "sub")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("added lines: 1", done.stdout)
        self.assertNotIn("holds no file with a line added", done.stdout)

    def test_simplify_prep_diff_refuses_a_ref_that_is_not_a_commit(self):
        self.write("mod/a.py", "a = 1\n")
        done = self.flow("simplify-prep", "mod", "--diff", "no-such-ref")
        self.assertEqual(done.returncode, 1)
        self.assertIn("--diff no-such-ref is not a commit", done.stderr)

    def test_simplify_prep_without_diff_keeps_the_whole_module_bound(self):
        self.branch_with({"mod/a.py": "a = 1\n"})
        done = self.flow("simplify-prep", "mod")
        self.assertIn("Pre-existing shape IS the target", done.stdout)
        self.assertNotIn("added lines:", done.stdout)

    def test_simplify_prep_slices_along_module_folders_and_drops_test_index_and_style_files(self):
        for module, count in (("a", 12), ("b", 12), ("c", 6)):
            for index in range(count):
                self.write(f"mod/{module}/f{index:02d}.py", "x = 1\n")
        self.write("mod/a/test_a.py", "x = 1\n")
        self.write("mod/b/index.ts", "x = 1\n")
        self.write("mod/c/theme.scss", "x {}\n")
        self.write("mod/__init__.py", "")
        self.git("add", "-A")
        listed = []
        outputs = []
        for number in ("1", "2"):
            done = self.flow("simplify-prep", "mod", "--slice", number)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn("split into 2 slices", done.stdout)
            self.assertIn("1 test, 2 index, 1 style, 0 generated file(s)", done.stdout)
            self.assertIn("(30 source file(s))", done.stdout)
            outputs.append(done.stdout)
            listed.append(re.findall(r"^- (mod/\S+)$", done.stdout, re.M))
        self.assertIn("modules: mod/a, mod/b;", outputs[0])
        self.assertIn("modules: mod/c;", outputs[1])
        for name in ("test_a.py", "index.ts", "theme.scss", "__init__.py"):
            self.assertFalse(any(name in path for paths in listed for path in paths), name)
        self.assertEqual(sum(len(paths) for paths in listed), 30)
        for module in ("a", "b", "c"):
            self.assert_folder_whole(listed, f"mod/{module}/")
        self.assertEqual(self.flow("simplify-prep", "mod", "--slice", "3").returncode, 1)

    def test_simplify_prep_drops_generated_files_and_does_not_list_them(self):
        self.write("mod/a.py", "x = 1\n")
        self.write("mod/dist/bundle.js", "x = 1\n")
        self.write("mod/package-lock.json", "{}\n")
        self.git("add", "-A")
        done = self.flow("simplify-prep", "mod")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("0 test, 0 index, 0 style, 2 generated file(s)", done.stdout)
        self.assertIn("(1 source file(s))", done.stdout)
        self.assertNotIn("bundle.js", done.stdout)
        self.assertNotIn("package-lock.json", done.stdout)

    def test_simplify_prep_with_only_test_index_or_style_files_stops(self):
        self.write("mod/test_a.py", "x = 1\n")
        self.write("mod/index.js", "x = 1\n")
        self.write("mod/a.css", "x {}\n")
        self.git("add", "-A")
        done = self.flow("simplify-prep", "mod")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("STOP:", done.stdout)
        self.assertIn("`mod`", done.stdout)
        self.assertIn("only test, index, style or generated files", done.stdout)
        self.assertIn("1 test, 1 index, 1 style, 0 generated", done.stdout)
        self.assertNotIn("dispatch prompt", done.stdout)

    def listed_slices(self, *targets):
        """The files each slice lists, for every slice of a simplify-prep call, in slice order."""
        slices = []
        number = 1
        while True:
            done = self.flow("simplify-prep", *targets, "--slice", str(number))
            if done.returncode != 0:
                return slices
            files = re.findall(r"^- (\S.*)$", done.stdout, re.M)
            self.assertLessEqual(len(files), 25, f"slice {number} is over the file limit")
            slices.append(files)
            number += 1

    def assert_folder_whole(self, slices, folder):
        holders = [files for files in slices if any(path.startswith(folder) for path in files)]
        self.assertEqual(len(holders), 1, f"{folder} was cut across slices")

    def test_simplify_plan_rejects_a_listed_file_outside_its_target(self):
        module = load_script_module()
        with self.assertRaises(module.simplify_flow.simplify_slices.SliceError) as caught:
            module.simplify_flow.simplify_slices.plan_slices([("mod", ["other/a.py"])], 25)
        self.assertIn("other/a.py", str(caught.exception))
        self.assertIn("mod", str(caught.exception))

    def test_simplify_prep_reports_a_file_outside_its_target_as_a_flow_error(self):
        module = load_script_module()
        opts = mock.Mock(slice=1)
        with self.assertRaises(module.RefactorFlowError) as caught:
            module.simplify_flow.simplify_report(opts, [("mod", ["other/a.py"])], str(self.repo), None, "", {})
        self.assertIn("simplify-prep:", str(caught.exception))
        self.assertIn("other/a.py", str(caught.exception))

    def test_simplify_prep_splits_an_over_limit_module_by_its_subfolders(self):
        for folder in ("x", "y"):
            for index in range(15):
                self.write(f"mod/big/{folder}/f{index:02d}.py", "x = 1\n")
        self.write("mod/loose.py", "x = 1\n")
        self.git("add", "-A")
        slices = self.listed_slices("mod")
        self.assertEqual(len(slices), 2)
        self.assert_folder_whole(slices, "mod/big/x/")
        self.assert_folder_whole(slices, "mod/big/y/")
        self.assertEqual(sum(files.count("mod/loose.py") for files in slices), 1)
        self.assertEqual(sum(len(files) for files in slices), 31)
        self.assertEqual(sorted(slices[0]), [f"mod/big/x/f{index:02d}.py" for index in range(15)])
        self.assertEqual(
            sorted(slices[1]), sorted([f"mod/big/y/f{index:02d}.py" for index in range(15)] + ["mod/loose.py"])
        )

    def test_simplify_prep_dot_target_keeps_module_folders_whole(self):
        for folder in ("a", "b"):
            for index in range(15):
                self.write(f"{folder}/f{index:02d}.py", "x = 1\n")
        self.git("add", "-A")
        slices = self.listed_slices(".")
        self.assertEqual(len(slices), 2)
        self.assert_folder_whole(slices, "a/")
        self.assert_folder_whole(slices, "b/")

    def test_simplify_prep_absolute_target_keeps_module_folders_whole(self):
        for folder in ("a", "b"):
            for index in range(15):
                self.write(f"mod/{folder}/f{index:02d}.py", "x = 1\n")
        self.git("add", "-A")
        done = self.flow("simplify-prep", str(self.repo / "mod"))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("modules: mod/a;", done.stdout)
        self.assertEqual(len(re.findall(r"^- mod/a/", done.stdout, re.M)), 15)

    def test_simplify_prep_stops_on_a_target_outside_the_repo(self):
        outside = self.temp_root / "elsewhere"
        outside.mkdir()
        (outside / "a.py").write_text("x = 1\n")
        self.write("mod/a.py", "x = 1\n")
        self.git("add", "-A")
        done = self.flow("simplify-prep", str(outside))
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("git ls-files failed", done.stderr)
        self.assertIn(str(outside), done.stderr)
        self.assertIn("outside repository", done.stderr)
        self.assertNotIn("dispatch prompt", done.stdout)

    def test_simplify_prep_counts_files_once_across_overlapping_folder_targets(self):
        for index in range(3):
            self.write(f"mod/a/f{index}.py", "x = 1\n")
        for index in range(2):
            self.write(f"mod/b/f{index}.py", "x = 1\n")
        self.git("add", "-A")
        done = self.flow("simplify-prep", "mod", "mod/a")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("(5 source file(s))", done.stdout)
        self.assertEqual(done.stdout.count("- mod/a/f0.py"), 1)

    def test_simplify_prep_names_a_missing_target_in_a_multi_target_call(self):
        self.write("mod/a.py", "x = 1\n")
        self.git("add", "-A")
        done = self.flow("simplify-prep", "mod", "ghost")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("STOP:", done.stdout)
        self.assertIn("ghost", done.stdout)
        self.assertNotIn("dispatch prompt", done.stdout)

    def test_simplify_prep_lists_non_ascii_and_spaced_files_and_dedupes_overlap(self):
        self.write("mod/café.py", "x = 1\n")
        self.write("mod/a b.py", "x = 1\n")
        self.git("add", "-A")
        done = self.flow("simplify-prep", "mod", "mod/café.py")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.count("- mod/café.py"), 1)
        self.assertIn("- mod/a b.py", done.stdout)
        self.assertIn("(2 source file(s))", done.stdout)

    def test_sliced_simplify_prep_run_row_counts_only_the_slice_files(self):
        for index in range(30):
            self.write(f"mod/f{index:02d}.py", "x = 1\ny = 2\n")
        self.git("add", "-A")
        done = self.flow("simplify-prep", "mod", "--slice", "2")
        slice_files = [line for line in done.stdout.splitlines() if line.startswith("- mod/")]
        self.assertEqual(len(slice_files), 5)
        self.assertEqual(self.diff_loc(done), "10")

    # -------------------------------------------------------------------- walk
    def test_walk_every_state_and_verb_ends_with_next_or_stop(self):
        def push_feature():
            origin = self.temp_root / "walk-origin.git"
            self.git("init", "-q", "--bare", "-b", "main", str(origin), cwd=self.temp_root)
            self.git("remote", "add", "origin", str(origin))
            self.git("push", "-q", "origin", "main")
            self.git("push", "-q", "-u", "origin", "feature")

        def checkout_orphan():
            self.git("checkout", "-q", "--orphan", "lone")
            self.write("lone.py", "z = 1\n")
            self.commit_all("lone")

        cases = [
            ("clean main", None),
            ("feature branch", lambda: self.branch_with({"feature.py": "x = 1\n"})),
            ("pushed feature branch", push_feature),
            ("orphan branch", checkout_orphan),
        ]
        for state, setup in cases:
            if setup:
                setup()
            self.write("src/a.py", "x = 1\n")
            self.git("add", "-A")
            verbs = [
                ("branch-prep",),
                ("audit-prep", "src"),
                ("audit-prep", "ghost"),
                ("simplify-prep", "src"),
                ("simplify-prep", "src", "ghost"),
            ]
            for verb in verbs:
                done = self.flow(*verb, extra_env={"REFACTOR_JSCPD_CMD": "/nonexistent-jscpd"})
                label = f"{state}: {' '.join(verb[:4])}"
                self.assertEqual(done.returncode, 0, f"{label}: {done.stderr}")
                self.assertRegex(self.last_line(done), r"^(NEXT|STOP): ", label)

            if state == "pushed feature branch":
                pushed = self.flow("branch-prep")
                self.assertIn("- feature.py", pushed.stdout)
                self.assertIn("base `origin/main`", pushed.stdout)

            prep = self.flow("simplify-prep", "src")
            prints_growth_check = state in ("feature branch", "pushed feature branch")
            self.assertEqual("Growth check" in prep.stdout, prints_growth_check, state)
            if prints_growth_check:
                done = self.flow("simplify-growth", *self.growth_args(prep))
                self.assertEqual(done.returncode, 0, f"{state}: {done.stderr}")
                self.assertRegex(self.last_line(done), r"^(NEXT|STOP): ", state)


if __name__ == "__main__":
    unittest.main()
