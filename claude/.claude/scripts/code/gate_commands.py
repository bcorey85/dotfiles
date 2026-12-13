"""Gate commands derived from a phase section: what to run for the files the phase names."""
import json
import os
import pathlib
import re
import shlex
import shutil
import sys

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(SCRIPTS_DIR / "lib"), str(SCRIPTS_DIR / "code")]
import check_scope
import gate_env
import memory_cap_scope
import one_script_change
import plan_format
import pytest_config
import script_utils
from command_words import words_with_operators
from launched_command import resolved_command_words
from plan_verification import verification_command
from source_paths import SCRIPT_SUFFIXES, is_runnable_test_file

# The plan argument that stands for a task with no plan file.
NO_PLAN = "-"
CARGO_CLIPPY = "cargo clippy --all-targets -- -D warnings"
# The scopes of a test, example or bench target, which the clippy step lints with no added `--tests`.
TEST_TARGET_FLAGS = ("--test", "--example", "--bench")
# One cargo target flag of a scope, with its name when it takes one: `--test orders`, `--bin tool`, `--lib`.
CARGO_NAMED_TARGET_FLAGS = {"--test", "--bin", "--example", "--bench"}
UNKNOWN_FAMILY = "unknown"
# The lock file that names a package manager, then the program that runs a package script.
PACKAGE_MANAGERS = (("pnpm-lock.yaml", "pnpm"), ("yarn.lock", "yarn"), ("package-lock.json", "npm"))
DEFAULT_PACKAGE_MANAGER = "npm"
TYPECHECK_SCRIPTS = ["typecheck", "type-check", "check-types", "tsc"]
PYTHON_RUNNERS = (("uv.lock", ["uv", "run"]), ("poetry.lock", ["poetry", "run"]), ("pdm.lock", ["pdm", "run"]),
                  ("Pipfile.lock", ["pipenv", "run"]))
SHELL_OPERATORS = {"&&", "||", ";", "|", "&"}
ENV_ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
# `manage.py test` asks before it deletes a test database a killed run left behind; the gate has no one to answer.
NO_INPUT_OPTIONS = {"--noinput", "--no-input"}


def nearest_directory_with(repo_dir, rel_path, manifest_name):
    manifest = script_utils.nearest_file_upward((repo_dir / rel_path).parent, manifest_name, repo_dir)
    return manifest.parent if manifest else None


def lock_file_manager(folder):
    """The program the lock file in `folder` names (pnpm-lock.yaml, yarn.lock, package-lock.json), else None."""
    for lock_file, program in PACKAGE_MANAGERS:
        if (folder / lock_file).is_file():
            return program
    return None


def package_manager(folder):
    """The program that runs a package script, by the lock file in the folder, else npm."""
    return lock_file_manager(folder) or DEFAULT_PACKAGE_MANAGER


def nested_package_manager(repo_dir, package_dir):
    """The package manager of the lock file in `package_dir`, else the repo root's."""
    return lock_file_manager(package_dir) or package_manager(repo_dir)


def package_script_command(manager, package_rel, arguments):
    # `<manager> [<folder flag> <dir>] <arguments>`: one simple command, with no `cd` before it.
    if not package_rel:
        return f"{manager} {arguments}"
    return f"{manager} {check_scope.PACKAGE_FOLDER_FLAGS[manager]} {shlex.quote(package_rel)} {arguments}"


def launched_binary(manager, binary_command):
    # The manager's launcher and the binary: `exec -- tool ...`, `exec tool ...` or `run tool ...`.
    launcher = " ".join(check_scope.PACKAGE_BINARY_LAUNCHERS[manager])
    return f"{launcher} {binary_command}"


