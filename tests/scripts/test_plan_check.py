"""Tests for plan_check.py: the argument handling of the check verb. The acceptance-criteria rows of
check are tested in test_spec_ac_check.py."""

import errno
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import plan_format

PLAN_CHECK = toolkit_paths.CODE_DIR / "plan_check.py"
ISSUE_SOURCE = "https://github.com/o/r/issues/1 labels: chore"
PLAN = (
    "## Phase Status\n\n- [ ] Phase 1: First (risk: low)\n- [x] Phase 2: Second (risk: low)\n\n## Phase 1: First\n\nx\n"
)


class PlanCheckCliTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)
        self.plan = self.folder / "spec.md"
        self.plan.write_text(PLAN)

    def run_plan_check(self, *args, env=None):
        return subprocess.run(
            [sys.executable, str(PLAN_CHECK), *args],
            cwd=self.folder,
            capture_output=True,
            text=True,
            check=False,
            env=env,
        )

    def test_a_verb_it_does_not_know_prints_the_usage_and_fails(self):
        done = self.run_plan_check("run", str(self.plan))

        self.assertEqual(done.returncode, 1)
        self.assertIn("usage: plan_check.py", done.stderr)

    def test_check_with_no_plan_path_prints_the_usage_and_fails(self):
        done = self.run_plan_check("check", "--final")

        self.assertEqual(done.returncode, 1)
        self.assertIn("usage: plan_check.py", done.stderr)

    def test_check_fails_a_reuse_map_search_whose_count_differs_from_the_rerun(self):
        (self.folder / "flatten.py").write_text("def strip_markdown(text):\n    return text\n")
        line = "- New `to_plain_text`: none listed. Searched: `rg -n 'markdown|plain text'` → {} hits\n"

        self.plan.write_text("# Spec\n\n## Reuse Map\n\n" + line.format(1))
        honest = self.run_plan_check("check", str(self.plan))
        self.plan.write_text("# Spec\n\n## Reuse Map\n\n" + line.format(0))
        false = self.run_plan_check("check", str(self.plan))

        self.assertEqual(honest.returncode, 0, honest.stdout + honest.stderr)
        self.assertEqual(false.returncode, 1, false.stdout + false.stderr)

    def check_reuse_line(self, search_part):
        self.plan.write_text(f"# Spec\n\n## Reuse Map\n\n- New `to_plain_text`: none listed.{search_part}\n")
        return self.run_plan_check("check", str(self.plan))

    def test_check_never_runs_another_program_named_by_a_reuse_map_search(self):
        marker = self.folder / "ran"
        script = self.folder / "run.sh"
        script.write_text(f"#!/bin/sh\ntouch '{marker}'\n")
        script.chmod(0o755)
        (self.folder / "flatten.py").write_text("markdown\n")
        searches = (
            (f"{script} markdown", 0),
            (f"rg markdown; {script}", 0),
            (f"rg --pre {script} markdown", 0),
            ("rg -z markdown", 1),
        )

        for command, claimed_hits in searches:
            with self.subTest(command):
                done = self.check_reuse_line(f" Searched: `{command}` → {claimed_hits} hits")

                self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
                self.assertFalse(marker.exists())

    def test_owner_prints_the_owner_of_the_ticket_beside_the_plan_as_json(self):
        ticket = self.folder / "00-ticket.md"
        ticket.write_text("# T-1: Thing\n\n## Background\n\nWords.\n")

        done = self.run_plan_check("owner", str(self.plan))

        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        owner = json.loads(done.stdout)
        self.assertEqual(owner["owner"], "plan")
        self.assertEqual(owner["ticket"], str(ticket))
        self.assertEqual(owner["rule"], plan_format.CRITERIA_OWNER_RULES["plan"])
        self.assertIsNone(owner["source"])

    def test_owner_given_the_plan_folder_reads_the_ticket_inside_it(self):
        (self.folder / "00-ticket.md").write_text(
            f"# T-1: Thing\n\nSource: {ISSUE_SOURCE}\n\n## Acceptance Criteria\n\n- Words.\n"
        )

        done = self.run_plan_check("owner", str(self.folder))

        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(json.loads(done.stdout)["owner"], "session")

    def test_owner_given_a_folder_with_a_ticket_and_no_plan_file_reads_the_ticket(self):
        self.plan.unlink()
        (self.folder / "00-ticket.md").write_text(
            f"# T-1: Thing\n\nSource: {ISSUE_SOURCE}\n\n## Acceptance Criteria\n\n- Words.\n"
        )

        done = self.run_plan_check("owner", str(self.folder))

        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(json.loads(done.stdout)["owner"], "session")

    def test_owner_given_a_folder_with_no_ticket_and_no_plan_file_names_the_expected_plan_files_and_fails(self):
        self.plan.unlink()

        done = self.run_plan_check("owner", str(self.folder))

        self.assertEqual(done.returncode, 1)
        self.assertIn("spec.md, plan.md or *-05-plan.md", done.stdout)

    def test_check_given_a_plan_folder_reads_its_plan_md_as_the_file_would_be_read(self):
        plan_folder = self.folder / "task"
        plan_folder.mkdir()
        plan_file = plan_folder / "plan.md"
        plan_file.write_text(PLAN.replace("- [x] Phase 2", "- [ ] Phase 2"))

        on_file = self.run_plan_check("check", str(plan_file))
        on_folder = self.run_plan_check("check", str(plan_folder))

        self.assertNotIn("Traceback", on_folder.stderr)
        self.assertEqual((on_folder.returncode, on_folder.stdout), (on_file.returncode, on_file.stdout))
        self.assertIn(str(plan_file), on_file.stdout)

    def test_check_missing_spec_reports_path_without_traceback(self):
        self.plan.unlink()
        (self.folder / "00-ticket.md").write_text("Ticket only\n")
        missing = self.plan
        result = self.run_plan_check("check", str(missing))

        self.assertEqual(result.returncode, 1)
        lines = result.stdout.splitlines()
        self.assertEqual(len(lines), 1)
        prefix = f"{missing}:"
        self.assertTrue(lines[0].startswith(prefix), lines[0])
        self.assertIn(os.strerror(errno.ENOENT), lines[0].removeprefix(prefix))
        self.assertNotIn("Traceback", result.stderr)

    def test_check_given_a_folder_with_no_plan_file_names_the_expected_plan_files_and_fails(self):
        plan_folder = self.folder / "empty"
        plan_folder.mkdir()

        done = self.run_plan_check("check", str(plan_folder))

        self.assertEqual(done.returncode, 1)
        self.assertNotIn("Traceback", done.stderr)
        self.assertIn("spec.md, plan.md or *-05-plan.md", done.stdout)

    def test_owner_stays_user_for_a_ticket_with_no_queue_source(self):
        (self.folder / "00-ticket.md").write_text("# Lane\n\n## Done when\n\n- The user's words.\n")

        done = self.run_plan_check("owner", str(self.plan))

        self.assertEqual(json.loads(done.stdout)["owner"], "user")

    def test_owner_with_no_path_or_two_paths_prints_the_usage_and_fails(self):
        for args in (("owner",), ("owner", str(self.plan), str(self.plan))):
            with self.subTest(args):
                done = self.run_plan_check(*args)

                self.assertNotEqual(done.returncode, 0)
                self.assertIn("usage:", done.stderr)

    def test_owner_with_no_ticket_beside_the_plan_prints_user(self):
        done = self.run_plan_check("owner", str(self.plan))

        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(json.loads(done.stdout)["owner"], "user")

    def test_owner_prints_the_error_and_fails_when_several_tickets_sit_beside_the_plan(self):
        (self.folder / "A-00-ticket.md").write_text("# T-1\n")
        (self.folder / "B-00-ticket.md").write_text("# T-2\n")

        done = self.run_plan_check("owner", str(self.plan))

        self.assertEqual(done.returncode, 1)
        self.assertIn("B-00-ticket.md", done.stdout)

    def test_a_plan_with_an_entry_that_has_no_section_fails_the_check(self):
        done = self.run_plan_check("check", str(self.plan))

        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn(
            f"{self.plan}:4: missing-section: Phase 2 is in Phase Status but the plan has no '## Phase 2' section.",
            done.stdout,
        )

    def test_closing_phase_entries_with_no_section_fail_the_check(self):
        self.plan.write_text(
            "## Phase Status\n\n- [ ] Phase 1: Build\n- [ ] Phase 2: Verify pass\n"
            "- [ ] Phase 3: Close pass\n\n## Phase 1: Build\n\nbuild text\n"
        )

        done = self.run_plan_check("check", str(self.plan))

        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn(f"{self.plan}:4: missing-section: Phase 2 is in Phase Status", done.stdout)
        self.assertIn(f"{self.plan}:5: missing-section: Phase 3 is in Phase Status", done.stdout)


