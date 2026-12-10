import glob
import json
import os
import pathlib
import re
import subprocess
import sys
import unittest

import row_files
import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import plan_format
import script_utils
import verifier_rows
from verifier_rows_fixture import (
    COMMENTED_TICKET,
    ESCAPER,
    FINDER,
    SPEC,
    TICKET,
    VERIFIER_ROWS_SCRIPT,
    RowsBase,
    done_row,
)

REAL_HOME = pathlib.Path.home()
MOVED_PLAN = """# Plan

## Phase Status

- [ ] Phase 1: Local work (risk: low)
- [-] Phase 2: Mac runs (risk: high) — moved to LED-16, per the user 2026-10-20

## Phase 1: Local work

#### Manual Verification (human-only):

- [ ] human-only: kept item

## Phase 2: Mac runs — moved to LED-16

#### Manual Verification (human-only):

- [ ] human-only: Mac item
- [ ] human-only: second Mac item
- [x] human-only: done Mac item

## Plan Deviations

- 2026-10-20: Phase 2 moves to LED-16.
"""

CLOSE_PASS_SPEC = """# Plan

## Phase Status

- [x] Phase 1: Build (risk: low)
- [x] Phase 2: Close pass (risk: high)

## Phase 1: Build

### Success Criteria

- [ ] build box that is not a close pass

## Phase 2: Close pass

### Success Criteria

#### Automated Verification:

- [ ] `pytest` passes
- [ ] **CI-verified**: the pipeline runs it
- [ ] N/A: nothing else to run

#### Manual Verification:

- [ ] manual box
"""

CLOSE_PASS_DONE_ROW = {"item": "Phase 2: close pass", "verdict": "done", "file": "src/cp.py", "line": 1,
                       "evidence": "e"}


