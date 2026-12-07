"""Tests for protected_lines.py and its use by the review loop's sign-off put-back."""
import pathlib
import sys
import tempfile
import unittest

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
sys.path.insert(0, str(toolkit_paths.REVIEW_DIR))
import protected_lines
import review_loop_signoffs

BEFORE = "# D\n\n- Ruled by the session.\n\n- plain note\n"


class StretchHelpersTest(unittest.TestCase):
    def test_adds_lines_only_is_true_for_inserts_and_false_for_any_other_change(self):
        self.assertTrue(protected_lines.adds_lines_only("a\nb\n", "a\nx\nb\ny\n"))
        self.assertTrue(protected_lines.adds_lines_only("a\nb", "a\nb\nc\n"))
        self.assertFalse(protected_lines.adds_lines_only("a\nb\n", "a\nb\n"))
        self.assertFalse(protected_lines.adds_lines_only("a\nb\n", "a\n"))
        self.assertFalse(protected_lines.adds_lines_only("a\nb\n", "a\nc\nd\n"))
        self.assertFalse(protected_lines.adds_lines_only("a\nb\n", "a\r\nb\r\n"))

    def test_entries_missing_counts_repeats(self):
        missing = protected_lines.entries_missing([(1, "a"), (2, "a"), (3, "b")], [(1, "a"), (2, "b")])

        self.assertEqual(missing, [(2, "a")])

    def test_entries_missing_in_stretches_names_the_repeat_the_edit_removed(self):
        before = [(2, "a"), (5, "a")]
        after = [(4, "a")]

        missing = protected_lines.entries_missing_in_stretches(before, after, [(2, 2)])

        self.assertEqual(missing, [(2, "a")])

    def test_changed_stretches_name_removed_and_rewritten_lines_of_the_first_text(self):
        stretches = protected_lines.changed_stretches("a\nb\nc\nd\n", "a\nc\nD\n")

        self.assertEqual(stretches, [(2, 2), (4, 4)])

    def test_old_line_whose_best_match_is_a_later_line_is_not_an_update_in_place(self):
        plan_line = "- Plan text: `lib/plan_format.py` reads every plan file."
        longer_line = "- Plan text: `lib/plan_format.py` reads every plan file, too."
        after_lines = [plan_line.replace("every", "each"), plan_line]
        self.assertFalse(protected_lines.lines_rewritten_in_place([plan_line, longer_line], after_lines, after_lines))

    def test_two_old_lines_never_share_one_new_line_and_each_match_starts_after_the_previous_one(self):
        first = "- Plan text: `lib/plan_format.py` reads every plan file."
        second = "- Review text: `review/handback.py` reads every hand-back row."
        cases = {
            "two similar old lines, one new line": ([first, first + " Twice."], [first + " Once."]),
            "the new lines come in the reverse order": ([first, second], [second + " Edited.", first + " Edited."]),
        }
        for name, (before_lines, after_lines) in cases.items():
            with self.subTest(name):
                rewritten = protected_lines.lines_rewritten_in_place(before_lines, after_lines, after_lines)

                self.assertFalse(rewritten, name)

    def test_an_old_line_with_a_better_match_among_the_rivals_is_not_an_update_in_place(self):
        before = "- Plan text: `lib/plan_format.py`."
        own = before + " Changed a lot more than this."
        rival = before + " `read`."
        self.assertFalse(protected_lines.lines_rewritten_in_place([before], [own], [own, rival]))

    def test_changed_line_ranges_name_both_sides_and_are_empty_for_equal_texts(self):
        self.assertEqual(protected_lines.changed_line_ranges("a\nb\n", "a\nx\ny\n"), [("replace", 1, 2, 1, 3)])
        self.assertEqual(protected_lines.changed_line_ranges("a\nb\n", "a\nb\n"), [])
        self.assertEqual(protected_lines.changed_line_ranges("a\n", "a\nb\n"), [("insert", 1, 1, 1, 2)])
        self.assertEqual(protected_lines.changed_line_ranges("a\nb\n", "a\n"), [("delete", 1, 2, 1, 1)])

    def test_rewritten_stretches_name_both_sides_of_a_replaced_stretch_and_skip_pure_removals(self):
        rewrites = protected_lines.rewritten_stretches("a\nb\nc\nd\ne\n", "a\nB\nB2\nc\ne\n")

        self.assertEqual(rewrites, [protected_lines.Rewrite((2, 2), (2, 3))])
        self.assertEqual(protected_lines.rewritten_stretches("a\nb\n", "a\n"), [])

    def test_consecutive_entry_runs_group_entries_by_consecutive_line_numbers(self):
        entries = [(1, "a"), (2, "b"), (5, "c")]

        self.assertEqual(protected_lines.consecutive_entry_runs(entries), [[(1, "a"), (2, "b")], [(5, "c")]])

    def test_a_removed_stretch_comes_back_only_at_its_protected_lines_when_not_whole(self):
        restored = protected_lines.restore_protected_lines("a\nb\nc\nd\n", "a\nd\n", [2], whole_stretch=False)

        self.assertEqual(restored, "a\nb\nd\n")


