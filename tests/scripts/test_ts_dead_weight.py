"""Tests for lib/ts_dead_weight.py: dead exports and single-caller forwarding wrappers in TS/JS diffs."""

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import toolkit_paths

SCRIPT = pathlib.Path(os.environ.get("TS_DEAD_WEIGHT_PATH") or toolkit_paths.LIB_DIR / "ts_dead_weight.py")


def git(repo, *args):
    done = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True)
    return done.stdout.strip()


class TsDeadWeightTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repo = pathlib.Path(self.temp.name)
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "user.name", "test")
        git(self.repo, "config", "user.email", "test@example.com")
        (self.repo / "README.md").write_text("init\n")
        git(self.repo, "add", "README.md")
        git(self.repo, "commit", "-q", "-m", "init")

    def write(self, relpath, content):
        target = self.repo / relpath
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)

    def run_cli(self, base="HEAD"):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--repo", str(self.repo), "--base", base],
            capture_output=True,
            text=True,
        )

    def test_flags_dead_export_used_only_by_its_own_test_and_allows_imported_export(self):
        self.write(
            "src/numbers.ts",
            "export function uniqueSortedNumbers(xs: number[]) { return [...new Set(xs)].sort(); }\n"
            "export function usedHelper(x: number) { return x + 1; }\n",
        )
        self.write(
            "src/numbers.test.ts",
            "import { uniqueSortedNumbers } from './numbers';\nuniqueSortedNumbers([1]);\n",
        )
        self.write("src/consumer.ts", "import { usedHelper } from './numbers';\nexport const out = usedHelper(1);\n")
        self.write("src/app.ts", "import { out } from './consumer';\nconsole.log(out);\n")

        done = self.run_cli()
        self.assertEqual(done.returncode, 1, done.stderr)
        entries = json.loads(done.stdout)["entries"]
        names = [(entry["kind"], entry["name"]) for entry in entries]
        self.assertIn(("dead-export", "uniqueSortedNumbers"), names)
        self.assertNotIn(("dead-export", "usedHelper"), names)

    def test_flags_single_caller_forwarding_wrapper_and_skips_multi_caller_wrapper(self):
        self.write(
            "src/cache.ts",
            "function readJsonOrNull(p: string) { return p ? {} : null; }\n"
            "function loadCache(p: string) {\n"
            "  return readJsonOrNull(p);\n"
            "}\n"
            "function loadShared(p: string) {\n"
            "  return readJsonOrNull(p);\n"
            "}\n"
            "const a = loadCache('x');\n"
            "const b = loadShared('y');\n"
            "const c = loadShared('z');\n"
            "console.log(a, b, c);\n",
        )

        done = self.run_cli()
        self.assertEqual(done.returncode, 1, done.stderr)
        entries = json.loads(done.stdout)["entries"]
        names = [(entry["kind"], entry["name"]) for entry in entries]
        self.assertIn(("single-caller-forwarder", "loadCache"), names)
        self.assertNotIn(("single-caller-forwarder", "loadShared"), names)

    def test_clean_diff_exits_zero(self):
        self.write("src/a.ts", "export function used(x: number) { const y = x + 1; return y; }\n")
        self.write("src/b.ts", "import { used } from './a';\nconsole.log(used(1));\n")

        done = self.run_cli()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["entries"], [])


if __name__ == "__main__":
    unittest.main()
