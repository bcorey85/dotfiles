"""merge_gate_paths.py and path_list.py: the landable-path list, excluded files and names, the rule-prose pattern."""
import importlib.util
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import git_raw_diff
import owner_lines
import path_list

SCRIPT = toolkit_paths.MERGE_GATE_PATHS_SCRIPT
_spec = importlib.util.spec_from_file_location("merge_gate_paths_under_test", SCRIPT)
merge_gate_paths = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(merge_gate_paths)

NULL_SHA = "0" * 40
PLANNED_EXCLUDED_FILES = (
    "claude/.claude/scripts/tools/merge_gate.py", "claude/.claude/scripts/tools/merge_gate_revert.py",
    "claude/.claude/scripts/tools/land_lane.py",
    "claude/.claude/scripts/lib/land_lane_calls.py", "claude/.claude/scripts/lib/merge_gate_paths.py",
    "claude/.claude/scripts/lib/merge_gate_state.py",
    "claude/.claude/scripts/lib/path_list.py", "claude/.claude/scripts/lib/github_run.py",
    "claude/.claude/scripts/tools/suite_receipt.py", "tests/run.sh", ".claude/merge-gate-paths",
    "claude/.claude/scripts/bash-safety-gate.sh", "claude/.claude/scripts/write-edit-safety-gate.sh",
    "claude/.claude/scripts/gates/git_discipline_gate.py", "claude/.claude/scripts/tools/hook-python",
    "claude/.claude/scripts/tools/pull_keep_index.py", "claude/.claude/scripts/tools/rule-anchors.sh",
    "claude/.claude/scripts/tools/repo-name", "claude/.claude/scripts/review/verify_common.py")
SCRIPTS_MD_BEFORE = "# T\n\n## Owners\n\n- Fact one: `lib/a.py`\n"


def run_check(*arguments, cwd=None):
    return subprocess.run([sys.executable, str(SCRIPT), "check", *arguments], capture_output=True, text=True,
                          cwd=cwd, check=False)


def git(repo, *arguments):
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
    subprocess.run(["git", *identity, *arguments], cwd=repo, check=True, capture_output=True, text=True)


def raw_entry(status, *paths, old_sha="a" * 40, new_sha="b" * 40):
    return git_raw_diff.RawEntry("100644", "100644", old_sha, new_sha, status, tuple(paths))


def blobs_from(texts):
    """A blob_text function over {sha: text}; the null sha and an unknown sha read as None."""
    return lambda sha: texts.get(sha)


class CheckCommandTests(unittest.TestCase):
    def test_committed_file_passes(self):
        committed = toolkit_paths.REPO_ROOT / merge_gate_paths.GATE_PATHS_FILE
        done = run_check(str(committed))
        self.assertEqual((done.returncode, done.stdout), (0, ""))

    def test_default_file_is_the_repo_top_list(self):
        done = run_check(cwd=toolkit_paths.REPO_ROOT / "tests")
        self.assertEqual((done.returncode, done.stdout), (0, ""))

    def test_each_bad_form_names_file_and_line(self):
        for bad in ("tests/*", "a/../b", "/abs/path", "./rel", "a//b"):
            with self.subTest(bad=bad), tempfile.TemporaryDirectory() as scratch:
                listed = pathlib.Path(scratch) / "list"
                listed.write_text(f"# note\ngood/\n{bad}\n")
                done = run_check(str(listed))
                self.assertEqual(done.returncode, 1, bad)
                self.assertTrue(done.stdout.startswith(f"{listed}:3: entry {bad!r} is not "), done.stdout)

    def test_missing_file_exits_one(self):
        with tempfile.TemporaryDirectory() as scratch:
            missing = pathlib.Path(scratch) / "absent"
            done = run_check(str(missing))
            self.assertEqual(done.returncode, 1)
            self.assertIn(str(missing), done.stdout)

    def test_usage_errors_exit_two(self):
        for arguments in ([], ["list"], ["check", "a", "b"]):
            with self.subTest(arguments=arguments):
                done = subprocess.run([sys.executable, str(SCRIPT), *arguments], capture_output=True, text=True,
                                      check=False)
                self.assertEqual(done.returncode, 2)


