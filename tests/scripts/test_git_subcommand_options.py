"""Checks for git_subcommand_options.py: git's own options before the subcommand."""

import os
import sys
import unittest

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))

from git_subcommand_options import git_c_directory, git_c_settings, git_options, is_git_word


class GitCSettingsTest(unittest.TestCase):
    def settings(self, *words):
        options, _index = git_options(["git", *words, "pull"])
        return git_c_settings(options)

    def test_a_bare_key_is_true_and_an_empty_value_stays_empty(self):
        self.assertEqual(self.settings("-c", "rebase.autoStash"), {"rebase.autostash": "true"})
        self.assertEqual(self.settings("-c", "rebase.autoStash="), {"rebase.autostash": ""})
        self.assertEqual(self.settings("-c", "rebase.autoStash=false"), {"rebase.autostash": "false"})


class IsGitWordTest(unittest.TestCase):
    def test_a_bare_git_or_a_path_to_git_counts_and_another_name_does_not(self):
        self.assertTrue(is_git_word("git"))
        self.assertTrue(is_git_word("/usr/bin/git"))
        self.assertFalse(is_git_word("git-lfs"))
        self.assertFalse(is_git_word("/usr/bin/gitk"))


class GitCDirectoryTest(unittest.TestCase):
    def test_each_c_option_moves_the_dir_and_a_tilde_is_expanded(self):
        self.assertEqual("/a/b/c", git_c_directory(["git", "-C", "b", "-C", "c", "commit"], "/a"))
        self.assertEqual("/b", git_c_directory(["git", "-C", "/b", "commit"], "/a"))
        self.assertEqual(os.path.expanduser("~/r"), git_c_directory(["git", "-C", "~/r", "commit"], "/a"))
        self.assertEqual("/a", git_c_directory(["git", "--no-pager", "commit"], "/a"))

    def test_an_alias_an_editor_or_an_identity_config_moves_nothing_and_another_c_is_not_followed(self):
        for config in ("alias.ci=commit", "core.editor=true", "sequence.editor=true", "user.name=x", "user.email=x@x"):
            with self.subTest(config):
                self.assertEqual("/a", git_c_directory(["git", "-c", config, "rebase", "--continue"], "/a"))
        for config in ("core.worktree=/w", "core.editorx=true"):
            with self.subTest(config):
                self.assertIsNone(git_c_directory(["git", "-c", config, "commit"], "/a"))

    def test_an_option_the_gate_does_not_follow_gives_none(self):
        for words in (
            ["git", "--git-dir=/g", "commit"],
            ["git", "--work-tree", "/w", "commit"],
            ["git", "--config-env=a=B", "commit"],
            ["git", "-C", "", "commit"],
            ["git", "-C"],
            ["git", "--unknown-flag", "commit"],
        ):
            with self.subTest(words):
                self.assertIsNone(git_c_directory(words, "/a"))


if __name__ == "__main__":
    unittest.main()
