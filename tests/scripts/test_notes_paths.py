"""Checks for lib/notes_paths.py: the notes-paths list read at a commit other than HEAD."""
import pathlib
import sys
import tempfile
import unittest

import toolkit_paths
from merge_fixtures import git

sys.path.insert(0, str(toolkit_paths.LIB_DIR))

import notes_paths


class CommittedNotesListAtCommitTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.repo = pathlib.Path(temporary.name)
        git(self.repo, "init", "-q")

    def commit_list(self, text):
        target = self.repo / notes_paths.NOTES_PATHS_FILE
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "list")
        return git(self.repo, "rev-parse", "HEAD").stdout.strip()

    def test_the_list_is_read_at_the_named_commit_and_head_by_default(self):
        first = self.commit_list("notes/\n")
        self.commit_list("notes/\nextra/\n")
        self.assertEqual(notes_paths.target_notes_entries(self.repo, "test", first), ["notes/"])
        self.assertEqual(notes_paths.target_notes_entries(self.repo, "test", "HEAD"), ["notes/", "extra/"])
        self.assertEqual(notes_paths.committed_notes_list(self.repo), (["notes/", "extra/"], []))

    def test_a_bad_entry_error_names_the_commit(self):
        first = self.commit_list("../escape/\n")
        entries, errors = notes_paths.read_notes_list(self.repo, first)
        self.assertEqual(entries, [])
        self.assertEqual(len(errors), 1)
        self.assertTrue(errors[0].startswith(f"{first}:.claude/notes-paths:1:"), errors)
        _entries, head_errors = notes_paths.committed_notes_list(self.repo)
        self.assertTrue(head_errors[0].startswith("HEAD:.claude/notes-paths:1:"), head_errors)

    def test_an_unknown_commit_gives_no_entries(self):
        self.commit_list("notes/\n")
        self.assertIsNone(notes_paths.target_notes_entries(self.repo, "test", "0" * 40))


if __name__ == "__main__":
    unittest.main()
