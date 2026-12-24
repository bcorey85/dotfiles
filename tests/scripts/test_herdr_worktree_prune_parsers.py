"""Usage, output parsing and formatting of herdr-worktree-prune and its libraries."""

import unittest

from herdr_worktree_prune_fixture import PruneTestCase, load_lib_module

byte_size = load_lib_module("byte_size")
prune_eval = load_lib_module("worktree_prune_eval")
worktree_git = load_lib_module("worktree_git")


class UsageTest(PruneTestCase):
    def test_help_prints_the_usage_block_and_says_list_mode_fetches(self):
        finished = self.lab.prune("--help")

        self.assertEqual(finished.returncode, 0)
        self.assertIn("Usage: herdr-worktree-prune", finished.stdout)
        self.assertIn("list mode too: it\nupdates only the remote-tracking ref", finished.stdout)

    def test_an_unknown_flag_or_extra_argument_prints_usage_on_stderr_and_exits_2(self):
        for argument in ("--force", "extra"):
            with self.subTest(argument):
                finished = self.lab.prune(argument)

                self.assertEqual(finished.returncode, 2)
                self.assertIn("usage: herdr-worktree-prune", finished.stderr)
                self.assertEqual(finished.stdout, "")


class ParserTest(unittest.TestCase):
    def test_stash_subjects_name_a_branch_only_in_the_two_forms_that_carry_one(self):
        cases = {
            "WIP on feature/x: 1a2b3c4 a subject: with a colon": "feature/x",
            "On feature/x: my message": "feature/x",
            "WIP on (no branch): 1a2b3c4 a subject": None,
            "On (no branch): my message": None,
            "autostash": None,
            "autostash while switching to 'main'": None,
        }
        for subject, expected in cases.items():
            with self.subTest(subject):
                self.assertEqual(prune_eval.parse_stash_subject(subject), expected)

    def test_porcelain_entries_keep_paths_with_spaces_and_newlines_whole(self):
        listing = (
            "worktree /x/a b\0HEAD 1\0branch refs/heads/f/a\0\0"
            "worktree /x/line\nbreak\0HEAD 2\0detached\0locked why not\0\0"
            "worktree /x/gone\0HEAD 3\0branch refs/heads/g\0prunable gitdir file\0\0"
        )

        found = worktree_git.parse_worktrees(listing)

        self.assertEqual([tree.path for tree in found], ["/x/a b", "/x/line\nbreak", "/x/gone"])
        self.assertEqual(found[0].branch, "f/a")
        self.assertTrue(found[1].detached and found[1].locked)
        self.assertEqual(found[1].lock_reason, "why not")
        self.assertTrue(found[2].prunable)

    def test_an_unknown_porcelain_field_stops_loudly(self):
        with self.assertRaises(worktree_git.PruneError):
            worktree_git.parse_worktrees("worktree /x\0HEAD 1\0surprise yes\0\0")

    def test_sizes_above_a_tebibyte_print_in_tib(self):
        cases = {
            512: "512 B",
            2048: "2.0 KiB",
            3 * 1024**3: "3.0 GiB",
            1500 * 1024**3: "1.5 TiB",
            3 * 1024**4: "3.0 TiB",
            None: "size unknown",
        }
        for size, expected in cases.items():
            with self.subTest(size):
                self.assertEqual(byte_size.human_size(size), expected)

    def test_inside_compares_whole_path_components(self):
        self.assertTrue(worktree_git.inside("/x/repo-a", "/x/repo-a"))
        self.assertTrue(worktree_git.inside("/x/repo-a/sub", "/x/repo-a"))
        self.assertFalse(worktree_git.inside("/x/repo-ab", "/x/repo-a"))


if __name__ == "__main__":
    unittest.main()