def package_binary_command(manager, package_rel, binary_command):
    # A dependency's binary: `npm exec -- tool ...`, `pnpm exec tool ...` or `yarn run tool ...`, with the folder flag
    # in a package folder. None for npm in a subfolder: `npm --prefix <dir> exec` runs the binary in the caller's
    # folder, not <dir>. A caller that needs one simple command with no `cd` (the phase gate) runs that package only
    # through its scripts; package_folder_binary_command changes into the folder instead.
    if manager == "npm" and package_rel:
        return None
    return package_script_command(manager, package_rel, launched_binary(manager, binary_command))


def package_folder_binary_command(manager, package_rel, binary_command):
    """The step that runs a dependency's binary in the package folder `package_rel`. For npm in a subfolder, where
    `npm --prefix <dir> exec` runs the binary in the caller's folder, the step changes into the folder in a subshell."""
    command = package_binary_command(manager, package_rel, binary_command)
    if command:
        return command
    return f"(cd {shlex.quote(package_rel)} && {manager} {launched_binary(manager, binary_command)})"


def crate_command(command, crate_rel):
    # The cargo command for the crate in `crate_rel`: `--manifest-path <dir>/Cargo.toml`, put before the ` -- ` that
    # starts the arguments for the tool cargo runs.
    if not crate_rel:
        return command

    manifest_path = shlex.quote(f"{crate_rel}/Cargo.toml")
    cargo_arguments, separator, tool_arguments = command.partition(" -- ")
    return f"{cargo_arguments} --manifest-path {manifest_path}{separator}{tool_arguments}"


def typecheck_script_name(scripts):
    """The name of the package script that type-checks, or None."""
    return next((name for name in TYPECHECK_SCRIPTS if name in scripts), None)


def js_test_runner(dependencies, scripts):
    """(the runner a package's dependencies name: `vitest run`, `jest` or None, whether its tests run under jest)."""
    runner = "vitest run" if "vitest" in dependencies else "jest" if "jest" in dependencies else None
    # With no runner dependency, a test script that names jest or react-scripts runs jest through a wrapper.
    wraps_jest = runner is None and re.search(r"\b(?:jest|react-scripts)\b", scripts.get("test", "")) is not None
    return runner, runner == "jest" or wraps_jest


def script_package_commands(repo_dir, package_dir, paths, derives_tests):
    package_json = json.loads((package_dir / "package.json").read_text())
    scripts = package_json.get("scripts", {})
    dependencies = {**package_json.get("dependencies", {}), **package_json.get("devDependencies", {})}
    package_rel = script_utils.directory_relative_to(repo_dir, package_dir)
    manager = nested_package_manager(repo_dir, package_dir)
    relative_paths = [str((repo_dir / path).relative_to(package_dir)) for path in paths]
    commands = []

    typecheck_name = typecheck_script_name(scripts)
    if typecheck_name:
        commands.append(package_script_command(manager, package_rel, f"run {typecheck_name}"))
    elif (package_dir / "tsconfig.json").is_file():
        commands.append(package_binary_command(manager, package_rel, "tsc --noEmit"))

    source_suffixes = sorted({pathlib.Path(p).suffix for p in relative_paths if p.endswith(SCRIPT_SUFFIXES)})
    if ("eslint" in dependencies or "lint" in scripts) and source_suffixes:
        eslint_command = "eslint {files:" + ",".join(source_suffixes) + "}"
        commands.append(package_binary_command(manager, package_rel, eslint_command))
    commands = [command for command in commands if command]

    if not derives_tests:
        return commands

    # A phase that names no script file in the package (a Python file under a folder that holds a package.json) has
    # no script test to derive.
    if not any(p.endswith(SCRIPT_SUFFIXES) for p in relative_paths):
        return commands

    # With no test file named, the gate runs the test files the coder changed. Only jest runs a file under __tests__/
    # that is not test-named.
    runner, runs_jest = js_test_runner(dependencies, scripts)
    test_paths = [p for p in relative_paths if p.endswith(SCRIPT_SUFFIXES) and is_runnable_test_file(p, runs_jest)]
    placeholder = "jest-tests" if runs_jest else "tests"
    scope = " ".join(shlex.quote(p) for p in test_paths) or "{" + placeholder + ":" + ",".join(SCRIPT_SUFFIXES) + "}"
    runner_command = package_binary_command(manager, package_rel, f"{runner} {scope}") if runner else None
    if runner_command:
        commands.append(runner_command)
    elif "test" in scripts:
        # pnpm passes a `--` through to the script, so the script would read the files as non-filters; npm and yarn
        # drop it.
        separator = "" if manager == "pnpm" else "-- "
        commands.append(package_script_command(manager, package_rel, f"test {separator}{scope}"))
    return commands


