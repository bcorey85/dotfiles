import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import toolkit_paths

SCRIPT = pathlib.Path(os.environ.get("PLAN_BASE_SCRIPT") or toolkit_paths.CODE_DIR / "plan_base.py")
sys.path.insert(0, str(SCRIPT.parent))
sys.path.insert(1, str(toolkit_paths.LIB_DIR))
import plan_base  # noqa: E402
from git_tree_files import GitTreeError  # noqa: E402


def git(repo, *args):
    identity = ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
    done = subprocess.run(["git", "-C", str(repo), *identity, *args], capture_output=True, text=True, check=True)
    return done.stdout.strip()


def commit_files(repo, message, files):
    for name, text in files.items():
        target = pathlib.Path(repo) / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


class PlanBaseTest(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.holder = pathlib.Path(os.path.realpath(holder.name))
        self.repo = self.holder / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")

    def test_the_base_is_the_parent_of_the_adding_commit_whatever_later_edits_do(self):
        first = commit_files(self.repo, "one", {"a.py": "1\n"})
        commit_files(self.repo, "plan", {"docs/plans/p/plan.md": "plan\n"})
        commit_files(self.repo, "edit", {"docs/plans/p/plan.md": "plan v2\n", "b.py": "2\n"})
        base = plan_base.PlanBase(self.repo, self.repo / "docs" / "plans" / "p" / "plan.md")
        self.assertEqual(base.commit(), first)
        self.assertEqual(base.short(), first[:12])
        self.assertEqual(base.paths(), frozenset({"a.py"}))
        self.assertIsInstance(base.paths(), frozenset)
        self.assertEqual([item.path for item in base.files()], ["a.py"])

    def test_a_re_added_plan_uses_the_parent_of_its_first_add(self):
        first = commit_files(self.repo, "one", {"a.py": "1\n"})
        commit_files(self.repo, "plan", {"plan.md": "x\n"})
        git(self.repo, "rm", "-q", "plan.md")
        git(self.repo, "commit", "-q", "-m", "drop")
        commit_files(self.repo, "plan again", {"plan.md": "y\n"})
        self.assertEqual(plan_base.PlanBase(self.repo, self.repo / "plan.md").commit(), first)

    def test_a_plan_path_with_a_glob_character_is_matched_literally(self):
        first = commit_files(self.repo, "one", {"a.py": "1\n"})
        commit_files(self.repo, "other", {"docs/plans/p1/plan.md": "x\n"})
        commit_files(self.repo, "plan", {"docs/plans/p[1]/plan.md": "x\n"})
        base = plan_base.PlanBase(self.repo, self.repo / "docs" / "plans" / "p[1]" / "plan.md")
        self.assertNotEqual(base.commit(), first)
        self.assertEqual(base.commit(), git(self.repo, "rev-parse", "HEAD~1"))

    def test_a_log_follow_config_does_not_change_the_base(self):
        first = commit_files(self.repo, "one", {"a.py": "1\n"})
        commit_files(self.repo, "plan", {"old/plan.md": "plan text that is long enough to match\n" * 5})
        git(self.repo, "mv", "old/plan.md", "plan.md")
        git(self.repo, "commit", "-q", "-m", "move")
        git(self.repo, "config", "log.follow", "true")
        base = plan_base.PlanBase(self.repo, self.repo / "plan.md")
        self.assertEqual(base.commit(), git(self.repo, "rev-parse", "HEAD~1"))
        self.assertNotEqual(base.commit(), first)

    def test_an_uncommitted_plan_and_a_plan_outside_the_repo_use_head(self):
        head = commit_files(self.repo, "one", {"a.py": "1\n"})
        (self.repo / "new_plan.md").write_text("x\n")
        outside = self.holder / "outside.md"
        outside.write_text("x\n")
        self.assertEqual(plan_base.PlanBase(self.repo, self.repo / "new_plan.md").commit(), head)
        self.assertEqual(plan_base.PlanBase(self.repo, outside).commit(), head)

    def test_a_symlinked_repo_dir_is_resolved(self):
        head = commit_files(self.repo, "one", {"a.py": "1\n"})
        link = self.holder / "link"
        os.symlink(self.repo, link)
        base = plan_base.PlanBase(link, link / "plan.md")
        self.assertEqual(base.repo_dir, self.repo)
        self.assertIsInstance(base.repo_dir, pathlib.Path)
        self.assertEqual(base.commit(), head)

    def test_the_root_commit_that_adds_the_plan_has_no_readable_parent(self):
        added = commit_files(self.repo, "root", {"plan.md": "x\n"})
        base = plan_base.PlanBase(self.repo, self.repo / "plan.md")
        with self.assertRaises(GitTreeError) as raised:
            base.commit()
        self.assertIn(f"{added[:12]} has no readable parent (first commit or shallow clone)", str(raised.exception))

    def test_a_depth_one_clone_has_no_readable_parent(self):
        commit_files(self.repo, "one", {"a.py": "1\n"})
        commit_files(self.repo, "plan", {"plan.md": "x\n"})
        clone = self.holder / "clone"
        subprocess.run(["git", "clone", "-q", "--depth", "1", f"file://{self.repo}", str(clone)], check=True,
                       capture_output=True)
        with self.assertRaises(GitTreeError) as raised:
            plan_base.PlanBase(clone, clone / "plan.md").commit()
        self.assertIn("no readable parent", str(raised.exception))

    def test_the_base_lookup_in_a_treeless_clone_is_not_read_and_fetches_nothing(self):
        commit_files(self.repo, "one", {"a.py": "1\n"})
        commit_files(self.repo, "plan", {"plan.md": "x\n"})
        git(self.repo, "config", "uploadpack.allowFilter", "true")
        clone = self.holder / "clone"
        subprocess.run(["git", "clone", "-q", "--no-checkout", "--filter=tree:0", f"file://{self.repo}", str(clone)],
                       check=True, capture_output=True)
        before = git(clone, "count-objects", "-v")
        with self.assertRaises(GitTreeError) as raised:
            plan_base.PlanBase(clone, clone / "plan.md").commit()
        self.assertIn("unable to read tree", str(raised.exception))
        self.assertEqual(git(clone, "count-objects", "-v"), before)

    def test_a_repo_with_no_commit_raises(self):
        with self.assertRaises(GitTreeError) as raised:
            plan_base.PlanBase(self.repo, self.repo / "plan.md").commit()
        self.assertIn("the repo has no commit", str(raised.exception))

    def test_no_git_on_the_path_raises(self):
        commit_files(self.repo, "one", {"a.py": "1\n"})
        empty = self.holder / "empty"
        empty.mkdir()
        with (
            mock.patch.dict(os.environ, {"PATH": str(empty)}),
            self.assertRaises(GitTreeError) as raised,
        ):
            plan_base.PlanBase(self.repo, self.repo / "a.py").commit()
        self.assertIn("cannot run git", str(raised.exception))

    def test_a_show_root_config_does_not_hide_a_plan_added_in_the_root_commit(self):
        commit_files(self.repo, "plan", {"plan.md": "x\n"})
        git(self.repo, "config", "log.showRoot", "false")
        with self.assertRaises(GitTreeError) as raised:
            plan_base.PlanBase(self.repo, self.repo / "plan.md").commit()
        self.assertIn("has no readable parent", str(raised.exception))

    def test_each_answer_and_each_error_is_cached(self):
        first = commit_files(self.repo, "one", {"a.py": "1\n"})
        commit_files(self.repo, "plan", {"plan.md": "x\n"})
        base = plan_base.PlanBase(self.repo, self.repo / "plan.md")
        self.assertEqual(base.commit(), first)
        commit_files(self.repo, "two", {"c.py": "3\n"})
        self.assertEqual(base.commit(), first)
        self.assertEqual(base.paths(), {"a.py"})

        broken = plan_base.PlanBase(self.holder, self.holder / "x.md")
        with self.assertRaises(GitTreeError) as first_error:
            broken.commit()
        with self.assertRaises(GitTreeError) as second_error:
            broken.commit()
        self.assertIs(first_error.exception, second_error.exception)


class NotReadTextTest(unittest.TestCase):
    def test_not_read_line_keeps_the_first_line_of_the_reason(self):
        line = plan_base.not_read_line("docs/p/plan.md", "base commit", "first\nsecond\nthird")
        self.assertEqual(line, "docs/p/plan.md: base tree not read: base commit: first")

    def test_base_not_read_gives_no_failure_and_one_line(self):
        rows = plan_base.base_not_read("p.md", GitTreeError("the repo has no commit"))
        self.assertEqual(rows.failures, [])
        self.assertEqual(rows.not_read, ["p.md: base tree not read: git read of the base: the repo has no commit"])
        self.assertEqual(rows, plan_base.CheckRows([], rows.not_read))


if __name__ == "__main__":
    unittest.main()
