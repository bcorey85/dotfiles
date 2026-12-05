"""Text check on the hillclimb skill: the waste step sits between the list step and the reader launch."""
import unittest

import toolkit_paths

HILLCLIMB_SKILL_FILE = toolkit_paths.CLAUDE_DIR / "skills" / "hillclimb" / "SKILL.md"


class HillclimbSkillTextTest(unittest.TestCase):
    def setUp(self):
        self.skill_text = HILLCLIMB_SKILL_FILE.read_text()

    def test_the_waste_step_sits_between_list_and_the_reader_launch(self):
        list_at = self.skill_text.index("hillclimb_reads.py list")
        waste_at = self.skill_text.index("hillclimb_waste.py")
        launch_at = self.skill_text.index("Launch one `general-purpose`")
        self.assertLess(list_at, waste_at)
        self.assertLess(waste_at, launch_at)


if __name__ == "__main__":
    unittest.main()
