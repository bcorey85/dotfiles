import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = pathlib.Path(os.environ.get("CODE_CORE_SCRIPT") or REPO_ROOT / "scripts" / "code_core.py")

MINIMAL_PLAN = """# Sample Plan

## Phase Status

- [ ] Phase 1: Add helper (risk: low)
- [ ] Phase 2: Wire caller (risk: low)

## Phase 1: Add helper

Edit `app.py`.

#### Automated Verification
- `python3 -c "import app"`

## Phase 2: Wire caller

Edit `app.py`.

## Testing Strategy

Run python checks.
"""


def run_git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True)


class CodeCoreCliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = pathlib.Path(self.tmp.name) / "repo"
        self.repo.mkdir()
        run_git(self.repo, "init", "-q")
        run_git(self.repo, "config", "user.email", "test@example.com")
        run_git(self.repo, "config", "user.name", "Test User")
        (self.repo / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
        plan_dir = self.repo / "docs" / "plans" / "sample"
        plan_dir.mkdir(parents=True)
        self.plan = plan_dir / "plan.md"
        self.plan.write_text(MINIMAL_PLAN, encoding="utf-8")
        (plan_dir / "acceptance-criteria.md").write_text("- [ ] AC1: VALUE is 2\n", encoding="utf-8")
        run_git(self.repo, "add", ".")
        run_git(self.repo, "commit", "-q", "-m", "initial")
        self.state = pathlib.Path(self.tmp.name) / "state.json"

    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True)

    def test_prepare_verify_advance_and_status_lifecycle(self):
        prep = self.run_cli("prepare", "--repo", str(self.repo), "--state", str(self.state), "--plan", str(self.plan))
        self.assertEqual(prep.returncode, 0, prep.stderr)
        prep_data = json.loads(prep.stdout)
        self.assertEqual(prep_data["status"], "prepared")
        self.assertEqual(prep_data["phase"], "1")
        self.assertFalse(prep_data["missing_ac"])

        (self.repo / "app.py").write_text("VALUE = 2\n", encoding="utf-8")
        ver = self.run_cli("verify", "--state", str(self.state), "--check", "python3 -m py_compile app.py")
        self.assertEqual(ver.returncode, 0, ver.stderr)
        ver_data = json.loads(ver.stdout)
        self.assertEqual(ver_data["status"], "verified")
        self.assertIn("app.py", ver_data["changed_files"])

        adv = self.run_cli(
            "advance",
            "--state",
            str(self.state),
            "--review-status",
            "converged",
            "--deviation",
            "- 2026-12-06: Kept VALUE inline.",
            "--tick",
        )
        self.assertEqual(adv.returncode, 0, adv.stderr)
        adv_data = json.loads(adv.stdout)
        self.assertEqual(adv_data["status"], "done")
        self.assertTrue(adv_data["ticked"])
        self.assertEqual(adv_data["boundary_block"], "B")
        self.assertEqual(adv_data["remaining_phases"], ["2"])
        self.assertIn("- [x] Phase 1:", self.plan.read_text(encoding="utf-8"))
        self.assertIn("Kept VALUE inline.", self.plan.read_text(encoding="utf-8"))

        stat = self.run_cli("status", "--state", str(self.state))
        self.assertEqual(stat.returncode, 0, stat.stderr)
        self.assertEqual(json.loads(stat.stdout)["status"], "done")

    def test_verify_exits_nonzero_when_check_fails(self):
        prep = self.run_cli("prepare", "--repo", str(self.repo), "--state", str(self.state))
        self.assertEqual(prep.returncode, 0, prep.stderr)
        ver = self.run_cli("verify", "--state", str(self.state), "--check", "false")
        self.assertEqual(ver.returncode, 1)
        self.assertEqual(json.loads(ver.stdout)["status"], "verify_failed")


if __name__ == "__main__":
    unittest.main()