def listed_commands(repo_dir, phase_section):
    # The commands the phase's Automated Verification lists, each once.
    listed = []
    for _, line in plan_format.automated_verification_rows(phase_section.splitlines()):
        if plan_format.runs_no_command(line):
            continue

        command = verification_command(line, repo_dir)
        if command and command not in listed:
            listed.append(command)
    return listed


def listed_words(listed):
    # The words of each listed command, leaving out one the shell splitter cannot read.
    for command in listed:
        words = words_with_operators(command)
        if words is not None:
            yield words


def chains_a_command(words):
    return any(word in SHELL_OPERATORS or word == "cd" for word in words)


def listed_python_runner(listed):
    # The words before `pytest` in the first listed pytest command, such as ["uv", "run"] or
    # ["DJANGO_SETTINGS_MODULE=app.test", ".venv/bin/python", "-m"], or None when it lists none. A command that
    # changes directory or chains another command before pytest gives no runner.
    for words in listed_words(listed):
        if "pytest" not in words:
            continue

        runner = words[:words.index("pytest")]
        if not chains_a_command(runner):
            return runner
    return None


def lists_pytest(listed):
    # True when any listed command runs pytest, with or without a usable runner.
    return any("pytest" in words for words in listed_words(listed))


def listed_django_test(listed):
    # (runner, options, manage script) of the first listed `<python> [<dir>/]manage.py test` command, or None when the
    # phase lists none. The runner is in the form of a pytest runner: ["uv", "run", "python", "-m"] for
    # `uv run python manage.py test`, so ruff runs through the same words. The options are the flags after `test` with
    # their values ("--keepdb", "--settings app.test"); the listed test labels are dropped, because the gate scopes
    # the run to the changed test modules. The manage script is the word as listed: `backend/manage.py`. A command
    # that chains another command first gives none.
    for words in listed_words(listed):
        manage_index = next((index for index, word in enumerate(words)
                             if pathlib.PurePosixPath(word).name == "manage.py"), None)
        if manage_index is None:
            continue

        is_test_command = words[manage_index + 1:manage_index + 2] == ["test"]
        runs_python = manage_index > 0 and pathlib.PurePosixPath(words[manage_index - 1]).name.startswith("python")
        if not (is_test_command and runs_python) or chains_a_command(words[:manage_index]):
            continue

        options = []
        after_test = words[manage_index + 2:]
        for position, word in enumerate(after_test):
            follows_value_option = position and after_test[position - 1] in check_scope.MANAGE_TEST_VALUE_OPTIONS
            if word.startswith("-") or follows_value_option:
                options.append(word)
        return [*words[:manage_index], "-m"], options, words[manage_index]
    return None


def nearest_manage_script(repo_dir, python_paths):
    # The repo-relative path of the manage.py nearest above the first Python path that has one, else None.
    for path in python_paths:
        manage_dir = nearest_directory_with(repo_dir, path, "manage.py")
        if manage_dir is not None:
            return (manage_dir / "manage.py").relative_to(repo_dir).as_posix()
    return None


def project_venv_runner(repo_dir):
    # The `-m` runner of the first project virtualenv that holds a python, else None.
    for venv in gate_env.VENV_FOLDERS:
        if (repo_dir / venv / "bin/python").is_file():
            return [f"{venv}/bin/python", "-m"]
    return None


