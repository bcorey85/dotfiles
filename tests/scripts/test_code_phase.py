"""Walks of code_phase.py: the verbs the /code fork runs, with stub step scripts and a stub review driver."""

import contextlib
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import toolkit_paths

sys.path[:0] = [str(toolkit_paths.LIB_DIR), str(toolkit_paths.CODE_DIR)]
import code_phase  # noqa: E402
import code_wait  # noqa: E402
import plan_format  # noqa: E402
import review_loop_plan  # noqa: E402
import script_core  # noqa: E402

REAL_AGENT_REPORT = code_wait.agent_report
AGENT_ID = "a1817e9d1060d81ea"
BASE = "abc123"
DONE = {"action": "done", "credit": code_phase.CREDIT_RECORDED}
ASK = {"action": "ask", "asks": [{"id": "f1", "file": "x.py", "line": 3, "title": "pick one"}]}
# A review_driver.py stand-in: records its flags and prints the result file beside it.
STUB_DRIVER = """import json, pathlib, sys
here = pathlib.Path(__file__).parent
state_file = pathlib.Path(sys.argv[sys.argv.index("--state") + 1])
(state_file.parent / "pid").write_text("0")
with open(here / "starts", "a") as starts:
    starts.write(json.dumps(sys.argv[1:]) + "\\n")
results = json.loads((here / "results").read_text())
print(json.dumps(results.pop(0)))
(here / "results").write_text(json.dumps(results))
"""


class CodePhaseTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name).resolve()
        self.repo = self.root / "repo"
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        self.plan = self.root / "spec.md"
        driver = self.root / "review_driver.py"
        driver.write_text(STUB_DRIVER)
        self.step_calls = []
        self.step_args = {}
        self.step_codes = {}
        previous_folder = os.getcwd()
        os.chdir(self.repo)
        self.addCleanup(os.chdir, previous_folder)
        report = code_wait.AgentReport(["The coder's report."], code_wait.IMPACT_RECORDS)
        self.agent_report = self.patch(code_wait, "agent_report", mock.Mock(return_value=report))
        self.patch(code_phase, "run_script", self.run_step)
        self.patch(code_wait, "REVIEW_DRIVER", driver)
        self.patch(code_wait, "POLL_SECONDS", 0.05)

    def patch(self, target, name, value):
        patcher = mock.patch.object(target, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)
        return value

    def run_step(self, name, args, repo):
        step = f"{name} {args[0]}" if name in ("coder_gate.py", "plan_edit.py") else name
        self.step_calls.append(step)
        self.step_args[step] = list(args)
        outputs = {"phase_start.py": f"{BASE}\n", "gate_commands.py": "pytest x\n", "coder_packet.py": "packet\n"}
        return script_core.ProcessResult(self.step_codes.get(step, 0), outputs.get(name, ""), "")

    def code_phase(self, *words):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code_phase.main(["code_phase.py", *words])
        return output.getvalue()

    def start(self):
        return self.code_phase("start", str(self.plan), "2")

    def review_results(self, *results):
        (self.root / "results").write_text(json.dumps(results))

    def driver_starts(self):
        starts = self.root / "starts"
        if not starts.exists():
            return []
        return [json.loads(line) for line in starts.read_text().splitlines()]

    def test_a_clean_phase_reviews_with_the_phase_s_flags_and_ticks(self):
        self.review_results(DONE)
        self.start()

        output = self.code_phase("after-coder", AGENT_ID)

        self.assertIn("TICKED: Phase 2", output)
        self.assertIn(code_phase.REVIEW_RUNS_LINE, output)
        self.assertIn("plan_edit.py tick", self.step_calls)
        flags = self.driver_starts()[0]
        for name, value in (("--base", BASE), ("--plan", str(self.plan)), ("--phase", "2"), ("--lane", "eng-spec")):
            self.assertEqual(value, flags[flags.index(name) + 1])

    def test_a_settled_question_that_needs_an_edit_sends_the_coder_back_before_the_review(self):
        question = "Should the screen read the total from the response?"
        report_text = f'Done.\nOPEN QUESTIONS: ["{question}"]'
        self.agent_report.return_value = code_wait.AgentReport([report_text], code_wait.IMPACT_RECORDS, report_text)
        ruling = {
            "question": question,
            "ruling": "settled",
            "answer": "Yes: the response carries it.",
            "source": "api/report.py:4",
            "needs_edit": True,
        }
        rule = self.patch(code_phase, "rule_questions", mock.Mock(return_value=[ruling]))
        self.review_results(DONE)
        self.start()

        first = self.code_phase("after-coder", AGENT_ID)

        self.assertIn("CODER ASKS SETTLED", first)
        self.assertIn("NEXT: SendMessage", first)
        self.assertEqual([], self.driver_starts())
        self.assertEqual(1, self.agent_report.call_count)
        edit_report = code_wait.AgentReport([report_text], code_wait.IMPACT_RECORDS, report_text)

        def edit_report_after_wait(*args, **kwargs):
            self.step_calls.append("coder report read")
            return edit_report

        self.agent_report.side_effect = edit_report_after_wait

        second = self.code_phase("after-coder", AGENT_ID)

        self.assertEqual(1, rule.call_count)
        self.assertEqual(2, self.agent_report.call_count)
        self.assertLess(self.step_calls.index("coder report read"), self.step_calls.index("coder_gate.py finish"))
        self.assertIn("TICKED: Phase 2", second)

    def coder_asks(self, *questions):
        report_text = f"Done.\nOPEN QUESTIONS: {json.dumps(questions)}"
        report = code_wait.AgentReport([report_text], code_wait.IMPACT_RECORDS, report_text)
        self.agent_report.return_value = report

    def ruler(self, **behavior):
        """Stub the harness call under the real rule_questions."""
        return self.patch(code_phase.harness_call, "invoke_harness", mock.Mock(**behavior))

    def test_the_ruler_runs_on_a_named_model_with_a_timeout_of_its_own(self):
        self.coder_asks("one?")
        invoke = self.ruler(return_value={"rulings": []})
        self.review_results(DONE)
        self.start()

        self.code_phase("after-coder", AGENT_ID)

        self.assertTrue(invoke.call_args.kwargs["model"])
        self.assertEqual(code_phase.RULER_TIMEOUT_SECONDS, invoke.call_args.kwargs["timeout"])

    def test_a_failed_ruler_call_is_retried_and_the_second_failure_leaves_the_questions_to_the_user(self):
        failures = {
            "harness error": (RuntimeError("claude failed\nstderr line"), "stderr line"),
            "timeout": (subprocess.TimeoutExpired(["claude"], 60), "timed out"),
        }
        for label, (error, reason) in failures.items():
            with self.subTest(label):
                self.coder_asks(f"first {label}?", f"second {label}?")
                invoke = self.ruler(side_effect=error)
                self.review_results(DONE)
                self.start()

                first = self.code_phase("after-coder", AGENT_ID)

                self.assertTrue(first.rstrip().splitlines()[-1].startswith("NEXT: run"))
                self.assertNotIn("CODER ASKS FOR THE USER:", first)
                self.assertNotIn("TICKED:", first)
                second = self.code_phase("after-coder", AGENT_ID)

                self.assertEqual(2, invoke.call_count)
                for_user = second.partition("CODER ASKS FOR THE USER:")[2]
                self.assertIn(f"- first {label}? (", for_user)
                self.assertIn(f"- second {label}? (", for_user)
                self.assertIn(reason, for_user)
                fallback_line = next(line for line in for_user.splitlines() if f"- first {label}?" in line)
                self.assertIn(reason, fallback_line)
                self.assertIn("TICKED:", second)

    def test_each_ruling_stays_with_its_question_and_an_unruled_one_goes_to_the_user(self):
        self.coder_asks("one?", "two?", "three?")
        rulings = [
            {"number": 2, "ruling": "user", "answer": "a tradeoff", "source": "b.py:2", "needs_edit": True},
            {"number": 1, "ruling": "settled", "answer": "yes", "source": "a.py:1", "needs_edit": False},
        ]
        self.ruler(return_value={"rulings": rulings})
        self.review_results(DONE)
        self.start()

        output = self.code_phase("after-coder", AGENT_ID)

        settled, _, for_user = output.partition("CODER ASKS FOR THE USER:")
        self.assertIn("- one? — yes (a.py:1)", settled)
        self.assertIn("- two? (a tradeoff)", for_user)
        self.assertIn("- three? (", for_user)
        self.assertNotIn("NEXT: SendMessage", output)
        self.assertIn("coder_gate.py finish", self.step_calls)
        self.assertIn("TICKED:", output)

    def test_a_later_coder_s_repeat_of_a_question_is_ruled_again(self):
        self.coder_asks("one?")
        invoke = self.ruler(return_value={"rulings": []})
        self.review_results(DONE, DONE)
        self.start()
        self.code_phase("after-coder", AGENT_ID)
        self.start()

        output = self.code_phase("after-coder", "a2928fae2171e92fb")

        self.assertEqual(2, invoke.call_count)
        self.assertIn("- one?", output)

    def test_a_question_with_too_little_time_left_is_ruled_by_the_next_call(self):
        self.coder_asks("one?")
        invoke = self.ruler(return_value={"rulings": []})
        self.review_results(DONE)
        self.start()

        with mock.patch.object(code_wait, "WAIT_SECONDS", 30):
            first = self.code_phase("after-coder", AGENT_ID)

        self.assertIn("NEXT: run", first)
        invoke.assert_not_called()

        second = self.code_phase("after-coder", AGENT_ID)

        invoke.assert_called_once()
        self.assertIn("- one?", second)

    def test_a_failed_gate_set_stops_the_start(self):
        self.step_codes["coder_gate.py set"] = 1

        output = self.start()

        self.assertIn("STOP:", output)
        self.assertNotIn("NEXT:", output)

    def test_a_failed_coder_gate_starts_no_review(self):
        self.step_codes["coder_gate.py finish"] = 1
        self.start()

        output = self.code_phase("after-coder", AGENT_ID)

        self.assertIn("NEXT: SendMessage", output)
        self.assertNotIn(code_phase.REVIEW_RUNS_LINE, output)
        self.assertEqual([], self.driver_starts())

        self.step_codes.clear()
        self.step_calls.clear()
        self.review_results(DONE)
        self.code_phase("after-coder", AGENT_ID)

        self.assertEqual(2, self.agent_report.call_count)
        self.assertIn("coder_gate.py finish", self.step_calls)

    def test_new_flags_after_the_coder_stage_are_refused(self):
        self.review_results(ASK)
        self.start()
        self.code_phase("after-coder", AGENT_ID)
        errors = io.StringIO()

        with contextlib.redirect_stderr(errors):
            self.code_phase("after-coder", AGENT_ID, "--", "--resume")

        self.assertIn("after-coder - -- --resume", errors.getvalue())
        self.assertEqual(1, self.agent_report.call_count)

    def real_coder_report(self, *records):
        """Run the real coder wait on a coder transcript that holds these records."""
        transcript = self.root / "agent.jsonl"
        transcript.write_text("".join(json.dumps(record) + "\n" for record in records))
        transcript.with_suffix(".meta.json").write_text(json.dumps({"agentType": "coder"}))
        self.patch(code_wait, "agent_report", REAL_AGENT_REPORT)
        self.patch(code_wait, "new_finished_transcript", lambda agent_id, printed: transcript)
        self.patch(code_wait, "AGENT_REPORTS_DIR", self.root / "agent-reports")
        self.patch(code_wait, "SETTLE_SECONDS", 0)

    def test_a_question_in_the_coder_s_transcript_reaches_the_user(self):
        text = 'Done.\nOPEN QUESTIONS: ["one?"]\nPLAN-IMPACT: none'
        content = [{"type": "text", "text": text}]
        self.real_coder_report({"type": "assistant", "message": {"content": content}})
        self.ruler(return_value={"rulings": []})
        self.review_results(DONE)
        self.start()

        output = self.code_phase("after-coder", AGENT_ID)

        self.assertIn("- one?", output.partition("CODER ASKS FOR THE USER:")[2])

    def test_a_refused_plan_impact_names_after_coder_and_starts_no_review(self):
        content = [{"type": "text", "text": "Done.\nPLAN-IMPACT: yes"}]
        self.real_coder_report({"type": "assistant", "message": {"content": content}})
        self.start()

        output = self.code_phase("after-coder", AGENT_ID)

        self.assertIn(code_wait.PLAN_IMPACT_REFUSED, output)
        self.assertIn(f"after-coder {AGENT_ID}", output)
        self.assertNotIn("code_wait.py agent", output)
        self.assertEqual([], self.driver_starts())
        self.assertNotIn("coder_gate.py finish", self.step_calls)

    def test_a_coder_with_no_report_is_asked_for_one_before_the_gate(self):
        self.real_coder_report()
        self.review_results(DONE)
        self.start()

        output = self.code_phase("after-coder", AGENT_ID)

        self.assertIn("NEXT: read the transcript", output)
        self.assertNotIn("coder_gate.py finish", self.step_calls)
        self.assertEqual([], self.driver_starts())

    def test_start_forwards_a_new_run_and_the_gate_evidence(self):
        self.code_phase("start", str(self.plan), "2", "--new-run", "--gate-evidence", "x")

        self.assertIn("coder_gate.py clear", self.step_calls)
        self.assertEqual(["--new-run"], self.step_args["phase_start.py"])
        self.assertEqual(["--gate-evidence", "x"], self.step_args["coder_packet.py"][-2:])

    def test_a_resume_start_keeps_the_gate(self):
        self.code_phase("start", str(self.plan), "2", "--resume")

        self.assertNotIn("coder_gate.py clear", self.step_calls)
        self.assertEqual(["--resume"], self.step_args["phase_start.py"])

    def test_a_run_with_no_plan_reviews_in_the_code_lane_and_ends(self):
        self.review_results(DONE)
        self.code_phase("start", "-", "1")

        output = self.code_phase("after-coder", AGENT_ID)

        self.assertIn("TICKED:", output)
        self.assertNotIn("coder_packet.py", self.step_calls)
        self.assertNotIn("plan_edit.py tick", self.step_calls)
        flags = self.driver_starts()[0]
        self.assertNotIn("--plan", flags)
        self.assertNotIn("--phase", flags)
        self.assertEqual("code", flags[flags.index("--lane") + 1])

    def test_the_run_notes_reach_the_review(self):
        self.review_results(DONE)
        self.start()
        notes = code_wait.phase_dir(str(self.repo)) / "run-notes.txt"
        notes.write_text("a ruling\n")

        self.code_phase("after-coder", AGENT_ID)

        flags = self.driver_starts()[0]
        self.assertEqual(str(notes), flags[flags.index("--notes-file") + 1])

    def test_a_rerun_after_ticked_does_not_tick_again(self):
        self.review_results(DONE)
        self.start()
        self.code_phase("after-coder", AGENT_ID)
        self.step_calls.clear()

        output = self.code_phase("after-coder", AGENT_ID)

        self.assertIn("TICKED: Phase 2", output)
        self.assertEqual([], self.step_calls)

    def test_the_started_review_is_saved_before_the_wait(self):
        self.review_results(DONE)
        self.start()
        progress_file = code_wait.phase_dir(str(self.repo)) / "after-coder.json"
        saved = []
        wait_for_driver = code_wait.wait_for_driver

        def read_progress_then_wait(repo, started, seconds):
            saved.append(json.loads(progress_file.read_text()))
            return wait_for_driver(repo, started, seconds)

        with mock.patch.object(code_wait, "wait_for_driver", read_progress_then_wait):
            self.code_phase("after-coder", AGENT_ID)

        self.assertTrue(saved[0]["review_started"])

    def test_an_older_result_than_the_joined_driver_is_not_ticked(self):
        self.start()
        folder = code_wait.phase_dir(str(self.repo))
        result_file = folder / code_wait.REVIEW_RESULT_FILE
        result_file.write_text(json.dumps(DONE))
        os.utime(result_file, (1, 1))
        (folder / code_wait.PID_FILE).write_text("0")
        (folder / code_wait.REVIEW_LOG_FILE).write_text("")

        with mock.patch.object(code_wait, "start_or_join_review", return_value=None):
            output = self.code_phase("after-coder", AGENT_ID)

        self.assertIn("STOP:", output)
        self.assertNotIn("plan_edit.py tick", self.step_calls)

    def test_a_refused_change_file_ticks_only_after_the_rerun_and_reviews_once(self):
        self.review_results(DONE)
        self.step_codes["phase_change_file.py"] = 1
        self.start()
        first = self.code_phase("after-coder", AGENT_ID)
        self.assertNotIn("plan_edit.py tick", self.step_calls)
        self.step_codes.clear()

        second = self.code_phase("after-coder", AGENT_ID)

        self.assertIn("NEXT:", first)
        self.assertIn("TICKED:", second)
        self.assertEqual(1, len(self.driver_starts()))

    def test_a_review_still_running_is_joined_by_the_rerun_not_started_again(self):
        self.review_results(DONE, DONE)
        self.start()
        wait_for_driver = code_wait.wait_for_driver

        def report_still_running(repo, started, seconds):
            wait_for_driver(repo, started, seconds)
            return False

        with mock.patch.object(code_wait, "wait_for_driver", report_still_running):
            first = self.code_phase("after-coder", AGENT_ID)
        second = self.code_phase("after-coder", AGENT_ID)

        self.assertIn("Still working", first)
        self.assertIn("TICKED:", second)
        self.assertEqual(1, len(self.driver_starts()))

    def test_each_ask_resume_reruns_the_review_with_the_first_call_s_flags(self):
        self.review_results(ASK, ASK, DONE)
        self.start()
        self.code_phase("after-coder", AGENT_ID, "--", "--fix-model", "haiku")

        asked = self.code_phase("after-coder", "-", "--", "--resume")
        ticked = self.code_phase("after-coder", "-", "--", "--resume")

        self.assertIn("STOP:", asked)
        self.assertIn("TICKED:", ticked)
        starts = self.driver_starts()
        self.assertEqual(3, len(starts))
        self.assertIn("--resume", starts[2])
        self.assertEqual("haiku", starts[2][starts[2].index("--fix-model") + 1])

    def test_a_result_that_does_not_end_the_phase_is_not_ticked(self):
        stopping = {
            "ask": ASK,
            "blocker": {**DONE, "blocker": "x"},
            "failed check": {**DONE, "failed_check": "x"},
            "open finding": {**DONE, "open": [{"id": "f1"}]},
            "no credit": {**DONE, "credit": "not recorded"},
        }
        for label, result in stopping.items():
            with self.subTest(label):
                self.review_results(result)
                self.start()

                output = self.code_phase("after-coder", AGENT_ID)

                self.assertIn("STOP:", output)
                self.assertNotIn("plan_edit.py tick", self.step_calls)

    def test_an_empty_diff_ends_the_phase_with_no_credit(self):
        self.review_results({"action": "done", "reason": code_phase.review_core.EMPTY_DIFF})
        self.start()

        self.assertIn("TICKED:", self.code_phase("after-coder", AGENT_ID))


