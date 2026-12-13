"""agent-cost: PEAK reads subagent transcripts."""

import pathlib
import shutil
import subprocess
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parents[2] / "scripts" / ".local" / "bin" / "agent-cost"
FIXTURES = pathlib.Path(__file__).resolve().parent / "fixtures"
PROJECTS = FIXTURES / "agent_cost_projects"
PEAK_EXPECTED = FIXTURES / "agent_cost_peak_expected.txt"


def table_rows(output):
    """Table rows keyed by their first column, each a list of the remaining fields."""
    lines = output.split("\n\n")[0].splitlines()[1:]
    return {line.split()[0]: line.split()[1:] for line in lines}


class AgentCostTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.home = pathlib.Path(scratch.name) / "home"
        self.home.mkdir()
        self.jq_dir = str(pathlib.Path(shutil.which("jq")).parent)

    def run_script(self, *arguments):
        environment = {
            "PATH": f"{self.jq_dir}:/usr/bin:/bin",
            "HOME": str(self.home),
            "LC_ALL": "C",
            "CLAUDE_PROJECTS_DIR": str(PROJECTS),
        }
        return subprocess.run([str(SCRIPT), *arguments], capture_output=True, text=True, env=environment)

    def test_peak_output_matches_master(self):
        report = self.run_script()

        self.assertEqual(report.returncode, 0, report.stderr)
        self.assertEqual(report.stdout.encode(), PEAK_EXPECTED.read_bytes())

    def test_missing_flag_value_exits_2_instead_of_looping(self):
        for flag in ("--days", "--since", "--by", "--repo"):
            with self.subTest(flag=flag):
                finished = subprocess.run([str(SCRIPT), flag], capture_output=True, text=True, timeout=5)
                self.assertEqual(finished.returncode, 2)


if __name__ == "__main__":
    unittest.main()
