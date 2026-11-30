"""Text checks on the hillclimb skill: each waste kind of the main list has its lines in the
reader brief, or is named here as one that only the main list holds.

The readers see the pages and the main session does not, so a kind the brief lacks
has no line for a reader to return it under.
A mapped line may cover only part of its kind: for example, the brief has only the
unchanged resend of "a hook block, a retry, a failed approach".
A new kind fails here until it has a brief line below or is marked MAIN_LIST_ONLY."""
import re
import unittest

import toolkit_paths

HILLCLIMB_SKILL_FILE = toolkit_paths.CLAUDE_DIR / "skills" / "hillclimb" / "SKILL.md"
BRIEF_FENCE = re.compile(r"^````(?:text)?\n", re.MULTILINE)
WRONG_OWNER = ("a step in the wrong owner: the main session doing work a subagent, lane or script could own, "
               "or a hop that only relays")
NEEDLESS_STOP = "a stop for the user, or a stop for a ruling the session could make itself"
USER_CORRECTION = ("the user corrected the session, repeated an instruction, or said a message was unclear; "
                   "a new request is none of these")
MAIN_LIST_ONLY = ()
BRIEF_LINES_BY_KIND = {
    "many calls to find one file or fact": (
        "calls that search for what the brief or an earlier result already gave",),
    "a repeat read of a file or fact the session already had": (
        "a file, search or command run again with the same result",),
    "a rework round": ("a review or fix round that changed nothing, or only wording",),
    "a hook block, a retry, a failed approach": ("a blocked or failed call sent again unchanged",),
    "a tool call that cost far more than it returned": ("a large result read for one line",),
    "a no-op: a rule line the session read that changed nothing it did": MAIN_LIST_ONLY,
    "a stage, lane or agent pass that ran and changed nothing (a review with no fix, a lane whose change was dropped)":
        ("an agent whose result nobody used, two agents on one question, a report copied on unchanged",),
    WRONG_OWNER: (WRONG_OWNER,),
    "a model or context mismatch: Opus where Sonnet would do, a poll or subagent that re-reads context to do nothing": (
        "a model or context mismatch: Opus where Sonnet would do, an agent that re-reads context to do nothing",
        "a poll, a sleep, a wait on work that was already done",
    ),
    NEEDLESS_STOP: (NEEDLESS_STOP,),
    USER_CORRECTION: (USER_CORRECTION,),
}


def bullets_after(text: str, heading_start: str) -> list[str]:
    """The first unbroken list after the line that starts with `heading_start`."""
    after_heading = text.split(f"\n{heading_start}", 1)[1]
    after_first_blank = after_heading.split("\n\n", 1)[1]
    list_text = after_first_blank.split("\n\n", 1)[0]
    return [line.removeprefix("- ") for line in list_text.splitlines()]


class HillclimbSkillTextTest(unittest.TestCase):
    def setUp(self):
        self.skill_text = HILLCLIMB_SKILL_FILE.read_text()
        fenced_parts = BRIEF_FENCE.split(self.skill_text)
        self.assertEqual(len(fenced_parts), 3, "SKILL.md must hold one reader brief, in a ````text block")
        self.brief_kinds = bullets_after(fenced_parts[1], "Waste, where")
        self.main_kinds = bullets_after(self.skill_text, "Waste of any sort")

    def test_every_main_waste_kind_has_a_line_here(self):
        self.assertEqual(sorted(self.main_kinds), sorted(BRIEF_LINES_BY_KIND))

    def test_the_reader_brief_lists_exactly_the_mapped_waste_kinds(self):
        brief_lines = [line for lines in BRIEF_LINES_BY_KIND.values() for line in lines]
        self.assertEqual(sorted(self.brief_kinds), sorted(brief_lines))

    def test_the_waste_step_sits_between_list_and_the_reader_launch(self):
        list_at = self.skill_text.index("hillclimb_reads.py list")
        waste_at = self.skill_text.index("hillclimb_waste.py")
        launch_at = self.skill_text.index("Launch one `general-purpose`")
        self.assertLess(list_at, waste_at)
        self.assertLess(waste_at, launch_at)


if __name__ == "__main__":
    unittest.main()