class CheckedRowsTest(RowsBase):
    def checked(self, rows, spec=SPEC):
        self.task_dir(spec=spec)
        found = self.inputs()
        plan_lines = verifier_rows.plan_lines_of(found)
        return found, verifier_rows.checked_rows(self.reply(rows), found, plan_lines)

    def covering(self, *extra):
        self.task_dir()
        return self.covering_rows(self.inputs(), *extra)

    def test_a_missing_id_and_label_become_missing_gap_rows_naming_the_plan(self):
        found, (rows, deferred) = self.checked([done_row("AC1"), done_row("Ticket #1")])

        gaps = [row for row in rows if verifier_rows.is_gap(row)]
        self.assertEqual(["AC2", "AC3", "Ticket #2", "Ticket #3"], [row["item"] for row in gaps])
        self.assertEqual({verifier_rows.NOT_VERDICTED}, {row["evidence"] for row in gaps})
        self.assertEqual({found.plan_rel}, {row["file"] for row in gaps})
        self.assertEqual([], deferred)

    def test_a_label_inside_a_longer_label_does_not_count_as_covered(self):
        self.task_dir(ticket="# T\n\n## Acceptance\n\n" + "".join(f"- item {n}\n" for n in range(1, 13)),
                      spec=None, criteria=None)
        found = self.inputs()
        rows = [done_row(f"Ticket #{n}") for n in range(2, 13)] + [done_row("Ticket #12")]

        kept, _ = verifier_rows.checked_rows(self.reply(rows), found, None)

        self.assertEqual(["Ticket #1"], [row["item"] for row in kept if verifier_rows.is_gap(row)])

    def test_a_bold_label_at_the_start_of_a_row_covers_its_criterion(self):
        self.task_dir(spec=None, criteria=None)
        found = self.inputs()
        rows = [{**done_row(f"Ticket #{n}"), "item": f"**Ticket #{n}**: item"} for n in (1, 2, 3)]

        kept, _ = verifier_rows.checked_rows(self.reply(rows), found, None)

        self.assertEqual([], [row for row in kept if verifier_rows.is_gap(row)])

    def test_a_label_named_only_mid_text_does_not_cover_it(self):
        self.task_dir(spec=None, criteria=None)
        found = self.inputs()
        rows = [done_row("Ticket #1"), done_row("Ticket #2"), done_row("Other", "see Ticket #3 for this")]

        kept, _ = verifier_rows.checked_rows(self.reply(rows), found, None)

        self.assertEqual(["Ticket #3"], [row["item"] for row in kept if verifier_rows.is_gap(row)])

    def test_an_id_named_inside_a_longer_id_does_not_count_as_covered(self):
        self.task_dir(criteria="# Acceptance Criteria\n\n- **AC1** — one.\n- **AC10** — ten.\n", spec=None,
                      ticket=TICKET)
        found = self.inputs()
        rows = [done_row("AC10"), done_row("Ticket #1"), done_row("Ticket #2"), done_row("Ticket #3")]

        kept, _ = verifier_rows.checked_rows(self.reply(rows), found, None)

        self.assertEqual(["AC1"], [row["item"] for row in kept if verifier_rows.is_gap(row)])

    def test_every_verdict_but_done_and_unsigned_overridden_is_a_gap_as_logged(self):
        extra = [{**done_row("AC1"), "verdict": "partial"},
                 {**done_row("AC2"), "verdict": "overridden"},
                 {**done_row("AC3"), "verdict": "overridden", "signoff": "user, 2026-12-06"},
                 {**done_row("Ticket #1"), "verdict": "failed-check"},
                 {**done_row("Ticket #2"), "verdict": "needs-manual"}]
        rows = self.covering(*extra)

        _, (kept, _) = self.checked(rows)

        self.assertEqual(["AC1", "AC2", "Ticket #1"], [row["item"].split(":")[0] for row in kept
                                                       if verifier_rows.is_gap(row)])

    def test_a_gap_with_no_file_names_the_plan(self):
        rows = self.covering({"item": "AC1: x", "verdict": "missing", "evidence": "e"})

        found, (kept, _) = self.checked(rows)

        self.assertEqual(found.plan_rel, kept[0]["file"])

    def test_a_line_range_keeps_its_first_number(self):
        rows = self.covering({**done_row("AC1"), "line": "12-20"})

        _, (kept, _) = self.checked(rows)

        self.assertEqual(12, kept[0]["line"])

    def test_a_line_that_names_a_test_keeps_the_row_at_line_zero(self):
        rows = self.covering({**done_row("AC1"), "line": "test_a_promise_passes"})

        _, (kept, _) = self.checked(rows)

        self.assertEqual(0, kept[0]["line"])
        self.assertIn("test_a_promise_passes", kept[0]["evidence"])

    def test_no_criterion_on_a_ticket_criterion_stops(self):
        rows = self.covering({**done_row("Ticket #1"), "verdict": "no-criterion"})

        with self.assertRaises(verifier_rows.CriteriaError) as caught:
            self.checked(rows)

        self.assertIn("no-criterion", str(caught.exception))

    def test_a_comment_that_adds_no_criterion_takes_no_criterion_and_is_not_a_gap(self):
        self.task_dir(ticket=COMMENTED_TICKET, spec=None, criteria=None)
        found = self.inputs()
        rows = [done_row("Ticket #1"), done_row("Ticket #2"), done_row("Ticket #3"), done_row("Comment #1"),
                {**done_row("Comment #2"), "verdict": "no-criterion"}]

        kept, _ = verifier_rows.checked_rows(self.reply(rows), found, None)

        self.assertEqual([], [row for row in kept if verifier_rows.is_gap(row)])

    def test_a_done_agent_run_row_with_no_output_stops_naming_the_item(self):
        rows = self.covering({**done_row("x"), "item": "**Agent-run**: time the import", "evidence": ""})

        with self.assertRaises(verifier_rows.CriteriaError) as caught:
            self.checked(rows)

        self.assertIn("Agent-run item", str(caught.exception))

    def test_a_done_agent_run_row_with_output_and_a_missing_one_without_are_kept(self):
        rows = self.covering({**done_row("x"), "item": "**Agent-run**: time the import", "evidence": "took 3s"},
                             {**done_row("x"), "item": "**Agent-run**: other", "verdict": "missing", "evidence": ""})

        _, (kept, _) = self.checked(rows)

        self.assertEqual(2, sum(1 for row in kept if "Agent-run" in row["item"]))

    def test_not_applicable_with_no_rows_is_no_rows_and_no_deferred(self):
        self.task_dir()

        result = verifier_rows.checked_rows({"rows": [], "not_applicable": True}, self.inputs(), None)

        self.assertEqual(([], []), result)

    def test_not_applicable_with_rows_stops(self):
        self.task_dir()

        with self.assertRaises(verifier_rows.CriteriaError):
            verifier_rows.checked_rows({"rows": [done_row("AC1")], "not_applicable": True}, self.inputs(), None)

    def test_rows_with_no_not_applicable_flag_that_are_empty_stop(self):
        self.task_dir()

        with self.assertRaises(verifier_rows.CriteriaError):
            verifier_rows.checked_rows({"rows": []}, self.inputs(), None)

    def test_a_malformed_reply_stops(self):
        self.task_dir()
        found = self.inputs()
        for reply in ("text", {"other": 1}, {"rows": [{"item": "x"}]}, {"rows": ["x"]}):
            with self.subTest(reply=reply), self.assertRaises(verifier_rows.CriteriaError):
                verifier_rows.checked_rows(reply, found, None)

    def test_split_ticket_labels_collapse_to_the_worse_verdict_on_the_schema_path(self):
        rows = [done_row("AC1"), done_row("AC2"), done_row("AC3"), done_row("Ticket #2"), done_row("Ticket #3"),
                {"item": "Ticket #1a: First half", "verdict": "done", "evidence": "e"},
                {"item": "Ticket #1b: Second half", "verdict": "partial", "file": "src/a.py",
                 "line": 25, "evidence": "src/a.py:25 missing edge case"}]

        _, (kept, _) = self.checked(rows)

        ticket_one = [row for row in kept if row["item"].startswith("Ticket #1:")]
        self.assertEqual(1, len(ticket_one))
        self.assertEqual("partial", ticket_one[0]["verdict"])
        self.assertIn("src/a.py:25", ticket_one[0]["evidence"])

    def test_a_markdown_report_collapses_split_labels_once_and_a_missing_label_is_a_gap(self):
        report = (
            "### Verdicts\n"
            "| Source item | Verdict | Evidence |\n"
            "|-------------|---------|----------|\n"
            "| Ticket #1a: First half | done | `src/a.py:10` passes |\n"
            "| Ticket #1b: Second half | partial | `src/a.py:25` missing edge case |\n"
            "| Ticket #2: Second thing | done | `src/b.py:5` |\n"
            "| AC1: First criterion | done | `tests/test_a.py:12` |\n"
            "| AC2: Second criterion | done | `tests/test_b.py:20` |\n"
            "| AC3: Third criterion | done | `tests/test_c.py:30` |\n"
        )
        self.task_dir()

        kept, _ = verifier_rows.checked_rows({"text": report}, self.inputs(), None)

        by_item = {row["item"].split(":")[0]: row for row in kept}
        self.assertEqual("partial", by_item["Ticket #1"]["verdict"])
        self.assertEqual(verifier_rows.NOT_VERDICTED, by_item["Ticket #3"]["evidence"])
        self.assertEqual("missing", by_item["Ticket #3"]["verdict"])

    def test_a_text_reply_that_says_no_criteria_in_scope_is_not_applicable(self):
        self.task_dir()

        result = verifier_rows.checked_rows({"text": "**Job 1**: N/A — no criteria in scope\n"}, self.inputs(), None)

        self.assertEqual(([], []), result)


