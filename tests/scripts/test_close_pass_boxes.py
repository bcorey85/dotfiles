"""lib/close_pass_boxes.py: a plan's close-pass phases, their open criteria boxes and the row that names the pass."""

import sys
import unittest

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import close_pass_boxes
import plan_format

CLOSE_PASS_PLAN = """# Plan

## Phase Status

- [x] Phase 1: Build (risk: low)
- [x] Phase 2: Close pass (risk: high)
- [ ] Phase 3: Verify pass (risk: low)

## Phase 1: Build

### Success Criteria

- [ ] build box that is not a close pass

## Phase 2: Close pass

### Changes Required

- [ ] a change line the section also holds, outside Success Criteria

### Success Criteria

- [ ] direct box under Success Criteria
- [X] ticked upper-case box
- [x] ticked lower-case box
- prose-only criterion

#### Automated Verification:

- [ ] `pytest` passes
  - [ ] nested box is not read
- [ ] N/A: nothing to run
- [ ] None: nothing to run
* [ ] N/A: star bullet
* [ ] **CI-verified**: star bullet
-  [ ] N/A two spaces
1. [ ] numbered open box
- [ ] **Manual-verified**: N/A
- [ ] **CI-verified**: the pipeline runs it
- [ ] Human-only: look at it
- [ ] **Agent-run**: time it
- N/A

```
- [ ] box inside a fence
```

#### Automated Verification

- [ ] box under a heading with no colon

#### Manual Verification:

- [ ] manual box
- [ ] another manual box

## Phase 3: Verify pass

- [ ] box of a phase that is not a close pass
"""


class ClosePassPhasesTest(unittest.TestCase):
    def phases(self, text=CLOSE_PASS_PLAN):
        return close_pass_boxes.close_pass_phases(text.splitlines(), "spec.md")

    def test_only_phases_that_run_close_branch_count_done_or_open(self):
        numbers = [entry["number"] for entry in self.phases()]
        self.assertEqual(numbers, ["2"])

    def test_the_older_recap_title_counts(self):
        text = CLOSE_PASS_PLAN.replace("Close pass", "Recap")
        self.assertEqual([entry["number"] for entry in self.phases(text)], ["2"])

    def test_an_open_close_pass_entry_is_returned(self):
        text = CLOSE_PASS_PLAN.replace("- [x] Phase 2: Close pass", "- [ ] Phase 2: Close pass")
        self.assertEqual([entry["number"] for entry in self.phases(text)], ["2"])

    def test_a_moved_close_pass_does_not_count(self):
        text = CLOSE_PASS_PLAN.replace(
            "- [x] Phase 2: Close pass (risk: high)", "- [-] Phase 2: Close pass (risk: high) — moved to LED-16"
        )
        text += "\n## Plan Deviations\n\n- Phase 2 moved to LED-16, per the user.\n"
        self.assertEqual(self.phases(text), [])

    def test_a_plan_that_does_not_parse_raises_with_the_parsers_line(self):
        text = CLOSE_PASS_PLAN.replace("## Phase 2: Close pass", "## Phase 7: Other")
        with self.assertRaisesRegex(plan_format.PlanFormatError, r"^spec\.md:\d+: "):
            self.phases(text)


class OpenCriteriaBoxesTest(unittest.TestCase):
    def open_boxes(self, text=CLOSE_PASS_PLAN):
        lines = text.splitlines()
        entry = close_pass_boxes.close_pass_phases(lines, "spec.md")[0]
        return close_pass_boxes.open_criteria_boxes(lines, entry)

    def test_each_top_level_open_box_that_counts_is_listed_with_its_file_line(self):
        lines = CLOSE_PASS_PLAN.splitlines()
        expected_texts = [
            "a change line the section also holds, outside Success Criteria",
            "direct box under Success Criteria",
            "`pytest` passes",
            "numbered open box",
            "box under a heading with no colon",
        ]
        found = self.open_boxes()
        self.assertEqual([text for _, text in found], expected_texts)
        for line_number, text in found:
            self.assertIn(text, lines[line_number - 1])

    def test_a_plan_whose_boxes_are_all_ticked_or_exempt_lists_none(self):
        text = (
            CLOSE_PASS_PLAN.replace("- [ ] a change line the section also holds, outside Success Criteria", "")
            .replace("- [ ] direct box", "- [x] direct box")
            .replace("- [ ] `pytest`", "- [x] `pytest`")
            .replace("- [ ] box under", "- [x] box under")
            .replace("1. [ ] numbered", "1. [x] numbered")
        )
        self.assertEqual(self.open_boxes(text), [])

    def test_a_deeper_heading_stays_inside_manual_verification_and_a_peer_heading_leaves_it(self):
        text = CLOSE_PASS_PLAN.replace(
            "- [ ] another manual box\n",
            "- [ ] another manual box\n\n##### Detail\n\n- [ ] still manual\n\n#### Cleanup\n\n- [ ] after manual\n",
        )
        texts = [box_text for _, box_text in self.open_boxes(text)]
        self.assertNotIn("still manual", texts)
        self.assertIn("after manual", texts)

    def test_a_box_after_a_rule_ends_manual_verification_and_is_listed(self):
        text = CLOSE_PASS_PLAN.replace(
            "- [ ] another manual box\n", "- [ ] another manual box\n\n---\n\n- [ ] after rule\n"
        )
        texts = [box_text for _, box_text in self.open_boxes(text)]
        self.assertIn("after rule", texts)
        self.assertNotIn("manual box", texts)


class ClosePassRowNumberTest(unittest.TestCase):
    def test_a_row_that_names_the_pass_itself_gives_its_phase_number(self):
        cases = {
            "Phase 2: close pass": "2",
            "Plan Phase 3: close pass recorded, tests green": "3",
            "Phase 3 close pass": "3",
            "**Phase 2**: Close Pass done": "2",
            "`Phase 2`: CLOSE PASS": "2",
            "Phase 2.1: close pass": "2.1",
            "__Phase 2__: close pass": "2",
            "_Phase 2_: close pass": "2",
        }
        for item, expected in cases.items():
            with self.subTest(item=item):
                self.assertEqual(close_pass_boxes.close_pass_row_number(item), expected)

    def test_a_row_that_only_mentions_a_close_pass_gives_none(self):
        cases = [
            "Phase 2: the fix-diff gate passed",
            "Close pass: a test that ...",
            "AC2: ... close pass",
            "Phase 2",
            "the close pass of Phase 2",
            "Phase 2: later close",
        ]
        for item in cases:
            with self.subTest(item=item):
                self.assertIsNone(close_pass_boxes.close_pass_row_number(item))


if __name__ == "__main__":
    unittest.main()
