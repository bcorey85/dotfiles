"""Exercise stale Vitest resolution through the coder-gate CLI."""
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

import toolkit_paths

GATE = pathlib.Path(os.environ.get("HOOK_SCRIPTS_DIR") or toolkit_paths.CODE_DIR) / "coder_gate.py"


class VitestHandbackTest(unittest.TestCase):
    def test_a_warmed_module_move_does_not_block_handback(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        root = pathlib.Path(scratch.name)
        repo = root / "repo"
        repo.mkdir()
        (root / "home").mkdir()
        runner = root / "vitest"
        runner.write_text("""#!/bin/sh
if [ "$2" = --experimental.fsModuleCache=false ]; then
    printf '      Tests  1 passed (1)\n'
    exit 0
fi
printf "Error: Cannot find module '/entry.ts' imported from module.test.ts\n      Tests  no tests\n" >&2
exit 1
""")
        runner.chmod(0o755)
        env = {**os.environ, "HOME": str(root / "home"), "PATH": f"{root}{os.pathsep}{os.environ['PATH']}",
               "CLAUDE_TOOLKIT_TELEMETRY": "0"}
        subprocess.run(["git", "init", "-q"], cwd=repo, env=env, check=True)
        subprocess.run([sys.executable, "-B", str(GATE), "set", "vitest run module.test.ts"], cwd=repo, env=env,
                       check=True, capture_output=True, text=True)

        finished = subprocess.run([sys.executable, "-B", str(GATE), "finish"], cwd=repo, env=env,
                                  capture_output=True, text=True)

        self.assertEqual(0, finished.returncode, finished.stdout + finished.stderr)
