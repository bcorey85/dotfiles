"""Checks for code/check_discovery.py: the full check found from a repo's own files."""

import contextlib
import io
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.CODE_DIR))
import check_discovery
import check_scope

FRONTEND_LINT = "npm --prefix frontend run lint"


def assert_lint_and_make_test_are_separate_parts(test, command):
    # A failing lint step must not skip the repo's own tests.
    test.assertNotIn("npm run lint && make test", command)
    test.assertIn("PART package exit", command)
    test.assertIn("PART tests exit", command)


class CheckDiscoveryTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.repo = pathlib.Path(scratch.name)

    def write(self, name, text):
        (self.repo / name).write_text(text)

    def write_package(self, **package):
        self.write("package.json", json.dumps(package))

    def discovered(self):
        return check_discovery.discovered_check_command(self.repo)

    def test_a_makefile_check_target_gives_make_check_ahead_of_a_package_check_script(self):
        self.write("Makefile", ".PHONY: check\ncheck: lint test\n\t@echo ok\n")
        self.write_package(scripts={"check": "tsc"})

        self.assertEqual("make check", self.discovered())

    def test_a_makefile_with_no_check_or_test_target_gives_none(self):
        self.write("Makefile", ".PHONY: build\nbuild:\n\t@echo ok\n")

        self.assertIsNone(self.discovered())

    def test_a_unittest_repo_with_a_makefile_test_target_runs_make_test_not_a_pytest_guess(self):
        self.write("Makefile", ".PHONY: test\ntest:\n\tpython3 -m unittest discover -s tests\n")
        (self.repo / "tests").mkdir()
        (self.repo / ".venv" / "bin").mkdir(parents=True)
        (self.repo / ".venv" / "bin" / "python").write_text("")

        self.assertEqual("make test", self.discovered())

    def test_a_makefile_test_target_wins_over_a_package_test_script_and_its_runner_dependency(self):
        self.write("Makefile", "test:\n\t@echo ok\n")
        self.write_package(scripts={"lint": "eslint .", "test": "vitest"}, devDependencies={"vitest": "^2"})

        assert_lint_and_make_test_are_separate_parts(self, self.discovered())

    def test_a_package_test_script_wins_over_a_pytest_guess(self):
        self.write_package(scripts={"test": "node --test"})
        (self.repo / "tests").mkdir()

        self.assertEqual("npm test", self.discovered())

    def test_a_package_check_script_runs_with_the_package_manager_of_the_lock_file(self):
        self.write_package(scripts={"check": "tsc"})
        cases = [("npm", None), ("pnpm", "pnpm-lock.yaml"), ("yarn", "yarn.lock")]
        for manager, lock_file in cases:
            with self.subTest(manager=manager):
                for stale in ("pnpm-lock.yaml", "yarn.lock"):
                    (self.repo / stale).unlink(missing_ok=True)
                if lock_file:
                    self.write(lock_file, "")

                self.assertEqual(f"{manager} run check", self.discovered())

    def test_a_package_with_no_check_script_gets_its_lint_type_check_and_vitest_run(self):
        self.write("pnpm-lock.yaml", "")
        self.write_package(scripts={"lint": "eslint .", "typecheck": "tsc --noEmit"}, devDependencies={"vitest": "^2"})

        self.assertEqual("pnpm run lint && pnpm run typecheck && pnpm exec vitest run", self.discovered())

    def test_a_package_with_only_a_test_script_runs_it_with_the_package_manager(self):
        self.write("yarn.lock", "")
        self.write_package(scripts={"test": "node --test"})

        self.assertEqual("yarn test", self.discovered())

    def test_a_django_repo_gets_ruff_and_manage_py_test_through_the_lock_file_runner(self):
        self.write("manage.py", "")
        self.write("pyproject.toml", "[tool.ruff]\nline-length = 100\n")
        self.write("uv.lock", "")

        self.assertEqual("uv run ruff check && uv run python manage.py test --noinput", self.discovered())

    def test_a_shell_wrapper_manage_py_runs_through_its_shell_not_python(self):
        self.write("manage.py", '#!/usr/bin/env bash\ncd backend && python manage.py "$@"\n')
        self.write("Pipfile.lock", "{}")

        self.assertEqual("pipenv run bash manage.py test --noinput", self.discovered())

    def test_a_python_manage_py_with_a_shebang_runs_through_python(self):
        self.write("manage.py", "#!/usr/bin/env python\nimport sys\n")

        self.assertEqual("python3 manage.py test --noinput", self.discovered())

    def test_a_pytest_repo_gets_pytest(self):
        self.write("pytest.ini", "[pytest]\naddopts = -q\n")

        self.assertEqual("python3 -m pytest", self.discovered())

    def test_a_repo_with_no_recognised_file_gives_none(self):
        self.write("README.md", "# hi\n")

        self.assertIsNone(self.discovered())


