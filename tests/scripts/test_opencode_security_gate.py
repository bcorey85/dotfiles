"""opencode's security-gate plugin hands each tool call to the Claude Code hooks and obeys their answer."""

import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

import toolkit_paths

PLUGIN = toolkit_paths.REPO_ROOT / "opencode" / ".config" / "opencode" / "plugins" / "security-gate.js"
GATES_LIB = toolkit_paths.REPO_ROOT / "scripts" / ".local" / "lib" / "claude-gates.mjs"
TOOLKIT_SCRIPTS = toolkit_paths.REPO_ROOT / "agent-toolkit" / "claude" / ".claude" / "scripts"

DRIVER = """
const [plugin_file, tool, args] = process.argv.slice(2);
const { SecurityGate } = await import(plugin_file);
const hooks = await SecurityGate({ directory: process.cwd() });
try {
  await hooks["tool.execute.before"]({ tool, sessionID: "s1" }, { args: JSON.parse(args) });
  console.log("pass");
} catch (error) {
  console.log(error.message);
}
"""

PRINT_GATES = """
const { PRE_TOOL_GATES } = await import(process.argv[1]);
console.log(JSON.stringify(Object.values(PRE_TOOL_GATES).flat()));
"""

DENY_AND_RECORD = """#!/bin/bash
cat > "$HOME/payload.json"
echo '{"hookSpecificOutput":{"permissionDecision":"deny","permissionDecisionReason":"no reading"}}'
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class OpencodeSecurityGateTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = pathlib.Path(scratch.name).resolve()
        self.gates_dir = self.root / "home" / ".claude" / "scripts"
        self.gates_dir.mkdir(parents=True)
        # Copied as .mjs, in the same layout, so any node loads the plugin and its relative import.
        self.plugin = self.root / "opencode" / ".config" / "opencode" / "plugins" / "security-gate.mjs"
        self.plugin.parent.mkdir(parents=True)
        shutil.copy(PLUGIN, self.plugin)
        lib_dir = self.root / "scripts" / ".local" / "lib"
        lib_dir.mkdir(parents=True)
        shutil.copy(GATES_LIB, lib_dir)
        self.driver = self.root / "driver.mjs"
        self.driver.write_text(DRIVER)

    def verdict(self, tool, args):
        environment = {**os.environ, "HOME": str(self.root / "home")}
        command = ["node", str(self.driver), str(self.plugin), tool, json.dumps(args)]
        finished = subprocess.run(command, capture_output=True, text=True, env=environment, timeout=60)
        self.assertEqual(finished.returncode, 0, finished.stderr)
        return finished.stdout.strip()

    def test_every_listed_gate_exists_in_the_toolkit(self):
        command = ["node", "--input-type=module", "-e", PRINT_GATES, GATES_LIB.as_uri()]
        finished = subprocess.run(command, capture_output=True, text=True, timeout=60)
        self.assertEqual(finished.returncode, 0, finished.stderr)
        gates = json.loads(finished.stdout)

        self.assertTrue(gates)
        missing = [gate for gate in gates if not (TOOLKIT_SCRIPTS / gate).is_file()]
        self.assertEqual(missing, [])

    def test_a_denied_read_is_blocked_with_the_hook_reason_and_claude_names(self):
        (self.gates_dir / "block-credential-read.sh").write_text(DENY_AND_RECORD)

        self.assertEqual(self.verdict("read", {"filePath": "~/notes"}), "no reading")

        payload = json.loads((self.root / "home" / "payload.json").read_text())
        self.assertEqual(payload["tool_name"], "Read")
        self.assertEqual(payload["tool_input"], {"file_path": str(self.root / "home" / "notes")})

    def test_a_read_of_the_process_environment_is_blocked(self):
        verdict = self.verdict("read", {"filePath": "/proc/self/environ"})

        self.assertIn("[proc_environ]", verdict)

    def test_a_read_of_a_password_file_the_hooks_let_through_is_blocked(self):
        verdict = self.verdict("grep", {"path": "/repo/vault/password", "pattern": "x"})

        self.assertIn("[read_creds]", verdict)

    def test_a_call_every_gate_passes_goes_through_and_a_gate_exit_2_blocks_with_its_stderr(self):
        (self.gates_dir / "bash-safety-gate.sh").write_text("exit 0\n")
        (self.gates_dir / "gates").mkdir()
        git_gate = self.gates_dir / "gates" / "git_discipline_gate.py"
        git_gate.write_text("")
        (self.gates_dir / "tools").mkdir()
        (self.gates_dir / "tools" / "hook-python").write_text(f'exec "{toolkit_paths.REAL_PYTHON}" "$@"\n')

        self.assertEqual(self.verdict("bash", {"command": "ls"}), "pass")

        git_gate.write_text("import sys\nsys.stderr.write('no git here\\n')\nsys.exit(2)\n")
        self.assertEqual(self.verdict("bash", {"command": "ls"}), "no git here")

    def test_a_write_under_the_workflows_folder_is_blocked(self):
        verdict = self.verdict("write", {"filePath": "/repo/.github/workflows/ci.yml", "content": "y"})

        self.assertIn("[write_protected]", verdict)

    def test_a_call_whose_gate_cannot_run_is_blocked(self):
        verdict = self.verdict("write", {"filePath": "/x", "content": "y"})

        self.assertIn("write-edit-safety-gate.sh exited 127 with no verdict", verdict)


if __name__ == "__main__":
    unittest.main()
