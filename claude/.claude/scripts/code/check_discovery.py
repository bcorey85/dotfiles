"""The full check of a repo that names none, found from the repo's own files.

In order: the Makefile `check` target (`make check`), the package.json `check` script (run with the repo's package
manager), then the repo's lint, type check and tests, built from what gate_commands.py already reads:
a package's lint and type-check scripts, ruff, and the repo's own test command (the Makefile `test` target, else the
package.json `test` script). Only a repo that names no test command gets a guessed runner: its vitest or jest
dependency, Django's `manage.py test` or pytest. The steps of one part join with `&&`. With changed paths, only the
part whose path kind a changed path has runs (the package part owns JS/TS/CSS paths and package.json, the Python part
.py and Python config paths; an HTML or JSON file counts as both), and a kind with no part runs none; a notes path
(Markdown under docs/ or at a path in the repo's `.claude/notes-paths`) is skipped; any other changed path of neither
kind (other Markdown, a non-Markdown file under docs/), no changed paths, or notes paths only runs every part.
Any other changed path under a folder that holds its own package.json (a `frontend/` package: its locale JSON, lock
file, tsconfig or HTML) belongs to the package part alone, unless it is a Python path. A repo whose root has no
package.json steps gets that package part from each such changed folder, in sorted order: its lint script (else
eslint), type-check script (else tsc with a tsconfig) and tests (its `test` script, else the runner its dependencies
name; none when the repo names a test command of its own), run with the folder's own lock file's manager, else the
root's. A step that runs an npm package's binary in a subfolder is left out. A notes path, a Python path and a docs
path that is not package source select no folder.
Several parts run each on its own (lib/check_parts.py) and the run fails when any failed.
None when the repo's files give no command."""
import json
import pathlib
import shlex
import sys
from collections import namedtuple

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(SCRIPTS_DIR / "lib"), str(SCRIPTS_DIR / "code")]

import gate_commands
import makefile_text
import notes_paths
import pytest_config
import script_utils
import source_paths
from check_parts import join_parts

PACKAGE_PART = "package"
PYTHON_PART = "python"
TESTS_PART = "tests"
# One check part: its name (PACKAGE_PART, PYTHON_PART, TESTS_PART) and the steps that join with &&.
CheckPart = namedtuple("CheckPart", ["name", "commands"])
CHECK_TARGET = "check"
TEST_TARGET = "test"


def read_package_json(package_dir):
    """The package.json in `package_dir` as a dict, or {} when there is none or it does not parse."""
    package_json = package_dir / "package.json"
    if not package_json.is_file():
        return {}

    try:
        package = json.loads(package_json.read_text(errors="replace"))
    except json.JSONDecodeError:
        return {}
    return package if isinstance(package, dict) else {}


def makefile_target_command(repo_dir, target):
    makefile = makefile_text.load_makefile(repo_dir)
    if makefile is None or not makefile.has_rule(target):
        return None
    return f"make {target}"


def package_check_command(repo_dir):
    scripts = read_package_json(repo_dir).get("scripts", {})
    if CHECK_TARGET not in scripts:
        return None

    program = gate_commands.package_manager(repo_dir)
    return f"{program} run {CHECK_TARGET}"


def own_test_command(repo_dir):
    """The test command the repo names itself: `make test` for a Makefile `test` target, else the package.json `test`
    script run with the package manager. None when it names neither."""
    make_test = makefile_target_command(repo_dir, TEST_TARGET)
    if make_test:
        return make_test

    scripts = read_package_json(repo_dir).get("scripts", {})
    if TEST_TARGET not in scripts:
        return None

    program = gate_commands.package_manager(repo_dir)
    return f"{program} {TEST_TARGET}"


def package_steps(package_dir, package_rel, program, guesses_tests):
    """The lint, type check and, when `guesses_tests`, the tests of the package in `package_dir`, in that order.
    `package_rel` is its folder relative to the repo ("" for the root package). The tests are the `test` script, else
    the runner its dependencies name. A step with no command (a binary of an npm package in a subfolder) is left
    out."""
    package = read_package_json(package_dir)
    if not package:
        return []

    scripts = package.get("scripts", {})
    dependencies = {**package.get("dependencies", {}), **package.get("devDependencies", {})}
    steps = []

    if "lint" in scripts:
        steps.append(gate_commands.package_script_command(program, package_rel, "run lint"))
    elif "eslint" in dependencies:
        steps.append(gate_commands.package_binary_command(program, package_rel, "eslint ."))

    typecheck_name = gate_commands.typecheck_script_name(scripts)
    if typecheck_name:
        steps.append(gate_commands.package_script_command(program, package_rel, f"run {typecheck_name}"))
    elif (package_dir / "tsconfig.json").is_file():
        steps.append(gate_commands.package_binary_command(program, package_rel, "tsc --noEmit"))

    steps = [step for step in steps if step]
    if not guesses_tests:
        return steps

    if TEST_TARGET in scripts:
        test_command = gate_commands.package_script_command(program, package_rel, TEST_TARGET)
        return [*steps, test_command]

    runner, _ = gate_commands.js_test_runner(dependencies, scripts)
    if not runner:
        return steps

    runner_command = gate_commands.package_binary_command(program, package_rel, runner)
    return [*steps, runner_command] if runner_command else steps