def project_python_runner(repo_dir, env=None):
    # The runner the repo's lock file or virtualenv names, or None when it names none. A lock file's runner counts only
    # when the program is on the PATH gate_env.check_env gives for `env` (the gate's environment; default os.environ);
    # otherwise the project virtualenv runs them. With
    # neither, the lock file's runner stays, so the run names the missing program.
    venv_runner = project_venv_runner(repo_dir)
    for lock_file, runner in PYTHON_RUNNERS:
        if not (repo_dir / lock_file).is_file():
            continue
        if venv_runner is None:
            return runner
        check_path = gate_env.check_env(repo_dir, env).get("PATH")
        if shutil.which(runner[0], path=check_path):
            return runner
        return venv_runner
    return venv_runner


def django_test_label(test_path, manage_dir):
    # The dotted module of a test file, from the folder that holds manage.py.
    relative_path = pathlib.PurePosixPath(test_path).relative_to(manage_dir)
    return ".".join(relative_path.with_suffix("").parts)


def python_test_command(runner, test_paths, django_options, manage_script="manage.py"):
    # pytest on the changed test files, or, when django_options is a list, `<manage_script> test` on the dotted labels
    # of the ones under the manage script's folder, labels before options. A Django phase that names no test file
    # there gives no test command: `manage.py test` with no label runs the whole suite, which the gate blocks.
    if django_options is None:
        scope = " ".join(shlex.quote(p) for p in test_paths) or "{tests:.py}"
        return f"{shlex.join([*runner, 'pytest'])} {scope}"

    manage_dir = pathlib.PurePosixPath(manage_script).parent
    labeled_paths = [path for path in test_paths if pathlib.PurePosixPath(path).is_relative_to(manage_dir)]
    if not labeled_paths:
        return None

    python_words = runner[:-1] if runner[-1:] == ["-m"] else [*runner, "python"]
    labels = [django_test_label(path, manage_dir) for path in labeled_paths]
    prompt_options = [] if NO_INPUT_OPTIONS & set(django_options) else ["--noinput"]
    return shlex.join([*python_words, manage_script, "test", *labels, *django_options, *prompt_options])


def ruff_check_command(repo_dir, runner):
    """`ruff check` through the runner (a bare system python gets none: ruff is usually its own program) when the
    repo's pyproject.toml names ruff, else None."""
    pyproject = repo_dir / "pyproject.toml"
    if not (pyproject.is_file() and "ruff" in pyproject.read_text()):
        return None

    program_words = [word for word in runner if not ENV_ASSIGNMENT.match(word)]
    runs_system_python = program_words[:1] in (["python"], ["python3"])
    ruff_runner = [] if runs_system_python else runner
    return shlex.join([*ruff_runner, "ruff", "check"])


def runner_script_commands(repo_dir, python_paths, derives_tests):
    """File-scoped toolkit lint and the named tests for repos with a runner script but no Python test config."""
    commands = []
    if one_script_change.is_toolkit_checkout(repo_dir):
        commands.append(f"bash {one_script_change.LINT_FILE} {{files:.py}}")
    runner = repo_dir / "tests" / check_scope.TEST_RUNNER_SCRIPT
    if not derives_tests or not runner.is_file():
        return commands

    names = [pathlib.PurePosixPath(path).name for path in python_paths
             if pathlib.PurePosixPath(path).parent == pathlib.PurePosixPath("tests/scripts")
             and is_runnable_test_file(path)]
    if names:
        commands.append(shlex.join(["python3", f"tests/{check_scope.TEST_RUNNER_SCRIPT}", *names]))
    return commands