class CommittedGatePathsTests(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.repo = pathlib.Path(self.scratch.name)
        git(self.repo, "init", "-q", "-b", "master")
        (self.repo / ".claude").mkdir()
        self.listed = self.repo / merge_gate_paths.GATE_PATHS_FILE

    def commit_list(self, text):
        self.listed.write_text(text)
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", "list")

    def test_reads_the_revision_not_the_work_tree(self):
        self.commit_list("tests/\n")
        self.listed.write_text("tests/\nsecrets/\n")
        entries = merge_gate_paths.committed_gate_paths(self.repo, "HEAD")
        self.assertEqual(entries, ["tests/"])

    def test_missing_list_names_revision_and_file(self):
        (self.repo / "other").write_text("x")
        git(self.repo, "add", "other")
        git(self.repo, "commit", "-q", "-m", "other")
        with self.assertRaises(merge_gate_paths.MergeGatePathsError) as raised:
            merge_gate_paths.committed_gate_paths(self.repo, "HEAD")
        self.assertIn("HEAD:.claude/merge-gate-paths", str(raised.exception))

    def test_unknown_revision_raises(self):
        self.commit_list("tests/\n")
        with self.assertRaises(merge_gate_paths.MergeGatePathsError) as raised:
            merge_gate_paths.committed_gate_paths(self.repo, "no-such-rev")
        self.assertTrue(str(raised.exception).startswith("no-such-rev:.claude/merge-gate-paths"), str(raised.exception))

    def test_each_bad_entry_gets_a_line(self):
        self.commit_list("good/\n../up\nglob*\n")
        with self.assertRaises(merge_gate_paths.MergeGatePathsError) as raised:
            merge_gate_paths.committed_gate_paths(self.repo, "HEAD")
        lines = str(raised.exception).splitlines()
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].startswith("HEAD:.claude/merge-gate-paths:2: "), lines)
        self.assertTrue(lines[1].startswith("HEAD:.claude/merge-gate-paths:3: "), lines)


class OutsideGatePathsTests(unittest.TestCase):
    def test_folder_and_exact_file_entries(self):
        entries = ["tests/scripts/", "docs/one.md"]
        paths = ["tests/scripts/a.py", "tests/scriptsx/a.py", "docs/one.md", "docs/one.md.bak", "docs/two.md",
                 "tests/run.sh"]
        outside = merge_gate_paths.outside_gate_paths(paths, entries)
        self.assertEqual(outside, ["docs/one.md.bak", "docs/two.md", "tests/run.sh", "tests/scriptsx/a.py"])

    def test_no_entries_leaves_every_path_outside(self):
        self.assertEqual(merge_gate_paths.outside_gate_paths(["b", "a"], []), ["a", "b"])


