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
import script_core  # noqa: E402

AGENT_ID = "a1817e9d1060d81ea"
BASE = "abc123"
DONE = {"action": "done", "credit": code_phase.CREDIT_RECORDED}
ASK = {"action": "ask", "asks": [{"id": "f1", "file": "x.py", "line": 3, "title": "pick one"}]}
# A review_driver.py stand-in: records its flags and prints the result file beside it.
STUB_DRIVER = """import json, pathlib, sys
here = pathlib.Path(__file__).parent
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

    def test_a_refused_plan_impact_starts_no_review(self):
        refused = code_wait.AgentReport([code_wait.PLAN_IMPACT_REFUSED], code_wait.IMPACT_REFUSED)
        self.agent_report.return_value = refused
        self.start()

        self.code_phase("after-coder", AGENT_ID)

        self.assertEqual([], self.driver_starts())
        self.assertNotIn("coder_gate.py finish", self.step_calls)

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


if __name__ == "__main__":
    unittest.main()
