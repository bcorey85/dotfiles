import glob
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import fake_ledger
import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import plan_format
import script_utils
import verifier_rows

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
REAL_CLAUDE = REPO_ROOT / "claude" / ".claude"
REAL_HOME = pathlib.Path.home()
VERIFIER_ROWS_SCRIPT = toolkit_paths.LIB_DIR / "verifier_rows.py"
RESOLVER = pathlib.Path(
    os.environ.get("RESOLVE_TASK_DIR_SCRIPT") or REAL_CLAUDE / "scripts" / "tools" / "resolve-task-dir.sh"
)
FINDER = pathlib.Path(
    os.environ.get("LOG_REVIEW_FINDING_SCRIPT") or REAL_CLAUDE / "skills" / "review" / "log-review-finding"
)
ESCAPER = pathlib.Path(os.environ.get("LOG_ESCAPE_SCRIPT") or REAL_CLAUDE / "scripts" / "telemetry" / "log-escape")
REPO_NAMER = pathlib.Path(os.environ.get("REPO_NAME_SCRIPT") or REAL_CLAUDE / "scripts" / "tools" / "repo-name")

GIT_ENV = {
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null",
}

TICKET = """# LED-9: Thing

## Work

- do it

## Acceptance

- First thing works
- Second thing
  wraps onto a second line
  - nested detail is not its own criterion
- Third thing

---

## Technical Notes

- not a criterion
"""

SPEC = """# Plan

## Contracts

### Success Criteria

#### Manual Verification (human-only, Brandon):

- [ ] Brandon reads the contract

#### Manual Verification:

- [ ] agent can drive this
- [ ] **Manual-verified** (human-only): read the thing
"""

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

CRITERIA = """# Acceptance Criteria

- **AC1** — First thing works.
- **AC2** — Second thing.
- **AC3** — Third thing.

## Manual only

- **AC3** — needs a real machine.
"""

REQUIREMENTS_TICKET = """# LED-9: Thing

## Requirements

- Requirement alpha
- Requirement beta

## Acceptance Criteria

- Criterion gamma
"""