class ClosePassRowTest(RowsBase):
    def setUp(self):
        super().setUp()
        self.task_dir(spec=CLOSE_PASS_SPEC)
        self.found = self.inputs()
        self.plan_path = self.repo / "docs" / "plans" / "LED-9-thing" / "spec.md"

    def checked(self, *extra):
        rows = self.covering_rows(self.found, *extra)
        return verifier_rows.checked_rows(self.reply(rows), self.found, verifier_rows.plan_lines_of(self.found))

    def test_a_done_row_for_a_close_pass_with_an_open_box_is_deferred_not_kept(self):
        kept, deferred = self.checked(CLOSE_PASS_DONE_ROW)

        self.assertEqual(["Phase 2: close pass"], [row["item"] for row in deferred])
        self.assertNotIn("Phase 2: close pass", [row["item"] for row in kept])

    def test_the_other_rows_of_the_batch_are_still_kept(self):
        clean_row = {"item": "Phase 1: Build", "verdict": "done", "file": "src/build.py", "line": 1, "evidence": "e"}

        kept, deferred = self.checked(clean_row, CLOSE_PASS_DONE_ROW)

        self.assertIn("Phase 1: Build", [row["item"] for row in kept])
        self.assertEqual(1, len(deferred))

    def test_ticked_boxes_keep_the_row(self):
        self.plan_path.write_text(CLOSE_PASS_SPEC.replace("- [ ] `pytest` passes", "- [x] `pytest` passes"))

        kept, deferred = self.checked(CLOSE_PASS_DONE_ROW)

        self.assertIn("Phase 2: close pass", [row["item"] for row in kept])
        self.assertEqual([], deferred)

    def test_a_plan_with_no_close_pass_keeps_the_row(self):
        self.plan_path.write_text(SPEC)

        kept, deferred = self.checked(CLOSE_PASS_DONE_ROW)

        self.assertIn("Phase 2: close pass", [row["item"] for row in kept])
        self.assertEqual([], deferred)

    def test_a_close_pass_row_with_another_verdict_is_kept(self):
        for verdict in ("partial", "missing"):
            with self.subTest(verdict=verdict):
                kept, deferred = self.checked({**CLOSE_PASS_DONE_ROW, "verdict": verdict})

                self.assertIn("Phase 2: close pass", [row["item"] for row in kept])
                self.assertEqual([], deferred)

    def test_a_row_that_names_another_phase_or_only_mentions_a_close_pass_is_kept(self):
        for item in ("Phase 1: build, before the close pass", "Phase 2: the fix-diff gate passed",
                     "AC2: second thing, checked before the close pass"):
            with self.subTest(item=item):
                kept, deferred = self.checked({**CLOSE_PASS_DONE_ROW, "item": item})

                self.assertIn(item, [row["item"] for row in kept])
                self.assertEqual([], deferred)

    def test_a_numeric_item_reads_like_its_text(self):
        rows = self.covering_rows(self.found, {**CLOSE_PASS_DONE_ROW, "item": "5"})
        numeric_rows = [{**rows[0], "item": 5}, *rows[1:]]
        plan_lines = verifier_rows.plan_lines_of(self.found)

        numeric = verifier_rows.checked_rows(self.reply(numeric_rows), self.found, plan_lines)

        self.assertEqual(verifier_rows.checked_rows(self.reply(rows), self.found, plan_lines), numeric)

    def test_a_plan_that_does_not_parse_stops_with_the_parsers_line(self):
        self.plan_path.write_text(CLOSE_PASS_SPEC.replace("## Phase 2: Close pass", "## Phase 7: Other"))

        with self.assertRaises(verifier_rows.CriteriaError) as caught:
            self.checked(CLOSE_PASS_DONE_ROW)

        self.assertRegex(str(caught.exception), r"LED-9-thing/spec\.md:\d+: ")
        self.assertIn("Phase 2 is in Phase Status but the plan has no '## Phase 2' section.", str(caught.exception))

    def test_a_done_close_pass_row_with_no_plan_is_kept(self):
        self.task_dir("LED-10-other", spec=None, criteria=None)
        found = self.inputs("docs/plans/LED-10-other")
        rows = self.covering_rows(found, CLOSE_PASS_DONE_ROW)

        kept, deferred = verifier_rows.checked_rows(self.reply(rows), found, None)

        self.assertIn("Phase 2: close pass", [row["item"] for row in kept])
        self.assertEqual([], deferred)

    def test_the_deferred_row_is_never_logged(self):
        kept, deferred = self.checked(CLOSE_PASS_DONE_ROW)

        verifier_rows.log_rows(str(self.repo), "LED-9-thing", self.base, self.found, kept, verifier_rows.RESULT_PASS)

        logged = json.dumps(row_files.local_rows(self.row_env))
        self.assertEqual(1, len(deferred))
        self.assertNotIn("close pass", logged)


