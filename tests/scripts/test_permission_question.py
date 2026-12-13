"""Checks for gates/permission_question.py's outward-step exemptions, driven through turn_end_gate.py."""
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

import toolkit_paths

SCRIPT = toolkit_paths.GATES_DIR / "turn_end_gate.py"


class PermissionQuestionOutwardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        for arguments in (("init", "-q"), ("config", "user.email", "t@example.com"),
                          ("config", "user.name", "t")):
            subprocess.run(["git", "-C", str(self.repo), *arguments], check=True, capture_output=True)
        (self.repo / "a.txt").write_text("x\n")
        subprocess.run(["git", "-C", str(self.repo), "add", "a.txt"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(self.repo), "commit", "-qm", "start"], check=True, capture_output=True)

    def run_gate(self, message):
        payload = {"hook_event_name": "Stop", "cwd": str(self.repo), "last_assistant_message": message,
                   "stop_hook_active": False, "transcript_path": ""}
        finished = subprocess.run([sys.executable, str(SCRIPT)], input=json.dumps(payload), capture_output=True,
                                  text=True, cwd=str(self.tmp))
        self.assertEqual((finished.returncode, finished.stderr), (0, ""))
        return finished.stdout

    def assert_passes(self, message):
        self.assertEqual(self.run_gate(message), "")

    def assert_sent_back(self, message):
        decision = json.loads(self.run_gate(message))
        self.assertEqual(decision["decision"], "block")
        self.assertIn("Take the step you offer now", decision["reason"])

    def test_glossary_addition_waits_for_approval_only_where_reserved(self):
        question = "Want me to add X to the glossary?"
        self.assert_sent_back(question)
        (self.repo / "CLAUDE.md").write_text(
            "Never coin a domain term, or add one to code, docs or the glossary, without\n"
            "the user's approval.\n")
        self.assert_passes(question)
        self.assert_sent_back("Want me to look up X in the glossary?")

    def test_offers_to_stop_a_process_or_change_an_api_setting_pass(self):
        for message in ("Found a duplicate from the earlier run. Want me to stop the duplicate local process?",
                        "A server is still holding the port. Want me to kill the leftover server?",
                        "The ruleset still allows force pushes. Want me to update it through the GitHub API?",
                        "Protection is off. Should I change the branch protection ruleset via the API?"):
            with self.subTest(message=message):
                self.assert_passes(message)

    def test_change_verb_questions_naming_github_pass(self):
        for message in ("The force-push allowance is still on. Want me to make that change on GitHub?",
                        "That setting is still off. Want me to apply that settings change on GitHub?",
                        "The old rule is still live. Want me to set that rule on GitHub?",
                        "Protection is still off. Want me to configure that protection setting on GitHub?"):
            with self.subTest(message=message):
                self.assert_passes(message)

        self.assert_sent_back("The totals still disagree. Want me to look it up on GitHub?")

    def test_local_offers_are_still_sent_back(self):
        for message in ("Fixed the total. Want me to fix the report too?",
                        "Tests passed. Want me to stop the test runner?"):
            with self.subTest(message=message):
                self.assert_sent_back(message)


if __name__ == "__main__":
    unittest.main()
