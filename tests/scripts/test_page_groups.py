"""Tests for lib/page_groups.py: page ranges of the groups of a run."""
import copy
import sys
import unittest

from toolkit_paths import LIB_DIR

sys.path.insert(0, str(LIB_DIR))
import page_groups
from page_groups import ItemPages


def pages_of(groups):
    """Every (item, page) of `groups`, with repeats."""
    return [(item, page) for ranges in groups.values() for item, first, last in ranges
            for page in range(first, last + 1)]


class PageGroupsTests(unittest.TestCase):
    def test_a_group_holds_at_most_eight_pages(self):
        items = [ItemPages("a", "t", (10,) * 20)]
        groups = page_groups.add_groups({}, items)
        self.assertEqual(groups, {"t1": [["a", 1, 8]], "t2": [["a", 9, 16]], "t3": [["a", 17, 20]]})

    def test_a_group_holds_at_most_180000_characters(self):
        items = [ItemPages("a", "s", (100000, 80000, 1, 100000))]
        groups = page_groups.add_groups({}, items)
        self.assertEqual(groups, {"s1": [["a", 1, 2]], "s2": [["a", 3, 4]]})

    def test_short_items_pack_together_and_kinds_never_mix(self):
        items = [ItemPages("a", "t", (5,)), ItemPages("b", "s", (5,)), ItemPages("c", "t", (5,)),
                 ItemPages("d", "shared", (5,))]
        groups = page_groups.add_groups({}, items)
        self.assertEqual(groups, {"shared1": [["d", 1, 1]], "t1": [["a", 1, 1], ["c", 1, 1]],
                                  "s1": [["b", 1, 1]]})

    def test_every_page_is_in_exactly_one_group(self):
        items = [ItemPages("a", "t", (50000,) * 9), ItemPages("b", "s", (170000, 170000, 3)),
                 ItemPages("c", "s", (1,) * 30)]
        groups = page_groups.add_groups({}, items)
        expected = [(entry.item, page) for entry in items for page in range(1, len(entry.page_chars) + 1)]
        group_pages = pages_of(groups)
        self.assertEqual(sorted(group_pages), sorted(expected))

    def test_existing_groups_never_change_and_input_is_not_mutated(self):
        first = page_groups.add_groups({}, [ItemPages("a", "t", (5, 5))])
        saved = copy.deepcopy(first)
        grown = page_groups.add_groups(first, [ItemPages("a", "t", (5, 5, 5)), ItemPages("b", "t", (5,))])
        self.assertEqual(first, saved)
        self.assertEqual(grown["t1"], saved["t1"])
        self.assertEqual(grown["t2"], [["a", 3, 3], ["b", 1, 1]])

    def test_covered_pages_is_the_last_page_of_each_item(self):
        groups = {"t1": [["a", 1, 2]]}
        self.assertEqual(page_groups.covered_pages(groups), {"a": 2})

    def test_nothing_to_add_returns_equal_groups(self):
        groups = {"t1": [["a", 1, 1]]}
        self.assertEqual(page_groups.add_groups(groups, [ItemPages("a", "t", (5,))]), groups)

    def test_a_page_over_the_character_limit_is_a_group_of_its_own(self):
        groups = page_groups.add_groups({}, [ItemPages("a", "t", (1, 200000, 1))])
        self.assertEqual(groups, {"t1": [["a", 1, 1]], "t2": [["a", 2, 2]], "t3": [["a", 3, 3]]})

    def test_a_transcript_that_fits_one_group_is_never_split(self):
        items = [ItemPages("a", "s", (10,) * 5), ItemPages("b", "s", (10,) * 4)]
        groups = page_groups.add_groups({}, items)
        self.assertEqual(groups, {"s1": [["a", 1, 5]], "s2": [["b", 1, 4]]})

    def test_a_long_transcript_splits_at_a_turn_start_page(self):
        items = [ItemPages("a", "t", (10,) * 12, turn_pages=(5, 10))]
        groups = page_groups.add_groups({}, items)
        self.assertEqual(groups, {"t1": [["a", 1, 4]], "t2": [["a", 5, 12]]})


if __name__ == "__main__":
    unittest.main()