class LogRowsTest(RowsBase):
    def setUp(self):
        super().setUp()
        self.task_dir()
        self.found = self.inputs()

    def log(self, rows, result=None):
        result = result or verifier_rows.verdict_result(rows, False)
        verifier_rows.log_rows(str(self.repo), "LED-9-thing", self.base, self.found, rows, result)

    def built(self, *extra):
        rows = self.covering_rows(self.found, *extra)
        kept, _ = verifier_rows.checked_rows(self.reply(rows), self.found, None)
        return kept

    def test_gaps_write_one_run_row_with_diff_base_and_a_plan_drift_finding_each(self):
        self.log(self.built({**done_row("AC2"), "verdict": "partial", "file": "src/f2.py", "line": 2},
                            {**done_row("AC3"), "verdict": "missing", "file": "src/f3.py", "line": 3}))

        logged = row_files.local_rows(self.row_env)
        run = logged[0]
        self.assertEqual((run["_type"], run["gate"], run["scope"], run["n_findings"], run["result"]),
                         ("review_run", "plan-verifier", "branch-exit", 2, "NEEDS CHANGES"))
        self.assertEqual("verify", run["lane"])
        self.assertNotIn("tree", run)
        numstat = self.git("diff", "--numstat", self.base).split()
        self.assertEqual(sum(int(n) for n in numstat[0::3] + numstat[1::3]), run["diff_loc"])
        findings = logged[1:]
        self.assertEqual(["plan-drift", "plan-drift"], [f["class"] for f in findings])
        self.assertEqual(["src/f2.py", "src/f3.py"], [f["file"] for f in findings])

    def test_a_gap_the_verifier_graded_logs_its_level_and_rule_id_and_an_ungraded_gap_logs_neither(self):
        self.log(self.built({**done_row("AC2"), "verdict": "missing", "file": "src/f2.py", "line": 2,
                             "level": "must-fix", "rule_id": "core:M4"},
                            {**done_row("AC3"), "verdict": "partial", "file": "src/f3.py", "line": 3}))

        graded, ungraded = row_files.local_rows(self.row_env)[1:]
        self.assertEqual(("must-fix", "core:M4"), (graded["level"], graded["rule_id"]))
        self.assertNotIn("level", ungraded)
        self.assertNotIn("rule_id", ungraded)

    def test_a_graded_gap_sent_as_split_labels_logs_its_level_and_rule_id(self):
        self.log(self.built({**done_row("AC2"), "item": "AC2a: first half"},
                            {**done_row("AC2"), "item": "AC2b: second half", "verdict": "missing",
                             "file": "src/f2.py", "line": 2, "level": "must-fix", "rule_id": "core:M4"}))

        (finding,) = row_files.local_rows(self.row_env)[1:]
        self.assertEqual(("must-fix", "core:M4"), (finding.get("level"), finding.get("rule_id")))

    def test_a_clean_run_logs_a_pass_row_and_no_finding(self):
        self.log(self.built())

        logged = row_files.local_rows(self.row_env)
        self.assertEqual(1, len(logged))
        self.assertEqual("PASS", logged[0]["result"])
        self.assertEqual(0, logged[0]["n_findings"])

    def test_a_not_applicable_run_logs_a_run_row_with_no_result(self):
        self.log([], verifier_rows.RESULT_NA)

        logged = row_files.local_rows(self.row_env)
        self.assertEqual(1, len(logged))
        self.assertNotIn("result", logged[0])

    def test_a_gap_without_a_file_logs_the_repo_relative_plan_path(self):
        self.log(self.built({"item": "AC1: x", "verdict": "missing", "evidence": "e"}))

        self.assertEqual("docs/plans/LED-9-thing/spec.md", row_files.local_rows(self.row_env)[1]["file"])

    def test_a_multiline_item_with_quotes_logs_as_one_finding(self):
        self.log(self.built({"item": "AC1: first\nsecond \"quoted\"", "verdict": "missing", "file": "src/a.py",
                             "line": 1, "evidence": "e"}))

        self.assertEqual(2, len(row_files.local_rows(self.row_env)))

    def test_a_row_the_logger_refuses_in_the_check_pass_writes_nothing(self):
        rows = self.built({**done_row("AC1"), "verdict": "missing", "file": "src/a.py", "line": 1})
        rows[0]["line"] = "not-a-line"

        with self.assertRaises(verifier_rows.CriteriaError) as caught:
            self.log(rows)

        self.assertIn("nothing was written", str(caught.exception))
        self.assertEqual([], row_files.local_rows(self.row_env))

    def test_a_logger_failing_mid_run_names_the_rows_not_logged_and_keeps_what_was_written(self):
        rows = self.built({"item": "AC1: first", "verdict": "missing", "evidence": "e"},
                          {"item": "AC2: second", "verdict": "missing", "evidence": "e"})
        os.environ["LOG_REVIEW_FINDING_SCRIPT"] = self.failing_write_logger(FINDER, "desc=AC2")

        with self.assertRaises(verifier_rows.CriteriaError) as caught:
            self.log(rows)

        self.assertIn("NOT logged: plan-drift finding: AC2: second", str(caught.exception))
        self.assertNotIn("NOT logged: plan-verifier run row", str(caught.exception))
        logged = row_files.local_rows(self.row_env)
        self.assertEqual(["review_run", "review_finding"], [row["_type"] for row in logged])

    def test_the_state_keeps_the_last_rows_and_the_head(self):
        self.log(self.built())

        state_file = next((self.temp_root / "state" / "verifier-rows").glob("*.json"))
        state = json.loads(state_file.read_text())
        self.assertEqual(self.git("rev-parse", "HEAD").strip(), state["head"])
        self.assertEqual(len(self.found.ids) + len(self.found.labels), len(state["lastRows"]))
        self.assertEqual([], state["escapes"])
        self.assertRegex(state["at"], r"^\d{4}-\d\d-\d\dT[\d:]+\.\d{3}Z$")


