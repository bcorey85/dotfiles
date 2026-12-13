import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
REAL_CLAUDE = pathlib.Path(os.environ.get("CODE_STEP_REAL_CLAUDE") or REPO_ROOT / "claude" / ".claude")
PACKET = pathlib.Path(os.environ.get("CODER_PACKET_SCRIPT") or REAL_CLAUDE / "scripts" / "code" / "coder_packet.py")

WHOLE_ID = "6"
DOTTED_ID = "6.1"
PLAN_WITH_A_DOTTED_PHASE_FIRST = f"""# Plan

## Phase Status

- [ ] Phase {DOTTED_ID}: Dotted
- [ ] Phase {WHOLE_ID}: Whole

## Phase {DOTTED_ID}: Dotted

dotted body

## Phase {WHOLE_ID}: Whole

whole body
"""
GATED_PLAN = PLAN_WITH_A_DOTTED_PHASE_FIRST.replace(
    f"- [ ] Phase {WHOLE_ID}: Whole\n", f"- [ ] Phase {WHOLE_ID}: Whole — gate: LED-5 merged\n", 1
)


class CoderPacketTest(unittest.TestCase):
    def setUp(self):
        temp_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temp_directory.cleanup)
        self.repo = pathlib.Path(temp_directory.name)
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True, capture_output=True)
        self.env = dict(os.environ, HOME=str(self.repo))

    def packet(self, plan_text, phase_number, *flag_words):
        (self.repo / "plan.md").write_text(plan_text)
        return subprocess.run(
            [sys.executable, str(PACKET), str(self.repo / "plan.md"), phase_number, *flag_words],
            cwd=self.repo,
            env=self.env,
            capture_output=True,
            text=True,
            timeout=60,
        )

    def test_uncited_phase_gets_the_agreed_terms_without_the_rest_of_the_decision_log(self):
        (self.repo / "03-decisions.md").write_text(
            "Keep the old layout.\nWord ruling by user at 2026-12-10: use `draftId`\n"
            "```\nWord ruling by example at 2026-12-10: use `sampleId`\n```\n"
        )
        plan = (
            "## Domain Language\n\n| Concept | Use | Retired | Output word | Contract-bound keys |\n"
            "| --- | --- | --- | --- | --- |\n| Unpublished post | draft | | Draft | post_id |\n\n"
            + PLAN_WITH_A_DOTTED_PHASE_FIRST
            + "\n## Plan Deviations\n"
            "- Word ruling by user at 2026-12-12: use `Publish`, not `Send` in output\n"
        )

        result = self.packet(plan, WHOLE_ID)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("| Unpublished post | draft | | Draft | post_id |", result.stdout)
        self.assertIn("use `draftId`", result.stdout)
        self.assertIn("use `Publish`, not `Send` in output", result.stdout)
        self.assertNotIn("sampleId", result.stdout)
        self.assertNotIn("Keep the old layout", result.stdout)

    def test_gate_evidence_opens_the_packet_with_the_release_as_the_caller_gave_it(self):
        evidence = "the user, 2026-10-31: go ahead with phase 6"

        result = self.packet(GATED_PLAN, WHOLE_ID, "--gate-evidence", evidence)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue(result.stdout.startswith(f"Gate evidence, as the caller gave it: {evidence}\n"))
        self.assertIn("do not ask for the release again", result.stdout)
        self.assertIn(f"Packet for Phase {WHOLE_ID}.", result.stdout)

    def test_help_prints_usage_and_exits_0(self):
        for flag in ("--help", "-h"):
            with self.subTest(flag=flag):
                result = subprocess.run(
                    [sys.executable, str(PACKET), flag],
                    cwd=self.repo,
                    env=self.env,
                    capture_output=True,
                    text=True,
                    timeout=60,
                )

                self.assertEqual(0, result.returncode, result.stderr)
                self.assertIn("usage: coder_packet.py", result.stdout)

    def test_a_packet_with_no_gate_evidence_names_no_gate(self):
        result = self.packet(PLAN_WITH_A_DOTTED_PHASE_FIRST, WHOLE_ID)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertNotIn("Gate evidence", result.stdout)

    def test_a_blank_gate_evidence_is_refused(self):
        result = self.packet(GATED_PLAN, WHOLE_ID, "--gate-evidence", " ")

        self.assertNotEqual(0, result.returncode)
        self.assertIn("usage: coder_packet.py", result.stderr)

    def test_the_placeholder_text_is_refused_as_gate_evidence(self):
        placeholder = "<who>, <when>: <what was released, in your own words>"
        result = self.packet(GATED_PLAN, WHOLE_ID, "--gate-evidence", placeholder)

        self.assertNotEqual(0, result.returncode)
        self.assertIn("usage: coder_packet.py", result.stderr)

    def test_gate_evidence_is_refused_for_a_phase_with_no_gate_clause(self):
        result = self.packet(GATED_PLAN, DOTTED_ID, "--gate-evidence", "the user, today: go")

        self.assertNotEqual(0, result.returncode)
        self.assertIn("usage: coder_packet.py", result.stderr)
        self.assertIn("no `— gate:` clause", result.stderr)
        self.assertEqual("", result.stdout)

    def test_gate_evidence_is_refused_for_a_closing_phase(self):
        plan_with_a_gated_closing_phase = GATED_PLAN.replace(
            "Whole — gate: LED-5 merged", "Refactor pass — gate: LED-5 merged"
        )

        result = self.packet(plan_with_a_gated_closing_phase, WHOLE_ID, "--gate-evidence", "the user, today: go")

        self.assertNotEqual(0, result.returncode)
        self.assertIn("closing phase", result.stderr)

    def test_a_phase_reads_its_own_section_when_a_dotted_phase_of_the_same_prefix_comes_first(self):
        result = self.packet(PLAN_WITH_A_DOTTED_PHASE_FIRST, WHOLE_ID)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn(f"plan.md lines 12-14 (Phase {WHOLE_ID})", result.stdout)

    def test_the_dotted_phase_reads_its_own_section(self):
        result = self.packet(PLAN_WITH_A_DOTTED_PHASE_FIRST, DOTTED_ID)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn(f"plan.md lines 8-11 (Phase {DOTTED_ID})", result.stdout)

    def test_a_phase_is_not_found_when_the_plan_has_only_its_dotted_phase(self):
        plan_with_only_the_dotted_phase = PLAN_WITH_A_DOTTED_PHASE_FIRST.split(f"## Phase {WHOLE_ID}: Whole")[0]

        result = self.packet(plan_with_only_the_dotted_phase, WHOLE_ID)

        self.assertNotEqual(0, result.returncode)
        self.assertIn(f"no Phase {WHOLE_ID} heading in the plan", result.stderr)

    def test_an_import_resolves_to_the_typescript_file_when_a_javascript_file_shares_its_stem(self):
        (self.repo / "src" / "orders").mkdir(parents=True)
        (self.repo / "src" / "lib").mkdir()
        (self.repo / "src" / "orders" / "list.service.ts").write_text('import { money } from "../lib/format";\n')
        (self.repo / "src" / "lib" / "format.mts").write_text("export const money = 1;\n")
        (self.repo / "src" / "lib" / "format.js").write_text("export const money = 1;\n")
        plan_naming_a_new_service = PLAN_WITH_A_DOTTED_PHASE_FIRST.replace(
            "whole body", "Create `src/orders/new.service.ts`."
        )

        result = self.packet(plan_naming_a_new_service, WHOLE_ID)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("- src/lib/format.mts", result.stdout)
        self.assertNotIn("- src/lib/format.js", result.stdout)

    def test_a_helper_folder_keeps_a_support_file_and_leaves_out_a_file_that_runs_alone(self):
        (self.repo / "src" / "orders").mkdir(parents=True)
        (self.repo / "tests" / "fixtures").mkdir(parents=True)
        service_source = 'import { order } from "../../tests/fixtures/order";\n'
        (self.repo / "src" / "orders" / "list.service.ts").write_text(service_source)
        (self.repo / "tests" / "fixtures" / "order.ts").write_text("export const order = 1;\n")
        (self.repo / "tests" / "fixtures" / "tests.py").write_text("pass\n")
        (self.repo / "tests" / "fixtures" / "test_helpers.ts").write_text("export const helper = 1;\n")
        (self.repo / "tests" / "fixtures" / "test_data.json").write_text("{}\n")
        (self.repo / "tests" / "fixtures" / "Orders.Test.ts").write_text("export {};\n")
        plan_naming_a_new_service = PLAN_WITH_A_DOTTED_PHASE_FIRST.replace(
            "whole body", "Create `src/orders/new.service.ts`."
        )

        result = self.packet(plan_naming_a_new_service, WHOLE_ID)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("- tests/fixtures/test_helpers.ts", result.stdout)
        self.assertIn("- tests/fixtures/test_data.json", result.stdout)
        self.assertNotIn("tests/fixtures/tests.py", result.stdout)
        self.assertNotIn("tests/fixtures/Orders.Test.ts", result.stdout)

    def test_a_phase_that_says_same_as_an_earlier_phase_gets_that_phases_lines(self):
        plan_with_a_reused_phase = PLAN_WITH_A_DOTTED_PHASE_FIRST.replace(
            "whole body", f"Mutants: same as Phase {DOTTED_ID}."
        )

        result = self.packet(plan_with_a_reused_phase, WHOLE_ID)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn(f"plan.md lines 8-11 (Phase {DOTTED_ID}, cited by Phase {WHOLE_ID})", result.stdout)

    def test_a_phase_gets_the_lines_of_a_phase_that_its_cited_phase_cites(self):
        plan_with_a_chain = "\n".join(
            [
                "# Plan",
                "",
                "## Phase 2: Base",
                "",
                "base body",
                "",
                "## Phase 3: Middle",
                "",
                "same as Phase 2.",
                "",
                "## Phase 4: Last",
                "",
                "same as Phase 3.",
                "",
            ]
        )

        result = self.packet(plan_with_a_chain, "4")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("(Phase 3, cited by Phase 4)", result.stdout)
        self.assertIn("(Phase 2, cited by Phase 4)", result.stdout)

    def test_two_phases_that_cite_each_other_are_each_included_once(self):
        plan_with_a_cycle = "\n".join(
            [
                "# Plan",
                "",
                "## Phase 3: First",
                "",
                "same as Phase 4.",
                "",
                "## Phase 4: Second",
                "",
                "same as Phase 3.",
                "",
            ]
        )

        result = self.packet(plan_with_a_cycle, "3")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(1, result.stdout.count("(Phase 4, cited by Phase 3)"))
        self.assertNotIn("(Phase 3, cited by Phase 3)", result.stdout)

    def test_a_citation_of_a_missing_phase_or_of_itself_is_skipped(self):
        plan_with_odd_citations = "\n".join(
            [
                "# Plan",
                "",
                "## Phase 2: Base",
                "",
                "base body",
                "",
                "## Phase 3: Last",
                "",
                "same as Phase 9. Also same as Phase 3.",
                "",
            ]
        )

        result = self.packet(plan_with_odd_citations, "3")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertNotIn("cited by Phase 3", result.stdout)

    def test_the_packet_names_a_level_3_test_strategy_with_its_sub_heading(self):
        plan_with_a_level_3_strategy = "\n".join(
            [
                "# Plan",
                "",
                "## Phase 1: x",
                "",
                "body",
                "",
                "### Test Strategy",
                "",
                "Cover it.",
                "#### Sub",
                "more",
                "### Next",
                "out",
                "",
            ]
        )

        result = self.packet(plan_with_a_level_3_strategy, "1")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("plan.md lines 7-11 (Testing Strategy)", result.stdout)

    def test_the_packet_ends_a_test_strategy_at_a_rule(self):
        plan_with_a_ruled_strategy = "\n".join(
            [
                "# Plan",
                "",
                "## Phase 1: x",
                "",
                "body",
                "",
                "## Test Strategy",
                "",
                "### Sub",
                "sub body",
                "---",
                "after",
                "",
            ]
        )

        result = self.packet(plan_with_a_ruled_strategy, "1")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("plan.md lines 7-10 (Testing Strategy)", result.stdout)

    def test_a_plan_outside_any_git_repository_stops_with_a_message(self):
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        plan = pathlib.Path(outside.name) / "plan.md"
        plan.write_text(PLAN_WITH_A_DOTTED_PHASE_FIRST)

        result = subprocess.run(
            [sys.executable, str(PACKET), str(plan), WHOLE_ID],
            cwd=outside.name,
            env=self.env,
            capture_output=True,
            text=True,
        )

        self.assertNotEqual(0, result.returncode)
        self.assertIn("is not inside a git repository", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_a_plan_under_git_dir_claude_plans_works_in_a_plain_repo_and_a_linked_worktree(self):
        plain_plan_dir = self.repo / ".git" / "claude-plans" / "feat"
        plain_plan_dir.mkdir(parents=True)
        plain_plan = plain_plan_dir / "plan.md"
        plain_plan.write_text(PLAN_WITH_A_DOTTED_PHASE_FIRST)
        (plain_plan_dir / "acceptance-criteria.md").write_text("- [ ] AC1\n")

        plain_result = subprocess.run(
            [sys.executable, str(PACKET), str(plain_plan), WHOLE_ID],
            cwd=self.repo,
            env=self.env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(0, plain_result.returncode, plain_result.stderr)
        self.assertIn(f"Packet for Phase {WHOLE_ID}. Paths are relative to {self.repo.resolve()}.", plain_result.stdout)
        self.assertIn(".git/claude-plans/feat/plan.md lines 12-14 (Phase 6)", plain_result.stdout)
        self.assertIn(".git/claude-plans/feat/acceptance-criteria.md (the requirements list)", plain_result.stdout)

        (self.repo / "README.md").write_text("hi\n")
        git_env = dict(
            self.env, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t"
        )
        subprocess.run(["git", "add", "README.md"], cwd=self.repo, env=git_env, check=True, capture_output=True)
        subprocess.run(
            ["git", "commit", "-q", "-m", "init"], cwd=self.repo, env=git_env, check=True, capture_output=True
        )
        wt_parent = tempfile.TemporaryDirectory()
        self.addCleanup(wt_parent.cleanup)
        wt_dir = pathlib.Path(wt_parent.name) / "linked"
        subprocess.run(
            ["git", "worktree", "add", "-q", "-b", "wt-branch", str(wt_dir)],
            cwd=self.repo,
            env=git_env,
            check=True,
            capture_output=True,
        )
        wt_git_dir = pathlib.Path(
            subprocess.run(
                ["git", "rev-parse", "--path-format=absolute", "--git-dir"],
                cwd=wt_dir,
                env=git_env,
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
        )
        wt_plan_dir = wt_git_dir / "claude-plans" / "wt-feat"
        wt_plan_dir.mkdir(parents=True)
        wt_plan = wt_plan_dir / "plan.md"
        wt_plan.write_text(PLAN_WITH_A_DOTTED_PHASE_FIRST)
        (wt_plan_dir / "acceptance-criteria.md").write_text("- [ ] AC1\n")

        wt_result = subprocess.run(
            [sys.executable, str(PACKET), str(wt_plan), WHOLE_ID],
            cwd=wt_dir,
            env=self.env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(0, wt_result.returncode, wt_result.stderr)
        self.assertIn(f"Packet for Phase {WHOLE_ID}. Paths are relative to {wt_dir.resolve()}.", wt_result.stdout)
        self.assertIn(f"{wt_plan.resolve()} lines 12-14 (Phase 6)", wt_result.stdout)
        self.assertIn(f"{(wt_plan_dir / 'acceptance-criteria.md').resolve()} (the requirements list)", wt_result.stdout)


if __name__ == "__main__":
    unittest.main()