def package_part_commands(repo_dir, guesses_tests):
    """The lint, type check and, when `guesses_tests`, the test runner its dependencies name, of the repo's root
    package, in that order."""
    program = gate_commands.package_manager(repo_dir)
    return package_steps(repo_dir, "", program, guesses_tests)


def nested_package_manager(repo_dir, package_dir):
    """The package manager of the lock file in `package_dir`, else the repo root's."""
    folder_manager = gate_commands.lock_file_manager(package_dir)
    if folder_manager:
        return folder_manager
    return gate_commands.package_manager(repo_dir)


def nested_package_part_commands(repo_dir, package_folders, guesses_tests):
    """The steps of each folder in `package_folders` (each ending in `/`), in sorted folder order, as package_steps
    gives them for a package in a subfolder."""
    commands = []
    for folder in sorted(package_folders):
        package_dir = repo_dir / folder
        program = nested_package_manager(repo_dir, package_dir)
        package_rel = folder.rstrip("/")
        commands.extend(package_steps(package_dir, package_rel, program, guesses_tests))
    return commands


def wrapper_shell(script):
    """The shell a `#!` line names, for a script whose `#!` line names no Python (`#!/usr/bin/env bash` gives bash),
    else None."""
    with script.open(errors="replace") as script_file:
        first_line = script_file.readline().strip()
    if not first_line.startswith("#!") or "python" in first_line:
        return None

    shebang_words = first_line[2:].split()
    if not shebang_words:
        return None
    program = pathlib.PurePosixPath(shebang_words[0]).name
    if program == "env" and len(shebang_words) > 1:
        return shebang_words[1]
    return program


def manage_py_words(repo_dir, runner):
    """The words that run the repo-root manage.py through the project runner: its shell for a shell wrapper (the
    runner puts its environment's python on PATH for the wrapper), else python."""
    shell = wrapper_shell(repo_dir / "manage.py")
    if shell:
        environment_words = [] if runner[-1:] == ["-m"] else runner
        return [*environment_words, shell, "manage.py"]

    python_words = runner[:-1] if runner[-1:] == ["-m"] else [*runner, "python"]
    return [*python_words, "manage.py"]


def python_part_commands(repo_dir, guesses_tests, env=None):
    """The ruff check and, when `guesses_tests`, the tests of a Python repo: `manage.py test` for a Django repo with
    no pytest-django settings, else pytest."""
    runs_django = (repo_dir / "manage.py").is_file() and not pytest_config.has_django_settings(repo_dir)
    runs_pytest = bool(pytest_config.pytest_options(repo_dir)) or (repo_dir / "conftest.py").is_file() \
        or (repo_dir / "tests").is_dir()
    if not (runs_django or runs_pytest):
        return []

    runner = gate_commands.project_python_runner(repo_dir, env) or ["python3", "-m"]
    commands = []
    ruff_command = gate_commands.ruff_check_command(repo_dir, runner)
    if ruff_command:
        commands.append(ruff_command)

    if not guesses_tests:
        return commands

    if runs_django:
        commands.append(shlex.join([*manage_py_words(repo_dir, runner), "test", "--noinput"]))
    else:
        commands.append(shlex.join([*runner, "pytest"]))
    return commands


def nested_package_folders(repo_dir, changed_paths):
    """The nearest folder, ending in `/`, above each changed path that holds a package.json. Not the repo root."""
    folders = set()
    for path in changed_paths:
        package_dir = gate_commands.nearest_directory_with(repo_dir, path, "package.json")
        if package_dir in (None, repo_dir):
            continue
        folders.add(f"{package_dir.relative_to(repo_dir)}/")
    return folders