class ChecklistTest(RowsBase):
    def test_a_ticket_edited_after_resolving_reaches_the_checklist(self):
        self.task_dir()
        found = self.inputs()
        self.write("docs/plans/LED-9-thing/00-ticket.md", TICKET.replace("- Third thing", "- Third thing, reworded"))

        lines = verifier_rows.checklist(found, [], ["src/a.py"])

        self.assertIn("- [ ] Ticket #3: Third thing, reworded\n      steps: <model>", lines)

    def test_manual_only_entries_come_from_the_criteria_file_and_human_only_plan_items_follow(self):
        self.task_dir()

        lines = verifier_rows.checklist(self.inputs(), [], [])

        self.assertIn("- [ ] (manual-only) AC3: needs a real machine.\n      steps: <model>", lines)
        self.assertIn("- [ ] (human-only) Brandon reads the contract\n      steps: <model>", lines)
        self.assertNotIn("agent can drive this", "\n".join(lines))

    def test_a_moved_phase_is_listed_with_its_ticket_and_its_items_are_not_in_the_checklist(self):
        self.task_dir(spec=MOVED_PLAN, criteria=None)

        text = "\n".join(verifier_rows.checklist(self.inputs(), [], []))

        self.assertIn("Phase 2 moved to LED-16: 2 unchecked Manual Verification item(s) go with it", text)
        self.assertIn("kept item", text)
        self.assertNotIn("Mac item", text.split("## Moved phases")[0])

    def test_a_moved_line_with_no_deviation_entry_stops_with_the_line(self):
        self.task_dir(spec=MOVED_PLAN.split("## Plan Deviations")[0], criteria=None)

        with self.assertRaises(verifier_rows.CriteriaError) as caught:
            self.inputs()

        self.assertRegex(str(caught.exception), r"spec\.md:\d+")

    def test_a_moved_line_with_no_ticket_key_stops_with_the_line(self):
        no_key = MOVED_PLAN.replace("moved to LED-16, per the user", "deferred, per the user")
        self.task_dir(spec=no_key, criteria=None)

        with self.assertRaises(verifier_rows.CriteriaError) as caught:
            self.inputs()

        self.assertIn("spec.md:6:", str(caught.exception))

    def test_a_topical_ticket_checklist_lists_the_criteria_file_ids(self):
        topical = "# LED-9: Thing\n\n## B1. Imports\n\n- First thing works\n\n## B2. Exports\n\n- Second thing\n"
        self.task_dir(ticket=topical)

        text = "\n".join(verifier_rows.checklist(self.inputs(), [], []))

        self.assertIn("- [ ] AC1: First thing works.\n      steps: <model>\n"
                      "- [ ] AC2: Second thing.\n      steps: <model>\n"
                      "- [ ] AC3: Third thing.", text)

    def test_manual_items_added_to_the_plan_after_resolving_reach_the_checklist(self):
        self.task_dir()
        found = self.inputs()
        self.write("docs/plans/LED-9-thing/spec.md",
                   SPEC + "\n#### Manual Verification (human-only):\n\n- [ ] human-only: late item — needs a phone\n"
                   "- [x] human-only: ticked item — done\n")

        text = "\n".join(verifier_rows.checklist(found, [], []))

        self.assertIn("late item", text)
        self.assertNotIn("ticked item", text)

    def test_needs_manual_rows_hotspots_and_done_evidence_are_listed(self):
        self.task_dir(spec=None, criteria=None)
        found = self.inputs()
        rows = [{**done_row("Ticket #1"), "file": "src/a.py", "line": 4},
                {**done_row("Ticket #2"), "verdict": "needs-manual"}]

        text = "\n".join(verifier_rows.checklist(found, rows, ["src/a.py", "src/b.py"]))

        self.assertIn("(needs-manual) Ticket #2: item", text)
        self.assertIn("## Diff hotspots (read these first, skim the rest)\n- src/a.py\n- src/b.py", text)
        self.assertIn("- src/a.py:4  Ticket #1: item", text)

    def test_hotspots_are_the_five_largest_paths_by_lines_changed(self):
        for number in range(1, 8):
            self.write(f"src/h{number}.py", "x\n" * number)
        self.commit_all("hotspots")

        self.assertEqual(["src/h7.py", "src/h6.py", "src/a.py", "src/h5.py", "src/h4.py"],
                         verifier_rows.hotspots(str(self.repo), self.base))