class ExcludedEntriesTests(unittest.TestCase):
    def excluded(self, entries, texts=None):
        return merge_gate_paths.excluded_entries(entries, blobs_from(texts or {}))

    def test_the_excluded_files_are_the_planned_set(self):
        expected = merge_gate_paths.STATIC_EXCLUDED_FILES | merge_gate_paths.imported_script_files(
            merge_gate_paths.IMPORT_WALK_ROOTS
        )
        self.assertEqual(set(merge_gate_paths.EXCLUDED_FILES), expected)
        self.assertTrue(set(PLANNED_EXCLUDED_FILES).issubset(merge_gate_paths.EXCLUDED_FILES))
        for transitive in (
            "claude/.claude/scripts/lib/launched_command.py",
            "claude/.claude/scripts/lib/shell_command.py",
            "claude/.claude/scripts/lib/shell_command_words.py",
            "claude/.claude/scripts/lib/shell_statements.py",
            "claude/.claude/scripts/lib/memory_cap_scope.py",
            "claude/.claude/scripts/lib/git_raw_diff.py",
            "claude/.claude/scripts/lib/script_utils.py",
        ):
            self.assertIn(transitive, merge_gate_paths.EXCLUDED_FILES)

    def test_import_walk_follows_new_transitive_imports(self):
        with tempfile.TemporaryDirectory() as scratch:
            scripts_dir = pathlib.Path(scratch)
            (scripts_dir / "tools").mkdir()
            (scripts_dir / "lib").mkdir()
            (scripts_dir / "tools" / "root_gate.py").write_text("import mid_mod\n")
            (scripts_dir / "lib" / "mid_mod.py").write_text("from leaf_mod import helper\n")
            (scripts_dir / "lib" / "leaf_mod.py").write_text("helper = 1\n")
            walked = merge_gate_paths.imported_script_files(
                ("claude/.claude/scripts/tools/root_gate.py",), scripts_dir=scripts_dir
            )
            self.assertEqual(
                walked,
                {
                    "claude/.claude/scripts/tools/root_gate.py",
                    "claude/.claude/scripts/lib/mid_mod.py",
                    "claude/.claude/scripts/lib/leaf_mod.py",
                },
            )

    def test_every_excluded_file_is_excluded(self):
        for path in sorted(PLANNED_EXCLUDED_FILES):
            with self.subTest(path=path):
                self.assertEqual(self.excluded([raw_entry("M", path)]), [(path, "excluded file")])

    def test_every_excluded_name_is_excluded_when_nested(self):
        for name in sorted(merge_gate_paths.EXCLUDED_NAMES):
            path = f"claude/.claude/scripts/lib/deep/{name}"
            with self.subTest(name=name):
                self.assertEqual(self.excluded([raw_entry("A", path)]), [(path, f"excluded name {name}")])

    def test_excluded_names_hold_the_prompt_markdown_names(self):
        for name in ("settings.json", "settings.local.json", "orchestration.md", "CLAUDE.md", "AGENTS.md",
                     "CLAUDE.local.md"):
            self.assertIn(name, merge_gate_paths.EXCLUDED_NAMES)

    def test_rename_away_from_an_excluded_path_is_excluded(self):
        old = "claude/.claude/scripts/tools/land_lane.py"
        found = self.excluded([raw_entry("R100", old, "claude/.claude/scripts/tools/other.py")])
        self.assertEqual(found, [(old, "excluded file")])

    def test_rename_onto_an_excluded_path_is_excluded(self):
        new = "docs/CLAUDE.md"
        found = self.excluded([raw_entry("R090", "docs/notes.md", new)])
        self.assertEqual(found, [(new, "excluded name CLAUDE.md")])

    def test_plain_paths_pass_and_result_is_sorted(self):
        entries = [raw_entry("M", "tests/scripts/test_a.py"), raw_entry("M", "z/settings.json"),
                   raw_entry("M", "a/orchestration.md")]
        found = self.excluded(entries)
        self.assertEqual(found, [("a/orchestration.md", "excluded name orchestration.md"),
                                 ("z/settings.json", "excluded name settings.json")])

    def scripts_md_entry(self, status, before, after):
        old_sha = "1" * 40 if before is not None else NULL_SHA
        new_sha = "2" * 40 if after is not None else NULL_SHA
        entry = raw_entry(status, owner_lines.SCRIPTS_CLAUDE_MD, old_sha=old_sha, new_sha=new_sha)
        return entry, blobs_from({"1" * 40: before, "2" * 40: after})

    def test_owner_lines_only_edit_of_scripts_claude_md_passes(self):
        after = SCRIPTS_MD_BEFORE + "- Fact two: `lib/b.py`\n"
        entry, blobs = self.scripts_md_entry("M", SCRIPTS_MD_BEFORE, after)
        self.assertEqual(merge_gate_paths.excluded_entries([entry], blobs), [])

    def test_prose_edit_add_and_delete_of_scripts_claude_md_are_excluded(self):
        prose = SCRIPTS_MD_BEFORE + "A prose line.\n"
        cases = {"prose edit": ("M", SCRIPTS_MD_BEFORE, prose), "add": ("A", None, SCRIPTS_MD_BEFORE),
                 "delete": ("D", SCRIPTS_MD_BEFORE, None)}
        for label, (status, before, after) in cases.items():
            with self.subTest(label=label):
                entry, blobs = self.scripts_md_entry(status, before, after)
                found = merge_gate_paths.excluded_entries([entry], blobs)
                self.assertEqual(found, [(owner_lines.SCRIPTS_CLAUDE_MD, merge_gate_paths.REASON_SCRIPTS_MD)])

    def test_unreadable_blob_of_modified_scripts_claude_md_is_excluded(self):
        entry, _blobs = self.scripts_md_entry("M", SCRIPTS_MD_BEFORE, SCRIPTS_MD_BEFORE + "- Fact: `lib/b.py`\n")
        cases = {"both blobs unreadable": blobs_from({}),
                 "new blob unreadable": blobs_from({"1" * 40: SCRIPTS_MD_BEFORE}),
                 "old blob unreadable": blobs_from({"2" * 40: SCRIPTS_MD_BEFORE})}
        for label, blobs in cases.items():
            with self.subTest(label=label):
                found = merge_gate_paths.excluded_entries([entry], blobs)
                self.assertEqual(found, [(owner_lines.SCRIPTS_CLAUDE_MD, merge_gate_paths.REASON_SCRIPTS_MD)])

    def test_other_claude_md_stays_excluded_by_name(self):
        path = "claude/.claude/CLAUDE.md"
        self.assertEqual(self.excluded([raw_entry("M", path)]), [(path, "excluded name CLAUDE.md")])


