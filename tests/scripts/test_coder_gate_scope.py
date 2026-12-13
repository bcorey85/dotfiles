"""Coder gate command scope, package folders and Bash refusals."""

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from coder_gate_test_support import GATE_SCRIPT, GIT_IDENTITY, load_gate_module

sys.path.insert(0, str(GATE_SCRIPT.parent.parent / "lib"))
import check_scope


class CommandCheckScopeTests(unittest.TestCase):
    def setUp(self):
        temp_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temp_directory.cleanup)
        self.project = pathlib.Path(temp_directory.name)
        self.gate = load_gate_module()

    def write_makefile(self, text, folder="", name="Makefile"):
        makefile_folder = self.project / folder
        makefile_folder.mkdir(parents=True, exist_ok=True)
        (makefile_folder / name).write_text(text)

    def scope(self, command):
        return check_scope.command_check_scope(command, self.project)

    def test_an_npm_prefix_exec_step_scopes_against_the_callers_folder(self):
        scanned_cwds = {}

        def record_cwd(simple_command, scan, assigned_names):
            scanned_cwds[simple_command.written_command] = simple_command.cwd

        with mock.patch.object(check_scope, "scan_words", record_cwd):
            check_scope.scan_command("npm --prefix pkg exec -- vitest run x", self.project, check_scope.CheckScan())
            check_scope.scan_command("pnpm -C pkg exec vitest run x", self.project, check_scope.CheckScan())

        self.assertEqual(self.project, scanned_cwds["npm --prefix pkg exec -- vitest run x"])
        self.assertEqual(self.project / "pkg", scanned_cwds["pnpm -C pkg exec vitest run x"])

    def test_a_directory_only_test_path_is_whole_only_when_it_is_the_repos_test_root(self):
        (self.project / "tests/unit").mkdir(parents=True)
        (self.project / "spec").mkdir()
        (self.project / "src/tests").mkdir(parents=True)
        cases = {
            "pytest tests/": "whole",
            "pytest tests": "whole",
            "pytest ./tests": "whole",
            "python -m pytest -q tests/": "whole",
            "pytest tests/unit": "targeted",
            "pytest tests/unit/": "targeted",
            "pytest tests/test_x.py": "targeted",
            "pytest src/tests": "targeted",
            "pytest spec": "targeted",
            "pytest tests/ --ignore=tests/slow": "targeted",
            "pytest tests/ -k slow": "targeted",
            "pytest tests/ tests/unit": "targeted",
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(expected, self.scope(command))

    def test_a_selection_flag_with_its_value_attached_and_a_rerun_flag_are_a_scope(self):
        cases = {
            "pytest -kfoo": "targeted",
            "uv run pytest -kfoo": "targeted",
            "pytest -mslow": "targeted",
            "npm test -- --testNamePattern=foo": "targeted",
            "npx jest --testPathPattern=src": "targeted",
            "pytest --lf": "targeted",
            "pytest --last-failed": "targeted",
            "pytest --sw": "targeted",
            "pytest --collect-only": "targeted",
            "pytest -q": "whole",
            "python -m unittest tests.test_a": "targeted",
            "python -m unittest -v tests.test_a": "targeted",
            "python -m unittest": "none",
            "python -m unittest discover": "none",
            "python -m unittest -v discover -s tests": "none",
            "python -m unittest -kfoo": "targeted",
            "python -m unittest discover -k foo": "targeted",
            "python -m unittest discover -s tests -p test_a*.py": "targeted",
            "python -m unittest discover tests test_a.py": "targeted",
            "python -m unittest discover tests": "none",
            "npx vitest run --test-name-pattern=foo": "targeted",
            "bun test --test-name-pattern=foo": "targeted",
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(expected, self.scope(command))

    def test_a_test_root_folder_is_a_path_for_a_javascript_test_run(self):
        (self.project / "tests").mkdir()

        for command in ("npx jest tests", "vitest tests", "npm test tests", "bun test tests"):
            with self.subTest(command):
                self.assertEqual("targeted", self.scope(command))

    def test_a_directory_only_test_path_is_whole_only_when_the_paths_cover_every_test_root(self):
        (self.project / "spec").mkdir()
        (self.project / "integration").mkdir()
        (self.project / "pytest.ini").write_text("[pytest]\ntestpaths = spec integration\n")
        cases = {
            "pytest spec": "targeted",
            "pytest integration/": "targeted",
            "pytest spec integration": "whole",
            "pytest integration ./spec/": "whole",
            "pytest spec integration -k slow": "targeted",
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(expected, self.scope(command))

    def test_a_flagged_command_is_scanned_in_its_flag_folder_with_the_bare_words(self):
        scanned = []
        scan = check_scope.CheckScan()
        with mock.patch.object(check_scope, "scan_words", side_effect=lambda command, *_: scanned.append(command)):
            check_scope.scan_command("pnpm -C pkg exec vitest run a.test.ts", str(self.project), scan)
            check_scope.scan_command("cd pkg && pnpm exec vitest run a.test.ts", str(self.project), scan)

        flagged, changed_directory = scanned
        self.assertEqual(self.project / "pkg", pathlib.Path(flagged.cwd))
        self.assertEqual(["pnpm", "exec", "vitest", "run", "a.test.ts"], flagged.words)
        self.assertEqual(changed_directory.words, flagged.words)
        self.assertEqual(pathlib.Path(changed_directory.cwd), pathlib.Path(flagged.cwd))

    def test_a_flagged_command_naming_every_test_root_of_its_flag_folder_reads_as_whole(self):
        package = self.project / "pkg"
        (package / "spec").mkdir(parents=True)
        (package / "integration").mkdir()
        (package / "pytest.ini").write_text("[pytest]\ntestpaths = spec integration\n")
        # Only a pytest run reads test roots, and no folder-flag package manager runs pytest, so the scope is read at
        # the scan: the flagged form hands the scope reader the same folder and words as the `cd` form, and
        # that folder holds the test roots the words name.
        scanned = []
        for path_words in ("spec integration", "spec"):
            scanned.clear()
            scan = check_scope.CheckScan()
            with mock.patch.object(check_scope, "scan_words", side_effect=lambda command, *_: scanned.append(command)):
                check_scope.scan_command(f"pnpm -C pkg exec pytest {path_words}", str(self.project), scan)
                check_scope.scan_command(f"cd pkg && pnpm exec pytest {path_words}", str(self.project), scan)

            flagged, changed_directory = scanned
            self.assertEqual(changed_directory.words, flagged.words, path_words)
            self.assertEqual(pathlib.Path(changed_directory.cwd), pathlib.Path(flagged.cwd), path_words)
            self.assertEqual({"spec", "integration"}, check_scope.test_root_directories(flagged.cwd), path_words)
            self.assertEqual(
                check_scope.direct_check_scope(changed_directory.words, changed_directory.cwd),
                check_scope.direct_check_scope(flagged.words, flagged.cwd),
                path_words,
            )

    def test_a_tests_folder_beside_the_testpaths_is_not_a_test_root(self):
        (self.project / "tests").mkdir()
        (self.project / "spec").mkdir()
        (self.project / "pytest.ini").write_text("[pytest]\ntestpaths = spec\n")
        cases = {
            "pytest spec": "whole",
            "pytest tests": "targeted",
            "pytest spec tests": "targeted",
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(expected, self.scope(command))

    def test_testpaths_globs_name_the_test_root_folders_they_match(self):
        (self.project / "tests/unit").mkdir(parents=True)
        (self.project / "tests/slow").mkdir()
        (self.project / "pkg_a/tests").mkdir(parents=True)
        (self.project / "pkg_b/tests").mkdir(parents=True)
        configs = {
            "tests/*": {
                "pytest tests/unit tests/slow": "whole",
                "pytest tests/unit": "targeted",
                "pytest tests": "targeted",
            },
            "pkg_*/tests": {"pytest pkg_a/tests pkg_b/tests": "whole", "pytest pkg_a/tests": "targeted"},
        }
        for testpaths, cases in configs.items():
            (self.project / "pytest.ini").write_text(f"[pytest]\ntestpaths = {testpaths}\n")
            for command, expected in cases.items():
                with self.subTest(testpaths=testpaths, command=command):
                    self.assertEqual(expected, self.scope(command))

    def test_testpaths_naming_a_file_keep_the_file_as_a_test_root(self):
        (self.project / "tests").mkdir()
        (self.project / "test_smoke.py").write_text("")
        (self.project / "pytest.ini").write_text("[pytest]\ntestpaths = tests test_smoke.py\n")
        cases = {"pytest tests": "targeted", "pytest tests test_smoke.py": "whole"}
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(expected, self.scope(command))

    def test_a_directory_only_test_path_with_no_tests_folder_is_targeted(self):
        self.assertEqual("targeted", self.scope("pytest tests/"))

    def test_the_pytest_testpaths_of_the_repo_are_a_test_root(self):
        (self.project / "spec").mkdir()
        configs = {
            "pytest.ini": "[pytest]\ntestpaths = spec\n",
            "tox.ini": "[pytest]\ntestpaths =\n    spec\n",
            "setup.cfg": "[tool:pytest]\ntestpaths = spec\n",
            "pyproject.toml": "[tool.pytest.ini_options]\ntestpaths = ['spec']\n",
        }
        for name, text in configs.items():
            with self.subTest(name):
                config_file = self.project / name
                config_file.write_text(text)
                try:
                    self.assertEqual("whole", self.scope("pytest spec"))
                    self.assertEqual("whole", self.scope("pytest spec/"))
                finally:
                    config_file.unlink()

    def test_a_test_root_folder_is_a_path_for_a_lint_run(self):
        (self.project / "tests").mkdir()

        for command in ("ruff check tests", "eslint tests", "npm run lint tests"):
            with self.subTest(command):
                self.assertEqual("targeted", self.scope(command))

    def test_a_pyproject_testpaths_string_is_a_test_root(self):
        (self.project / "spec").mkdir()
        (self.project / "pyproject.toml").write_text("[tool.pytest.ini_options]\ntestpaths = 'spec'\n")

        self.assertEqual("whole", self.scope("pytest spec"))

    def test_a_pyproject_that_cannot_be_read_names_no_testpaths(self):
        (self.project / "spec").mkdir()
        (self.project / "pyproject.toml").write_text("[tool.pytest.ini_options\n")

        self.assertEqual("targeted", self.scope("pytest spec"))

    def test_a_direct_command_is_judged_whole_targeted_or_none(self):
        cases = {
            "pytest": "whole",
            "npm run build": "whole",
            "FOO=1 pytest .": "whole",
            "pytest tests/test_x.py": "targeted",
            "jest --onlyChanged": "targeted",
            "git status": "none",
            "pytest 'unclosed": "unresolved",
            "poetry run pytest": "whole",
            "pipenv run pytest": "whole",
            "poetry run pytest tests/test_x.py": "targeted",
            ".venv/bin/python -m pytest": "whole",
            ".venv/bin/python -m pytest tests/test_x.py": "targeted",
            "python manage.py test": "whole",
            "pipenv run python manage.py test": "whole",
            "python manage.py test --noinput": "whole",
            "python manage.py test app.tests": "targeted",
            "python manage.py migrate": "none",
            "python manage.py test -v 2": "whole",
            "python manage.py test --settings x": "whole",
            "./manage.py test": "whole",
            "python backend/manage.py test": "whole",
            "poetry run python backend/manage.py test app.tests": "targeted",
            "python3.12 -m pytest": "whole",
            "uv run pytest": "whole",
            "timeout 60 docker exec c pytest": "whole",
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(expected, self.scope(command))

    def test_a_runner_read_by_its_flags_is_targeted_on_a_name_or_selector_and_none_without(self):
        targeted = (
            "cargo test empty_input",
            "cargo test tests/foo.rs",
            "cargo test -p core",
            "cargo test --package=core",
            "cargo test --test integration",
            "cargo test --test=integration",
            "cargo test --bench=parse",
            "cargo test --lib",
            "cargo test --doc",
            "cargo test --bins",
            "cargo nextest run parser",
            "cargo nextest run -E 'test(parser)'",
            "cargo nextest run -E='test(parser)'",
            "go test -run TestX ./...",
            "go test -run=TestX ./...",
            "go test ./pkg/...",
            "go test .",
            "rspec spec",
            "rspec -e login",
            "bundle exec rspec spec/models/user_spec.rb",
            "mypy src",
            "pyright src",
            "phpunit tests",
            "phpunit --filter testLogin",
            "phpunit --filter=testLogin",
            "bats -p test/login.bats",
            "docker compose exec web cargo test tests/x.rs",
            "mypy -p app",
            "go test -fuzz=FuzzParse",
            "mypy --module=app",
            "rspec --pattern=spec/models",
            "rspec --only-failures",
            "bats --filter=login",
            "cargo nextest run --skip=slow",
            "cargo nextest run --run-ignored only",
            "cargo nextest run --run-ignored=ignored-only",
            "cargo nextest run --partition hash:1/2",
            "cargo nextest run --partition=count:1/3",
            "cargo test -- --ignored",
            "npx rspec spec",
            "npx mypy src",
            "bunx mypy src",
            "phpunit --group=slow",
            "phpunit --testsuite=unit",
            "dotnet test --filter=Login",
            "bats --filter-tags=smoke",
            "rspec --tag=slow",
            "rspec --example=login",
            "go test -skip=TestX ./...",
            "mypy --package=app",
            "cargo nextest run --filterset='test(x)'",
            "cargo test --tests",
            "rspec --next-failure",
            "cargo test --bin=app",
            "cargo test --example=demo",
            "cargo test --examples",
            "cargo test --benches",
            "cargo nextest run --filter-expr=x",
            "tsc src/a.ts",
            "npx tsc src/a.ts",
        )
        whole_runs_read_none = (
            "mypy .",
            "pyright .",
            "rspec .",
            "phpunit .",
            "bats .",
            "dotnet test .",
            "cargo test",
            "cargo nextest run",
            "cargo +nightly test",
            "cargo test --manifest-path=/r/a/Cargo.toml",
            "cargo test --target-dir target/x",
            "cargo test --color always",
            "cargo clippy --workspace -- -D warnings",
            "go test ./...",
            "go vet -p 4 ./...",
            "go test -coverprofile cover/c.out ./...",
            "go build -o bin/app ./...",
            "go test -mod vendor ./...",
            "tsc -p packages/web/tsconfig.json",
            "npx tsc --project packages/web/tsconfig.json",
            "tsc -t es2020 --noEmit",
            "dotnet test --project src/App",
            "dotnet test --logger trx",
            "bats -p",
            "rspec --format documentation",
            "bundle exec rspec --format progress",
            "phpunit --configuration phpunit.xml",
            "mypy --python-version 3.11",
            "pyright --pythonversion 3.11",
            "go test -coverpkg ./pkg/... ./...",
            "go test -bench . ./...",
            "go test -benchtime 2s -trace t.out ./...",
            "go test -fuzztime 10s ./...",
            "phpunit -d memory_limit=1G",
            "cargo nextest run --retries 2",
            "phpunit --coverage-clover coverage.xml",
            "rspec --out results.txt .",
            "go test -buildmode pie ./...",
            "cargo test --workspace -- --format terse",
            "cargo test -- --logfile out.txt",
            "bats -j 4 .",
            "pyright --level error .",
            'dotnet test --collect "Code Coverage"',
            "cargo nextest run --run-ignored all",
            "cargo nextest run --run-ignored=default",
            "cargo nextest run -P ci",
            "phpunit --cache-directory .cache",
            "phpunit --processes 4",
            "phpunit --log-tap out.tap",
            "rspec --failure-exit-code 2",
            "rspec --deprecation-out log.txt",
            "rspec -O .rspec-ci",
            "dotnet test --results-directory out",
            "dotnet test -e CI=1",
            "dotnet test --blame-hang-timeout 5m",
            "mypy --always-true DEBUG .",
        )

        for command in targeted:
            with self.subTest(targeted=command):
                self.assertEqual("targeted", self.scope(command))

        # A whole run of these runners stays "none", so the coder gate lets a coder run it.
        for command in whole_runs_read_none:
            with self.subTest(whole=command):
                self.assertEqual("none", self.scope(command))

    def test_a_run_that_excludes_part_of_the_suite_is_targeted(self):
        excluding_runs = (
            "cargo clippy --workspace --exclude foo -- -D warnings",
            "cargo test --workspace --exclude=foo",
            "cargo nextest run --workspace --exclude foo",
            "mypy --exclude tests .",
            "mypy --exclude=tests .",
            "rspec --exclude-pattern spec/slow/**",
            "rspec --exclude-pattern=spec/slow/**",
            "phpunit --exclude-group slow",
            "phpunit --exclude-group=slow",
            "phpunit --exclude-filter=testSlow",
            "phpunit --exclude-testsuite unit",
            "phpunit --exclude-testsuite=unit",
            "bats --negative-filter=slow .",
            "python manage.py test --exclude-tag slow",
            "python manage.py test --exclude-tag=slow",
            "pytest --ignore=tests/slow",
            "pytest --ignore-glob=tests/slow*",
            "pytest --deselect=tests/test_a.py::t",
            "npx vitest run --exclude=src/slow",
            "npx jest --testPathIgnorePatterns=slow",
            "npm test -- --testPathIgnorePatterns=slow",
            "npm test -- --exclude-tag=slow",
            "yarn test --exclude-tag=slow",
            "npx eslint --ignore-pattern=src/gen .",
            "npx eslint --ignore-path=.eslintignore .",
            "ruff check --exclude=src/gen",
            "ruff check --extend-exclude=src/gen",
        )

        for command in excluding_runs:
            with self.subTest(command=command):
                self.assertEqual("targeted", self.scope(command))

    def test_a_run_with_a_flag_that_leaves_nothing_out_is_whole(self):
        whole_runs = (
            "pytest --import-mode=importlib",
            "npx vitest run --reporter=verbose",
            "npx eslint --max-warnings=0 .",
            "ruff check --output-format=github",
            "python manage.py test --settings=x",
            "ruff check --ignore=E501 .",
        )

        for command in whole_runs:
            with self.subTest(command=command):
                self.assertEqual("whole", self.scope(command))

    def test_make_scope_is_read_from_the_makefile(self):
        eight_deep = "".join(f"t{number}: t{number + 1}\n" for number in range(8)) + "t8:\n\tpytest\n"
        cases = [
            (
                "a runner wrapper is read through",
                {"Makefile": "test:\n\tpytest\n"},
                [("poetry run make test", "whole")],
            ),
            (
                "a recipe that runs the whole suite is whole",
                {"Makefile": "test:\n\tpytest\n"},
                [("make test", "whole")],
            ),
            (
                "a recipe that names a test file is targeted",
                {"Makefile": "test:\n\tpytest tests/test_x.py\n"},
                [("make test", "targeted")],
            ),
            (
                "no target runs the first goal",
                {"Makefile": ".PHONY: test lint\nlint:\n\truff check src\ntest:\n\tpytest\n"},
                [("make", "targeted")],
            ),
            (
                "no target honors the default goal variable",
                {"Makefile": ".DEFAULT_GOAL := test\nlint:\n\truff check src\ntest:\n\tpytest\n"},
                [("make", "whole")],
            ),
            (
                "prerequisites are followed",
                {"Makefile": "check: lint test\nlint:\n\truff check src\ntest:\n\t@pytest\n"},
                [("make check", "whole")],
            ),
            (
                "make recursion in a recipe is followed",
                {"Makefile": "all:\n\t$(MAKE) test\ntest:\n\t-pytest\n"},
                [("make all", "whole")],
            ),
            ("prerequisites that form a cycle end", {"Makefile": "a: b\nb: a\n"}, [("make a", "none")]),
            ("recursion deeper than the cap is unresolved", {"Makefile": eight_deep}, [("make t0", "unresolved")]),
            (
                "the directory option picks the makefile",
                {"sub/Makefile": "test:\n\tpytest\n", "Makefile": "test:\n\tpytest tests/a.py\n"},
                [
                    ("make -C sub test", "whole"),
                    ("make --directory=sub test", "whole"),
                    ("cd sub && make test", "whole"),
                    ("make test", "targeted"),
                ],
            ),
            (
                "the file option picks the makefile",
                {"ci.mk": "test:\n\tpytest\n", "Makefile": "test:\n\tpytest tests/a.py\n"},
                [("make -f ci.mk test", "whole"), ("make --file=ci.mk test", "whole"), ("make -fci.mk test", "whole")],
            ),
            (
                "variables in a recipe are expanded",
                {
                    "Makefile": "RUNNER = pytest\nARGS ?=\nBRACED := ${RUNNER}\ntest:\n\t$(RUNNER) $(ARGS)\n"
                    "other:\n\t${BRACED} tests/a.py\n"
                },
                [("make test", "whole"), ("make other", "targeted")],
            ),
            (
                "a recipe continued over lines is joined",
                {"Makefile": "test:\n\tpytest \\\n\t  tests/test_x.py\n"},
                [("make test", "targeted")],
            ),
            (
                "a variable argument is let through",
                {"Makefile": "test:\n\tpytest $(FILE)\n"},
                [("make test FILE=tests/test_x.py", "unresolved")],
            ),
            (
                "a variable assignment before make is let through",
                {"Makefile": "test:\n\tpytest $(TESTS)\n"},
                [("TESTS=tests/a.py make test", "unresolved")],
            ),
            (
                "order-only prerequisites are followed",
                {"Makefile": "check: lint | test\nlint:\n\truff check tests/a.py\ntest:\n\tpytest\n"},
                [("make check", "whole")],
            ),
            (
                "order-only prerequisites alone are followed",
                {"Makefile": "check: | test\ntest:\n\tpytest\n"},
                [("make check", "whole")],
            ),
            (
                "recipe lines inside a define block belong to no rule",
                {"Makefile": "test:\n\tpytest tests/a.py\ndefine HELP\n\tpytest\nendef\n"},
                [("make test", "targeted")],
            ),
            (
                "a target whose chain ran past the depth cap is read again by a shorter path",
                {"Makefile": "check: p test\np: q\nq: test\ntest: u\nu: v\nv:\n\tpytest\n"},
                [("make check", "whole")],
            ),
            (
                "recursion into another directory reads that directory's makefile",
                {
                    "Makefile": "test:\n\tpytest tests/a.py\nall:\n\t$(MAKE) -C sub test\n",
                    "sub/Makefile": "test:\n\tpytest\n",
                },
                [("make all", "whole")],
            ),
            (
                "recursion inside another directory reads that directory's makefile",
                {"Makefile": "test:\n\tpytest tests/a.py\n", "sub/Makefile": "all:\n\t$(MAKE) test\ntest:\n\tpytest\n"},
                [("make -C sub all", "whole")],
            ),
            ("no makefile is let through", {}, [("make test", "unresolved")]),
            ("no such target is let through", {"Makefile": "lint:\n\truff check src\n"}, [("make test", "unresolved")]),
            (
                "a whole recipe command beats an unresolved one",
                {"Makefile": "test:\n\tpytest\n"},
                [("make missing test", "whole")],
            ),
            (
                "a recipe that runs through docker is judged by the command inside",
                {"Makefile": "test:\n\t@docker compose run --rm app npm test\n"},
                [("make test", "whole")],
            ),
        ]
        for label, makefiles, commands in cases:
            with self.subTest(label):
                for path, text in makefiles.items():
                    folder, _, name = path.rpartition("/")
                    self.write_makefile(text, folder=folder, name=name)
                for command, expected in commands:
                    self.assertEqual(expected, self.scope(command), command)
                for path in makefiles:
                    (self.project / path).unlink()

    def test_an_assignment_dropped_by_a_wrapper_lets_make_through_and_a_wrapper_inside_docker_is_peeled(self):
        self.write_makefile("test:\n\tnpm test\n")
        cases = {
            "env TESTS=a make test": "unresolved",
            "TESTS=a make test": "unresolved",
            "docker exec x timeout 60 make test": "whole",
            "docker exec x env TESTS=a make test": "unresolved",
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(expected, self.scope(command))

    def test_an_assignment_before_a_docker_call_lets_the_inner_make_through_only_when_the_call_forwards_it(self):
        self.write_makefile("test:\n\tpytest\n")
        cases = {
            "COMPOSE_PROJECT_NAME=x docker compose exec app make test": "whole",
            "FILE=x docker compose exec -e OTHER app make test": "whole",
            "FILE=x docker compose exec -e FILE=y app make test": "unresolved",
            "docker compose exec -e FILE=tests/a.py app make test": "unresolved",
            "FILE=x docker compose exec -e FILE app make test": "unresolved",
            "FILE=x docker compose run --rm --env FILE app make test": "unresolved",
            "FILE=x docker exec --env=FILE app make test": "unresolved",
            "FILE=x docker exec -eFILE app make test": "unresolved",
            "A=1 FILE=x docker compose exec -e FILE app make test": "unresolved",
            "FILE=x docker compose exec -e FILE app pytest": "whole",
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(expected, self.scope(command))

    def test_make_that_runs_no_recipe_is_none(self):
        self.write_makefile("test:\n\tpytest\n")
        options = (
            "-n",
            "--dry-run",
            "--just-print",
            "--recon",
            "-q",
            "--question",
            "--help",
            "-h",
            "-t",
            "--touch",
            "-nk",
            "-sn",
        )
        for option in options:
            with self.subTest(option=option):
                self.assertEqual("none", self.scope(f"make {option} test"))
        self.assertEqual("none", self.scope("make -n test FILE=x"))
        self.assertEqual("none", self.scope("docker compose exec app make -n test"))
        self.assertEqual("whole", self.scope("make -s -j4 test"))

    def test_make_that_prints_the_data_base_or_sets_output_sync_still_runs_the_recipe(self):
        self.write_makefile("test:\n\tpytest\n")

        for option in ("-p", "--print-data-base", "-Onone", "-O"):
            with self.subTest(option=option):
                self.assertEqual("whole", self.scope(f"make {option} test"))

    def test_a_recipe_after_an_include_export_define_or_vpath_line_still_belongs_to_its_rule(self):
        lines_before_the_recipe = {
            "include": "include other.mk",
            "dash include": "-include other.mk",
            "sinclude": "sinclude other.mk",
            "export with assignment": "export FOO = 1",
            "export without assignment": "export FOO",
            "unexport": "unexport FOO",
            "vpath": "vpath %.c src",
            "define block": "define HELP\nTHE TEXT\n\tnot a recipe\nA = 1\nendef",
            "nested define block": "define OUTER\ndefine INNER\nx\nendef\ny\nendef",
            "exported define block": "export define HELP\nx\nendef",
        }
        for name, line in lines_before_the_recipe.items():
            with self.subTest(name=name):
                self.write_makefile(f"test:\n{line}\n\tpytest\n")

                self.assertEqual("whole", self.scope("make test"))

    def test_docker_exec_and_run_are_judged_by_the_command_inside(self):
        cases = {
            "docker compose exec -T app pytest": "whole",
            "docker-compose run --rm -e A=1 app pytest": "whole",
            "docker exec -it -w /app web npm test": "whole",
            "docker run --rm --name x -v /a:/b image pytest": "whole",
            "docker run --memory 1g --cpus 2 app pytest": "whole",
            "docker compose exec app pytest tests/test_x.py": "targeted",
            "docker compose exec app ls": "none",
            "docker compose up -d": "none",
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(expected, self.scope(command))

    def test_the_refusal_text_shows_the_recipe_command_and_the_make_call_as_written(self):
        self.write_makefile("test:\n\tPYTHONPATH=. pytest\n")

        recipe_reason = self.gate.whole_package_reason("make test", self.project)
        docker_reason = self.gate.whole_package_reason("docker compose exec app make test", self.project)

        self.assertIn("`make test` runs `PYTHONPATH=. pytest` in target `test`", recipe_reason)
        self.assertIn("`docker compose exec app make test` runs `PYTHONPATH=. pytest` in target `test`", docker_reason)

    def test_the_bash_hook_names_the_target_and_recipe_command_it_refuses(self):
        self.write_makefile("test:\n\t@docker compose exec -T app pytest\n")
        environment = {**os.environ, "CLAUDE_TOOLKIT_TELEMETRY": "0"}
        event = {"agent_type": "coder", "cwd": str(self.project), "tool_input": {"command": "make test"}}

        done = subprocess.run(
            [sys.executable, "-B", str(GATE_SCRIPT), "bash-hook"],
            input=json.dumps(event),
            env=environment,
            capture_output=True,
            text=True,
        )

        decision = json.loads(done.stdout)["hookSpecificOutput"]
        self.assertEqual("deny", decision["permissionDecision"])
        reason = decision["permissionDecisionReason"]
        self.assertIn("`make test` runs `docker compose exec -T app pytest` in target `test`", reason)
        self.assertIn("targeted command", reason)

    def test_the_bash_hook_lets_a_targeted_make_target_through(self):
        self.write_makefile("test:\n\tpytest tests/test_x.py\n")
        environment = {**os.environ, "CLAUDE_TOOLKIT_TELEMETRY": "0"}
        event = {"agent_type": "coder", "cwd": str(self.project), "tool_input": {"command": "make test"}}

        done = subprocess.run(
            [sys.executable, "-B", str(GATE_SCRIPT), "bash-hook"],
            input=json.dumps(event),
            env=environment,
            capture_output=True,
            text=True,
        )

        self.assertEqual("", done.stdout)
        self.assertEqual(0, done.returncode)
        self.assertEqual("", done.stderr)

    def test_a_code_fork_cannot_write_a_repo_file_through_bash(self):
        subprocess.run(["git", "init", "-q", str(self.project)], check=True)
        environment = {**os.environ, "CLAUDE_TOOLKIT_TELEMETRY": "0"}
        event = {
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "agent_type": "code-fork",
            "cwd": str(self.project),
            "tool_input": {"command": "printf 'app = 1\\n' > src/app.py"},
        }

        done = subprocess.run(
            [sys.executable, "-B", str(GATE_SCRIPT), "bash-hook"],
            input=json.dumps(event),
            env=environment,
            capture_output=True,
            text=True,
        )

        self.assertEqual(0, done.returncode, done.stderr)
        self.assertEqual("deny", json.loads(done.stdout)["hookSpecificOutput"]["permissionDecision"])

    def test_the_bash_hook_refuses_a_coders_shell_write_into_a_repo_file_and_not_the_main_sessions(self):
        subprocess.run(["git", "init", "-q", str(self.project)], check=True)
        environment = {**os.environ, "CLAUDE_TOOLKIT_TELEMETRY": "0"}
        writes = {
            "cd src && cat >> app.py <<'EOF'\nx = 1\nEOF": "src/app.py",
            "sed -i 's/a/b/' src/app.py && sed -n 1p src/app.py": "src/app.py",
            "cp /tmp/app.py.bak src/app.py": "src/app.py",
            "python3 - <<'EOF'\np = 'src/app.py'\nopen(p, 'w').write('x')\nEOF": "src/app.py",
            "python3 -c \"open('src/app.py', 'w').write('x')\"": "src/app.py",
            "perl -pi -e 's/a/b/' src/app.py": "src/app.py",
            "mv /tmp/app.py src/app.py": "src/app.py",
            "install -m 644 /tmp/app.py src/app.py": "src/app.py",
            "cp -rt src /tmp/x.py": "src/x.py",
            "mv -vt src /tmp/x.py": "src/x.py",
            "cp -tsrc /tmp/x.py": "src/x.py",
            "cp --target=src /tmp/x.py": "src/x.py",
            "python3 - <<'EOF'\nfrom pathlib import Path\np = Path('src/app.py')\np.write_text('x')\nEOF": "src/app.py",
            "python3 -c \"from pathlib import Path; Path('src/app.py').open('w')\"": "src/app.py",
            "f=src/app.py && sed -i 's/a/b/' \"$f\"": "src/app.py",
            (
                "python3 - <<'EOF'\ndef sub(p, a, b):\n    open(p, 'w').write(a + b)\nsub('src/app.py', 'a', 'b')\nEOF"
            ): "src/app.py",
        }
        reads = [
            "S=/tmp/scratch; for n in 1 2; do cp $S/base.db $S/run$n.db; done",
            "sed -n 1p src/app.py",
            "cp src/app.py /tmp/app.py.bak",
            "git mv src/app.py src/main.py",
            "python3 -m pytest src/app.py",
            "npx prettier --write src/app.py",
            "python3 -c \"print(open('src/app.py', 'r').read())\"",
            "sed -i '' 's/a/b/' /tmp/app.py",
            "python3 -c \"p = 'src/app.py'\nfor p in ['/tmp/q']: open(p, 'w')\"",
        ]
        for command, written_path in [*writes.items(), *((command, None) for command in reads)]:
            outcomes = {}
            for agent_type in ("coder", None):
                event = {"agent_type": agent_type, "cwd": str(self.project), "tool_input": {"command": command}}
                done = subprocess.run(
                    [sys.executable, "-B", str(GATE_SCRIPT), "bash-hook"],
                    input=json.dumps(event),
                    env=environment,
                    capture_output=True,
                    text=True,
                )
                outcomes[agent_type] = done.stdout

            with self.subTest(command=command):
                self.assertEqual("", outcomes[None])
                if written_path is None:
                    self.assertEqual("", outcomes["coder"])
                    continue

                decision = json.loads(outcomes["coder"])["hookSpecificOutput"]
                self.assertEqual("deny", decision["permissionDecision"])
                self.assertIn(written_path, decision["permissionDecisionReason"])
                self.assertIn("with Write or Edit", decision["permissionDecisionReason"])


class PackageFolderFlagTests(unittest.TestCase):
    def setUp(self):
        temp_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temp_directory.cleanup)
        self.repo = pathlib.Path(temp_directory.name).resolve()
        self.env = {**os.environ, **GIT_IDENTITY}
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True, env=self.env)
        (self.repo / "pkg" / "src").mkdir(parents=True)
        (self.repo / "pkg" / "src" / "a.ts").write_text("export {}\n")
        (self.repo / "other.ts").write_text("export {}\n")
        self.gate = load_gate_module()

    def test_files_resolve_against_the_folder_a_package_manager_flag_names(self):
        commands = {
            "pnpm": "pnpm -C pkg exec eslint {files:.ts}",
            "npm": "npm --prefix pkg exec -- eslint {files:.ts}",
            "yarn": "yarn --cwd pkg run eslint {files:.ts}",
        }
        for manager, command in commands.items():
            with self.subTest(manager=manager):
                filled = self.gate.fill_files(command, str(self.repo))
                if manager == "npm":
                    # npm exec runs in the caller's folder, so the paths stay repo-relative.
                    self.assertEqual(command.replace("{files:.ts}", "other.ts pkg/src/a.ts"), filled)
                    continue

                self.assertEqual(command.replace("{files:.ts}", "src/a.ts"), filled)

    def test_an_npm_prefix_exec_step_runs_in_the_repo_folder(self):
        command = "npm --prefix pkg exec -- vitest run {files}"

        self.assertEqual(str(self.repo), self.gate.command_directory(command, str(self.repo)))

    def test_command_directory_reads_the_folder_flag_a_cd_and_an_env_prefix(self):
        cases = {
            "pnpm -C": "pnpm -C pkg exec eslint x.ts",
            "npm --prefix": "npm --prefix pkg run lint",
            "yarn --cwd": "yarn --cwd pkg run eslint x.ts",
            "env prefix": "CI=1 pnpm -C pkg exec eslint x.ts",
            "cd wins over a flag": "cd pkg && pnpm -C other exec eslint x.ts",
        }
        for label, command in cases.items():
            with self.subTest(label):
                self.assertEqual(str(self.repo / "pkg"), self.gate.command_directory(command, str(self.repo)), label)
        self.assertEqual(str(self.repo), self.gate.command_directory("pnpm exec eslint x.ts", str(self.repo)))

    def test_package_folder_split(self):
        cases = [
            (["pnpm", "-C", "pkg", "exec", "x"], "pkg", ["pnpm", "exec", "x"]),
            (["pnpm", "-C"], None, ["pnpm", "-C"]),
            (["pnpm", "exec", "-C", "x"], None, ["pnpm", "exec", "-C", "x"]),
            (["npm", "-C", "pkg", "test"], None, ["npm", "-C", "pkg", "test"]),
            ([], None, []),
        ]
        for words, folder, bare in cases:
            with self.subTest(words=words):
                self.assertEqual((folder, bare), check_scope.package_folder_split(words))

    def test_package_exec_runner_reads_binary_runs_only(self):
        cases = [
            ("npm --prefix pkg exec -- vitest run x", ["vitest", "run", "x"]),
            ("npm exec vitest", ["vitest"]),
            ("pnpm -C pkg exec tsc --noEmit", ["tsc", "--noEmit"]),
            ("yarn --cwd pkg run eslint x.ts", ["eslint", "x.ts"]),
            ("yarn --cwd pkg run typecheck", None),
            ("yarn run lint", None),
            ("npm run lint", None),
            ("pnpm -C pkg test", None),
        ]
        for command, wanted in cases:
            with self.subTest(command=command):
                _, bare_words = check_scope.package_folder_split(command.split())
                self.assertEqual(wanted, check_scope.package_exec_runner(bare_words))

    def test_yarn_run_scripts_stay_checks(self):
        for script in ("lint", "build", "typecheck", "test"):
            with self.subTest(script=script):
                self.assertTrue(check_scope.is_check(f"yarn run {script}"))
        self.assertEqual("whole", check_scope.command_check_scope("yarn run test", str(self.repo)))
        self.assertEqual("whole", check_scope.command_check_scope("yarn run build", str(self.repo)))
        self.assertEqual("targeted", check_scope.command_check_scope("yarn run test a.test.ts", str(self.repo)))

    def test_a_script_run_with_a_folder_flag_scores_as_without_it(self):
        pairs = [
            ("npm --prefix pkg test -- src/a.test.ts", "npm test -- src/a.test.ts"),
            ("pnpm -C pkg test -- src/a.test.ts", "pnpm test -- src/a.test.ts"),
            ("yarn --cwd pkg test -- src/a.test.ts", "yarn test -- src/a.test.ts"),
            ("npm --prefix pkg run build", "npm run build"),
            ("pnpm -C pkg run build", "pnpm run build"),
            ("yarn --cwd pkg run build", "yarn run build"),
        ]
        for flagged, plain in pairs:
            with self.subTest(flagged=flagged):
                self.assertEqual(
                    check_scope.command_check_scope(plain, str(self.repo)),
                    check_scope.command_check_scope(flagged, str(self.repo)),
                )
                self.assertNotEqual("none", check_scope.command_check_scope(flagged, str(self.repo)))
        for command in ("npm --prefix pkg run typecheck", "pnpm -C pkg run typecheck", "yarn --cwd pkg run typecheck"):
            with self.subTest(command=command):
                self.assertTrue(check_scope.is_check(command))

    def test_a_binary_run_with_a_folder_flag_scores_as_the_bare_binary(self):
        plain = "npx tsc --noEmit"
        flagged_commands = (
            "npm --prefix pkg exec -- tsc --noEmit",
            "pnpm -C pkg exec tsc --noEmit",
            "yarn --cwd pkg run tsc --noEmit",
        )
        for flagged in flagged_commands:
            with self.subTest(flagged=flagged):
                self.assertEqual(
                    check_scope.command_check_scope(plain, str(self.repo)),
                    check_scope.command_check_scope(flagged, str(self.repo)),
                )
                self.assertTrue(check_scope.is_check(flagged))

    def test_a_folder_flag_command_with_a_targeted_test_file_is_no_whole_check(self):
        commands = (
            "pnpm -C pkg exec vitest run src/a.test.ts",
            "npm --prefix pkg exec -- vitest run src/a.test.ts",
            "yarn --cwd pkg run vitest run src/a.test.ts",
        )
        for command in commands:
            with self.subTest(command=command):
                self.assertFalse(check_scope.runs_whole_check(command, str(self.repo)))
                self.assertEqual("targeted", check_scope.command_check_scope(command, str(self.repo)))


if __name__ == "__main__":
    unittest.main()
