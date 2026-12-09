"""Checks for the review feed order in hunk's shared file-groups table: Code, Tests, Index, Migrations."""
import json
import pathlib
import shutil
import subprocess
import unittest

import toolkit_paths  # noqa: F401  (guards the real review row files for every test process)

DOTFILES_DIR = pathlib.Path(__file__).resolve().parents[2]
FILE_GROUPS = DOTFILES_DIR / "hunk" / ".config" / "hunk" / "extensions" / "lib" / "file-groups.ts"


def grouped_order(paths):
    """Runs groupedOrder in node over records that carry an id, so id passthrough is checked too."""
    script = (
        f"const {{ groupedOrder }} = await import({json.dumps(FILE_GROUPS.as_uri())});\n"
        "let text = '';\n"
        "for await (const chunk of process.stdin) { text += chunk; }\n"
        "const files = JSON.parse(text).map((path, id) => ({ path, id }));\n"
        "process.stdout.write(JSON.stringify(groupedOrder(files)));\n"
    )
    finished = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        input=json.dumps(paths),
        capture_output=True,
        text=True,
        timeout=60,
    )
    if finished.returncode != 0:
        raise AssertionError(finished.stdout + finished.stderr)
    return json.loads(finished.stdout)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class GroupedOrderTest(unittest.TestCase):
    def ordered_paths(self, paths):
        return [file["path"] for file in grouped_order(paths)]

    def test_feed_runs_code_tests_index_migrations_and_keeps_input_order_inside_a_group(self):
        paths = [
            "app/migrations/0002_b.py",
            "tests/test_a.py",
            "src/z.ts",
            "src/index.ts",
            "app/migrations/0001_a.py",
            "src/a.ts",
            "src/b.test.ts",
        ]

        expected = [
            "src/z.ts",
            "src/a.ts",
            "tests/test_a.py",
            "src/b.test.ts",
            "src/index.ts",
            "app/migrations/0002_b.py",
            "app/migrations/0001_a.py",
        ]
        self.assertEqual(self.ordered_paths(paths), expected)

    def test_migrations_init_is_migrations_not_index(self):
        paths = ["app/migrations/__init__.py", "app/__init__.py", "app/models.py"]

        expected = ["app/models.py", "app/__init__.py", "app/migrations/__init__.py"]
        self.assertEqual(self.ordered_paths(paths), expected)

    def test_fixture_directories_are_tests(self):
        paths = ["tests/fixtures/x.json", "src/fixture/y.json", "src/code.ts"]

        expected = ["src/code.ts", "tests/fixtures/x.json", "src/fixture/y.json"]
        self.assertEqual(self.ordered_paths(paths), expected)

    def test_tests_win_over_migrations(self):
        paths = ["app/migrations/test_0001.py", "app/migrations/0001_a.py", "src/a.ts"]

        expected = ["src/a.ts", "app/migrations/test_0001.py", "app/migrations/0001_a.py"]
        self.assertEqual(self.ordered_paths(paths), expected)

    def test_non_python_file_under_migrations_stays_code(self):
        paths = ["app/migrations/foo.ts", "tests/test_a.py"]

        expected = ["app/migrations/foo.ts", "tests/test_a.py"]
        self.assertEqual(self.ordered_paths(paths), expected)

    def test_other_fields_pass_through_untouched(self):
        files = grouped_order(["tests/test_a.py", "src/a.ts"])

        self.assertEqual(files, [{"path": "src/a.ts", "id": 1}, {"path": "tests/test_a.py", "id": 0}])


if __name__ == "__main__":
    unittest.main()