def python_commands(repo_dir, paths, listed_runner=None, listed_django=None, phase_lists_pytest=False, *,
                    derives_tests, env=None):
    # Tests run through the phase's listed runner, else the repo's lock file or virtualenv, else python3. Ruff runs
    # through the same runner, except a bare system python, where ruff is usually its own program. The tests are
    # `manage.py test` when the phase lists one, or when a manage.py sits at the root or above the phase's Python
    # files, no pytest-django settings sit beside it or at the root and the phase lists no pytest command; otherwise
    # pytest.
    python_paths = [p for p in paths if p.endswith(".py")]
    manage_script = nearest_manage_script(repo_dir, python_paths)
    has_config = any((repo_dir / name).is_file() for name in ("pyproject.toml", "pytest.ini", "setup.cfg", "manage.py"))
    if not python_paths:
        return []

    if not (has_config or manage_script):
        return runner_script_commands(repo_dir, python_paths, derives_tests)

    django_options = None
    if listed_django:
        listed_runner, django_options, manage_script = listed_django
    elif not phase_lists_pytest and manage_script:
        manage_dir = (repo_dir / manage_script).parent
        if not pytest_config.has_django_settings(repo_dir) and not pytest_config.has_django_settings(manage_dir):
            django_options = []

    runner = listed_runner if listed_runner is not None else project_python_runner(repo_dir, env)
    if runner is None:
        runner = ["python3", "-m"]
    commands = []
    ruff_command = ruff_check_command(repo_dir, runner)
    if ruff_command:
        commands.append(f"{ruff_command} {{files:.py}}")

    if not derives_tests:
        return commands

    discovers_django_tests = django_options is not None
    test_paths = [p for p in python_paths if is_runnable_test_file(p, discovers_django_tests=discovers_django_tests)]
    test_command = python_test_command(runner, test_paths, django_options, manage_script)
    if test_command:
        commands.append(test_command)
    return commands


def cargo_test_scope(crate_dir, file_in_crate):
    # The cargo test arguments for one Rust file, given the crate directory and the file's path from it, or None when
    # no test belongs to it. `src/bin/<name>.rs` and every file under `src/bin/<name>/` are the binary `<name>`.
    # Any other file under `src/`, `lib.rs` and `main.rs` included, runs the library and binary unit tests
    # (`--lib --bins`) in a crate with a `src/lib.rs`, and the binaries (`--bins`) in a crate with none; `--lib` alone
    # would skip the unit tests in `main.rs` and in the modules only `main.rs` reaches. `tests/<name>.rs` is the test
    # target `<name>`. Any file under `tests/<dir>/` is the test target `<dir>` when `tests/<dir>/main.rs` exists, and
    # otherwise a helper that any integration test can include, so it runs every test target (`--tests`),
    # which already covers the library and every binary, so the crate's other test commands are dropped.
    # A `src/` change does not run the integration tests in `tests/`, because CI runs the full suite.
    # No module filter: a test in an unchanged module can pin the old behavior of the changed one, and the cost is
    # compiling the test binary, which a filter does not save.
    parts = pathlib.PurePosixPath(file_in_crate).with_suffix("").parts
    if len(parts) < 2:
        return None

    if parts[0] == "tests":
        return target_directory_scope(crate_dir, parts, "--test", "--tests")

    if parts[0] != "src":
        return None

    is_under_bin_directory = parts[1] == "bin" and len(parts) > 2
    if is_under_bin_directory:
        return shlex.join(["--bin", parts[2]])

    return crate_unit_scope(crate_dir)


def target_directory_scope(crate_dir, parts, single_flag, all_flag):
    # The target of a file under a target folder such as `tests/`, given its path parts without the suffix:
    # `<folder>/<name>` and any file of `<folder>/<name>/` that has a main.rs are the target `<name>` (single_flag);
    # a file of a folder without one is a helper any target can include, so every target runs (all_flag).
    if len(parts) == 2:
        return shlex.join([single_flag, parts[1]])

    is_target_main_file = parts[2:] == ("main",)
    is_target_directory = is_target_main_file or (crate_dir / parts[0] / parts[1] / "main.rs").is_file()
    return shlex.join([single_flag, parts[1]]) if is_target_directory else all_flag


