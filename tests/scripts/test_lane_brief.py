"""Checks that the lane brief's standing-ruling template matches the standing-ruling parser format."""

import unittest

import toolkit_paths

LANE_BRIEF_FILE = toolkit_paths.CLAUDE_DIR / "skills" / "_shared" / "lane-brief.md"


class LaneBriefTest(unittest.TestCase):
    def test_the_ruling_form_matches_the_standing_ruling_reader(self):
        text = LANE_BRIEF_FILE.read_text()
        self.assertIn("`Standing ruling by <who> at <YYYY-MM-DD>: ", text)
        self.assertIn(" covers: rewords`", text)


if __name__ == "__main__":
    unittest.main()