class EscapesTest(RowsBase):
    def setUp(self):
        super().setUp()
        self.gap = {"item": "AC2: second", "verdict": "partial", "file": "src/f2.py", "line": 2, "evidence": "e",
                    "guard": "check", "severity": "medium"}

    def run_escapes(self, rows, source="-"):
        return subprocess.run([sys.executable, str(VERIFIER_ROWS_SCRIPT), "escapes", "--repo", str(self.repo),
                               "--rows", source], capture_output=True, text=True, input=json.dumps(rows),
                              env=self.env)

    def escape_rows(self):
        return row_files.file_rows(self.env, "REVIEW_ESCAPES_FILE")

    def test_a_gap_with_a_guard_logs_a_drift_gate_escape(self):
        graded = {**self.gap, "level": "must-fix", "rule_id": "core:M3"}

        done = self.run_escapes([graded, {**self.gap, "item": "AC3: third", "file": "src/f3.py", "guard": "none"}])

        self.assertEqual(0, done.returncode, done.stderr)
        self.assertEqual({"logged": 2, "skipped_duplicates": 0}, json.loads(done.stdout))
        escapes = self.escape_rows()
        self.assertEqual(["check", "none"], [e["guard"] for e in escapes])
        self.assertEqual("drift-gate", escapes[0]["gate_missed"])
        self.assertEqual("medium", escapes[0]["severity"])
        self.assertEqual(("must-fix", "core:M3"), (escapes[0]["level"], escapes[0]["rule_id"]))

    def test_the_same_escape_is_not_logged_twice_across_calls(self):
        self.run_escapes([self.gap])

        again = self.run_escapes([self.gap, {**self.gap, "item": "AC3: third"}])

        self.assertEqual({"logged": 1, "skipped_duplicates": 1}, json.loads(again.stdout))
        self.assertEqual(2, len(self.escape_rows()))

    def test_an_escape_is_not_logged_again_after_log_rows_saves_the_rows_state(self):
        self.run_escapes([self.gap])
        branch = script_utils.current_branch(self.repo)
        verifier_rows.log_rows(str(self.repo), branch, self.base, None, [], verifier_rows.RESULT_PASS)

        again = self.run_escapes([self.gap])

        self.assertEqual({"logged": 0, "skipped_duplicates": 1}, json.loads(again.stdout))
        self.assertEqual(1, len(self.escape_rows()))

    def test_the_same_escape_twice_in_one_call_is_logged_once(self):
        done = self.run_escapes([self.gap, self.gap])

        self.assertEqual({"logged": 1, "skipped_duplicates": 1}, json.loads(done.stdout))

    def test_a_guard_the_logger_refuses_stops_the_run_before_any_write(self):
        stub = self.temp_root / "refusing-logger"
        stub_body = f'case "$*" in\n  *guard=wish*) echo refused >&2; exit 1 ;;\nesac\nexec bash "{ESCAPER}" "$@"\n'
        stub.write_text(stub_body)
        self.env["LOG_ESCAPE_SCRIPT"] = str(stub)

        done = self.run_escapes([self.gap, {**self.gap, "item": "AC3: third", "guard": "wish"}])

        self.assertEqual(2, done.returncode)
        self.assertIn("nothing was written", done.stderr)
        self.assertEqual([], self.escape_rows())

    def test_a_logger_failing_mid_run_names_the_rows_not_logged_and_records_only_written_keys(self):
        second = {**self.gap, "item": "AC3: third", "file": "src/f3.py"}
        os.environ["LOG_ESCAPE_SCRIPT"] = self.failing_write_logger(ESCAPER, "desc=AC3")

        with self.assertRaises(verifier_rows.CriteriaError) as caught:
            verifier_rows.log_escapes(str(self.repo), [self.gap, second])

        self.assertIn("NOT logged: drift-gate escape: AC3: third", str(caught.exception))
        self.assertEqual(1, len(self.escape_rows()))
        state_file = next((self.temp_root / "state" / "verifier-rows").glob("*.json"))
        state = json.loads(state_file.read_text())
        self.assertEqual([verifier_rows.escape_key(self.gap)], state["escapes"])

    def test_a_gap_with_no_guard_exits_2_and_logs_nothing(self):
        bare = {key: value for key, value in self.gap.items() if key != "guard"}

        done = self.run_escapes([self.gap, bare])

        self.assertEqual(2, done.returncode)
        self.assertIn("needs a `guard`", done.stderr)
        self.assertEqual([], self.escape_rows())

    def test_a_row_that_is_not_a_gap_exits_2(self):
        done = self.run_escapes([{**self.gap, "verdict": "done"}])

        self.assertEqual(2, done.returncode)
        self.assertIn("is not a gap", done.stderr)

    def test_a_gaps_object_is_read_as_its_gap_list(self):
        done = self.run_escapes({"gaps": [self.gap]})

        self.assertEqual({"logged": 1, "skipped_duplicates": 0}, json.loads(done.stdout))

    def test_a_detached_head_exits_2(self):
        self.git("checkout", "-q", "--detach")

        done = self.run_escapes([self.gap])

        self.assertEqual(2, done.returncode)
        self.assertIn("detached HEAD", done.stderr)


