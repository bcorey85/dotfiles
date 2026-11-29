"""verify-prep with a queue item as the ticket: the item's `## Done when` bullets are the criteria, and the owner comes
from the item's own `generated.by`."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

import test_queue_ticket
import test_verify_branch_script as branch
import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import plan_format
import queue_ticket_text

PLAN_CHECK = toolkit_paths.CODE_DIR / "plan_check.py"
MODEL_AUTHOR = '{"by": "claude-code/claude-fable-5-2", "at": "2026-11-15T09:45:40-06:00"}'
THREE_BULLETS = "- First thing\n- Second thing\n- Third thing\n"


def queue_item(done_when=THREE_BULLETS, generated=MODEL_AUTHOR, heading="## Done when"):
    generated_line = f"generated: {generated}\n" if generated is not None else ""
    return (f'---\ntype: "QueueItem"\ntitle: "t"\n{generated_line}kind: "live-edit"\n---\n\n## Context\n\nWhy.\n\n'
            f"{heading}\n\n{done_when}")


class QueueTicketTest(branch.VerifyBranchBase):
    def prep_ticket(self, text):
        ticket = self.temp_root / "item.md"
        ticket.write_bytes(text.encode())
        return self.prep("--ticket-file", str(ticket))

    def prepared_criteria(self):
        return self.context()["criteria"]

    def assert_ticket_lines(self, expected):
        self.assertEqual(expected, self.prepared_criteria()["ticketLines"])

    def test_a_queue_item_exits_0_with_its_done_when_bullets_and_a_session_owner(self):
        done = self.prep_ticket(queue_item())

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assert_ticket_lines(["Ticket #1: First thing", "Ticket #2: Second thing", "Ticket #3: Third thing"])
        self.assertEqual("session", self.prepared_criteria()["criteriaOwner"]["owner"])
        self.assertIn("criteria owner: session", done.stdout)

    def test_a_human_author_owns_the_criteria_as_user(self):
        done = self.prep_ticket(queue_item(generated='{"by": "human:brandon", "at": "2026-11-15"}'))

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual("user", self.prepared_criteria()["criteriaOwner"]["owner"])

    def test_a_process_author_owns_the_criteria_as_session(self):
        done = self.prep_ticket(queue_item(generated='{"by": "process:build-queue", "at": "2026-11-15"}'))

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual("session", self.prepared_criteria()["criteriaOwner"]["owner"])

    def test_an_empty_done_when_does_not_pass_with_zero_criteria(self):
        done = self.prep_ticket(queue_item(done_when=""))

        self.assertNotEqual(done.returncode, 0)
        self.assertIn("has no criteria", done.stderr)

    def test_a_bullet_wrapped_over_two_lines_is_one_criterion(self):
        done = self.prep_ticket(queue_item(done_when="- First thing\n  wraps here\n- Second\n"))

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assert_ticket_lines(["Ticket #1: First thing wraps here", "Ticket #2: Second"])

    def test_a_nested_bullet_folds_into_its_parent(self):
        done = self.prep_ticket(queue_item(done_when="- First thing\n  - nested detail\n- Second\n"))

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assert_ticket_lines(["Ticket #1: First thing nested detail", "Ticket #2: Second"])

    def test_the_next_heading_ends_the_done_when_section(self):
        done = self.prep_ticket(queue_item(done_when="- First thing\n\n## Notes\n\n- not a criterion\n"))

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assert_ticket_lines(["Ticket #1: First thing"])

    def test_acceptance_criteria_and_done_when_at_one_level_are_both_read(self):
        text = queue_item(done_when="- From done when\n") + "\n## Acceptance Criteria\n\n- From acceptance\n"

        done = self.prep_ticket(text)

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assert_ticket_lines(["Ticket #1: From done when", "Ticket #2: From acceptance"])

    def test_the_first_heading_with_items_wins_when_the_earlier_one_is_empty(self):
        text = queue_item(done_when="") + "\n## Acceptance Criteria\n\n- From acceptance\n"

        done = self.prep_ticket(text)

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assert_ticket_lines(["Ticket #1: From acceptance"])

    def test_the_heading_matches_in_any_case(self):
        for heading in ("## Done When", "## DONE WHEN", "### done when:"):
            with self.subTest(heading=heading):
                done = self.prep_ticket(queue_item(heading=heading))

                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(3, len(self.prepared_criteria()["ticketLines"]))
                for state_file in (self.temp_root / "state").glob("*.json"):
                    state_file.unlink()

    def test_one_prose_paragraph_is_one_criterion(self):
        done = self.prep_ticket(queue_item(done_when="The thing works end to end.\n"))

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assert_ticket_lines(["Ticket #1: The thing works end to end."])
        self.assertEqual("session", self.prepared_criteria()["criteriaOwner"]["owner"])

    def test_a_paragraph_wrapped_over_three_lines_is_joined_by_one_space_per_line_break(self):
        done = self.prep_ticket(queue_item(done_when="The thing\nworks   end\n  to end.\n"))

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assert_ticket_lines(["Ticket #1: The thing works   end to end."])

    def test_two_paragraphs_are_two_criteria(self):
        done = self.prep_ticket(queue_item(done_when="First thing\nwraps.\n\nSecond thing.\n"))

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assert_ticket_lines(["Ticket #1: First thing wraps.", "Ticket #2: Second thing."])

    def test_prose_before_bullets_stops_naming_the_line(self):
        done = self.prep_ticket(queue_item(done_when="Lead-in sentence:\n\n- First thing\n"))

        self.assertEqual(done.returncode, 2)
        self.assertIn("item.md:14:", done.stderr)
        self.assertIn("prose in the criteria section is not a list item", done.stderr)

    def test_prose_after_bullets_stops_naming_the_line(self):
        done = self.prep_ticket(queue_item(done_when="- First thing\n\nA ruling narrowed this.\n"))

        self.assertEqual(done.returncode, 2)
        self.assertIn("item.md:16:", done.stderr)
        self.assertIn("A ruling narrowed this.", done.stderr)

    def test_prose_under_acceptance_criteria_still_stops(self):
        done = self.prep_ticket(queue_item(done_when="Plain prose.\n", heading="## Acceptance Criteria"))

        self.assertEqual(done.returncode, 2)
        self.assertIn("prose in the criteria section is not a list item", done.stderr)

    def test_a_fenced_block_in_a_prose_done_when_stops(self):
        done = self.prep_ticket(queue_item(done_when="Prose.\n\n```\ncode\n```\n"))

        self.assertEqual(done.returncode, 2)
        self.assertIn("fenced block in a prose criteria section", done.stderr)

    def test_a_tilde_fenced_block_in_a_prose_done_when_stops(self):
        done = self.prep_ticket(queue_item(done_when="Prose.\n\n~~~\nfoo\n\nbar\n~~~\n"))

        self.assertEqual(done.returncode, 2)
        self.assertIn("fenced block in a prose criteria section", done.stderr)

    def test_prose_done_when_with_crlf_line_ends(self):
        done = self.prep_ticket(queue_item(done_when="First thing\nwraps.\n\nSecond thing.\n").replace("\n", "\r\n"))

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assert_ticket_lines(["Ticket #1: First thing wraps.", "Ticket #2: Second thing."])

    def test_crlf_line_ends_still_read_the_criteria_and_the_session_owner(self):
        done = self.prep_ticket(queue_item().replace("\n", "\r\n"))

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assert_ticket_lines(["Ticket #1: First thing", "Ticket #2: Second thing", "Ticket #3: Third thing"])
        self.assertEqual("session", self.prepared_criteria()["criteriaOwner"]["owner"])

    def test_done_when_without_frontmatter_is_read_and_owned_by_the_user(self):
        done = self.prep_ticket("# T\n\n## Done when\n\n" + THREE_BULLETS)

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assert_ticket_lines(["Ticket #1: First thing", "Ticket #2: Second thing", "Ticket #3: Third thing"])
        self.assertEqual("user", self.prepared_criteria()["criteriaOwner"]["owner"])

    def test_a_broken_generated_value_stops_naming_the_file_and_line(self):
        done = self.prep_ticket(queue_item(generated="{not json"))

        self.assertEqual(done.returncode, 2)
        self.assertIn("item.md:4:", done.stderr)
        self.assertIn("`generated:` is not a JSON object", done.stderr)
        self.assertNotIn("criteria owner: user", done.stdout)

    def test_a_queue_item_with_no_generated_key_stops(self):
        done = self.prep_ticket(queue_item(generated=None))

        self.assertEqual(done.returncode, 2)
        self.assertIn("has no `generated:` frontmatter key", done.stderr)
        self.assertNotIn("criteria owner: user", done.stdout)

    def test_a_ticket_with_no_criteria_heading_still_exits_2(self):
        done = self.prep_ticket(queue_item().replace("## Done when", "## Outcome"))

        self.assertEqual(done.returncode, 2)
        self.assertIn("no criteria heading", done.stderr)


class RunRulesTmpdirTest(branch.VerifyBranchBase):
    def test_the_run_rules_keep_the_default_tmpdir_and_allow_no_tmp_redirect_ban(self):
        self.task_dir()

        done = self.prep()

        self.assertEqual(done.returncode, 0, done.stderr)
        payload = done.stdout.split("subagent_type=plan-verifier", 1)[1]
        self.assertIn("TMPDIR", payload)
        self.assertIn("keep the default TMPDIR", payload)
        self.assertIn("never set TMPDIR", payload)
        self.assertNotIn("Never write it to /tmp", payload)


class CriteriaReaderStopsTest(unittest.TestCase):
    def test_a_done_when_heading_with_a_suffix_stops_beside_a_real_criteria_heading(self):
        text = "# T\n\n## Done when (narrowed by ruling)\n\n- one\n\n## Acceptance Criteria\n\n- two\n"

        with self.assertRaises(plan_format.PlanFormatError) as raised:
            plan_format.ticket_criteria(text, "t.md")

        self.assertIn("t.md:3:", str(raised.exception))
        self.assertIn("## Done when (narrowed by ruling)", str(raised.exception))

    def test_a_sub_heading_inside_a_prose_done_when_stops_naming_the_line(self):
        text = "## Done when\n\nThe thing works.\n\n#### Detail\n\nMore.\n"

        with self.assertRaises(plan_format.PlanFormatError) as raised:
            plan_format.ticket_criteria(text, "t.md")

        self.assertIn("t.md:5:", str(raised.exception))
        self.assertIn("sub-heading", str(raised.exception))

    def test_a_blockquote_inside_a_prose_done_when_stops_naming_the_line(self):
        text = "## Done when\n\nThe thing works.\n> quoted ruling\n"

        with self.assertRaises(plan_format.PlanFormatError) as raised:
            plan_format.ticket_criteria(text, "t.md")

        self.assertIn("t.md:4:", str(raised.exception))
        self.assertIn("blockquote", str(raised.exception))

    def test_a_level_2_done_when_wins_over_an_earlier_level_3_acceptance_criteria(self):
        text = "# T\n\n### Acceptance Criteria\n\n- sub one\n\n## Done when\n\n- top one\n- top two\n"

        criteria = plan_format.ticket_criteria(text, "t.md")

        self.assertEqual([item["text"] for item in criteria], ["top one", "top two"])

    def test_a_queue_item_with_no_generated_key_names_line_1_not_a_body_line(self):
        folder_handle = tempfile.TemporaryDirectory()
        self.addCleanup(folder_handle.cleanup)
        item = pathlib.Path(folder_handle.name) / "item.md"
        item.write_text(queue_item(generated=None).replace("Why.", "generated: not frontmatter"))

        with self.assertRaises(plan_format.PlanFormatError) as raised:
            plan_format.criteria_owner(item)

        self.assertIn(f"{item}:1:", str(raised.exception))


class CriteriaSectionsTest(unittest.TestCase):
    def read(self, text):
        return [(item["number"], item["label"], item["text"]) for item in plan_format.ticket_criteria(text, "t.md")]

    def assert_stops_at_line(self, text, line_number):
        with self.assertRaises(plan_format.PlanFormatError) as raised:
            plan_format.ticket_criteria(text, "t.md")

        self.assertIn(f"t.md:{line_number}:", str(raised.exception))

    def test_every_same_level_section_yields_its_items_numbered_in_document_order(self):
        level_2 = ("# T\n\n## Done when\n\n- a1\n- a2\n\n## Context\n\nWords here.\n\n## Done when\n\n- b1\n\n---\n\n"
                   "After the rule.\n\n## Done when\n\n- c1\n")
        level_3 = ("# T\n\n## Item A\n\n### Done when\n\n- a1\n- a2\n\n### Notes\n\nWords here.\n\n## Item B\n\n"
                   "### Done when\n\n- b1\n\n---\n\n## Item C\n\n### Done when\n\n- c1\n")
        expected = [(1, "Ticket #1", "a1"), (2, "Ticket #2", "a2"), (3, "Ticket #3", "b1"), (4, "Ticket #4", "c1")]
        for level, text in (("level 2", level_2), ("level 3", level_3)):
            with self.subTest(level=level):
                self.assertEqual(expected, self.read(text))

    def test_a_prose_section_beside_a_bullet_section_is_read_by_its_own_rule(self):
        text = "# T\n\n## Done when\n\nA prose criterion\nover two lines.\n\n## Acceptance Criteria\n\n- bullet one\n"

        self.assertEqual([(1, "Ticket #1", "A prose criterion over two lines."), (2, "Ticket #2", "bullet one")],
                         self.read(text))

    def test_a_level_3_section_under_another_level_2_heading_is_not_read_beside_a_level_2_section(self):
        text = ("# T\n\n## Done when\n\n- top one\n\n## Other\n\n### Acceptance Criteria\n\n- sub one\n\n"
                "## Requirements\n\n- top two\n")

        self.assertEqual([(1, "Ticket #1", "top one"), (2, "Ticket #2", "top two")], self.read(text))

    def test_text_before_the_first_top_level_item_stops_naming_its_line(self):
        sections = {
            "later section of indented items": ("## Done when\n\n- a\n\n## Acceptance Criteria\n\n  - b\n  - c\n", 7),
            "later section of indented prose": ("## Done when\n\n- a\n\n## Acceptance Criteria\n\n  prose\n", 7),
            "later section of indented bullet before a top-level one": (
                "## Done when\n\n- a\n\n## Acceptance Criteria\n\n  - b\n- c\n", 7),
            "later section of indented prose before a top-level item": (
                "## Done when\n\n- a\n\n## Acceptance Criteria\n\n  prose\n- c\n", 7),
            "middle section between filled ones": ("## Done when\n\n- a\n\n## Done when\n\n  - b\n\n"
                                                   "## Acceptance Criteria\n\n- c\n", 7),
        }
        for shape, (text, line_number) in sections.items():
            with self.subTest(shape=shape):
                self.assert_stops_at_line(text, line_number)

    def test_a_criteria_heading_nested_in_a_criteria_section_stops_naming_its_line(self):
        outer_sections = {
            "bullets": "## Done when\n\n- one\n\n### Acceptance Criteria\n\n- two\n",
            "prose": "## Done when\n\nProse.\n\n### Acceptance Criteria\n",
        }
        for shape, text in outer_sections.items():
            with self.subTest(outer=shape):
                self.assert_stops_at_line(text, 5)

    def test_a_level_with_no_items_falls_through_to_the_next_lower_level(self):
        text = "# T\n\n## Done when\n\n## Item A\n\n### Done when\n\n- a1\n\n## Item B\n\n### Done when\n\n- b1\n"

        self.assertEqual([(1, "Ticket #1", "a1"), (2, "Ticket #2", "b1")], self.read(text))

    def test_a_lower_level_is_not_parsed_when_a_higher_level_holds_items(self):
        text = "# T\n\n## Done when\n\n- top one\n\n## Other\n\n### Acceptance Criteria\n\nstray prose\n"

        self.assertEqual([(1, "Ticket #1", "top one")], self.read(text))

    def test_a_heading_with_no_items_beside_a_lower_empty_one_is_not_a_missing_heading(self):
        text = "# T\n\n### Requirements\n\n## Done when\n\n## Acceptance Criteria\n"

        with self.assertRaises(plan_format.PlanFormatError) as raised:
            plan_format.ticket_criteria(text, "t.md")

        self.assertNotIsInstance(raised.exception, plan_format.NoCriteriaHeadingError)
        self.assertIn("heading `## Done when` has no criteria", str(raised.exception))

    def test_an_empty_section_beside_a_filled_one_is_skipped(self):
        text = "# T\n\n## Done when\n\n## Acceptance Criteria\n\n- a\n\n## Requirements\n\n- b\n"

        self.assertEqual([(1, "Ticket #1", "a"), (2, "Ticket #2", "b")], self.read(text))

    def test_a_bad_later_section_stops_naming_its_line(self):
        text = "# T\n\n## Done when\n\n- a\n\n## Acceptance Criteria\n\nstray prose\n"

        self.assert_stops_at_line(text, 9)


class QueueItemContextTest(unittest.TestCase):
    ITEM_PATH = pathlib.Path("queue/bad.md")

    def assert_item_stops(self, after, expected_text):
        item_text = test_queue_ticket.queue_item("Bad", after=after)

        with self.assertRaises(plan_format.PlanFormatError) as raised:
            queue_ticket_text.item_context(self.ITEM_PATH, item_text)

        self.assertIn(expected_text, str(raised.exception))

    def test_a_lower_level_criteria_heading_in_the_context_is_a_second_criteria_heading(self):
        self.assert_item_stops("## Notes\n\n### Acceptance\n- extra\n", "second criteria heading")

    def test_prose_under_a_later_criteria_heading_stops_the_item(self):
        self.assert_item_stops("## Acceptance\nstray prose\n", "prose in the criteria section is not a list item")


class OrdinaryPlanOwnerTest(unittest.TestCase):
    def test_plan_check_owner_still_names_user_for_a_plan_beside_an_ordinary_ticket(self):
        folder_handle = tempfile.TemporaryDirectory()
        self.addCleanup(folder_handle.cleanup)
        folder = pathlib.Path(folder_handle.name)
        (folder / "00-ticket.md").write_text("# T\n\n## Acceptance\n\n- one\n")
        (folder / "spec.md").write_text("# Spec\n")

        done = subprocess.run([sys.executable, str(PLAN_CHECK), "owner", str(folder / "spec.md")],
                              capture_output=True, text=True, env={**os.environ})

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(plan_format.CRITERIA_OWNER_USER, json.loads(done.stdout)["owner"])


if __name__ == "__main__":
    unittest.main()
