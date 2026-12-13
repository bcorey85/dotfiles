"""Recovery paths for text-mode Pi reviews."""

import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from review_driver_test_support import ReviewDriverHelpers, graded, write_executable, write_text


class PiReviewTest(ReviewDriverHelpers, unittest.TestCase):
    def test_ticket_prefix_covers_the_criteria_file_id_used_as_ticket_fallback(self):
        root, repo, env = self.subtract_repo()
        task = os.path.join(repo, "docs", "plans", "T-1-thing")
        write_text(os.path.join(task, "00-ticket.md"), "# T-1: Thing\n\n## Work\n\nDo the thing.\n")
        write_text(
            os.path.join(task, "acceptance-criteria.md"),
            "# Acceptance Criteria\n\n- **AC1** — Do the thing.\n- **AC2** — Check the thing.\n",
        )
        write_executable(
            os.path.join(root, "bin", "pi"),
            """#!/usr/bin/env python3
import json, sys
prompt = sys.stdin.read()
rows = [{"item": "_Ticket AC1_: Do the thing", "verdict": "done", "file": "app.py", "evidence": "app.py:2"}]
print(json.dumps({"rows": rows} if '"not_applicable"' in prompt else {"findings": []}))
""",
        )
        proc = self.run_driver(root, repo, env, "--harness", "pi", "--model", "test", "--criteria", task)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        criteria = json.loads(proc.stdout)["criteria"]
        self.assertEqual([row["item"] for row in criteria["gaps"]], ["AC2"])
        self.assertIsNone(criteria["error"])

    def test_ticket_rows_do_not_verdict_separate_criteria_file_ids(self):
        root, repo, env = self.subtract_repo()
        task = os.path.join(repo, "docs", "plans", "T-1-thing")
        write_text(os.path.join(task, "00-ticket.md"), "# T-1: Thing\n\n## Acceptance\n\n- First thing.\n")
        write_text(
            os.path.join(task, "acceptance-criteria.md"), "# Acceptance Criteria\n\n- **AC1** — Separate requirement.\n"
        )
        write_executable(
            os.path.join(root, "bin", "pi"),
            """#!/usr/bin/env python3
import json, sys
prompt = sys.stdin.read()
rows = [{"item": label, "verdict": "done", "file": "app.py", "evidence": "app.py:2"}
        for label in ("Ticket #1", "Ticket **AC1**: First thing")]
print(json.dumps({"rows": rows} if '"not_applicable"' in prompt else {"findings": []}))
""",
        )
        proc = self.run_driver(root, repo, env, "--harness", "pi", "--model", "test", "--criteria", task)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        criteria = json.loads(proc.stdout)["criteria"]
        self.assertEqual([row["item"] for row in criteria["gaps"]], ["AC1"])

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
    print(json.dumps({"rulings": [{"id": ask_id, "ruling": "reject"}]}))
else:
    print(json.dumps({"findings": json.loads(os.environ["FAKE_FINDINGS"])}))
""",
        )
        proc = self.run_driver(root, repo, env, "--harness", "pi", "--model", "test", "--rule-asks")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["action"], "ask")