class HarnessTimeoutTest(unittest.TestCase):
    def test_the_harness_subprocess_gets_the_call_s_timeout(self):
        finished = subprocess.CompletedProcess([], 0, stdout='{"result": "ok"}', stderr="")

        with (
            mock.patch.object(code_phase.harness_call.subprocess, "run", return_value=finished) as run,
            contextlib.redirect_stderr(io.StringIO()),
        ):
            code_phase.harness_call.invoke_harness("claude", ".", "p", timeout=7)

        self.assertEqual(7, run.call_args.kwargs["timeout"])


class DomainSourcesTest(unittest.TestCase):
    def test_the_tracked_glossaries_then_the_plan_and_the_files_beside_it(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        repo = pathlib.Path(folder.name).resolve()
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        plan_folder = f"{plan_format.PLANS_DIR}feature/"
        plan = f"{plan_folder}{plan_format.SPEC_FILE_NAME}"
        criteria = f"{plan_folder}{plan_format.CRITERIA_FILE_NAME}"
        decisions = f"{plan_folder}{plan_format.DECISION_LOG_NAME}"
        for name in ("docs/Glossary.md", "untracked/glossary.md", plan, criteria, decisions):
            (repo / name).parent.mkdir(parents=True, exist_ok=True)
            (repo / name).write_text("text\n")
        subprocess.run(["git", "-C", str(repo), "add", "docs/Glossary.md"], check=True)

        sources = review_loop_plan.domain_sources(str(repo), str(repo / plan))

        self.assertEqual(["docs/Glossary.md", plan, criteria, decisions], sources)

    def plan_folder_with(self, *names):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        repo = pathlib.Path(folder.name).resolve()
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        plan_folder = f"{plan_format.PLANS_DIR}feature/"
        for name in names:
            (repo / plan_folder / name).parent.mkdir(parents=True, exist_ok=True)
            (repo / plan_folder / name).write_text("text\n")
        return repo, plan_folder

    def test_a_slug_prefixed_ticket_is_listed_between_the_criteria_and_the_decisions(self):
        ticket_name = "feature-00-ticket.md"
        repo, plan_folder = self.plan_folder_with(
            plan_format.SPEC_FILE_NAME, plan_format.CRITERIA_FILE_NAME, ticket_name, plan_format.DECISION_LOG_NAME
        )
        plan = f"{plan_folder}{plan_format.SPEC_FILE_NAME}"

        sources = review_loop_plan.domain_sources(str(repo), str(repo / plan))

        expected = [
            plan,
            f"{plan_folder}{plan_format.CRITERIA_FILE_NAME}",
            f"{plan_folder}{ticket_name}",
            f"{plan_folder}{plan_format.DECISION_LOG_NAME}",
        ]
        self.assertEqual(expected, sources)

    def test_several_slug_prefixed_tickets_leave_the_ticket_out_without_an_error(self):
        repo, plan_folder = self.plan_folder_with(
            plan_format.SPEC_FILE_NAME, "a-00-ticket.md", "b-00-ticket.md", plan_format.DECISION_LOG_NAME
        )
        plan = f"{plan_folder}{plan_format.SPEC_FILE_NAME}"

        sources = review_loop_plan.domain_sources(str(repo), str(repo / plan))

        self.assertEqual([plan, f"{plan_folder}{plan_format.DECISION_LOG_NAME}"], sources)

    def test_a_plan_with_no_folder_of_its_own_lists_no_file_beside_it(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = pathlib.Path(folder.name).resolve()
        repo = root / "worktree"
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        plan_folder = root / "git-dir" / "claude-plans" / "feature"
        plan_folder.mkdir(parents=True)
        for name in (plan_format.SPEC_FILE_NAME, plan_format.TICKET_FILE_NAME, plan_format.DECISION_LOG_NAME):
            (plan_folder / name).write_text("text\n")
        plan = str(plan_folder / plan_format.SPEC_FILE_NAME)

        sources = review_loop_plan.domain_sources(str(repo), plan)

        self.assertEqual([plan], sources)


class ReviewerBriefPlanPathTest(unittest.TestCase):
    def test_an_absolute_plan_path_briefs_the_same_as_its_repo_relative_form(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        repo = pathlib.Path(folder.name).resolve()
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        plan_folder = f"{plan_format.PLANS_DIR}feature/"
        spec = repo / plan_folder / plan_format.SPEC_FILE_NAME
        spec.parent.mkdir(parents=True, exist_ok=True)
        spec.write_text("# Spec\n\n## Phase 1: Build\n\nDo it.\n")
        (repo / plan_folder / plan_format.DECISION_LOG_NAME).write_text("# Decisions\n")
        (repo / plan_folder / plan_format.CRITERIA_FILE_NAME).write_text("# AC\n")
        relative = f"{plan_folder}{plan_format.SPEC_FILE_NAME}"
        absolute = str(repo / relative)
        header = {"phase": "1"}
        self.assertEqual(
            review_loop_plan.reviewer_brief({**header, "plan": relative}, "HANDOFF", str(repo)),
            review_loop_plan.reviewer_brief({**header, "plan": absolute}, "HANDOFF", str(repo)),
        )
        self.assertEqual(
            review_loop_plan.fix_plan_lines(str(repo), relative, "1"),
            review_loop_plan.fix_plan_lines(str(repo), absolute, "1"),
        )


if __name__ == "__main__":
    unittest.main()