class RuleProsePathsTests(unittest.TestCase):
    def test_matches_agents_skills_rules_and_top_level_markdown(self):
        paths = ["claude/.claude/agents/a.md", "claude/.claude/skills/s/SKILL.md", "claude/.claude/rules/r.md",
                 "claude/.claude/top.md", "claude/.claude/scripts/lib/x.md", "claude/.claude/sub/y.md",
                 "docs/a.md", "claude/.claude/top.txt"]
        found = merge_gate_paths.rule_prose_paths(paths)
        self.assertEqual(found, ["claude/.claude/agents/a.md", "claude/.claude/rules/r.md",
                                 "claude/.claude/skills/s/SKILL.md", "claude/.claude/top.md"])

    def test_pattern_equals_the_pre_commit_hook_drift_pattern(self):
        hook = (toolkit_paths.REPO_ROOT / ".githooks" / "pre-commit").read_text()
        found = re.search(r"^drift_pattern='([^']*)'$", hook, re.MULTILINE)
        self.assertIsNotNone(found, "no drift_pattern= line in .githooks/pre-commit")
        self.assertEqual(merge_gate_paths.RULE_PROSE_PATTERN, found.group(1))


class CommittedConfigTests(unittest.TestCase):
    def test_the_committed_path_list_holds_the_planned_entries(self):
        text = (toolkit_paths.REPO_ROOT / merge_gate_paths.GATE_PATHS_FILE).read_text()
        entries = [entry for _, entry in path_list.list_entries(text)]
        self.assertEqual(
            entries,
            [
                "claude/.claude/scripts/",
                "claude/.claude/skills/",
                "claude/.claude/agents/",
                "claude/.claude/rules/",
                "tests/scripts/",
                "docs/changes/",
                "docs/rule-anchors.md",
                "scripts/.local/bin/",
            ],
        )


class PathListTests(unittest.TestCase):
    def test_list_entries_skips_blank_and_comment_lines_with_numbers(self):
        text = "# c\n\n  a/b/  \nfile.py\n   # indented comment\n"
        self.assertEqual(path_list.list_entries(text), [(3, "a/b/"), (4, "file.py")])

    def test_entry_error_accepts_literals_and_rejects_the_rest(self):
        for good in ("a/", "a/b.py", "a b/c"):
            self.assertIsNone(path_list.entry_error(good), good)
        for bad in ("*", "a?", "a[1]", "{a}", "a]", "a}", "$x", "`x`", "~", "a\\b", "/a", "./a", "a/./b", "a/../b",
                    "..", "a//b", "a\nb"):
            self.assertIn(path_list.ENTRY_FORM, path_list.entry_error(bad) or "", repr(bad))

    def test_list_errors_name_the_line(self):
        errors = path_list.list_errors("ok/\n*.py\n", "lst")
        self.assertEqual(len(errors), 1)
        self.assertTrue(errors[0].startswith("lst:2: entry '*.py' is not "), errors)

    def test_matches_entry_folder_prefix_versus_exact_file(self):
        self.assertTrue(path_list.matches_entry("a/b.py", "a/"))
        self.assertFalse(path_list.matches_entry("ab/c.py", "a/"))
        self.assertTrue(path_list.matches_entry("a", "a"))
        self.assertFalse(path_list.matches_entry("a/b", "a"))


if __name__ == "__main__":
    unittest.main()