def crate_unit_scope(crate_dir):
    # The library and binaries (`--lib --bins`) of a crate with a `src/lib.rs`, the binaries (`--bins`) of one without.
    if (crate_dir / "src" / "lib.rs").is_file():
        return "--lib --bins"
    return "--bins"


def crate_of_rust_path(repo_dir, path):
    # (crate directory, path inside the crate, is a `.rs` file) for a `.rs` file or a `Cargo.toml` inside a crate;
    # None for any other path or one outside every crate.
    is_rust_file = path.endswith(".rs")
    if not (is_rust_file or pathlib.PurePosixPath(path).name == "Cargo.toml"):
        return None

    crate_dir = nearest_directory_with(repo_dir, path, "Cargo.toml")
    if crate_dir is None:
        return None

    return crate_dir, str((repo_dir / path).relative_to(crate_dir)), is_rust_file


def example_or_bench_scope(crate_dir, path_in_crate):
    # `--example <name>` for a file of `examples/<name>.rs` or `examples/<name>/main.rs`, `--bench <name>` likewise
    # for `benches/`; `--examples` / `--benches` for a helper directory without a main.rs; else None. They add no
    # cargo test, so only the clippy builder asks.
    parts = pathlib.PurePosixPath(path_in_crate).with_suffix("").parts
    if len(parts) < 2:
        return None

    target_flags = {"examples": ("--example", "--examples"), "benches": ("--bench", "--benches")}.get(parts[0])
    if target_flags is None:
        return None

    single_flag, all_flag = target_flags
    return target_directory_scope(crate_dir, parts, single_flag, all_flag)


def cargo_scope_flags(scope):
    words = iter(words_with_operators(scope) or ())
    for word in words:
        yield shlex.join([word, next(words)]) if word in CARGO_NAMED_TARGET_FLAGS else word


def scoped_clippy_commands(repo_dir, paths):
    # One clippy per crate, on the targets the named files belong to, with warnings denied, for a phase whose listed
    # cargo commands run no clippy. A manifest, or a file outside `src/`, `tests/`, `examples/` and `benches/`,
    # lints the library and binaries. A scope that is no test, example or bench target also lints `--tests`, since
    # clippy skips a `#[cfg(test)]` module unless it builds the test targets.
    scopes_by_crate = {}
    for path in paths:
        crate_file = crate_of_rust_path(repo_dir, path)
        if crate_file is None:
            continue

        crate_dir, path_in_crate, is_rust_file = crate_file
        scope = None
        if is_rust_file:
            scope = example_or_bench_scope(crate_dir, path_in_crate) or cargo_test_scope(crate_dir, path_in_crate)

        crate_scopes = scopes_by_crate.setdefault(crate_dir, [])

        is_test_target_scope = scope is not None and scope.startswith(TEST_TARGET_FLAGS)
        clippy_scope = scope or crate_unit_scope(crate_dir)
        if not is_test_target_scope:
            clippy_scope += " --tests"

        target_flags = cargo_scope_flags(clippy_scope)
        crate_scopes += [target_flag for target_flag in target_flags if target_flag not in crate_scopes]

    commands = []
    for crate_dir, crate_scopes in scopes_by_crate.items():
        clippy = f"cargo clippy {' '.join(crate_scopes)} -- -D warnings"
        crate_rel = script_utils.directory_relative_to(repo_dir, crate_dir)
        commands.append(crate_command(clippy, crate_rel))
    return commands


