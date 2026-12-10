"""Exercise the Vitest recovery path through the coder-gate CLI."""

import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

import toolkit_paths

GATE = pathlib.Path(os.environ.get("HOOK_SCRIPTS_DIR") or toolkit_paths.CODE_DIR) / "coder_gate.py"


class VitestHandbackTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = pathlib.Path(scratch.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        home = self.root / "home"
        home.mkdir()
        self.env = {
            **os.environ,
            "HOME": str(home),
            "PATH": f"{self.root}{os.pathsep}{os.environ['PATH']}",
            "CLAUDE_TOOLKIT_TELEMETRY": "0",
        }
        subprocess.run(["git", "init", "-q"], cwd=self.repo, env=self.env, check=True)

    def finish_with_missing_module(self, launcher, command, retry_output):
        runner = self.root / launcher
        runner.write_text("""#!/bin/sh
printf '%s\\n' "$@" END >> "$HOME/arguments"
for word do
    if [ "$word" = --experimental.fsModuleCache=false ]; then
        if [ -n "$EARLY_OUTPUT" ]; then
            printf '%s\\n' "$EARLY_OUTPUT" >&2
        fi
        printf '%s\\n' "$RETRY_OUTPUT"
        exit 0
    fi
done
printf "Error: Cannot find module '/entry.ts' imported from module.test.ts\\n%s\\n" "$INITIAL_DIAGNOSTIC" >&2
printf '%s\\n' "${INITIAL_SUMMARY:-      Tests  no tests}"
exit 1
""")
        runner.chmod(0o755)
        self.env["RETRY_OUTPUT"] = retry_output
        subprocess.run(
            [sys.executable, "-B", str(GATE), "set", command],
            cwd=self.repo,
            env=self.env,
            check=True,
            capture_output=True,
            text=True,
        )
        return subprocess.run(
            [sys.executable, "-B", str(GATE), "finish"], cwd=self.repo, env=self.env, capture_output=True, text=True
        )

    def test_finish_retries_a_missing_module_with_the_original_target(self):
        target = "routes/[id]/fsModuleCache.test.ts"
        self.env["INITIAL_DIAGNOSTIC"] = "      Tests  1 passed (1)"
        finished = self.finish_with_missing_module(
            "pnpm", f"pnpm -C web exec vitest run '{target}'", "      Tests  1 passed (1)"
        )
        self.assertEqual(0, finished.returncode, finished.stdout + finished.stderr)
        self.assertIn("ran the stored commands: pass", finished.stdout)
        prefix = ["-C", "web", "exec", "vitest", "run"]
        arguments = (pathlib.Path(self.env["HOME"]) / "arguments").read_text().splitlines()
        self.assertEqual(
            [*prefix, target, "END", *prefix, "--experimental.fsModuleCache=false", target, "END"], arguments
        )

    def test_finish_keeps_the_original_failure_if_no_tests_passed(self):
        self.env["EARLY_OUTPUT"] = "      Tests  1 passed (1)"
        finished = self.finish_with_missing_module("vitest", "vitest run module.test.ts", "      Tests  1 skipped (1)")
        self.assertEqual(1, finished.returncode, finished.stdout + finished.stderr)
        self.assertIn("Cannot find module '/entry.ts'", finished.stdout)

    def test_finish_does_not_retry_an_executed_failure(self):
        self.env["INITIAL_DIAGNOSTIC"] = "      Tests  no tests"
        self.env["INITIAL_SUMMARY"] = "      Tests  1 failed (1)"
        finished = self.finish_with_missing_module("vitest", "vitest run module.test.ts", "      Tests  1 passed (1)")
        self.assertEqual(1, finished.returncode, finished.stdout + finished.stderr)