class ChangedPathPartsTest(unittest.TestCase):
    # A repo with a package part (lint script) and a Python part (pytest).
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.repo = pathlib.Path(scratch.name)
        self.write("package.json", json.dumps({"scripts": {"lint": "eslint ."}}))
        self.write("pytest.ini", "[pytest]\naddopts = -q\n")

    def write(self, name, text):
        (self.repo / name).write_text(text)

    def discovered(self):
        return check_discovery.discovered_check_command(self.repo)

    def discovered_for(self, changed_paths):
        return check_discovery.discovered_check_command(self.repo, changed_paths)

    def assert_runs_each_part_alone(self, command):
        self.assertIn("npm run lint", command)
        self.assertIn("python3 -m pytest", command)
        self.assertIn("FAILED PARTS:", command)

    def test_a_frontend_only_change_gives_only_the_package_part(self):
        paths = ["src/App.tsx", "src/app.css", "package.json"]
        self.assertEqual("npm run lint", self.discovered_for(paths))

    def test_a_backend_only_change_gives_only_the_python_part(self):
        paths = ["app/views.py", "pytest.ini", "requirements.txt"]
        self.assertEqual("python3 -m pytest", self.discovered_for(paths))

    def test_a_template_or_fixture_change_runs_both_parts(self):
        for paths in (["app/templates/page.html"], ["app/fixtures/seed.json"], ["app/templates/page.html", "a.py"]):
            with self.subTest(paths=paths):
                self.assert_runs_each_part_alone(self.discovered_for(paths))

    def test_a_root_config_change_runs_both_parts(self):
        for paths in (
            ["Makefile.local"],
            ["pnpm-lock.yaml"],
            [".github/workflows/ci.yml"],
            ["src/App.tsx", "Makefile.local"],
        ):
            with self.subTest(paths=paths):
                self.assert_runs_each_part_alone(self.discovered_for(paths))

    def test_a_code_file_under_a_docs_folder_keeps_its_kind(self):
        paths = ["src/docs/Page.tsx", "app/views.py"]
        self.assert_runs_each_part_alone(self.discovered_for(paths))

    def test_doc_paths_beside_frontend_files_do_not_widen_the_check_to_every_part(self):
        paths = ["src/App.tsx", "docs/plans/x/plan.md"]
        self.assertEqual("npm run lint", self.discovered_for(paths))

    def test_doc_paths_beside_python_files_do_not_widen_the_check_to_every_part(self):
        paths = ["app/views.py", "docs/x.md"]
        self.assertEqual("python3 -m pytest", self.discovered_for(paths))

    def test_a_non_markdown_file_under_docs_still_widens_the_check_to_every_part(self):
        self.assert_runs_each_part_alone(self.discovered_for(["src/App.tsx", "docs/openapi.yaml"]))

    def test_a_markdown_file_outside_docs_widens_the_check_to_every_part(self):
        self.assert_runs_each_part_alone(self.discovered_for(["src/App.tsx", "README.md"]))

    def test_a_docs_only_change_runs_every_part(self):
        self.assert_runs_each_part_alone(self.discovered_for(["docs/plans/x/plan.md", "docs/x.md"]))

    def test_no_changed_paths_given_runs_both_parts(self):
        self.assert_runs_each_part_alone(self.discovered_for(None))
        self.assert_runs_each_part_alone(self.discovered_for([]))
        self.assert_runs_each_part_alone(self.discovered())

    def test_frontend_and_backend_changes_run_both_parts(self):
        self.assert_runs_each_part_alone(self.discovered_for(["src/a.ts", "app/b.py"]))

    def test_a_change_that_touches_no_existing_part_runs_no_guessed_part(self):
        pathlib.Path(self.repo / "package.json").unlink()

        self.assertIsNone(self.discovered_for(["src/App.tsx"]))

    def test_the_repos_own_test_command_is_a_part_of_its_own(self):
        self.write("Makefile", "test:\n\t@echo ok\n")

        command = self.discovered_for(["src/App.tsx"])

        assert_lint_and_make_test_are_separate_parts(self, command)

    def test_the_repos_own_test_command_runs_when_no_guessed_part_is_touched(self):
        pathlib.Path(self.repo / "package.json").unlink()
        self.write("Makefile", "test:\n\t@echo ok\n")

        self.assertEqual("make test", self.discovered_for(["src/App.tsx"]))