@unittest.skipUnless(toolkit_paths.REAL_PLANS_ENABLED, toolkit_paths.REAL_PLANS_SKIP_REASON)
class RealPlansTest(unittest.TestCase):
    """Real task dirs under ~/dev/*/docs/{plans,eng-specs}/: the criteria parse, and no id is silently dropped."""

    BOLD_ID_LINE = re.compile(r"^\s*[-*]\s+\*\*(AC[^*]*)\*\*", re.M)

    def task_dirs(self):
        dirs = set()
        for root in ("plans", "eng-specs"):
            for pattern in ("00-ticket.md", "*-00-ticket.md"):
                found = glob.glob(str(REAL_HOME / "dev" / "*" / "docs" / root / "*" / pattern))
                dirs.update(pathlib.Path(p).parent for p in found)
        return sorted(d for d in dirs if self.has_criteria_or_spec(d))

    def has_criteria_or_spec(self, task_dir):
        if (task_dir / "acceptance-criteria.md").is_file() or (task_dir / "spec.md").is_file():
            return True
        return any(task_dir.glob("*-05-plan.md"))

    def ticket_path(self, task_dir):
        fixed = task_dir / "00-ticket.md"
        return fixed if fixed.is_file() else sorted(task_dir.glob("*-00-ticket.md"))[0]

    def test_every_real_ticket_yields_criteria_and_every_criteria_id_parses(self):
        dirs = self.task_dirs()
        if not dirs:
            self.skipTest("no real plans on this machine")
        counts = []
        for task_dir in dirs:
            with self.subTest(task_dir=str(task_dir)):
                criteria_path = task_dir / "acceptance-criteria.md"
                entries, manual, text = [], [], ""
                if criteria_path.is_file():
                    text = criteria_path.read_text()
                    entries, manual = plan_format.parse_criteria_file(text, str(criteria_path))
                found = plan_format.labelled_ticket_criteria(self.ticket_path(task_dir).read_text(), str(task_dir),
                                                             entries)
                self.assertGreaterEqual(len(found), 1)
                if criteria_path.is_file():
                    parsed = len(entries) + len(manual)
                    expected = sum(len(re.findall(r"AC\d+", span)) for span in self.BOLD_ID_LINE.findall(text))
                    plain = len(re.findall(r"\*\*AC\d+\*\*", text))
                    counts.append((str(task_dir), parsed, expected, plain))
                    self.assertGreaterEqual(parsed, 1)
                    self.assertEqual(parsed, expected)
                    self.assertGreaterEqual(parsed, plain)
                plans = [task_dir / "spec.md", *task_dir.glob("*-05-plan.md")]
                for plan_path in plans:
                    if plan_path.is_file():
                        verifier_rows.manual_items(plan_path.read_text(), str(plan_path))
        for name, parsed, expected, plain in counts:
            print(f"{name}: parsed {parsed} ids; bold-id lines hold {expected}; **ACn** occurrences {plain}",
                  file=sys.stderr)

    def test_single_file_plans_with_a_stub_list_fail_loudly_not_misread(self):
        plans = sorted(glob.glob(str(REAL_HOME / "dev" / "residuum" / "docs" / "eng-specs" / "RES-[3-6]-*.md")))
        if not plans:
            self.skipTest("no single-file plans on this machine")
        for plan_path in plans:
            with self.subTest(plan=plan_path):
                with self.assertRaises(plan_format.PlanFormatError) as caught:
                    plan_format.labelled_ticket_criteria(pathlib.Path(plan_path).read_text(), plan_path)
                self.assertIn("Acceptance Stubs", str(caught.exception))
                self.assertIn(f"{plan_path}:", str(caught.exception))

    def test_resolve_inputs_runs_on_every_real_task_dir_with_a_repo(self):
        dirs = self.task_dirs()
        if not dirs:
            self.skipTest("no real plans on this machine")
        parsed = 0
        for task_dir in dirs:
            repo_root = next((c for c in (task_dir, *task_dir.parents) if (c / ".git").exists()), None)
            if repo_root is None:
                continue
            with self.subTest(task_dir=str(task_dir)):
                found = verifier_rows.resolve_inputs(repo_root, str(task_dir))
                self.assertTrue(found.labels or found.ids)
                parsed += 1
        print(f"parsed {parsed} of {len(dirs)} real task dirs", file=sys.stderr)


if __name__ == "__main__":
    unittest.main()
