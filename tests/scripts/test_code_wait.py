"""Tests for code_wait.py: the agent wait and the review wait of the /code fork."""

import contextlib
import importlib.util
import io
import json
import os
import pathlib
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import plan_impact

module_spec = importlib.util.spec_from_file_location("code_wait", toolkit_paths.CODE_DIR / "code_wait.py")
code_wait = importlib.util.module_from_spec(module_spec)
module_spec.loader.exec_module(code_wait)

AGENT_ID = "a1817e9d1060d81ea"
OTHER_AGENT_ID = "a2928f0e2171e92fb"
REPORT = "Phase 0 is implemented."
STORE_SESSION = "sess-store"


def handback_records(report, call_id="toolu_1"):
    call = {"type": "tool_use", "id": call_id, "name": "SubagentHandback", "input": {"message": report}}
    result = {
        "type": "tool_result",
        "tool_use_id": call_id,
        "content": [{"type": "text", "text": '{"success":true,"message":"Report delivered to your caller."}'}],
    }
    return [
        {"type": "assistant", "message": {"content": [{"type": "text", "text": "Done."}, call]}},
        {"type": "user", "message": {"content": [result]}},
    ]


def temp_dir(test):
    folder = tempfile.TemporaryDirectory()
    test.addCleanup(folder.cleanup)
    return pathlib.Path(folder.name)


def init_repo(repo):
    subprocess.run(["git", "init", "-q", str(repo)], check=True)


def printed(call, *args):
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        call(*args)
    return output.getvalue()


def patch_projects_and_waits(test):
    """Points the transcript folder at `test.projects` and zeroes the waits for the test's lifetime."""
    patchers = [
        mock.patch.object(code_wait.session_registry, "projects_dir", return_value=test.projects),
        mock.patch.object(code_wait, "WAIT_SECONDS", 0),
        mock.patch.object(code_wait, "SETTLE_SECONDS", 0),
    ]
    for patcher in patchers:
        patcher.start()
        test.addCleanup(patcher.stop)


WAIT_COMMAND = "python3 code_wait.py review"
# A review_driver.py stand-in: records its start and its pid, waits for `release` beside it, prints a result.
STUB_DRIVER = """import os, pathlib, sys, time
here = pathlib.Path(__file__).parent
with open(here / "starts", "a") as starts:
    starts.write("start\\n")
state = pathlib.Path(sys.argv[sys.argv.index("--state") + 1])
(state.parent / "pid").write_text(str(os.getpid()))
while not (here / "release").exists():
    time.sleep(0.05)
print('{"action": "done"}')
"""


