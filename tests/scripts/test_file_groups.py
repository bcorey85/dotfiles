"""Checks for the review feed order in hunk's shared file-groups table: Contracts first, Generated last."""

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

    def test_docs_sit_between_tests_and_index(self):
        paths = ["src/index.ts", "README.md", "docs/guide.rst", "notes.TXT", "tests/test_a.py", "src/a.ts"]

        expected = ["src/a.ts", "tests/test_a.py", "README.md", "notes.TXT", "docs/guide.rst", "src/index.ts"]
        self.assertEqual(self.ordered_paths(paths), expected)

    def test_markdown_under_tests_stays_tests(self):
        paths = ["tests/fixtures/expected.md", "CHANGELOG.md"]

        expected = ["tests/fixtures/expected.md", "CHANGELOG.md"]
        self.assertEqual(self.ordered_paths(paths), expected)

    def test_files_cluster_by_directory_in_first_appearance_order(self):
        paths = ["src/b/x.ts", "src/a/y.ts", "src/b/z.ts", "top.ts", "src/a/w.ts"]

        expected = ["src/b/x.ts", "src/b/z.ts", "src/a/y.ts", "src/a/w.ts", "top.ts"]
        self.assertEqual(self.ordered_paths(paths), expected)

    def test_every_group_in_review_order(self):
        paths = [
            "package-lock.json",
            "app/migrations/0001_a.py",
            "src/index.ts",
            ".github/workflows/ci.yml",
            "README.md",
            "tests/test_a.py",
            "src/app.scss",
            "src/a.ts",
            "api/user.proto",
        ]

        expected = [
            "api/user.proto",
            "src/a.ts",
            "src/app.scss",
            "tests/test_a.py",
            "README.md",
            ".github/workflows/ci.yml",
            "src/index.ts",
            "app/migrations/0001_a.py",
            "package-lock.json",
        ]
        self.assertEqual(self.ordered_paths(paths), expected)

    def test_snapshots_and_lockfiles_are_generated_even_under_tests(self):
        paths = ["tests/__snapshots__/a.test.ts.snap", "nvim/lazy-lock.json", "uv.lock", "tests/test_a.py"]

        expected = ["tests/test_a.py", "tests/__snapshots__/a.test.ts.snap", "nvim/lazy-lock.json", "uv.lock"]
        self.assertEqual(self.ordered_paths(paths), expected)

    def test_generated_directory_is_generated(self):
        paths = ["src/generated/api.ts", "src/a.ts"]

        expected = ["src/a.ts", "src/generated/api.ts"]
        self.assertEqual(self.ordered_paths(paths), expected)

    def test_requirements_txt_is_config_not_docs(self):
        paths = ["requirements-dev.txt", "NOTES.txt"]

        expected = ["NOTES.txt", "requirements-dev.txt"]
        self.assertEqual(self.ordered_paths(paths), expected)

    def test_openapi_yaml_is_contracts_not_config(self):
        paths = ["config.yaml", "api/openapi.yaml", "Dockerfile"]

        expected = ["api/openapi.yaml", "config.yaml", "Dockerfile"]
        self.assertEqual(self.ordered_paths(paths), expected)

    def test_other_fields_pass_through_untouched(self):
        files = grouped_order(["tests/test_a.py", "src/a.ts"])

        self.assertEqual(files, [{"path": "src/a.ts", "id": 1}, {"path": "tests/test_a.py", "id": 0}])


if __name__ == "__main__":
    unittest.main()