class InPlaceRestoreTest(unittest.TestCase):
    LIMITS = "limit = 1\nlimit = 2\nlimit = 3\nlimit = 4\nlimit = 5\n"
    EVEN_REWRITE = "limit = 1\nlimit = 20\nlimit = three\nlimit = 4\nlimit = 6\n"

    def test_in_place_puts_a_lost_line_back_at_its_own_offset_in_an_even_rewrite(self):
        restored = protected_lines.restore_protected_lines(self.LIMITS, self.EVEN_REWRITE, [3], in_place=True)

        self.assertEqual(restored, "limit = 1\nlimit = 20\nlimit = 3\nlimit = 4\nlimit = 6\n")

    def test_in_place_replaces_a_rewritten_comment_line_with_the_lost_one(self):
        before = "a = 1\n# set the Bash timeout up to 600000 ms\nb = 2\n"
        after = "a = 10\n# about 150 seconds\nb = 2\n"
        restored = protected_lines.restore_protected_lines(before, after, [2], in_place=True)

        self.assertEqual(restored, "a = 10\n# set the Bash timeout up to 600000 ms\nb = 2\n")

    def test_in_place_puts_two_lost_lines_of_one_stretch_back_at_their_own_offsets(self):
        before = "l1\nl2\nl3\nl4\nl5\n"
        after = "m1\nm2\nm3\nm4\nm5\n"

        restored = protected_lines.restore_protected_lines(before, after, [2, 4], in_place=True)

        self.assertEqual(restored, "m1\nl2\nm3\nl4\nm5\n")

    def test_in_place_leaves_a_protected_line_the_pass_did_not_change_alone(self):
        before = "l1\nl2\nl3\nl4\n"
        after = "m1\nl2\nm3\nm4\n"

        restored = protected_lines.restore_protected_lines(before, after, [2, 3], in_place=True)

        self.assertEqual(restored, "m1\nl2\nl3\nm4\n")

    def test_in_place_with_never_replace_keeps_every_line_of_an_uneven_rewrite(self):
        after = "limit = 1\nlimit = 20\nlimit = three\nextra = 9\nlimit = 4\nlimit = 6\n"

        restored = protected_lines.restore_protected_lines(self.LIMITS, after, [3], whole_stretch=False,
                                                           may_replace=lambda _line: False, in_place=True)

        self.assertEqual(restored, "limit = 1\nlimit = 3\nlimit = 20\nlimit = three\nextra = 9\nlimit = 4\n"
                                   "limit = 6\n")

    def test_in_place_false_is_unchanged(self):
        restored = protected_lines.restore_protected_lines(self.LIMITS, self.EVEN_REWRITE, [3])

        self.assertEqual(restored, "limit = 1\nlimit = 3\nlimit = three\nlimit = 4\nlimit = 6\n")