class WaitAgentTest(unittest.TestCase):
    def setUp(self):
        self.projects = temp_dir(self)
        patch_projects_and_waits(self)
        reports_patcher = mock.patch.object(code_wait, "AGENT_REPORTS_DIR", temp_dir(self) / "agent-reports")
        reports_patcher.start()
        self.addCleanup(reports_patcher.stop)
        self.repo = temp_dir(self)
        init_repo(self.repo)
        cwd_patcher = mock.patch.object(code_wait.pathlib.Path, "cwd", return_value=self.repo)
        cwd_patcher.start()
        self.addCleanup(cwd_patcher.stop)

    def write_transcript(self, records, finished=None, agent_type=None):
        subagents = self.projects / "proj/session/subagents"
        subagents.mkdir(parents=True)
        transcript = subagents / f"agent-{AGENT_ID}.jsonl"
        transcript.write_text("".join(json.dumps(record) + "\n" for record in records))
        if finished is None and agent_type is None:
            return
        meta = {}
        if finished is not None:
            meta["finished"] = finished
        if agent_type is not None:
            meta["agentType"] = agent_type
        transcript.with_suffix(".meta.json").write_text(json.dumps(meta))

    def append_records(self, records):
        transcript = self.projects / f"proj/session/subagents/agent-{AGENT_ID}.jsonl"
        with transcript.open("a") as handle:
            handle.write("".join(json.dumps(record) + "\n" for record in records))

    def wait(self):
        return printed(code_wait.main, ["code_wait.py", "agent", AGENT_ID])

    def test_a_second_wait_does_not_print_the_report_an_earlier_wait_printed(self):
        self.write_transcript(handback_records(REPORT))

        first = self.wait()
        second = self.wait()

        self.assertEqual(first.strip(), REPORT)
        lines = second.strip().splitlines()
        self.assertEqual(lines[0], code_wait.STILL_WORKING)
        self.assertNotIn(REPORT, second)
        record_file = code_wait.printed_report_file(AGENT_ID)
        printed_line = json.loads(record_file.read_text())["line"]
        self.assertIn(f"line {printed_line + 1}", lines[1])
        self.assertIn(f"agent-{AGENT_ID}.jsonl", lines[1])

    def test_the_printed_report_record_does_not_depend_on_the_cwd(self):
        self.write_transcript(handback_records(REPORT))
        outside_a_checkout = temp_dir(self)
        elsewhere = temp_dir(self)
        init_repo(elsewhere)

        with mock.patch.object(code_wait.pathlib.Path, "cwd", return_value=outside_a_checkout):
            first = self.wait()
        with mock.patch.object(code_wait.pathlib.Path, "cwd", return_value=elsewhere):
            second = self.wait()

        self.assertEqual(first.strip(), REPORT)
        self.assertEqual(second.strip().splitlines()[0], code_wait.STILL_WORKING)
        self.assertNotIn(REPORT, second)

    def test_a_record_file_the_wait_cannot_read_stops_loudly(self):
        self.write_transcript(handback_records(REPORT))
        record_file = code_wait.printed_report_file(AGENT_ID)
        record_file.parent.mkdir(parents=True)
        bad_contents = {
            "not json": "not json",
            "no line": '{"time": "t"}',
            "no time": '{"line": 1}',
            "line not a number": '{"line": "abc", "time": "t"}',
        }
        for name, contents in bad_contents.items():
            with self.subTest(name):
                record_file.write_text(contents)

                with self.assertRaises(SystemExit) as stop:
                    self.wait()

                self.assertIn(str(record_file), str(stop.exception))

    def test_a_finished_agent_with_no_report_records_nothing_printed(self):
        self.write_transcript([{"type": "assistant", "message": {"content": []}}], finished=True)

        output = self.wait()

        self.assertIn(code_wait.NO_REPORT, output)
        self.assertFalse(code_wait.printed_report_file(AGENT_ID).exists())

    def test_a_resumed_agent_s_second_hand_back_prints_as_the_next_report(self):
        self.write_transcript(handback_records(REPORT))
        self.wait()
        resume = {"type": "attachment", "attachment": {"type": "queued_command", "prompt": "Do phase 1."}}
        self.append_records([resume, *handback_records("Phase 1 is implemented.", "toolu_2")])

        self.assertEqual(self.wait().strip(), "Phase 1 is implemented.")

    def test_a_resumed_agent_whose_meta_still_says_finished_keeps_working_without_a_new_hand_back(self):
        self.write_transcript(handback_records(REPORT), finished=True)
        self.wait()
        resume = {"type": "attachment", "attachment": {"type": "queued_command", "prompt": "Do phase 1."}}
        more_text = {"type": "assistant", "message": {"content": [{"type": "text", "text": "Working."}]}}
        self.append_records([resume, more_text])

        output = self.wait()

        self.assertEqual(output.strip().splitlines()[0], code_wait.STILL_WORKING)
        self.assertNotIn(REPORT, output)

    def test_a_resumed_agent_with_no_new_hand_back_keeps_working(self):
        self.write_transcript(handback_records(REPORT))
        self.wait()
        resume = {"type": "attachment", "attachment": {"type": "queued_command", "prompt": "Do phase 1."}}
        self.append_records([resume])

        output = self.wait()

        self.assertEqual(output.strip().splitlines()[0], code_wait.STILL_WORKING)
        self.assertNotIn(REPORT, output)

    def test_a_last_text_with_no_hand_back_prints_once(self):
        self.write_transcript(
            [{"type": "assistant", "message": {"content": [{"type": "text", "text": REPORT}]}}], finished=True
        )

        first = self.wait()
        second = self.wait()

        self.assertEqual(first.strip(), REPORT)
        self.assertEqual(second.strip().splitlines()[0], code_wait.STILL_WORKING)
        self.assertNotIn(REPORT, second)

    def test_a_resumed_agent_s_new_text_after_a_last_text_report_prints_as_the_next_report(self):
        first_text = {"type": "assistant", "message": {"content": [{"type": "text", "text": REPORT}]}}
        self.write_transcript([first_text], finished=True)
        self.wait()
        resume = {"type": "attachment", "attachment": {"type": "queued_command", "prompt": "Do phase 1."}}
        more_text = {"type": "assistant", "message": {"content": [{"type": "text", "text": "Working."}]}}
        self.append_records([resume, more_text])

        self.assertEqual(self.wait().strip(), "Working.")

    def test_a_delivered_hand_back_prints_its_report(self):
        self.write_transcript(handback_records(REPORT))

        self.assertEqual(self.wait().strip(), REPORT)

    def test_an_agent_still_at_work_says_to_run_again(self):
        self.write_transcript([handback_records(REPORT)[0]], finished=False)

        self.assertEqual(self.wait().strip(), code_wait.STILL_WORKING)

    def test_an_agent_not_yet_written_says_to_run_again(self):
        self.assertEqual(self.wait().strip(), code_wait.STILL_WORKING)

    def test_a_finished_meta_without_a_hand_back_prints_the_last_text(self):
        self.write_transcript(
            [{"type": "assistant", "message": {"content": [{"type": "text", "text": REPORT}]}}], finished=True
        )

        self.assertEqual(self.wait().strip(), REPORT)

    def test_a_denied_hand_back_is_not_a_finish(self):
        records = handback_records(REPORT)
        records[1]["message"]["content"][0]["is_error"] = True
        self.write_transcript(records)

        self.assertEqual(self.wait().strip(), code_wait.STILL_WORKING)

    def test_a_denied_hand_back_message_is_not_the_report_of_a_finished_agent(self):
        later_text = "The real report."
        records = handback_records("Denied message.")
        records[1]["message"]["content"][0]["is_error"] = True
        records.append({"type": "assistant", "message": {"content": [{"type": "text", "text": later_text}]}})
        self.write_transcript(records, finished=True)

        self.assertEqual(self.wait().strip(), later_text)

    def test_a_coder_report_that_only_says_yes_is_asked_once_then_stops(self):
        yes_report = f"{REPORT}\nPLAN-IMPACT: yes"
        self.write_transcript(handback_records(yes_report), agent_type="coder")

        first = self.wait()

        self.assertIn(code_wait.PLAN_IMPACT_REFUSED, first)
        self.assertIn(plan_impact.FIXED_FORM, first)
        self.assertNotIn(code_wait.PLAN_IMPACT_STOP, first)
        resume = {"type": "attachment", "attachment": {"type": "queued_command", "prompt": "Send the block."}}
        self.append_records([resume, *handback_records(yes_report, "toolu_2")])

        second = self.wait()

        stop_lines = [line for line in second.splitlines() if line.startswith(code_wait.PLAN_IMPACT_STOP)]
        self.assertEqual(len(stop_lines), 1)
        self.assertIn(f"agent-{AGENT_ID}.jsonl", stop_lines[0])
        self.assertNotIn(plan_impact.RECORDS_LABEL, second)