def phase_plan(first_mark, second_mark, first_items="- [ ] N/A — test", second_items="- [ ] N/A — test", extra=""):
    return (
        f"## Phase Status\n\n- [{first_mark}] Phase 1: First (risk: low)\n"
        f"- [{second_mark}] Phase 2: Second (risk: low)\n\n"
        f"## Phase 1: First\n\n#### Automated Verification:\n\n{first_items}\n\n"
        f"## Phase 2: Second\n\n#### Automated Verification:\n\n{second_items}\n{extra}"
    )


class SpecAcRowsTest(unittest.TestCase):
    STANDING = "Standing ruling by Pat at 2026-11-19: every criterion reword follows one rule covers: rewords"
    CRITERIA = "# Acceptance Criteria\n\n- **AC1** — The cache may reuse a stored value (Ticket #1, reworded)\n"

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)
        self.spec = self.folder / "spec.md"
        (self.folder / "00-ticket.md").write_text(
            "# T-1: Thing\n\nSource: https://example.com/T-1\n\n## Acceptance Criteria\n\n"
            "- The cache reuses the stored value\n"
        )
        (self.folder / "acceptance-criteria.md").write_text(self.CRITERIA)

    def spec_rows(self, standing_line):
        self.spec.write_text(f"# Plan\n\n## Plan Deviations\n\n{standing_line}\n")
        sys.path.insert(0, str(toolkit_paths.CODE_DIR))
        import plan_check

        return plan_check.spec_ac_rows(self.spec)

    def test_a_reworded_ticket_criterion_gives_no_row_under_a_standing_reword_ruling(self):
        self.assertEqual(self.spec_rows(self.STANDING), [])

    def test_the_same_reword_gives_a_drift_row_with_no_standing_ruling(self):
        self.assertEqual(len(self.spec_rows("- none")), 1)

    def test_a_bad_standing_line_gives_one_row_naming_the_plan_file_and_line(self):
        rows = self.spec_rows("Standing ruling by Pat at yesterday: x covers: rewords")

        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0].startswith(f"{self.spec}:5:"), rows[0])


class PlanCheckVerdictTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = pathlib.Path(folder.name).resolve()
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        (self.repo / "backend").mkdir()
        (self.repo / "CLAUDE.md").write_text("Quality check: `npm run lint && npx vitest run`\n")
        self.plan = self.repo / "spec.md"

    def check(self, text, cwd=None):
        self.plan.write_text(text)
        return subprocess.run(
            [sys.executable, str(PLAN_CHECK), "check", str(self.plan)],
            cwd=cwd or self.repo,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_a_clean_plan_with_any_heading_level_and_indented_notes_passes(self):
        done = self.check(
            "## Phase Status\n\n- [ ] Phase 1: A\n  - [ ] note under one\n- [ ] Phase 2: B\n"
            "- [ ] Phase 3.5: C\n\n"
            "## Phase 1: A\n\n#### Automated Verification:\n\n- [ ] N/A — test\n\n"
            "### Phase 2: B\n\n#### Automated Verification:\n\n- [ ] N/A — test\n\n"
            "#### Phase 3.5: C\n\n#### Automated Verification:\n\n- [ ] N/A — test\n"
        )

        self.assertEqual((0, ""), (done.returncode, done.stdout), done.stderr)

    def test_an_expected_red_line_that_holds_passes_also_from_a_repo_subfolder(self):
        text = phase_plan(" ", " ", first_items="Expected red: `npx vitest run` until Phase 2\n- [ ] N/A — test")

        for cwd in (self.repo, self.repo / "backend"):
            with self.subTest(cwd=cwd.name):
                done = self.check(text, cwd)

                self.assertEqual((0, ""), (done.returncode, done.stdout), done.stderr)

    def test_an_expected_red_line_that_does_not_hold_fails(self):
        line = "Expected red: `npx vitest run` until Phase 1"

        done = self.check(phase_plan(" ", " ", first_items=line))

        self.assertEqual(1, done.returncode, done.stdout)
        self.assertIn(": expected-red-not-later: ", done.stdout)

    def test_only_open_phases_have_their_verification_items_checked(self):
        bad_item = "- [ ] it works"
        clean_item = "- [ ] **Check**: lists - `ls -l`"

        closed_first = self.check(phase_plan("x", " ", bad_item, clean_item))
        open_first = self.check(phase_plan(" ", " ", bad_item, clean_item))

        self.assertEqual((0, ""), (closed_first.returncode, closed_first.stdout), closed_first.stderr)
        self.assertEqual(1, open_first.returncode)
        self.assertIn("Phase 1:", open_first.stdout)
        self.assertNotIn("Phase 2:", open_first.stdout)

    def test_a_closing_phase_reports_only_a_moving_base_diff(self):
        plan = (
            "## Phase Status\n\n- [ ] Phase 1: First (risk: low)\n"
            "- [ ] Phase 2: Refactor pass - /refactor cleanup sweep (risk: low)\n\n"
            "## Phase 1: First\n\n#### Automated Verification:\n\n- [ ] **Check**: lists - `ls -l`\n\n"
            "## Phase 2: Refactor pass\n\n"
        )
        prose_box = "- [ ] the sweep is done\n"
        moving_box = "- [ ] diff is read - `git diff main...HEAD`\n"

        prose_only = self.check(plan + prose_box)
        moving = self.check(plan + moving_box)

        self.assertEqual((0, ""), (prose_only.returncode, prose_only.stdout), prose_only.stderr)
        self.assertEqual(1, moving.returncode)
        self.assertIn("Phase 2:", moving.stdout)
        self.assertIn("moving branch name", moving.stdout)

    def test_a_verification_heading_in_other_words_becomes_a_failure_row(self):
        text = phase_plan(" ", " ").replace(
            "## Phase 1: First\n\n#### Automated Verification:",
            "## Phase 1: First\n\n#### Automated Tests Verification:",
            1,
        )

        done = self.check(text)

        self.assertEqual(1, done.returncode, done.stdout)
        self.assertIn(
            f"{self.plan}:8: Phase 1: heading `#### Automated Tests Verification:` is not a verification heading",
            done.stdout,
        )

    def test_an_open_phase_with_no_automated_verification_heading_fails_and_names_the_phase(self):
        text = (
            "## Phase Status\n\n- [ ] Phase 1: First (risk: low)\n\n"
            "## Phase 1: First\n\n#### Verification:\n\n- [ ] **Check**: lists - `ls -l`\n"
        )

        done = self.check(text)

        self.assertEqual(1, done.returncode, done.stdout)
        self.assertIn("Phase 1:", done.stdout)

    def test_items_under_a_verification_heading_of_any_level_are_checked(self):
        for level in range(1, 7):
            with self.subTest(level=level):
                text = phase_plan(" ", " ", first_items="- [ ] it works").replace(
                    "#### Automated", "#" * level + " Automated", 1
                )

                done = self.check(text)

                self.assertEqual(1, done.returncode, done.stdout)
                self.assertIn(f"{self.plan}:10: Phase 1: - [ ] it works", done.stdout)

    def test_a_manual_verification_section_that_does_not_parse_is_reported_with_its_line(self):
        text = phase_plan(
            " ",
            " ",
            extra="\n#### Manual Verification:\n\n"
            "- [ ] **Manual-verified** (agent-verified): hit /orders\n  ```\n  curl /orders\n  ```\n",
        )
        bad_line = text[: text.index("  ```")].count("\n") + 1

        done = self.check(text)

        self.assertEqual(1, done.returncode, done.stdout)
        self.assertIn(f"{self.plan}:{bad_line}:", done.stdout)


CLEAN_SPEC = (
    "## Phase Status\n\n- [ ] Phase 1: A\n\n## Phase 1: A\n\n#### Automated Verification:\n\n- [ ] N/A — test\n"
)


class DomainLanguageCheckTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = pathlib.Path(folder.name).resolve()
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        (self.repo / "docs").mkdir()
        self.glossary = self.repo / "docs" / "glossary.md"
        self.glossary.write_text("# Glossary\n")
        subprocess.run(["git", "-C", str(self.repo), "add", "docs/glossary.md"], check=True)
        self.spec = self.repo / "spec.md"

    def check(self, spec_text):
        self.spec.write_text(spec_text)
        return subprocess.run(
            [sys.executable, str(PLAN_CHECK), "check", str(self.spec)],
            cwd=self.repo,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_a_word_ruling_line_off_the_form_fails(self):
        spec_text = CLEAN_SPEC + "\n## Domain Language\n\nNone: no concept touched.\n"
        (self.repo / "03-decisions.md").write_text("- Word ruling: say delivery from now on\n")

        done = self.check(spec_text)

        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("03-decisions.md:1:", done.stdout)

    def test_a_spec_with_a_missing_or_empty_domain_language_section_fails_in_a_glossary_repo(self):
        empty_section = (
            CLEAN_SPEC
            + "\n## Domain Language\n\n"
            + "| Concept | Use | Retired | Output word | Contract-bound keys |\n"
            + "| --- | --- | --- | --- | --- |\n"
        )
        specs = {"no heading": CLEAN_SPEC, "empty section": empty_section}

        for label, spec in specs.items():
            with self.subTest(label):
                done = self.check(spec)

                self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
                self.assertIn("Domain Language", done.stdout)


CRITERIA_SPEC = (
    "## Phase Status\n\n- [ ] Phase 1: First (risk: low)\n\n"
    "## Phase 1: First\n\n#### Automated Verification:\n\n- [ ] N/A — test\n\n"
    "## Acceptance Criteria\n\nSee the criteria file.\n"
)
NUMBERED = "1. **AC1** — the first thing.\n2. **AC2** — the second thing.\n"
BULLETED = "- **AC1** — the first thing.\n- **AC2** — the second thing.\n"
SUFFIXED = "- **AC12** — base.\n- **AC12a** — first part.\n- **AC7b** — other.\n"
UNBOLDED = "1. AC1 — the first thing.\n"


class CriteriaGrammarTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)
        (self.folder / "spec.md").write_text(CRITERIA_SPEC)

    def final_check(self, criteria_text):
        (self.folder / plan_format.CRITERIA_FILE_NAME).write_text(criteria_text)
        return subprocess.run(
            [sys.executable, str(PLAN_CHECK), "check", "--final", str(self.folder / "spec.md")],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_plan_check_final_refuses_a_numbered_list(self):
        done = self.final_check(NUMBERED)

        self.assertEqual(done.returncode, 1)
        self.assertIn("acceptance-criteria.md:1:", done.stdout + done.stderr)

    def test_plan_check_final_refuses_a_list_that_holds_no_id(self):
        done = self.final_check(UNBOLDED)

        self.assertEqual(done.returncode, 1)
        self.assertIn("holds no", done.stdout + done.stderr)

    def test_plan_check_final_passes_a_bulleted_list(self):
        done = self.final_check(BULLETED)

        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIsNone(plan_format.criteria_file_failure(BULLETED))

    def test_a_letter_suffixed_id_passes_plan_check(self):
        done = self.final_check(SUFFIXED)

        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        ids = list(plan_format.criteria_by_id(SUFFIXED))
        self.assertEqual(sorted(ids, key=plan_format.criterion_id_order), [ids[2], ids[0], ids[1]])
        self.assertEqual(plan_format.criterion_ids_in("covers AC12a and ticket AC4"), ["AC12a"])
        self.assertEqual(plan_format.criteria_by_id(SUFFIXED)["AC12a"], "first part.")


class OrdinaryPlanOwnerTest(unittest.TestCase):
    def test_plan_check_owner_still_names_user_for_a_plan_beside_an_ordinary_ticket(self):
        folder_handle = tempfile.TemporaryDirectory()
        self.addCleanup(folder_handle.cleanup)
        folder = pathlib.Path(folder_handle.name)
        (folder / "00-ticket.md").write_text("# T\n\n## Acceptance\n\n- one\n")
        (folder / "spec.md").write_text("# Spec\n")

        done = subprocess.run(
            [sys.executable, str(PLAN_CHECK), "owner", str(folder / "spec.md")],
            capture_output=True,
            text=True,
            env={**os.environ},
        )

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(plan_format.CRITERIA_OWNER_USER, json.loads(done.stdout)["owner"])


if __name__ == "__main__":
    unittest.main()