def cargo_commands(repo_dir, paths, derives_tests, *, targeted=False):
    commands_by_crate = {}
    for path in paths:
        crate_file = crate_of_rust_path(repo_dir, path)
        if crate_file is None:
            continue

        crate_dir, path_in_crate, is_rust_file = crate_file
        crate_commands = commands_by_crate.setdefault(crate_dir, [] if targeted else [CARGO_CLIPPY])
        if not is_rust_file or not derives_tests:
            continue

        scope = cargo_test_scope(crate_dir, path_in_crate)
        test_command = f"cargo test {scope}" if scope else None
        if test_command and test_command not in crate_commands:
            crate_commands.append(test_command)

    commands = scoped_clippy_commands(repo_dir, paths) if targeted else []
    for crate_dir, crate_commands in commands_by_crate.items():
        if "cargo test --tests" in crate_commands:
            crate_commands = ["cargo test --tests"] if targeted else [CARGO_CLIPPY, "cargo test --tests"]

        crate_rel = script_utils.directory_relative_to(repo_dir, crate_dir)
        commands += [crate_command(command, crate_rel) for command in crate_commands]
    return commands


def takes_listed_test_command(command, repo_dir):
    # A listed test command the gate can store: `coder_gate.py set` refuses one that runs a whole suite.
    return check_scope.runs_tests(command) and not check_scope.runs_whole_check(command, str(repo_dir))


def runs_cargo(command):
    # True when a step of the command runs cargo once its wrappers are peeled: `cd crate && cargo test`,
    # `CARGO_BUILD_JOBS=4 cargo check`, `nice -n 19 env CARGO_BUILD_JOBS=4 cargo nextest run`. False for text the
    # shell splitter cannot read.
    return any(pathlib.PurePosixPath(words[0]).name == "cargo" for words in resolved_command_words(command))


def test_command_families(command):
    # The runner families a listed test command runs: "js", "python" or "cargo", read from its text. A command that
    # names none of them, such as `make test-consistency` or `just test`, is the UNKNOWN_FAMILY.
    return check_scope.runner_family(command) or {UNKNOWN_FAMILY}


def derive_gate_commands(repo_dir, phase_section, env=None):
    # The phase's listed test commands that run less than a whole suite are the gate's test commands, verbatim, and no
    # test command is derived. A phase that lists none of those gets the test commands derived from the files it names.
    # Listed cargo commands replace the derived ones; when none of them runs clippy, a clippy scoped to the named
    # files' targets runs before them.
    paths = plan_format.named_paths(phase_section, repo_dir)
    listed = listed_commands(repo_dir, phase_section)
    return derive_gate_commands_for(repo_dir, paths, listed, env)


def derive_gate_commands_for(repo_dir, paths, listed, env=None, *, include_changed_tests=False):
    # The gate commands for the named `paths` and the phase's `listed` commands, by the rules of derive_gate_commands.
    by_package = {}
    for path in paths:
        package_dir = nearest_directory_with(repo_dir, path, "package.json")
        if package_dir is not None:
            by_package.setdefault(package_dir, []).append(path)

    listed_tests = [command for command in listed if takes_listed_test_command(command, repo_dir)
                    and (not include_changed_tests or not memory_cap_scope.whole_verification_command(
                        command, str(repo_dir)))]
    listed_families = set().union(*(test_command_families(command) for command in listed_tests))
    derives_js_tests = include_changed_tests or not listed_families & {"js", UNKNOWN_FAMILY}
    derives_python_tests = include_changed_tests or not listed_families & {"python", UNKNOWN_FAMILY}
    derives_cargo_tests = not listed_families & {"cargo", UNKNOWN_FAMILY}

    commands = []
    for package_dir, package_paths in by_package.items():
        commands += script_package_commands(repo_dir, package_dir, package_paths, derives_js_tests)
    listed_cargo = [command for command in listed if runs_cargo(command)
                    and not memory_cap_scope.whole_verification_command(command, str(repo_dir))]
    lists_clippy = any(check_scope.runs_cargo_clippy(command) for command in listed_cargo)
    if include_changed_tests:
        commands += list(dict.fromkeys([*cargo_commands(repo_dir, paths, True, targeted=True), *listed_cargo]))
    elif not listed_cargo:
        commands += cargo_commands(repo_dir, paths, derives_cargo_tests)
    elif lists_clippy:
        commands += listed_cargo
    else:
        commands += scoped_clippy_commands(repo_dir, paths) + listed_cargo
    listed_runner = listed_python_runner(listed)
    listed_django = listed_django_test(listed)
    phase_lists_pytest = lists_pytest(listed)
    commands += python_commands(repo_dir, paths, listed_runner, listed_django, phase_lists_pytest,
                                derives_tests=derives_python_tests, env=env)
    commands += [command for command in listed_tests if command not in commands]
    return commands