class ReviewWaitTest(unittest.TestCase):
    def test_a_driver_that_exits_with_no_result_is_reported_as_failed(self):
        repo = temp_dir(self)
        init_repo(repo)
        driver = temp_dir(self) / "review_driver.py"
        driver.write_text("import sys\nsys.exit('driver broke')\n")
        run_folder = repo / ".git" / "code-phase"
        run_folder.mkdir()
        (run_folder / "review-result.json").write_text('{"action": "done"}')
        output = io.StringIO()
        with (
            mock.patch.object(code_wait, "REVIEW_DRIVER", driver),
            mock.patch.object(code_wait, "WAIT_SECONDS", 20),
            mock.patch.object(code_wait, "POLL_SECONDS", 0.05),
            contextlib.redirect_stdout(output),
        ):
            code = code_wait.main(["code_wait.py", "review", str(repo), "--", "--harness", "claude"])

        self.assertEqual(code, 1)
        self.assertIn("driver broke", output.getvalue())

    def test_a_result_older_than_the_last_driver_is_not_reported_as_its_result(self):
        repo = temp_dir(self)
        init_repo(repo)
        run_folder = repo / ".git" / "code-phase"
        run_folder.mkdir()
        result_file = run_folder / "review-result.json"
        result_file.write_text('{"action": "done"}')
        os.utime(result_file, (1000, 1000))
        (run_folder / "review-driver.log").write_text("another driver's log\n")
        ended = subprocess.Popen([sys.executable, "-c", ""])
        ended.wait()
        (run_folder / "pid").write_text(str(ended.pid))
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = code_wait.main(["code_wait.py", "review", str(repo)])

        self.assertEqual(code, 1)
        self.assertNotIn("exited 0", output.getvalue())

    def test_a_start_while_a_driver_runs_starts_no_second_driver(self):
        repo = temp_dir(self)
        init_repo(repo)
        stub_dir = temp_dir(self)
        driver = stub_dir / "review_driver.py"
        driver.write_text(STUB_DRIVER)
        start = ["code_wait.py", "review", str(repo), "--", "--harness", "claude"]
        run_folder = repo / ".git" / "code-phase"
        patchers = [
            mock.patch.object(code_wait, "REVIEW_DRIVER", driver),
            mock.patch.object(code_wait, "WAIT_SECONDS", 0),
        ]
        for patcher in patchers:
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup((stub_dir / "release").touch)

        first = printed(code_wait.main, start)
        pid_file = run_folder / "pid"
        pid_written = code_wait.script_utils.wait_for(lambda: pid_file.is_file() and pid_file.read_text(), 20, 0.05)
        self.assertTrue(pid_written, "the stub wrote no pid")
        driver_pid = int(pid_file.read_text())
        self.assertEqual(os.getsid(driver_pid), driver_pid)
        second = printed(code_wait.main, start)
        (stub_dir / "release").touch()
        result_file = run_folder / "review-result.json"
        self.assertTrue(code_wait.script_utils.wait_for(lambda: result_file.stat().st_size, 20, 0.05))
        output = io.StringIO()
        # The driver prints its result before it exits, so the wait call needs time to see the exit under load.
        with contextlib.redirect_stdout(output), mock.patch.object(code_wait, "WAIT_SECONDS", 20):
            code = code_wait.main(["code_wait.py", "review", str(repo)])

        self.assertIn("exited 0", output.getvalue())
        self.assertIn(str(result_file.resolve()), output.getvalue())

        self.assertIn("Still working", first)
        self.assertIn("Still working", second)
        self.assertEqual((stub_dir / "starts").read_text(), "start\n")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(result_file.read_text()), {"action": "done"})

    def test_a_driver_outside_the_caller_s_tree_that_a_signal_kills_is_reported_with_the_signal(self):
        repo = temp_dir(self)
        init_repo(repo)
        stub_dir = temp_dir(self)
        driver = stub_dir / "review_driver.py"
        driver.write_text(STUB_DRIVER)
        self.addCleanup((stub_dir / "release").touch)
        with mock.patch.object(code_wait, "REVIEW_DRIVER", driver), mock.patch.object(code_wait, "WAIT_SECONDS", 0):
            printed(code_wait.main, ["code_wait.py", "review", str(repo), "--", "--harness", "claude"])
        pid_file = repo / ".git" / "code-phase" / "pid"
        self.assertTrue(code_wait.script_utils.wait_for(lambda: pid_file.is_file() and pid_file.read_text(), 20, 0.05))
        driver_pid = int(pid_file.read_text())
        # Claude Code stops a Bash call by signalling every process whose parent chain leads to the call.
        ancestors = []
        pid = driver_pid
        while pid > 1:
            parent = subprocess.run(["ps", "-o", "ppid=", "-p", str(pid)], capture_output=True, text=True).stdout
            pid = int(parent.strip() or 0)
            ancestors.append(pid)
        self.assertNotIn(os.getpid(), ancestors)

        os.kill(driver_pid, signal.SIGKILL)
        output = io.StringIO()
        with contextlib.redirect_stdout(output), mock.patch.object(code_wait, "WAIT_SECONDS", 20):
            code = code_wait.main(["code_wait.py", "review", str(repo)])

        self.assertEqual(code, 1)
        self.assertIn("SIGKILL", output.getvalue())


if __name__ == "__main__":
    unittest.main()
