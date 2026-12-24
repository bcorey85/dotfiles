"""The --check verb of herdr-worktree-prune."""

import json
import unittest

from herdr_worktree_prune_fixture import PruneTestCase, line_of


class CheckVerbTest(PruneTestCase):
    def check(self, tree, *extra, env=None):
        finished = self.lab.prune("--check", str(tree), *extra, env=env)
        self.assertEqual(finished.returncode, 0, finished.stderr)
        return json.loads(finished.stdout)

    def test_check_verdicts_by_the_close_rules(self):
        clean = self.lab.merged_lane("lane-clean")
        dirty = self.lab.merged_lane("lane-dirty")
        (dirty / "scratch.txt").write_text("not committed\n")
        unmerged = self.lab.lane("lane-unmerged")
        pushed_unmerged = self.lab.lane("lane-pushed")
        self.lab.git(pushed_unmerged, "push", "-q", "origin", "feature/lane-pushed")
        squashed = self.lab.lane("lane-squash")
        self.lab.git(self.lab.main, "merge", "-q", "--squash", "feature/lane-squash")
        self.lab.git(self.lab.main, "commit", "-q", "-m", "squash")
        self.lab.git(self.lab.main, "push", "-q", "origin", "main")
        listed = self.lab.prune()
        expected = {
            clean: ("remove", None, None),
            dirty: ("keep", "uncommitted changes", "uncommitted changes"),
            unmerged: ("keep", "not pushed", "commits not on any branch of origin"),
            pushed_unmerged: ("remove", None, None),
            squashed: ("keep", "not pushed", "commits not on any branch of origin"),
        }

        for tree, (verdict, code, reason_part) in expected.items():
            with self.subTest(tree.name):
                answer = self.check(tree)

                self.assertEqual((answer["verdict"], answer["code"]), (verdict, code))
                self.assertEqual(answer["path"], str(tree))
                self.assertEqual(answer["branch"], f"feature/{tree.name}")
                line = line_of(listed, tree)
                if verdict == "keep":
                    self.assertIn(reason_part, answer["reason"])
                else:
                    self.assertIsNone(answer["reason"])
                if tree == dirty:
                    self.assertTrue(line.endswith(answer["reason"]), line)
                if tree == pushed_unmerged:
                    self.assertTrue(line.startswith("keep"), line)

    def test_a_workspace_with_a_checkout_path_an_agent_and_a_process_do_not_keep_a_pushed_clean_tree(self):
        tree = self.lab.merged_lane("lane-a")
        self.lab.set_workspaces([{"label": "lane-a", "worktree": {"checkout_path": str(tree)}}])
        self.lab.set_agents([{"cwd": str(tree)}])
        self.hold_cwd(tree)

        answer = self.check(tree)

        self.assertEqual(answer["verdict"], "remove")
        self.assertTrue(line_of(self.lab.prune(), tree).startswith("keep"))

    def test_an_open_lane_keeps_the_tree_unless_check_names_it(self):
        tree = self.lab.merged_lane("lane-a")
        self.lab.open_lane("lane-a", tree)

        kept = self.check(tree)
        named = self.check(tree, "--lane", "lane-a")

        self.assertEqual((kept["verdict"], kept["code"]), ("keep", "open lane"))
        self.assertIn("lane lane-a is open", kept["reason"])
        self.assertEqual(named["verdict"], "remove", named)

    def test_a_workspace_with_the_folder_name_and_no_path_keeps_it_outside_tuios_only(self):
        tree = self.lab.merged_lane("lane-a")
        self.lab.set_workspaces([{"label": "lane-a"}])

        outside = self.check(tree)
        inside = self.check(tree, env={**self.lab.env, "TUIOS_SOCKET": "/x"})

        empty = self.check(tree, env={**self.lab.env, "TUIOS_SOCKET": ""})

        self.assertEqual(outside["verdict"], "keep", outside)
        self.assertEqual(inside["verdict"], "remove", inside)
        self.assertEqual(empty["verdict"], "keep", empty)

    def test_check_keeps_the_tree_when_a_herdr_list_does_not_answer(self):
        tree = self.lab.merged_lane("lane-a")
        for kind in ("workspace", "agent"):
            with self.subTest(kind):
                (self.lab.state_dir / f"fail-{kind}").write_text("")

                answer = self.check(tree)

                self.assertEqual((answer["verdict"], answer["code"]), ("keep", "cannot check"))
                (self.lab.state_dir / f"fail-{kind}").unlink()

    def test_a_path_that_is_not_a_worktree_exits_1_with_the_message(self):
        finished = self.lab.prune("--check", str(self.root / "nowhere"))

        self.assertEqual(finished.returncode, 1)
        self.assertEqual(finished.stdout, "")
        self.assertIn("is not a worktree of this repository", finished.stderr)

    def test_check_and_remove_with_a_bad_command_line_print_usage_and_exit_2(self):
        shapes = (
            ("--check",),
            ("--check", "a", "b"),
            ("--remove",),
            ("--remove", "a", "b"),
            ("--check", "a", "--wait", "1"),
            ("--lane", "x"),
            ("--wait", "1"),
            ("--remove", "a", "--wait", "x"),
            ("--remove", "a", "--apply"),
            ("--remove", "a", "--branches"),
            ("--check", "a", "--apply"),
            ("--remove", "--apply"),
            ("--remove", "--wait"),
            ("--check", "--remove"),
            ("--remove", "--lane"),
            ("--check", "--branches"),
            ("--check", "--lane"),
            ("--check", "--wait"),
            ("--check", ""),
            ("--remove", "x", "--lane", "--wait"),
            ("--check", "a", "--lane", "--wait"),
            ("--remove", "a", "--wait", "9" * 7),
            ("--remove", "a", "--wait", "9" * 5000),
        )
        for arguments in shapes:
            with self.subTest(arguments):
                finished = self.lab.prune(*arguments)

                self.assertEqual(finished.returncode, 2)
                self.assertIn("usage: herdr-worktree-prune", finished.stderr)


if __name__ == "__main__":
    unittest.main()