def parts_to_run(parts, changed_paths, declared_notes=(), package_folders=()):
    """The CheckParts a change touches. A path under one of `package_folders` that is not a notes or Python path
    counts as the package part alone. A shared path (a template or a JSON file, read by both kinds of code) counts as
    both kinds. A notes path (Markdown under docs/ or at a path in `declared_notes`) is skipped. A path of neither
    kind (root config, lock file, CI, any other Markdown path, a non-Markdown file under docs/), no changed path, or a
    change of notes paths only runs every part. A change of source kinds that match no existing part runs none of
    them."""
    if not changed_paths:
        return parts

    kinds = set()
    for path in changed_paths:
        if notes_paths.is_notes_path(path, declared_notes):
            continue
        in_package_folder = any(script_utils.path_is_under(path, folder) for folder in package_folders)
        if in_package_folder and not source_paths.is_python_path(path):
            kinds.add(PACKAGE_PART)
        elif source_paths.is_shared_path(path):
            kinds.update((PACKAGE_PART, PYTHON_PART))
        elif source_paths.is_package_path(path):
            kinds.add(PACKAGE_PART)
        elif source_paths.is_python_path(path):
            kinds.add(PYTHON_PART)
        else:
            return parts

    if not kinds:
        return parts
    return [part for part in parts if part.name in kinds]


def discovered_parts(repo_dir, changed_paths=None):
    """The CheckParts for the parts `changed_paths` touch (every part when None or empty). The repo's own test command
    is a part of its own, run after the others, even when no guessed part is touched. A root package with no steps
    gives the package part from the nested package folders that a changed path lies in, unless it is a notes path, a
    Python path or a docs path that is not package source."""
    own_tests = own_test_command(repo_dir)
    guesses_tests = own_tests is None
    declared_notes = notes_paths.reported_notes_list(repo_dir, "check-discovery") if changed_paths else ()
    code_paths = [path for path in changed_paths or ()
                  if not notes_paths.is_notes_path(path, declared_notes) and not source_paths.is_python_path(path)]
    package_folders = nested_package_folders(repo_dir, code_paths)
    package_commands = package_part_commands(repo_dir, guesses_tests)
    if not package_commands:
        source_paths_changed = [path for path in code_paths
                                if not source_paths.is_doc_path(path) or source_paths.is_package_path(path)]
        step_folders = nested_package_folders(repo_dir, source_paths_changed)
        package_commands = nested_package_part_commands(repo_dir, step_folders, guesses_tests)
    parts = [CheckPart(PACKAGE_PART, package_commands),
             CheckPart(PYTHON_PART, python_part_commands(repo_dir, guesses_tests))]
    parts = [part for part in parts if part.commands]
    parts = parts_to_run(parts, changed_paths, declared_notes, package_folders)
    if own_tests:
        parts.append(CheckPart(TESTS_PART, [own_tests]))
    return parts


def part_commands_check(repo_dir, changed_paths=None, left_out_steps=()):
    """The discovered parts' commands, joined by join_parts, with each part's steps in `left_out_steps` taken out of
    that part first. A part left with no step is dropped; None when no part is left. A change that touches no guessed
    part, in a repo that names no test command of its own, gives None too. When the repo's suite does not run in CI
    and no Expected red step is left out, full_check.py reads that as `not run (the change touches no part of the
    discovered check)`, not as a repo with no check."""
    kept = []
    for part in discovered_parts(repo_dir, changed_paths):
        commands = [command for command in part.commands if command not in left_out_steps]
        if commands:
            kept.append(CheckPart(part.name, commands))
    if not kept:
        return None
    return join_parts(kept)


def discovered_check_steps(repo, changed_paths=None):
    """The steps of the discovered parts, in run order; empty when a Makefile or package `check` target runs as one
    command."""
    repo_dir = pathlib.Path(repo)
    if makefile_target_command(repo_dir, CHECK_TARGET) or package_check_command(repo_dir):
        return []
    return [command for part in discovered_parts(repo_dir, changed_paths) for command in part.commands]


def discovered_check_command(repo, changed_paths=None, left_out_steps=()):
    """The full check the repo's own files give, or None. `changed_paths` (relative to the repo) narrows the
    guessed parts to the ones the change touches; the Makefile and package `check` targets run as they are.
    `left_out_steps` are taken out of each guessed part."""
    repo_dir = pathlib.Path(repo)
    make_check = makefile_target_command(repo_dir, CHECK_TARGET)
    return (make_check or package_check_command(repo_dir)
            or part_commands_check(repo_dir, changed_paths, left_out_steps))