COMMENTED_TICKET = TICKET + """
## Comments

### Ann — 2026-11-01

Also: the export must keep the header row.

### Bo — 2026-11-02

Looks good.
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


def done_row(label, text="item", file="src/f.py"):
    return {"item": f"{label}: {text}", "verdict": "done", "file": file, "line": 1, "evidence": "e"}


class RowsBase(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.temp_root = pathlib.Path(temp_dir.name)
        (self.temp_root / "home" / ".claude").mkdir(parents=True)
        self.repo = self.temp_root / "myrepo"
        self.repo.mkdir()
        self.ledger_env = fake_ledger.install(self.temp_root)
        self.escapes_file = self.temp_root / "escapes.jsonl"
        self.env = {
            **os.environ, **GIT_ENV, **self.ledger_env, "HOME": str(self.temp_root / "home"),
            "CLAUDE_TOOLKIT_TELEMETRY": "1", "TOOLKIT_STATE_DIR": str(self.temp_root / "state"),
            "REVIEW_ESCAPES_FILE": str(self.escapes_file), "RESOLVE_TASK_DIR_SCRIPT": str(RESOLVER),
            "LOG_REVIEW_FINDING_SCRIPT": str(FINDER), "LOG_ESCAPE_SCRIPT": str(ESCAPER),
            "REPO_NAME_SCRIPT": str(REPO_NAMER)}
        patcher = mock.patch.dict(os.environ, self.env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.git("init", "-q", "-b", "master")
        self.write("README.md", "hello\n")
        self.commit_all("init")
        self.base = self.git("rev-parse", "HEAD").strip()
        self.git("checkout", "-q", "-b", "LED-9-thing")
        self.write("src/a.py", "print(1)\n" * 5)
        self.commit_all("work")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, env=self.env, check=True, capture_output=True,
                              text=True).stdout

    def commit_all(self, message="more"):
        self.git("add", ".")
        self.git("commit", "-q", "--allow-empty", "-m", message)

    def write(self, rel_path, body):
        target = self.repo / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body)
        return target

    def task_dir(self, name="LED-9-thing", ticket=TICKET, spec=SPEC, criteria=CRITERIA):
        if ticket is not None:
            self.write(f"docs/plans/{name}/00-ticket.md", ticket)
        if spec is not None:
            self.write(f"docs/plans/{name}/spec.md", spec)
        if criteria is not None:
            self.write(f"docs/plans/{name}/acceptance-criteria.md", criteria)
        self.commit_all("plan")

    def inputs(self, target="docs/plans/LED-9-thing"):
        return verifier_rows.resolve_inputs(self.repo, target)

    def ledger_rows(self, row_type):
        return fake_ledger.local_rows(self.ledger_env, row_type)

    def failing_write_logger(self, real_logger, failing_arg):
        """A logger that passes every `--check` and fails the write whose arguments hold `failing_arg`."""
        stub = self.temp_root / "failing-logger"
        stub.write_text('case "$*" in\n'
                        f'  *--check*) ;;\n  *"{failing_arg}"*) echo boom >&2; exit 1 ;;\nesac\n'
                        f'exec bash "{real_logger}" "$@"\n')
        return str(stub)

    def reply(self, rows):
        return {"rows": rows}

    def covering_rows(self, inputs, *extra):
        """A `done` row for each id and label of the inputs that `extra` leaves unnamed."""
        named = " ".join(row["item"] for row in extra)
        built = [*extra]
        for name in [*inputs.ids, *inputs.labels]:
            if not re.search(re.escape(name) + r"\b", named):
                built.append(done_row(name))
        return built


class ResolveInputsTest(RowsBase):
    def test_several_task_dirs_ask_which(self):
        self.task_dir("LED-9-one")
        self.task_dir("LED-9-two", ticket=TICKET + "\n")

        with self.assertRaises(verifier_rows.CriteriaError) as caught:
            verifier_rows.resolve_inputs(self.repo, "LED-9")

        self.assertIn("ask which", str(caught.exception))
        self.assertIn("LED-9-one", str(caught.exception))
        self.assertIn("LED-9-two", str(caught.exception))

    def test_no_plan_names_the_issue_and_the_jira_steps_for_the_ticket_file(self):
        with self.assertRaises(verifier_rows.CriteriaError) as caught:
            verifier_rows.resolve_inputs(self.repo, "LED-77")

        message = str(caught.exception)
        self.assertIn("queue_ticket.py", message)
        self.assertIn("<issue>...", message)
        self.assertIn("00-ticket.md", message)
        self.assertIn("jira-ticket.md", message)

    def test_ticket_labels_ids_and_ticket_lines_come_from_the_ticket_and_the_criteria_file(self):
        self.task_dir()

        found = self.inputs()

        self.assertEqual(found.labels, ["Ticket #1", "Ticket #2", "Ticket #3"])
        self.assertEqual(found.ids, ["AC1", "AC2", "AC3"])
        self.assertEqual(found.ticket_lines[1], "Ticket #2: Second thing wraps onto a second line nested detail "
                                                "is not its own criterion")
        self.assertEqual(found.plan_rel, "docs/plans/LED-9-thing/spec.md")
        self.assertEqual(found.manual_count, 3)

    def test_each_ticket_comment_is_a_label_after_the_ticket_criteria(self):
        self.task_dir(ticket=COMMENTED_TICKET, spec=None, criteria=None)

        found = self.inputs()

        self.assertEqual(found.labels, ["Ticket #1", "Ticket #2", "Ticket #3", "Comment #1", "Comment #2"])
        self.assertEqual(found.ticket_lines[3], "Comment #1: Ann — 2026-11-01 Also: the export must keep the "
                                                "header row.")

    def test_a_comment_section_that_says_none_adds_no_label(self):
        for suffix in ("\nComments: none\n", "\n**Comments:** none\n", "\n## Comments\n\nnone\n"):
            with self.subTest(suffix=suffix):
                self.task_dir(ticket=TICKET + suffix, spec=None, criteria=None)

                self.assertEqual(self.inputs().labels, ["Ticket #1", "Ticket #2", "Ticket #3"])

    def test_a_second_criteria_section_is_part_of_the_labels(self):
        self.task_dir(ticket=REQUIREMENTS_TICKET, spec=None, criteria=None)

        found = self.inputs()

        self.assertEqual(found.ticket_lines[2], "Ticket #3: Criterion gamma")

    def test_a_ticket_with_no_plan_resolves_with_no_plan(self):
        self.task_dir(spec=None, criteria=None)

        found = self.inputs()

        self.assertIsNone(found.plan)
        self.assertEqual(found.ids, [])
        self.assertEqual(found.plan_rel, "docs/plans/LED-9-thing/00-ticket.md")

    def test_text_before_the_first_comment_heading_stops_with_path_and_line(self):
        ticket = "# T\n\n## Acceptance\n\n- a\n\n## Comments\n\nstray words\n\n### Ann — 2026-11-01\n\nbody\n"
        self.task_dir(ticket=ticket, spec=None, criteria=None)

        with self.assertRaises(verifier_rows.CriteriaError) as caught:
            self.inputs()

        self.assertIn("00-ticket.md:9:", str(caught.exception))

    def test_a_ticket_with_no_criteria_heading_stops(self):
        self.task_dir(ticket="# LED-9: Thing\n\n## Work\n\n- do it\n", spec=None, criteria=None)

        with self.assertRaises(verifier_rows.CriteriaError):
            self.inputs()


class PlanOnlyTest(RowsBase):
    PLAN_REL = "docs/plans/x/plan.md"

    def plan_folder(self, criteria=CRITERIA):
        self.write(self.PLAN_REL, SPEC)
        if criteria is not None:
            self.write("docs/plans/x/acceptance-criteria.md", criteria)
        self.commit_all("plan folder")

    def assert_plan_only(self, found):
        self.assertEqual(found.mode, "plan-only")
        self.assertIsNone(found.ticket)
        self.assertEqual(found.labels, ["AC1", "AC2", "AC3"])
        self.assertEqual(len(found.ids), 3)
        self.assertEqual(found.owner["owner"], "plan")
        self.assertEqual(found.plan_rel, self.PLAN_REL)

    def test_the_plan_md_path_resolves_to_its_folder_with_no_ticket(self):
        self.plan_folder()

        self.assert_plan_only(self.inputs(self.PLAN_REL))

    def test_the_folder_resolves_with_no_ticket(self):
        self.plan_folder()

        self.assert_plan_only(self.inputs("docs/plans/x"))

    def test_a_folder_with_spec_and_plan_md_uses_plan_md(self):
        self.plan_folder()
        self.write("docs/plans/x/spec.md", SPEC)
        self.commit_all("spec too")

        self.assert_plan_only(self.inputs("docs/plans/x"))

    def test_a_ticket_beside_plan_md_makes_plan_md_the_plan(self):
        self.write("docs/plans/x/00-ticket.md", TICKET)
        self.plan_folder()

        found = self.inputs("docs/plans/x")

        self.assertEqual(found.plan_rel, self.PLAN_REL)
        self.assertEqual(found.labels[:3], ["Ticket #1", "Ticket #2", "Ticket #3"])

    def test_criteria_with_only_a_manual_only_section_stop(self):
        self.plan_folder(criteria="# Acceptance Criteria\n\n## Manual only\n\n- **AC1** — needs a real machine.\n")

        with self.assertRaises(verifier_rows.CriteriaError) as caught:
            self.inputs("docs/plans/x")

        self.assertIn("holds no criterion outside its manual-only section", str(caught.exception))

    def test_a_folder_with_no_criteria_file_names_what_is_missing(self):
        self.plan_folder(criteria=None)

        with self.assertRaises(verifier_rows.CriteriaError) as caught:
            self.inputs("docs/plans/x")

        self.assertIn("missing for a plan-only run", str(caught.exception))


class QueueTicketCriteriaTest(RowsBase):
    """The criteria reader on a plain ticket with no queue frontmatter."""

    def ticket_lines(self, done_when):
        self.task_dir(ticket=f"# T\n\n## Done when\n\n{done_when}", spec=None, criteria=None)
        return self.inputs().ticket_lines

    def test_a_bullet_wrapped_over_two_lines_is_one_criterion(self):
        self.assertEqual(["Ticket #1: First thing wraps here", "Ticket #2: Second"],
                         self.ticket_lines("- First thing\n  wraps here\n- Second\n"))

    def test_a_nested_bullet_folds_into_its_parent(self):
        self.assertEqual(["Ticket #1: First thing nested detail", "Ticket #2: Second"],
                         self.ticket_lines("- First thing\n  - nested detail\n- Second\n"))

    def test_the_next_heading_ends_the_done_when_section(self):
        self.assertEqual(["Ticket #1: First thing"],
                         self.ticket_lines("- First thing\n\n## Notes\n\n- not a criterion\n"))

    def test_one_prose_paragraph_is_one_criterion(self):
        self.assertEqual(["Ticket #1: The thing works end to end."], self.ticket_lines("The thing works end to end.\n"))

    def test_two_paragraphs_are_two_criteria(self):
        self.assertEqual(["Ticket #1: First thing wraps.", "Ticket #2: Second thing."],
                         self.ticket_lines("First thing\nwraps.\n\nSecond thing.\n"))

    def test_crlf_line_ends_read_the_same_criteria(self):
        self.assertEqual(["Ticket #1: First thing wraps.", "Ticket #2: Second thing."],
                         self.ticket_lines("First thing\nwraps.\n\nSecond thing.\n".replace("\n", "\r\n")))

    def test_crlf_line_ends_leave_no_carriage_return_on_bulleted_criteria(self):
        self.assertEqual(["Ticket #1: First thing", "Ticket #2: Second thing", "Ticket #3: Third thing"],
                         self.ticket_lines("- First thing\r\n- Second thing\r\n- Third thing\r\n"))

    def test_an_empty_done_when_does_not_pass_with_zero_criteria(self):
        self.task_dir(ticket="# T\n\n## Done when\n\n", spec=None, criteria=None)

        with self.assertRaises(verifier_rows.CriteriaError) as caught:
            self.inputs()

        self.assertIn("has no criteria", str(caught.exception))

    def test_prose_before_bullets_stops_naming_the_line(self):
        self.task_dir(ticket="# T\n\n## Done when\n\nLead-in sentence:\n\n- First thing\n", spec=None, criteria=None)

        with self.assertRaises(verifier_rows.CriteriaError) as caught:
            self.inputs()

        self.assertIn("00-ticket.md:5:", str(caught.exception))
        self.assertIn("prose in the criteria section is not a list item", str(caught.exception))

    def test_a_fenced_block_in_a_prose_done_when_stops(self):
        self.task_dir(ticket="# T\n\n## Done when\n\nProse.\n\n```\ncode\n```\n", spec=None, criteria=None)

        with self.assertRaises(verifier_rows.CriteriaError) as caught:
            self.inputs()

        self.assertIn("fenced block in a prose criteria section", str(caught.exception))

    def test_a_tilde_fenced_block_in_a_prose_done_when_stops(self):
        self.task_dir(ticket="# T\n\n## Done when\n\nProse.\n\n~~~\nfoo\n\nbar\n~~~\n", spec=None, criteria=None)

        with self.assertRaises(verifier_rows.CriteriaError) as caught:
            self.inputs()

        self.assertIn("fenced block in a prose criteria section", str(caught.exception))

    def test_the_first_heading_with_items_wins_when_the_earlier_one_is_empty(self):
        text = "# T\n\n## Done when\n\n\n## Acceptance Criteria\n\n- From acceptance\n"
        self.task_dir(ticket=text, spec=None, criteria=None)

        self.assertEqual(["Ticket #1: From acceptance"], self.inputs().ticket_lines)

    def test_the_heading_matches_in_any_case(self):
        for heading in ("## Done When", "## DONE WHEN", "### done when:"):
            with self.subTest(heading=heading):
                self.task_dir(ticket=f"# T\n\n{heading}\n\n- one\n- two\n- three\n", spec=None, criteria=None)

                self.assertEqual(3, len(self.inputs().ticket_lines))

    def test_a_paragraph_wrapped_over_three_lines_is_joined_by_one_space_per_line_break(self):
        self.assertEqual(["Ticket #1: The thing works   end to end."],
                         self.ticket_lines("The thing\nworks   end\n  to end.\n"))

    def test_prose_after_bullets_stops_naming_the_line(self):
        text = "# T\n\n## Done when\n\n- First thing\n\nA ruling narrowed this.\n"
        self.task_dir(ticket=text, spec=None, criteria=None)

        with self.assertRaises(verifier_rows.CriteriaError) as caught:
            self.inputs()

        self.assertIn("00-ticket.md:7:", str(caught.exception))
        self.assertIn("A ruling narrowed this.", str(caught.exception))

    def test_prose_under_acceptance_criteria_still_stops(self):
        self.task_dir(ticket="# T\n\n## Acceptance Criteria\n\nPlain prose.\n", spec=None, criteria=None)

        with self.assertRaises(verifier_rows.CriteriaError) as caught:
            self.inputs()

        self.assertIn("prose in the criteria section is not a list item", str(caught.exception))

    def test_acceptance_criteria_and_done_when_at_one_level_are_both_read(self):
        text = "# T\n\n## Done when\n\n- From done when\n\n## Acceptance Criteria\n\n- From acceptance\n"
        self.task_dir(ticket=text, spec=None, criteria=None)

        self.assertEqual(["Ticket #1: From done when", "Ticket #2: From acceptance"], self.inputs().ticket_lines)

    def test_a_done_when_with_no_frontmatter_is_owned_by_the_user(self):
        self.task_dir(ticket="# T\n\n## Done when\n\n- one\n", spec=None, criteria=None)

        self.assertEqual("user", self.inputs().owner["owner"])


class VerifierPromptTest(RowsBase):
    def test_the_run_rules_keep_the_default_tmpdir_and_name_the_output_dir(self):
        self.task_dir()
        found = self.inputs()

        prompt = verifier_rows.verifier_prompt(found, str(self.repo), "abc123", self.base)

        self.assertIn("keep the default TMPDIR", prompt)
        self.assertIn("never set TMPDIR", prompt)
        self.assertNotIn("Never write it to /tmp", prompt)
        output_dir = pathlib.Path(self.git("rev-parse", "--absolute-git-dir").strip()) / "verify-output"
        self.assertIn(str(output_dir), prompt)
        self.assertTrue(output_dir.is_dir())

    def test_the_prompt_lists_the_criteria_the_diff_scope_and_the_owner(self):
        self.task_dir(ticket=COMMENTED_TICKET)
        found = self.inputs()

        prompt = verifier_rows.verifier_prompt(found, str(self.repo), "abc123", self.base)

        self.assertIn(f"diff scope: base {self.base}", prompt)
        self.assertIn("Ticket #3: Third thing\nComment #1: Ann — 2026-11-01 Also: the export must keep the header "
                      "row.\nComment #2: Bo — 2026-11-02 Looks good.", prompt)
        self.assertIn(f"criteria owner: {found.owner['owner']}", prompt)

    def test_the_prompt_lists_the_criteria_file_ids_no_ticket_line_names(self):
        self.task_dir()
        found = self.inputs()
        found.labels.append("AC2")

        prompt = verifier_rows.verifier_prompt(found, str(self.repo), "abc123", self.base)

        self.assertIn(f"criteria file ids: AC1, AC3 ({found.criteria_path})", prompt)

    def test_the_output_dir_is_emptied_by_the_next_prompt(self):
        self.task_dir()
        found = self.inputs()
        verifier_rows.verifier_prompt(found, str(self.repo), "abc123", self.base)
        leftover = pathlib.Path(self.git("rev-parse", "--absolute-git-dir").strip()) / "verify-output" / "old.log"
        leftover.write_text("old")

        verifier_rows.verifier_prompt(found, str(self.repo), "abc123", self.base)

        self.assertFalse(leftover.exists())

    def test_the_gate_variables_the_plan_commands_start_with_reach_the_prompt(self):
        spec = SPEC + ("\n## Phase 1: Work\n\n#### Automated Verification:\n\n"
                       "- [ ] **Test-verified**: passes - `LEDGER_EDIT_WATCH_PY=/x/edit_watch.py cargo test`\n")
        self.task_dir(spec=spec)

        prompt = verifier_rows.verifier_prompt(self.inputs(), str(self.repo), "abc123", self.base)

        self.assertIn("LEDGER_EDIT_WATCH_PY=/x/edit_watch.py", prompt)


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

        logged = json.dumps(fake_ledger.local_rows(self.ledger_env))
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

        logged = fake_ledger.local_rows(self.ledger_env)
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

        graded, ungraded = fake_ledger.local_rows(self.ledger_env)[1:]
        self.assertEqual(("must-fix", "core:M4"), (graded["level"], graded["rule_id"]))
        self.assertNotIn("level", ungraded)
        self.assertNotIn("rule_id", ungraded)

    def test_a_graded_gap_sent_as_split_labels_logs_its_level_and_rule_id(self):
        self.log(self.built({**done_row("AC2"), "item": "AC2a: first half"},
                            {**done_row("AC2"), "item": "AC2b: second half", "verdict": "missing",
                             "file": "src/f2.py", "line": 2, "level": "must-fix", "rule_id": "core:M4"}))

        (finding,) = fake_ledger.local_rows(self.ledger_env)[1:]
        self.assertEqual(("must-fix", "core:M4"), (finding.get("level"), finding.get("rule_id")))

    def test_a_clean_run_logs_a_pass_row_and_no_finding(self):
        self.log(self.built())

        logged = fake_ledger.local_rows(self.ledger_env)
        self.assertEqual(1, len(logged))
        self.assertEqual("PASS", logged[0]["result"])
        self.assertEqual(0, logged[0]["n_findings"])

    def test_a_not_applicable_run_logs_a_run_row_with_no_result(self):
        self.log([], verifier_rows.RESULT_NA)

        logged = fake_ledger.local_rows(self.ledger_env)
        self.assertEqual(1, len(logged))
        self.assertNotIn("result", logged[0])

    def test_a_gap_without_a_file_logs_the_repo_relative_plan_path(self):
        self.log(self.built({"item": "AC1: x", "verdict": "missing", "evidence": "e"}))

        self.assertEqual("docs/plans/LED-9-thing/spec.md", fake_ledger.local_rows(self.ledger_env)[1]["file"])

    def test_a_multiline_item_with_quotes_logs_as_one_finding(self):
        self.log(self.built({"item": "AC1: first\nsecond \"quoted\"", "verdict": "missing", "file": "src/a.py",
                             "line": 1, "evidence": "e"}))

        self.assertEqual(2, len(fake_ledger.local_rows(self.ledger_env)))

    def test_a_row_the_logger_refuses_in_the_check_pass_writes_nothing(self):
        rows = self.built({**done_row("AC1"), "verdict": "missing", "file": "src/a.py", "line": 1})
        rows[0]["line"] = "not-a-line"

        with self.assertRaises(verifier_rows.CriteriaError) as caught:
            self.log(rows)

        self.assertIn("nothing was written", str(caught.exception))
        self.assertEqual([], fake_ledger.local_rows(self.ledger_env))

    def test_a_logger_failing_mid_run_names_the_rows_not_logged_and_keeps_what_was_written(self):
        rows = self.built({"item": "AC1: first", "verdict": "missing", "evidence": "e"},
                          {"item": "AC2: second", "verdict": "missing", "evidence": "e"})
        os.environ["LOG_REVIEW_FINDING_SCRIPT"] = self.failing_write_logger(FINDER, "desc=AC2")

        with self.assertRaises(verifier_rows.CriteriaError) as caught:
            self.log(rows)

        self.assertIn("NOT logged: plan-drift finding: AC2: second", str(caught.exception))
        self.assertNotIn("NOT logged: plan-verifier run row", str(caught.exception))
        logged = fake_ledger.local_rows(self.ledger_env)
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
        return fake_ledger.recorded_rows(self.ledger_env, "review_escape")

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


class RealPlansTest(unittest.TestCase):
    """Real task dirs under ~/dev/*/docs/{plans,eng-specs}/ with a criteria file, spec.md or *-05-plan.md:
    the criteria parse, and no id is silently dropped."""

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
