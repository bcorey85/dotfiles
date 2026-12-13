"""Tests for lib/merged_ranges.py: ranges that share a point join; the rest stay apart."""

import datetime
import sys
import unittest

from toolkit_paths import LIB_DIR

sys.path.insert(0, str(LIB_DIR))
from merged_ranges import merged_ranges


class MergedRangesTest(unittest.TestCase):
    def test_each_shape_of_input_merges_as_stated(self):
        cases = {
            "empty": ([], []),
            "one": ([(1, 3)], [(1, 3)]),
            "disjoint": ([(1, 3), (5, 6)], [(1, 3), (5, 6)]),
            "touching at one point": ([(1, 3), (3, 5)], [(1, 5)]),
            "nested": ([(1, 9), (2, 4)], [(1, 9)]),
            "identical": ([(2, 4), (2, 4)], [(2, 4)]),
            "unsorted": ([(8, 9), (1, 2), (5, 6)], [(1, 2), (5, 6), (8, 9)]),
            "adjacent integers share no point": ([(1, 3), (4, 6)], [(1, 3), (4, 6)]),
            "a chain joined through a third range": ([(1, 4), (7, 9), (4, 7)], [(1, 9)]),
            "a single point": ([(2, 2), (2, 2), (3, 3)], [(2, 2), (3, 3)]),
        }
        for name, (ranges, expected) in cases.items():
            with self.subTest(name):
                self.assertEqual(expected, merged_ranges(ranges))

    def test_datetimes_merge_like_numbers(self):
        def at(minute):
            return datetime.datetime(2026, 11, 22, 14, minute, tzinfo=datetime.timezone.utc)

        ranges = [(at(10), at(20)), (at(20), at(30)), (at(40), at(50))]

        self.assertEqual([(at(10), at(30)), (at(40), at(50))], merged_ranges(ranges))

    def test_the_input_is_not_changed(self):
        ranges = [(5, 6), (1, 5)]

        merged_ranges(ranges)

        self.assertEqual([(5, 6), (1, 5)], ranges)


if __name__ == "__main__":
    unittest.main()