def plan_gate_commands(repo_dir, plan, phase, env=None, *, paths=None):
    # Returns (commands, has_section): the gate commands of one plan phase, or of the whole plan when it has no entry
    # for the phase, and whether the plan has that entry. Explicit paths replace the plan's named paths; with
    # no plan (`-`), only those paths are used.
    if plan == NO_PLAN:
        return derive_gate_commands_for(repo_dir, paths or (), [], env, include_changed_tests=paths is not None), False

    plan_lines = (repo_dir / plan).read_text().splitlines()
    section = plan_format.phase_text(plan_lines, phase)
    has_section = section is not None
    phase_section = section if has_section else "\n".join(plan_lines)
    if paths is None:
        return derive_gate_commands(repo_dir, phase_section, env), has_section
    tests = [path for path in plan_format.named_paths(phase_section, repo_dir)
             if is_runnable_test_file(path, counts_jest_tests_folder=True)
             or is_runnable_test_file(path, discovers_django_tests=True)
             or (path.endswith(".rs") and "tests" in pathlib.PurePosixPath(path).parts)]
    covered_paths = list(dict.fromkeys([*paths, *tests]))
    commands = derive_gate_commands_for(repo_dir, covered_paths, listed_commands(repo_dir, phase_section), env,
                                        include_changed_tests=True)
    from coder_gate_commands import fill_files

    filled = [fill_files(command, str(repo_dir), paths=covered_paths) for command in commands]
    return list(filter(None, filled)), has_section


def go_test_commands(repo_dir, paths):
    """Use the current-package test command for each changed package inside a Go module."""
    packages = dict.fromkeys((repo_dir / path).parent for path in paths
                             if path.endswith(".go") and nearest_directory_with(repo_dir, path, "go.mod"))
    return [f"cd {shlex.quote(str(package.relative_to(repo_dir)))} && go test ."
            for package in packages if any(package.glob("*.go"))]


def changed_gate_commands(repo_dir, base, plan=NO_PLAN, phase=None, env=None):
    """Derive test and lint commands for the actual diff, without running a whole check."""
    from coder_gate_commands import fill_files

    changed = script_utils.changed_files(repo_dir, base, with_deleted=True)
    paths = [path for path in changed if (repo_dir / path).is_file()]
    commands, _ = plan_gate_commands(repo_dir, plan, phase, env, paths=paths)
    commands = list(dict.fromkeys([*commands, *go_test_commands(repo_dir, changed)]))
    commands = filter(None, (fill_files(command, str(repo_dir), paths=paths) for command in commands))
    return [command for command in commands if not memory_cap_scope.whole_verification_command(command, str(repo_dir))]



def main(argv):
    # Prints one gate command per line for `coder_gate.py set`: the plan's commands.
    if len(argv) != 3:
        sys.exit("usage: gate_commands.py <plan> <phase number> (`-` for no plan)")

    repo_dir = script_utils.repo_root(os.getcwd())
    if repo_dir is None:
        sys.exit("gate_commands: run it from inside the repo")

    plan_rel = None if argv[1] == NO_PLAN else argv[1]
    check_environment = gate_env.repo_check_env(repo_dir, plan_rel)
    commands, _ = plan_gate_commands(repo_dir, argv[1], argv[2], check_environment)
    print("\n".join(commands))


if __name__ == "__main__":
    main(sys.argv)
