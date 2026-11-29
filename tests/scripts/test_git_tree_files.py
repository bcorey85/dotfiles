import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import toolkit_paths

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = pathlib.Path(
    os.environ.get("GIT_TREE_FILES_SCRIPT")
    or REPO_ROOT / "claude" / ".claude" / "scripts" / "lib" / "git_tree_files.py"
)
sys.path.insert(0, str(SCRIPT.parent))
sys.path.insert(1, str(toolkit_paths.LIB_DIR))
import git_tree_files  # noqa: E402


def git(repo, *args):
    identity = ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
    done = subprocess.run(["git", "-C", str(repo), *identity, *args], capture_output=True, text=True, check=True)
    return done.stdout.strip()


class GitTreeFilesTest(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.holder = pathlib.Path(holder.name)
        self.repo = self.holder / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "docs").mkdir()
        (self.repo / "src").mkdir()
        (self.repo / "src" / "a.py").write_text("def widget_one(): pass\n")
        (self.repo / "docs" / "n.md").write_text("widget_one in docs\n")
        (self.repo / "bin.dat").write_bytes(b"widget_one\0\1\2")
        (self.repo / "run.sh").write_text("#!/bin/sh\n")
        (self.repo / "run.sh").chmod(0o755)
        (self.repo / "é ü.txt").write_text("widget_one\n")
        os.symlink("src/a.py", self.repo / "link.py")
        git(self.repo, "add", "-A")
        git(self.repo, "update-index", "--add", "--cacheinfo", f"160000,{'1' * 40},sub")
        git(self.repo, "commit", "-q", "-m", "one")
        self.commit = git(self.repo, "rev-parse", "HEAD")

    def test_list_files_gives_blobs_symlinks_submodules_and_non_ascii_names(self):
        listed = {item.path: item for item in git_tree_files.list_files(self.repo, self.commit)}
        self.assertEqual(set(listed), {"src/a.py", "docs/n.md", "bin.dat", "run.sh", "é ü.txt", "link.py", "sub"})
        self.assertEqual(listed["link.py"].mode, "120000")
        self.assertEqual(listed["sub"].mode, "160000")
        self.assertEqual(listed["run.sh"].mode, "100755")

    def test_read_blobs_returns_each_body_and_runs_no_git_for_no_oids(self):
        self.assertEqual(git_tree_files.read_blobs("/no/such/repo", []), {})
        listed = {item.path: item for item in git_tree_files.list_files(self.repo, self.commit)}
        oids = [listed["src/a.py"].oid, listed["bin.dat"].oid]
        blobs = git_tree_files.read_blobs(self.repo, oids)
        self.assertEqual(blobs[oids[0]], b"def widget_one(): pass\n")
        self.assertEqual(blobs[oids[1]], b"widget_one\0\1\2")

    def test_read_blobs_raises_on_a_missing_object(self):
        with self.assertRaises(git_tree_files.GitTreeError):
            git_tree_files.read_blobs(self.repo, ["2" * 40])

    def test_read_blobs_raises_on_an_oid_that_is_not_a_blob(self):
        tree_oid = git(self.repo, "rev-parse", "HEAD^{tree}")
        for oid in (tree_oid, self.commit):
            with self.subTest(oid=oid), self.assertRaises(git_tree_files.GitTreeError):
                git_tree_files.read_blobs(self.repo, [oid])

    def test_write_copy_writes_regular_files_modes_and_an_empty_git_folder(self):
        dest = self.holder / "copy"
        files = git_tree_files.list_files(self.repo, self.commit)
        git_tree_files.write_copy(self.repo, files, dest)
        copied = {str(item.relative_to(dest)) for item in dest.rglob("*") if item.is_file()}
        self.assertEqual(copied, {"src/a.py", "docs/n.md", "bin.dat", "run.sh", "é ü.txt"})
        self.assertEqual((dest / "src" / "a.py").read_text(), "def widget_one(): pass\n")
        self.assertTrue(os.access(dest / "run.sh", os.X_OK))
        self.assertFalse(os.access(dest / "src" / "a.py", os.X_OK))
        self.assertFalse((dest / "link.py").exists() or (dest / "link.py").is_symlink())
        self.assertFalse((dest / "sub").exists())
        self.assertEqual(list((dest / ".git").iterdir()), [])

    def test_write_copy_raises_when_the_destination_cannot_be_written(self):
        blocker = self.holder / "blocker"
        blocker.write_text("a file")
        with self.assertRaises(git_tree_files.GitTreeError):
            git_tree_files.write_copy(self.repo, git_tree_files.list_files(self.repo, self.commit), blocker / "inside")

    def test_write_copy_leaves_out_unsafe_paths_of_a_built_tree(self):
        blob = git(self.repo, "rev-parse", f"{self.commit}:src/a.py")
        unsafe_names = ["a/../b", ".GIT/x", "a//b", "a/.git/x", "./a"]
        names = [*unsafe_names, "a/.gitignore"]
        files = [git_tree_files.TreeFile(mode="100644", oid=blob, path=name) for name in names]
        dest = self.holder / "copy"
        git_tree_files.write_copy(self.repo, files, dest)
        copied = {str(item.relative_to(dest)) for item in dest.rglob("*") if item.is_file()}
        self.assertEqual(copied, {"a/.gitignore"})
        self.assertEqual(list((dest / ".git").iterdir()), [])
        self.assertFalse((self.holder / "b").exists())

    def test_files_naming_ignores_color_config(self):
        git(self.repo, "config", "color.ui", "always")
        found = git_tree_files.files_naming(self.repo, self.commit, "widget_one")
        self.assertEqual(found, ["src/a.py", "é ü.txt"])

    def test_files_naming_ignores_submodule_recurse_config(self):
        outer = self.holder / "outer"
        outer.mkdir()
        git(outer, "init", "-q", "-b", "main")
        (outer / "a.py").write_text("widget_two\n")
        git(outer, "add", ".")
        git(outer, "commit", "-q", "-m", "one")
        git(outer, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(self.repo), "sub")
        git(outer, "commit", "-q", "-m", "two")
        git(outer, "config", "submodule.recurse", "true")
        (outer / "sub" / "s.py").write_text("widget_two\n")
        found = git_tree_files.files_naming(outer, "HEAD", "widget_two")
        self.assertEqual(found, ["a.py"])

    def test_files_naming_finds_whole_words_in_text_files_outside_docs(self):
        found = git_tree_files.files_naming(self.repo, self.commit, "widget_one")
        self.assertEqual(found, ["src/a.py", "é ü.txt"])

    def test_files_naming_matches_whole_words_and_fixed_strings_only(self):
        (self.repo / "longer.txt").write_text("widget_oneX\n")
        (self.repo / "fixed.txt").write_text("axb\n")
        (self.repo / "dotted.txt").write_text("a.b\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "two")
        commit = git(self.repo, "rev-parse", "HEAD")
        self.assertEqual(git_tree_files.files_naming(self.repo, commit, "widget_one"), ["src/a.py", "é ü.txt"])
        self.assertEqual(git_tree_files.files_naming(self.repo, commit, "a.b"), ["dotted.txt"])

    def test_files_naming_raises_when_git_cannot_read_a_blob(self):
        (self.repo / "z.py").write_text("def widget_one(): pass\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "two")
        commit = git(self.repo, "rev-parse", "HEAD")
        blob = git(self.repo, "rev-parse", f"{commit}:src/a.py")
        (self.repo / ".git" / "objects" / blob[:2] / blob[2:]).unlink()
        with self.subTest(case="a hit remains"), self.assertRaises(git_tree_files.GitTreeError):
            git_tree_files.files_naming(self.repo, commit, "widget_one")
        with self.subTest(case="no other hit"), self.assertRaises(git_tree_files.GitTreeError):
            git_tree_files.files_naming(self.repo, commit, "widget_one_missing")

    def test_read_blobs_raises_on_a_bad_frame(self):
        oid = "1" * 40
        frames = {
            "no newline after the body": f"{oid} blob 5\nab".encode(),
            "size is not a number": f"{oid} blob x\nabc\n".encode(),
        }
        for label, data in frames.items():
            finished = subprocess.CompletedProcess([], 0, stdout=data, stderr="")
            with (
                self.subTest(label),
                mock.patch.object(git_tree_files.script_utils, "run_or_raise", return_value=finished),
                self.assertRaises(git_tree_files.GitTreeError),
            ):
                git_tree_files.read_blobs(self.repo, [oid])

    def test_list_files_runs_git_without_lazy_fetch_and_with_the_time_limit(self):
        real = git_tree_files.script_utils.run_or_raise
        with mock.patch.object(git_tree_files.script_utils, "run_or_raise", side_effect=real) as spy:
            git_tree_files.list_files(self.repo, self.commit)
        self.assertEqual(spy.call_args.kwargs["env"]["GIT_NO_LAZY_FETCH"], "1")
        self.assertEqual(spy.call_args.kwargs["timeout"], 60)

    def test_files_naming_with_no_hit_is_empty_and_a_bad_commit_raises(self):
        self.assertEqual(git_tree_files.files_naming(self.repo, self.commit, "absent_word"), [])
        with self.assertRaises(git_tree_files.GitTreeError):
            git_tree_files.files_naming(self.repo, "0" * 40, "widget_one")

    def test_a_folder_that_is_no_repo_raises(self):
        with self.assertRaises(git_tree_files.GitTreeError):
            git_tree_files.list_files(self.holder, "HEAD")


if __name__ == "__main__":
    unittest.main()