class RewrittenStretchTest(unittest.TestCase):
    def test_an_unmatched_lost_line_goes_after_the_last_placed_line_not_in_front(self):
        before = ["alpha beta gamma delta\n", "zzzz qqqq\n"]
        stretch = ["alpha beta gamma delta!\n", "code()\n"]

        restored = protected_lines.rewritten_stretch(before, [0, 1], stretch)

        self.assertEqual(restored, ["alpha beta gamma delta\n", "zzzz qqqq\n", "code()\n"])

    def test_two_unmatched_lost_lines_after_one_placed_line_keep_their_order(self):
        before = ["alpha beta gamma delta\n", "zzzz qqqq\n", "wwww rrrr\n"]
        stretch = ["alpha beta gamma delta!\n", "code()\n"]

        restored = protected_lines.rewritten_stretch(before, [0, 1, 2], stretch)

        self.assertEqual(restored, ["alpha beta gamma delta\n", "zzzz qqqq\n", "wwww rrrr\n", "code()\n"])

    def test_unmatched_lines_in_front_and_after_a_later_placed_line_each_keep_their_slot(self):
        before = ["zzzz qqqq\n", "alpha beta gamma delta\n", "wwww rrrr\n"]
        stretch = ["code()\n", "alpha beta gamma delta!\n", "more()\n"]

        restored = protected_lines.rewritten_stretch(before, [0, 1, 2], stretch)

        self.assertEqual(restored, ["zzzz qqqq\n", "code()\n", "alpha beta gamma delta\n", "wwww rrrr\n", "more()\n"])

    def test_an_unmatched_lost_line_with_nothing_placed_goes_in_front(self):
        restored = protected_lines.rewritten_stretch(["zzzz qqqq\n"], [0], ["code()\n"])

        self.assertEqual(restored, ["zzzz qqqq\n", "code()\n"])


class RestoreProtectedLinesTest(unittest.TestCase):
    def test_a_changed_protected_line_goes_back_and_other_edits_stay(self):
        after = "# D\n\n- Ruled by the user.\n\n- plain note, edited\n"

        restored = protected_lines.restore_protected_lines(BEFORE, after, [3])

        self.assertEqual(restored, "# D\n\n- Ruled by the session.\n\n- plain note, edited\n")

    def test_a_removed_protected_line_goes_back_and_a_line_added_elsewhere_stays(self):
        after = "# D\n\n- plain note\n- Ruled by someone else.\n"

        restored = protected_lines.restore_protected_lines(BEFORE, after, [3])

        self.assertEqual(restored, "# D\n\n- Ruled by the session.\n\n- plain note\n- Ruled by someone else.\n")

    def test_an_unprotected_removal_stays_removed(self):
        restored = protected_lines.restore_protected_lines(BEFORE, "# D\n\n- Ruled by the session.\n\n", [3])

        self.assertEqual(restored, "# D\n\n- Ruled by the session.\n\n")


class SignoffHost(review_loop_signoffs.SignoffRuns):
    """The two members undo_signoff_pass reads: the repo and the ask list."""

    def __init__(self, repo):
        self.repo = repo
        self.asks = []

    def add_ask(self, _gate, item):
        self.asks.append(item)


class UndoSignoffPassTest(unittest.TestCase):
    def test_a_sign_off_another_session_added_during_the_pass_is_not_erased(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp)
            log = repo / "docs" / "plans" / "x" / "03-decisions.md"
            log.parent.mkdir(parents=True)
            original = "# D\n\n- Ruled by the session, 2026-11-11.\n"
            log.write_text(original)
            host = SignoffHost(str(repo))
            snapshot = review_loop_signoffs.snapshot_signoffs(repo, [])
            # The coder rewrites the first ruling; the orchestrator appends its own during the pass.
            log.write_text("# D\n\n- Ruled by the user, 2026-11-11.\n\n- Ruled by the orchestrator, 2026-11-12.\n")

            put_back = host.undo_signoff_pass(snapshot, [], set())

            self.assertEqual([entry.path for entry in put_back], ["docs/plans/x/03-decisions.md"])
            self.assertEqual(log.read_text(), original + "\n- Ruled by the orchestrator, 2026-11-12.\n")

    def test_an_absolute_scope_path_is_keyed_repo_relative_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp)
            log = repo / "docs" / "plans" / "x" / "03-decisions.md"
            log.parent.mkdir(parents=True)
            log.write_text("# D\n\n- Ruled by the session, 2026-11-11.\n")

            snapshot = review_loop_signoffs.snapshot_signoffs(repo, [str(log)])

            self.assertEqual(list(snapshot.texts), ["docs/plans/x/03-decisions.md"])


if __name__ == "__main__":
    unittest.main()
