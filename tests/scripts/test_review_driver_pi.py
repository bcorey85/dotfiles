"""Recovery paths for text-mode Pi reviews."""

import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from review_driver_test_support import ReviewDriverHelpers, graded, write_executable


class PiReviewTest(ReviewDriverHelpers, unittest.TestCase):
    def test_prose_reply_can_recover_on_retry(self):
        root, repo, env = self.subtract_repo()
        write_executable(
            os.path.join(root, "bin", "pi"),
            """#!/usr/bin/env python3
import hashlib, os, pathlib, sys
key = hashlib.sha256(sys.stdin.buffer.read()).hexdigest()
marker = pathlib.Path(os.environ["HOME"]).parent / key
if marker.exists():
    print('{"findings": []}')
else:
    marker.touch()
    print('No issues found.')
""",
        )
        proc = self.run_driver(root, repo, env, "--harness", "pi", "--model", "test")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["action"], "done")

    def test_ruling_without_reason_leaves_ask_open(self):
        root, repo, env = self.subtract_repo()
        ask = graded({"file": "app.py", "line": 2, "severity": "ask", "title": "Change subtraction?", "detail": "?"})
        env["FAKE_FINDINGS"] = json.dumps([ask])
        write_executable(
            os.path.join(root, "bin", "pi"),
            r"""#!/usr/bin/env python3
import json, os, re, sys
prompt = sys.stdin.read()
if '"rulings"' in prompt:
    ask_id = re.search(r"^- \[([^\]]+)\]", prompt, re.M)[1]
    print(json.dumps({"rulings": [{"id": ask_id, "decision": "reject"}]}))
else:
    print(json.dumps({"findings": json.loads(os.environ["FAKE_FINDINGS"])}))
""",
        )
        proc = self.run_driver(root, repo, env, "--harness", "pi", "--model", "test", "--rule-asks")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["action"], "ask")
