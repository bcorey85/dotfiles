import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

import toolkit_paths  # noqa: F401  (guards the real review row files for every test process)

EXTENSION = pathlib.Path(__file__).resolve().parents[2] / "hunk/.config/hunk/extensions/claude-review.ts"


class HunkReviewNotesTest(unittest.TestCase):
    def test_saving_a_note_preserves_a_mirror_with_a_malformed_record(self):
        node = shutil.which("node")
        if node is None:
            self.skipTest("Node is not installed")
        version = subprocess.check_output([node, "--version"], text=True, timeout=10)
        if tuple(map(int, version[1:].split(".")[:2])) < (22, 7):
            self.skipTest("Node 22.7+ is needed to load the TypeScript extension")

        with tempfile.TemporaryDirectory() as root:
            subprocess.run(["git", "init", "-q", root], check=True, timeout=10)
            result = subprocess.run(
                [
                    node,
                    "--experimental-strip-types",
                    "--input-type=module",
                    "-e",
                    r"""
import assert from 'node:assert/strict';
import { appendFileSync, readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
const { default: activate } = await import(process.argv[1]);
const handlers = new Map();
const diagnostics = [];
activate({
  registerFileView() {}, registerCommand() {}, transformChangeset() {},
  on: (event, handler) => handlers.set(event, handler),
  log: (message) => diagnostics.push(message),
});
const save = (id) => handlers.get('note_created')({
  note: { id, filePath: 'example.txt', hunkIndex: 0, side: 'new', line: 1, body: id, draft: false },
}, { cwd: process.cwd() });
save('first');
save('second');
const dir = join(process.env.XDG_STATE_HOME, 'hunk-claude');
const mirror = join(dir, readdirSync(dir)[0]);
appendFileSync(mirror, '{malformed\n');
const original = readFileSync(mirror);
assert.equal(diagnostics.length, 0);
save('third');
assert.deepEqual(readFileSync(mirror), original, 'earlier notes must survive a failed mirror update');
assert.equal(diagnostics.length, 1, 'the note event should report the failure');
""",
                    EXTENSION.as_uri(),
                ],
                cwd=root,
                env={**os.environ, "XDG_STATE_HOME": root, "HUNK_REVIEW_PIDFILE": str(pathlib.Path(root) / "hunk.pid")},
                capture_output=True,
                text=True,
                timeout=10,
            )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