class FrontendInSubfolderTest(unittest.TestCase):
    # A Django repo whose only package.json sits in frontend/: its root gives no package part, and a change under
    # frontend/ gives one.
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.repo = pathlib.Path(scratch.name)
        (self.repo / "manage.py").write_text("#!/usr/bin/env python\nimport sys\n")
        (self.repo / "frontend" / "src").mkdir(parents=True)
        (self.repo / "frontend" / "package.json").write_text(json.dumps({"scripts": {"lint": "eslint ."}}))
        (self.repo / "frontend" / "src" / "App.tsx").write_text("export const App = () => null\n")

    def discovered_for(self, changed_paths):
        return check_discovery.discovered_check_command(self.repo, changed_paths)

    def commit_notes_paths(self, text):
        (self.repo / ".claude").mkdir()
        (self.repo / ".claude" / "notes-paths").write_text(text)
        git = ["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@example.com"]
        subprocess.run([*git, "init", "-q"], check=True)
        subprocess.run([*git, "add", ".claude/notes-paths"], check=True)
        subprocess.run([*git, "commit", "-q", "-m", "notes paths"], check=True)

    def write_frontend_package(self, folder="frontend", **package):
        (self.repo / folder).mkdir(parents=True, exist_ok=True)
        (self.repo / folder / "package.json").write_text(json.dumps(package))

    def test_a_frontend_file_with_a_plan_doc_discovers_the_frontend_command_and_no_backend_command(self):
        paths = ["frontend/src/App.tsx", "docs/plans/x/plan.md"]
        self.assertEqual(FRONTEND_LINT, self.discovered_for(paths))

    def test_other_files_of_the_frontend_folder_beside_a_plan_doc_discover_the_frontend_command_only(self):
        paths = [
            "frontend/src/locales/en.json",
            "frontend/package-lock.json",
            "frontend/pnpm-lock.yaml",
            "frontend/tsconfig.json",
            "frontend/index.html",
            "frontend/.eslintrc",
            "docs/plans/x/plan.md",
        ]
        for path in paths[:-1]:
            with self.subTest(path=path):
                self.assertEqual(FRONTEND_LINT, self.discovered_for([path]))
        self.assertEqual(FRONTEND_LINT, self.discovered_for(paths))

    def test_a_frontend_package_gets_its_lint_type_check_and_test_steps_in_order(self):
        self.write_frontend_package(scripts={"lint": "eslint .", "typecheck": "tsc", "test": "vitest run"})

        command = self.discovered_for(["frontend/src/App.tsx"])

        self.assertEqual(
            "npm --prefix frontend run lint && npm --prefix frontend run typecheck && npm --prefix frontend test",
            command,
        )

    def test_a_frontend_package_without_scripts_gets_eslint_tsc_and_its_test_runner(self):
        self.write_frontend_package(devDependencies={"eslint": "^9", "vitest": "^2"})
        (self.repo / "frontend" / "pnpm-lock.yaml").write_text("")
        (self.repo / "frontend" / "tsconfig.json").write_text("{}")

        command = self.discovered_for(["frontend/src/App.tsx"])

        self.assertEqual(
            "pnpm -C frontend exec eslint . && pnpm -C frontend exec tsc --noEmit && pnpm -C frontend exec vitest run",
            command,
        )

    def test_the_package_manager_is_the_folders_lock_file_else_the_roots(self):
        (self.repo / "yarn.lock").write_text("")
        self.assertEqual("yarn --cwd frontend run lint", self.discovered_for(["frontend/src/App.tsx"]))

        (self.repo / "frontend" / "pnpm-lock.yaml").write_text("")
        self.assertEqual("pnpm -C frontend run lint", self.discovered_for(["frontend/src/App.tsx"]))

    def test_npm_binary_steps_of_a_nested_package_run_in_the_package_folder(self):
        self.write_frontend_package(scripts={"lint": "eslint ."}, devDependencies={"vitest": "^2"})
        (self.repo / "frontend" / "tsconfig.json").write_text("{}")

        command = self.discovered_for(["frontend/src/App.tsx"])

        self.assertEqual(
            "npm --prefix frontend run lint && (cd frontend && npm exec -- tsc --noEmit) "
            "&& (cd frontend && npm exec -- vitest run)",
            command,
        )

    def test_an_npm_nested_package_with_tool_dependencies_and_no_scripts_gives_a_check(self):
        self.write_frontend_package(devDependencies={"vitest": "^2"})

        command = self.discovered_for(["frontend/src/App.tsx"])

        self.assertEqual("(cd frontend && npm exec -- vitest run)", command)
        self.assertEqual("whole", check_scope.command_check_scope(command, self.repo))
        self.assertTrue(check_scope.runs_tests(command))

    def test_a_repo_with_its_own_test_command_runs_it_and_no_frontend_test_step(self):
        self.write_frontend_package(scripts={"lint": "eslint .", "test": "vitest run"})
        (self.repo / "Makefile").write_text("test:\n\t@echo ok\n")

        command = self.discovered_for(["frontend/src/App.tsx"])

        self.assertIn("PART package exit", command)
        self.assertIn("npm --prefix frontend run lint", command)
        self.assertNotIn("npm --prefix frontend test", command)
        self.assertIn("make test", command)
        self.assertNotIn("manage.py", command)

    def test_a_frontend_and_a_python_change_run_both_parts(self):
        command = self.discovered_for(["frontend/src/App.tsx", "app/b.py"])

        self.assertIn("npm --prefix frontend run lint", command)
        self.assertIn("manage.py test", command)
        self.assertIn("PART package exit", command)
        self.assertIn("PART python exit", command)

    def test_each_changed_package_folder_adds_its_steps_in_sorted_order(self):
        self.write_frontend_package("admin", scripts={"lint": "eslint ."})

        command = self.discovered_for(["frontend/src/App.tsx", "admin/main.ts"])

        self.assertEqual("npm --prefix admin run lint && npm --prefix frontend run lint", command)

    def test_a_notes_only_change_under_the_frontend_folder_selects_no_frontend_step(self):
        self.commit_notes_paths("frontend/notes/\n")

        command = self.discovered_for(["frontend/notes/x.md"])

        self.assertNotIn("npm --prefix", command)
        self.assertIn("manage.py test", command)

    def test_a_folders_own_npm_lock_file_beats_the_roots_manager(self):
        for root_lock in ("yarn.lock", "pnpm-lock.yaml"):
            with self.subTest(root_lock=root_lock):
                (self.repo / root_lock).write_text("")
                (self.repo / "frontend" / "package-lock.json").write_text("")
                self.assertEqual("npm --prefix frontend run lint", self.discovered_for(["frontend/src/App.tsx"]))
                (self.repo / root_lock).unlink()

    def test_a_docs_only_change_selects_no_frontend_step(self):
        python_part_only = self.discovered_for([])
        self.assertIn("manage.py test", python_part_only)
        self.assertEqual(python_part_only, self.discovered_for(["docs/plans/x/plan.md"]))
        for path in ("frontend/README.md", "frontend/docs/x.txt", "frontend/docs/g.md"):
            with self.subTest(path=path):
                self.assertIsNone(self.discovered_for([path]))

    def test_a_package_source_file_under_a_docs_folder_selects_its_folder(self):
        (self.repo / "frontend" / "docs").mkdir()
        (self.repo / "frontend" / "docs" / "Page.tsx").write_text("export default 1\n")

        self.assertEqual(FRONTEND_LINT, self.discovered_for(["frontend/docs/Page.tsx"]))

    def test_a_root_package_with_steps_wins_over_a_nested_package(self):
        (self.repo / "package.json").write_text(json.dumps({"scripts": {"lint": "eslint ."}}))

        self.assertEqual("npm run lint", self.discovered_for(["frontend/src/App.tsx"]))

    def test_a_python_file_under_the_frontend_folder_selects_no_frontend_step(self):
        self.assertEqual(self.discovered_for(["scripts/gen.py"]), self.discovered_for(["frontend/scripts/gen.py"]))

    def test_a_frontend_package_with_nothing_to_run_discovers_none(self):
        self.write_frontend_package()

        self.assertIsNone(self.discovered_for(["frontend/src/App.tsx"]))

    def test_a_json_file_outside_the_frontend_folder_still_counts_for_the_python_part(self):
        self.assertIn("manage.py test", self.discovered_for(["templates/data.json"]))
        self.assertIn("manage.py test", self.discovered_for(["frontend/src/App.tsx", "app/b.py"]))

    def test_a_python_file_under_the_frontend_folder_still_counts_for_the_python_part(self):
        self.assertIn("manage.py test", self.discovered_for(["frontend/scripts/gen.py"]))

    def test_a_declared_notes_path_inside_the_frontend_folder_is_a_notes_path_not_a_package_path(self):
        self.commit_notes_paths("frontend/notes/\n")

        command = self.discovered_for(["frontend/notes/x.md"])

        self.assertIsNotNone(command)
        self.assertIn("manage.py test", command)
        self.assertEqual(FRONTEND_LINT, self.discovered_for(["frontend/src/App.tsx", "frontend/notes/x.md"]))

    def test_a_deeper_package_folder_counts_for_the_package_part_alone(self):
        (self.repo / "apps" / "web").mkdir(parents=True)
        (self.repo / "apps" / "web" / "package.json").write_text("{}")

        self.assertIsNone(self.discovered_for(["apps/web/en.json"]))

    def test_a_python_change_beside_a_root_package_json_runs_only_the_python_part(self):
        (self.repo / "package.json").write_text(json.dumps({"scripts": {"lint": "eslint ."}}))
        (self.repo / "app").mkdir()

        command = self.discovered_for(["app/b.py"])

        self.assertIn("manage.py test", command)
        self.assertNotIn("eslint", command)

    def test_the_own_test_command_runs_beside_the_frontend_part_when_the_change_touches_no_python_part(self):
        (self.repo / "Makefile").write_text("test:\n\t@echo ok\n")
        paths = ["frontend/src/App.tsx", "docs/plans/x/plan.md"]

        command = self.discovered_for(paths)

        self.assertIn("npm --prefix frontend run lint", command)
        self.assertIn("make test", command)
        self.assertNotIn("manage.py", command)

    def test_a_declared_notes_path_beside_a_frontend_file_does_not_widen_the_check(self):
        paths = ["frontend/src/App.tsx", "planning/x/plan.md"]
        self.assertIn("manage.py test", self.discovered_for(paths))

        self.commit_notes_paths("planning/\n")

        self.assertEqual(FRONTEND_LINT, self.discovered_for(paths))

    def test_a_change_of_declared_notes_paths_only_runs_every_part(self):
        self.commit_notes_paths("planning/\n")

        command = self.discovered_for(["planning/x/plan.md"])

        self.assertIsNotNone(command)
        self.assertIn("manage.py test", command)

    def test_a_bad_notes_list_prints_its_errors_and_declares_no_entries(self):
        self.commit_notes_paths("../outside/\n")
        paths = ["frontend/src/App.tsx", "planning/x/plan.md"]

        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            command = check_discovery.discovered_check_command(self.repo, paths)

        self.assertIn("[check-discovery] ", stderr.getvalue())
        self.assertIn(".claude/notes-paths", stderr.getvalue())
        self.assertIn("manage.py test", command)

    def test_a_bad_notes_list_prints_each_error_once_however_often_the_parts_are_discovered(self):
        self.commit_notes_paths("../outside/\n")
        paths = ["frontend/src/App.tsx", "planning/x/plan.md"]

        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            first = check_discovery.discovered_check_command(self.repo, paths)
            second = check_discovery.discovered_check_command(self.repo, paths)

        printed = [line for line in stderr.getvalue().splitlines() if line.startswith("[check-discovery] ")]
        self.assertEqual(len(printed), len(set(printed)))
        self.assertTrue(printed)
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
