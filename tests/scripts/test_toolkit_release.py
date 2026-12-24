"""Tests for toolkit-release against a stub gh: no call reaches GitHub."""

import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

from stubs import write_stub

SCRIPT = pathlib.Path(__file__).resolve().parents[2] / "scripts" / ".local" / "bin" / "toolkit-release"
RUN_TIMEOUT_SECONDS = 30

# Run 111 is the release and 222 the pin. GitHub answers 404 for the release run on its first two reads.
GH_BODY = """
echo "$*" >> "$STUB_STATE/calls"
case "$*" in
"api "*/git/ref/heads/master*) echo tipsha ;;
"api "*status=success*) echo 1 ;;
"release view --repo "*) if [ -f "$STUB_STATE/released" ]; then echo v1.1.0; else echo v1.0.0; fi ;;
"release view v1.1.0 "*) echo notes ;;
"workflow run toolkit-release.yml "*) echo https://github.com/o/r/actions/runs/111 ;;
"workflow run toolkit-pin.yml "*) echo https://github.com/o/r/actions/runs/222 ;;
"run view 111 "* | "run watch 111 "*)
    echo read >> "$STUB_STATE/reads"
    if [ "$(wc -l < "$STUB_STATE/reads")" -le 2 ]; then
        echo "failed to get run: HTTP 404: Not Found" >&2
        exit 1
    fi
    case "$*" in "run watch "*) touch "$STUB_STATE/released" ;; esac
    ;;
"run view 222 "* | "run watch 222 "*) ;;
"pr list "*) echo "MERGED https://github.com/o/r/pull/1" ;;
*) echo "unexpected gh call: $*" >&2; exit 1 ;;
esac
"""


class ToolkitReleaseTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = pathlib.Path(os.path.realpath(scratch.name))
        self.script = self.root / "dotfiles" / "scripts" / ".local" / "bin" / SCRIPT.name
        self.script.parent.mkdir(parents=True)
        shutil.copy(SCRIPT, self.script)
        install_dir = self.root / "dotfiles" / "install"
        shutil.copytree(SCRIPT.parents[3] / "install" / "lib", install_dir / "lib")
        write_stub(install_dir / "update", 'touch "$STUB_STATE/updated"')
        stub_dir = self.root / "stubs"
        stub_dir.mkdir()
        write_stub(stub_dir / "gh", GH_BODY)
        write_stub(stub_dir / "sleep", "exit 0")
        write_stub(stub_dir / "git", "echo v1.1.0")
        self.state = self.root / "state"
        self.state.mkdir()
        self.env = {
            **os.environ,
            "PATH": f"{stub_dir}{os.pathsep}{os.environ['PATH']}",
            "STUB_STATE": str(self.state),
        }

    def test_a_release_run_that_github_publishes_late_is_waited_for(self):
        finished = subprocess.run(
            [str(self.script)], env=self.env, capture_output=True, text=True, timeout=RUN_TIMEOUT_SECONDS
        )

        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        self.assertNotIn("run failed", finished.stdout)
        self.assertTrue((self.state / "updated").exists())
        calls = (self.state / "calls").read_text().splitlines()
        release_watches = [call for call in calls if call.startswith("run watch 111 ")]
        self.assertEqual(len(release_watches), 1, calls)


if __name__ == "__main__":
    unittest.main()
