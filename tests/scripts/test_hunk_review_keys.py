"""Checks that no claude-review key is a default key of a built-in command in the installed hunk.

A built-in key wins over an extension's, so a colliding extension command never runs. The built-in keys are read
from the installed hunk's bundle; the test skips when hunk is not installed through npm.
"""

import json
import pathlib
import re
import shutil
import subprocess
import unittest

import toolkit_paths  # noqa: F401  (guards the real review row files for every test process)

EXTENSION = pathlib.Path(__file__).resolve().parents[2] / "hunk/.config/hunk/extensions/claude-review.ts"

# Built-in commands live in the review, view and app catalogs, one object literal each.
BUILTIN_COMMAND = re.compile(
    r'\{\s*id: "(hunk\.(?:app|review|view)\.[^"]+)",(?:(?!\n    \}).)*?defaultKeys: (\[(?:\s*"[^"]*",?)*\s*\])',
    re.S,
)

LIST_KEYS = r"""
const { default: activate } = await import(process.argv[1]);
const keys = {};
activate({
  registerFileView() {}, transformChangeset() {}, on() {}, log() {},
  registerCommand: (command) => { keys[command.id] = [command.key ?? []].flat(); },
});
console.log(JSON.stringify(keys));
"""


def normalized(chord):
    """`shift+x` and `X` are the same chord."""
    match = re.fullmatch(r"shift\+([a-z])", chord)
    return match.group(1).upper() if match else chord


def installed_hunk_bundle():
    npm = shutil.which("npm")
    if npm is None:
        return None
    result = subprocess.run([npm, "root", "-g"], capture_output=True, text=True, timeout=30)
    if result.returncode != 0:
        return None
    bundle = pathlib.Path(result.stdout.strip()) / "hunkdiff" / "dist" / "npm" / "main.js"
    return bundle if bundle.is_file() else None


class ClaudeReviewKeysTest(unittest.TestCase):
    def builtin_keys(self, bundle):
        owners = {}
        for match in BUILTIN_COMMAND.finditer(bundle.read_text()):
            for chord in json.loads(match.group(2)):
                owners.setdefault(normalized(chord), match.group(1))
        return owners

    def extension_keys(self):
        node = shutil.which("node")
        if node is None:
            self.skipTest("Node is not installed")
        result = subprocess.run(
            [node, "--experimental-strip-types", "--input-type=module", "-e", LIST_KEYS, EXTENSION.as_uri()],
            capture_output=True,
            text=True,
            timeout=20,
        )
        if result.returncode != 0 and "strip-types" in result.stderr:
            self.skipTest("Node 22.7+ is needed to load the TypeScript extension")
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout.splitlines()[-1])

    def test_no_claude_review_key_is_a_builtin_default_key(self):
        bundle = installed_hunk_bundle()
        if bundle is None:
            self.skipTest("hunk is not installed through npm")
        builtin = self.builtin_keys(bundle)
        self.assertIn("E", builtin, "the built-in catalog was not found in the hunk bundle")
        collisions = [
            f"{command_id} key {chord} is taken by {builtin[normalized(chord)]}"
            for command_id, chords in self.extension_keys().items()
            for chord in chords
            if normalized(chord) in builtin
        ]
        self.assertEqual(collisions, [])


if __name__ == "__main__":
    unittest.main()
