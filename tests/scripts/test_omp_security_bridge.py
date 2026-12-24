"""The omp hook hands each tool call to the Claude Code hooks and returns their block."""

import os
import pathlib
import subprocess
import tempfile
import unittest

import toolkit_paths
from stubs import node_with_type_stripping

BRIDGE = toolkit_paths.REPO_ROOT / "omp" / ".omp" / "agent" / "hooks" / "pre" / "claude-security-bridge.ts"

GATE_DENYING_SECRETS = """#!/bin/bash
if grep -q secret; then
    echo '{"hookSpecificOutput":{"permissionDecision":"deny","permissionDecisionReason":"no reading"}}'
fi
"""

DRIVER = """
import assert from 'node:assert/strict';
const { default: bridge } = await import(process.argv[1]);
const handlers = new Map();
bridge({ on: (event, handler) => handlers.set(event, handler) });
const call = (toolName, input) => handlers.get('tool_call')({ toolName, input }, { cwd: process.cwd() });
const blocked = { block: true, reason: 'no reading' };
assert.deepEqual(await call('read', { path: '/repo/secret' }), blocked);
assert.equal(await call('read', { path: '/repo/notes' }), undefined);
assert.deepEqual(await call('ast_edit', { paths: ['/repo/notes', '/repo/secret'] }), blocked);
"""


class OmpSecurityBridgeTest(unittest.TestCase):
    def test_a_denied_path_blocks_the_call_and_a_passing_one_does_not(self):
        node = node_with_type_stripping()
        if node is None:
            self.skipTest("Node 22.7+ is needed to load the TypeScript hook")

        with tempfile.TemporaryDirectory() as home:
            gates_dir = pathlib.Path(home) / ".claude" / "scripts"
            gates_dir.mkdir(parents=True)
            for gate in ("block-credential-read.sh", "write-edit-safety-gate.sh"):
                (gates_dir / gate).write_text(GATE_DENYING_SECRETS)

            finished = subprocess.run(
                [node, "--experimental-strip-types", "--input-type=module", "-e", DRIVER, BRIDGE.as_uri()],
                cwd=home,
                env={**os.environ, "HOME": home},
                capture_output=True,
                text=True,
                timeout=60,
            )

        self.assertEqual(finished.returncode, 0, finished.stderr)


if __name__ == "__main__":
    unittest.main()
