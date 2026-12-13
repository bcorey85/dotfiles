"""The one owner of every question about a shell command line. It says whether the command runs tests (runs_tests,
names_test_runner), whether a step can print a runner summary of its own (prints_own_runner_summary), which runner
families it runs (runner_family), whether it is a test, lint, typecheck or build run (is_check), whether it names a
test filter (names_test_filter) or a cargo test target (names_cargo_test_target), and how wide a check it runs: a
whole test suite, lint or build, a targeted run, or none (command_check_scope). A whole run of a runner in
RUNNER_VALUE_FLAGS reads none, not whole. A make target or a docker exec or run call is judged by the commands it
runs (make is read from the Makefile text; a NAME=value argument, a missing Makefile or a missing target makes the
scope "unresolved", which the coder gate refuses; make -n, -q, -t or -h runs no
recipe line except one marked `+` or one that names `$(MAKE)`, which is not judged). Runner wrappers (poetry,
pipenv or uv run, env, timeout and the like) are peeled first, so the command they run is the one judged."""

import os
import pathlib
import shlex
from collections import namedtuple

import bash_ast
import source_paths
from check_runners import (  # noqa: F401  (re-exported: callers import these from check_scope)
    BUILD_PREFIXES,
    CARGO_CRATE_VALUE_FLAGS,
    CARGO_CRATE_WIDE_FLAGS,
    CARGO_WHOLE_TREE_FLAGS,
    CHANGED_FILES_FLAGS,
    CHECK_PROGRAMS,
    CHECK_RUN_LEAVES_OUT_FLAGS,
    CHECK_RUN_PREFIXES,
    CHECK_SCRIPTS,
    CHECK_SUBCOMMANDS,
    DISCOVER_VALUE_OPTIONS,
    DJANGO_TEST_RUN,
    FULL_SUITE_PATTERNS,
    LEAVES_OUT_FLAGS,
    LOOKUP_PROGRAMS,
    MAKE_PROGRAMS,
    MANAGE_TEST_VALUE_OPTIONS,
    MAX_MAKE_DEPTH,
    NEXTEST_IGNORED_ONLY_VALUES,
    NEXTEST_SUBCOMMAND,
    NON_PROGRAM_KINDS,
    NON_RUFF_LEAVE_OUT_FLAG_SETS,
    NON_TEST_PROGRAMS,
    PACKAGE_BINARY_LAUNCHERS,
    PACKAGE_EXTRA_EXEC_WORDS,
    PACKAGE_FOLDER_FLAGS,
    PACKAGE_MANAGERS,
    PACKAGE_SCRIPT_RUNNERS,
    PACKAGE_VALUE_FLAGS,
    PACKAGE_VERBS,
    PACKAGE_VERBS_AND_LOOKUPS,
    PYTEST_MODULE_WORDS,
    PYTEST_RUN_PREFIXES,
    PYTHON_PROGRAM,
    RUNNER_FAMILY_PATTERNS,
    RUNNER_LAUNCHERS,
    RUNNER_SELECTOR_SWITCHES,
    RUNNER_SELECTOR_VALUE_FLAGS,
    RUNNER_VALUE_FLAGS,
    SCOPE_RANK,
    SCRIPT_RUNNERS,
    SCRIPT_VARIANT_WORDS,
    SELECTION_VALUE_FLAGS,
    SUBCOMMAND_RUNNERS,
    TEST_FILTER,
    TEST_FILTER_FLAGS,
    TEST_RUNNER,
    TEST_RUNNER_SCRIPT,
    TEST_RUNNER_WORDS,
    TEST_WORD,
    UNITTEST_FLAG_OPTIONS,
    UNITTEST_MODULE_WORDS,
    UNITTEST_NAME_FILTER_OPTIONS,
    UNITTEST_PATTERN_OPTIONS,
    UNITTEST_PREFIX,
    UNITTEST_SELECTION_FLAGS,
    UNITTEST_START_OPTIONS,
    WHOLE_GO_MODULE,
    WHOLE_PACKAGE_PATHS,
    cargo_test_arguments,
    names_django_test_run,
    names_test_runner,
    package_manager_verb,
    path_program_runs_tests,
    program_runs_tests,
    runner_family,
    runner_script_arguments,
    step_installs_or_looks_up,
    step_runs_test_runner_script,
    step_runs_test_script,
    step_runs_tests,
    test_word_is_subcommand,
    without_crate_wide_flags,
)
from command_words import (
    options_before_separator,
    without_assignments,
    without_flag_values,
)
from launched_command import command_after_wrappers, docker_forwarded_variables, docker_set_variables, unwrap_docker


def matches_prefix(words, prefix):
    if len(words) < len(prefix):
        return False
    for word, expected in zip(words, prefix, strict=False):
        script_variant = expected in SCRIPT_VARIANT_WORDS and word.startswith(expected + ":")
        if word != expected and not script_variant:
            return False
    return True


def test_root_directories(repo_dir):
    from pytest_config import configured_test_roots

    return configured_test_roots(repo_dir)


def direct_check_scope(words, cwd=None):
    # "whole" for a build or a test or lint run with no path, test name, changed-files flag or exclude flag,
    # "targeted" for one with, "none" for any other command and for a whole run of a runner in RUNNER_VALUE_FLAGS.
    # After a pytest prefix, path words that name every test root of cwd between them are no scope; naming only some
    # is a scope.
    # The caller has peeled the runner wrappers. A python program is judged by its basename.
    _, words = package_folder_split(words)
    exec_runner = package_exec_runner(words)
    if exec_runner:
        # A package manager's exec step runs the binary as `npx` would.
        words = ["npx", *exec_runner]

    if words and PYTHON_PROGRAM.fullmatch(os.path.basename(words[0])):
        words = ["python", *words[1:]]
    elif words and os.path.basename(words[0]) == "manage.py":
        words = ["python", *words]

    if any(matches_prefix(words, prefix) for prefix in BUILD_PREFIXES):
        return "whole"

    if len(words) >= 3 and words[0] == "python" and os.path.basename(words[1]) == "manage.py" and words[2] == "test":
        leave_out_words = [word for word in words[3:] if word.split("=", 1)[0] in LEAVES_OUT_FLAGS["manage.py"]]
        labels = [
            word for word in without_flag_values(words[3:], MANAGE_TEST_VALUE_OPTIONS) if not word.startswith("-")
        ]
        return "targeted" if labels or leave_out_words else "whole"

    for prefix in CHECK_RUN_PREFIXES:
        if matches_prefix(words, prefix):
            return check_run_scope(words, prefix, cwd)
    if names_unittest_module(words):
        return "targeted"
    runner_script_words = runner_script_arguments(words)
    if runner_script_words is not None:
        return "targeted" if any(not word.startswith("-") for word in runner_script_words) else "whole"
    return "targeted" if runner_names_part_of_suite(words) else "none"


def check_run_scope(words, prefix, cwd):
    # "targeted" or "whole" for a command that starts with one of CHECK_RUN_PREFIXES, as direct_check_scope reads it.
    leave_out_flags = LEAVES_OUT_FLAGS["ruff"] if prefix == ["ruff", "check"] else CHECK_RUN_LEAVES_OUT_FLAGS
    pytest_run = prefix in PYTEST_RUN_PREFIXES
    args = words[len(prefix) :]
    if pytest_run:
        from pytest_config import pytest_scope_args

        args = pytest_scope_args(args)
    roots = test_root_directories(cwd) if cwd is not None and pytest_run else frozenset()
    named_roots = {os.path.normpath(word) for word in args} & roots
    # Naming one root of several leaves the others out, so the roots are no scope only when all are named.
    roots = roots if named_roots == roots else frozenset()
    # A word that starts with a selection flag has its value attached (`-kfoo`, `--testNamePattern=foo`); the
    # space form already reads its value as a scope word.
    selection_flags = () if prefix == ["ruff", "check"] else SELECTION_VALUE_FLAGS
    scope_words = [
        word
        for word in args
        if word.startswith(CHANGED_FILES_FLAGS)
        or word.startswith(selection_flags)
        or word.split("=", 1)[0] in leave_out_flags
        or not (word.startswith("-") or word == "run" or word in WHOLE_PACKAGE_PATHS or os.path.normpath(word) in roots)
    ]
    return "targeted" if scope_words else "whole"


def names_unittest_module(words):
    # True for `python -m unittest` given a test name, a module, a selection flag (-k, -p, --pattern) or `discover`
    # with both a start directory and a pattern. A bare run and `discover` with at most a start directory run the
    # suite and stay "none".
    if words[: len(UNITTEST_PREFIX)] != UNITTEST_PREFIX:
        return False

    unittest_words = words[len(UNITTEST_PREFIX) :]
    if any(word.startswith(UNITTEST_SELECTION_FLAGS) for word in unittest_words):
        return True

    positional_words = [word for word in unittest_words if not word.startswith("-")]
    if not positional_words:
        return False
    if positional_words[0] != "discover":
        return True

    # `discover` takes its start directory and pattern positionally; -s and -t carry theirs as the next word.
    discover_words = unittest_words[unittest_words.index("discover") + 1 :]
    discover_positionals = [
        word for word in without_flag_values(discover_words, DISCOVER_VALUE_OPTIONS) if not word.startswith("-")
    ]
    return len(discover_positionals) > 1


def package_folder_split(words):
    # (the folder a package manager's own folder flag names, the words without that flag): `pnpm -C pkg exec x` gives
    # ("pkg", ["pnpm", "exec", "x"]). (None, words) when the command has no such leading flag.
    program = os.path.basename(words[0]) if words else ""
    folder_flag = PACKAGE_FOLDER_FLAGS.get(program)
    if folder_flag is None or words[1:2] != [folder_flag] or len(words) < 3:
        return None, words
    return words[2], [words[0], *words[3:]]


def package_command_folder(words):
    # (the folder a package manager's folder flag moves the command to, the words without that flag). The folder is
    # None for an `npm --prefix <dir> exec` step: npm runs the binary in the caller's cwd.
    flag_folder, bare_words = package_folder_split(words)
    is_npm = bool(words) and os.path.basename(words[0]) == "npm"
    if flag_folder and is_npm and package_exec_runner(bare_words) is not None:
        return None, bare_words
    return flag_folder, bare_words


def package_exec_runner(bare_words):
    # The words a package manager's exec step runs (`pnpm exec vitest run x`, bare of any folder flag, gives
    # `vitest run x`; yarn runs a binary through `run`, which also runs a package script, so a yarn step counts only
    # when it names a program of CHECK_PROGRAMS), else None when the words are no such step.
    program = os.path.basename(bare_words[0]) if bare_words else ""
    exec_words = [*PACKAGE_BINARY_LAUNCHERS.get(program, [])[:1], *PACKAGE_EXTRA_EXEC_WORDS.get(program, [])]
    arguments = bare_words[1:]
    if not arguments or arguments[0] not in exec_words:
        return None

    binary_words = arguments[1:]
    if binary_words[:1] == ["--"]:
        binary_words = binary_words[1:]
    if program == "yarn" and (not binary_words or os.path.basename(binary_words[0]) not in CHECK_PROGRAMS):
        return None
    return binary_words


def launched_runner(words):
    # The words of the runner that a launcher such as npx, bundle exec or a package manager's exec runs, else the words
    # as they are.
    exec_runner = package_exec_runner(words)
    if exec_runner is not None:
        return exec_runner

    for launcher in RUNNER_LAUNCHERS:
        if words[: len(launcher)] == launcher:
            return words[len(launcher) :]
    return words


def runner_names_part_of_suite(words):
    # True when a runner of RUNNER_VALUE_FLAGS runs on part of its suite: a positional word or a selector flag. Its
    # whole run stays "none", so a caller that acts on "whole" reads these runners as before. A nextest
    # `--run-ignored only` and a libtest `--ignored` run only the ignored tests, so they count as part of the suite.
    runner_words = launched_runner(words)
    program = os.path.basename(runner_words[0]) if runner_words else ""
    if program not in RUNNER_VALUE_FLAGS:
        return False

    selector_value_flags = RUNNER_SELECTOR_VALUE_FLAGS.get(program, set())
    selector_flags = selector_value_flags | RUNNER_SELECTOR_SWITCHES.get(program, set())
    if program == "cargo" and runs_only_ignored_tests(runner_words[1:]):
        return True

    run_words = without_flag_values(runner_words[1:], RUNNER_VALUE_FLAGS[program] | selector_value_flags)
    # A +toolchain word is cargo's, not a scope. A bare "." names the whole package for every runner but go, where
    # `go test .` runs one package.
    whole_package_words = set() if program == "go" else WHOLE_PACKAGE_PATHS
    positional_words = [
        word
        for word in run_words
        if not word.startswith(("-", "+")) and word != WHOLE_GO_MODULE and word not in whole_package_words
    ]
    if program in SUBCOMMAND_RUNNERS:
        subcommand_length = len(NEXTEST_SUBCOMMAND) if positional_words[:2] == NEXTEST_SUBCOMMAND else 1
        positional_words = positional_words[subcommand_length:]

    flag_names = {word.split("=", 1)[0] for word in run_words if word.startswith("-")}
    return bool(flag_names & selector_flags or positional_words)


def runs_only_ignored_tests(cargo_words):
    # True when a nextest --run-ignored flag, as `--run-ignored only` or `--run-ignored=only`, runs only the ignored
    # tests.
    for index, word in enumerate(cargo_words):
        if word.startswith("--run-ignored="):
            ignored_value = word.split("=", 1)[1]
        elif word == "--run-ignored" and index + 1 < len(cargo_words):
            ignored_value = cargo_words[index + 1]
        else:
            continue

        if ignored_value in NEXTEST_IGNORED_ONLY_VALUES:
            return True
    return False


class CheckScan:
    # What a command line runs: the widest scope found, and the make recipe commands that run a whole suite.
    def __init__(self, extra_whole=None):
        self.extra_whole = extra_whole
        self.scope = "none"
        self.whole_recipes = []
        self.visited_depths = {}

    def note(self, scope):
        if SCOPE_RANK[scope] > SCOPE_RANK[self.scope]:
            self.scope = scope

    def runs_whole(self):
        return self.scope == "whole"


# One simple command being scanned. written_command is the command as written, with its NAME=value words and any
# docker call; words are the same command with the NAME=value words dropped, which is what gets judged.
# recipe is (the make call, the target) while the command is a line of a make recipe.
# A namedtuple, not a dataclass: dataclasses loads inspect, which slows every hook that imports this module.
SimpleCommand = namedtuple("SimpleCommand", ["words", "written_command", "cwd", "depth", "recipe"])

# The Makefile a target is read from, and what the scan of its targets shares.
MakeTargetScan = namedtuple("MakeTargetScan", ["makefile", "makefile_key", "scan", "make_call"])


def program_statements(parsed):
    # The statements that start a program: `[ ... ]`, `[[ ... ]]`, `export`/`local` and `unset` start none.
    return [statement for statement in parsed.statements if statement.kind not in NON_PROGRAM_KINDS]


def simple_command_words(command):
    # The words of each simple command of the command, its NAME=value words first, or None when the text cannot be
    # read.
    parsed = bash_ast.read_command(command)
    if not parsed.readable:
        return None
    word_lists = [list(statement.all_words) for statement in program_statements(parsed)]
    return [words for words in word_lists if words]


def step_words_after_wrappers(command):
    # The words of each simple command with its wrappers peeled; [] when the text cannot be read.
    commands = simple_command_words(command)
    if commands is None:
        return []
    peeled_lists = [command_after_wrappers(words) for words in commands]
    return [words for words in peeled_lists if words]


def scan_command(command, cwd, scan, depth=0, recipe=None):
    # recipe is (the make call, the target) while the command is a line of a make recipe.
    simple_command_list = simple_command_words(command)
    if simple_command_list is None:
        # The text cannot be read: the scope is unresolved.
        scan.note("unresolved")
        return

    for words in simple_command_list:
        written_command = shlex.join(words)
        command_words = without_assignments(words)
        assigned_names = dropped_assignment_names(words, command_words)
        words = command_words
        moved_cwd = cwd_after_cd(words, cwd)
        if moved_cwd is not None:
            cwd = moved_cwd
            continue
        flag_folder, bare_words = package_command_folder(words)
        command_cwd = cwd
        if flag_folder:
            command_cwd = pathlib.Path(cwd) / flag_folder
        simple_command = SimpleCommand(bare_words, written_command, command_cwd, depth, recipe)
        scan_words(simple_command, scan, assigned_names)


def cwd_after_cd(words, cwd):
    # The directory a bare `cd X` (the words of one simple command) moves to, or None when the command is no such cd.
    if len(words) == 2 and words[0] == "cd":
        return pathlib.Path(cwd) / words[1]
    return None


def cwd_after_command(command, cwd):
    # The directory the shell is in after the command: each bare `cd X` among its simple commands, in order, moves it.
    # The cwd unchanged when the text cannot be read.
    simple_command_list = simple_command_words(command)
    if simple_command_list is None:
        return cwd

    for words in simple_command_list:
        moved_cwd = cwd_after_cd(without_assignments(words), cwd)
        if moved_cwd is not None:
            cwd = moved_cwd
    return cwd


def dropped_assignment_names(words, peeled_words):
    # The names of the NAME=value words in the prefix that command_after_wrappers dropped from words.
    dropped_words = words[: len(words) - len(peeled_words)]
    return {word.split("=", 1)[0] for word in dropped_words if "=" in word and not word.startswith("-")}


def scan_words(simple_command, scan, assigned_names=frozenset()):
    # assigned_names holds the names of the NAME=value words that came before the command.
    words = simple_command.words
    peeled_words = command_after_wrappers(words, peel_containers=False)
    assigned_names = assigned_names | dropped_assignment_names(words, peeled_words)
    words = peeled_words
    inner_words = unwrap_docker(words)
    forwarded_names = docker_forwarded_variables(words)
    set_names = docker_set_variables(words)
    if inner_words is not None:
        peeled_inner_words = command_after_wrappers(inner_words, peel_containers=False)
        set_names = set_names | dropped_assignment_names(inner_words, peeled_inner_words)
        words = peeled_inner_words
    if not words:
        return

    if pathlib.PurePath(words[0]).name in MAKE_PROGRAMS:
        # A NAME=value right before make can narrow the target, as one after it does. One before a docker call
        # reaches the make inside the container only when the call forwards it with -e NAME or --env NAME. A docker
        # -e NAME=value or --env NAME=value sets one inside the container, so it reaches the make as well, as does
        # one set by a wrapper inside the container (docker exec x env NAME=v make).
        reaches_make = assigned_names if inner_words is None else (assigned_names & forwarded_names) | set_names
        if reaches_make:
            scan.note("unresolved")
            return
        scan_make(simple_command._replace(words=words), scan)
        return

    scope = "whole" if scan.extra_whole and scan.extra_whole(words) else direct_check_scope(words, simple_command.cwd)
    scan.note(scope)
    if scope == "whole" and simple_command.recipe:
        scan.whole_recipes.append((*simple_command.recipe, simple_command.written_command))


def scan_make(simple_command, scan):
    from makefile_text import load_makefile, parse_make_arguments  # Loaded here: the hooks must start fast.

    arguments = parse_make_arguments(simple_command.words[1:])
    # Printing the commands (-n), answering a question (-q), touching the targets (-t) or printing help (-h) runs no
    # recipe line except one marked `+` or one that names `$(MAKE)`, which is not judged.
    if arguments.runs_no_recipe:
        return

    # A NAME=value argument can narrow the target, so the coder gate and a full-check receipt both let the call
    # through.
    if arguments.has_variable_assignment or simple_command.depth >= MAX_MAKE_DEPTH:
        scan.note("unresolved")
        return

    directory = pathlib.Path(simple_command.cwd) / arguments.directory
    makefile = load_makefile(directory, arguments.files)
    if makefile is None:
        scan.note("unresolved")
        return

    recipe = simple_command.recipe
    make_call = recipe[0] if recipe else simple_command.written_command
    target_scan = MakeTargetScan(makefile, (directory, tuple(arguments.files)), scan, make_call)
    targets = arguments.targets or [makefile.default_goal]
    for target in targets:
        if target is None or not makefile.has_rule(target):
            scan.note("unresolved")
            continue
        scan_target(target_scan, target, simple_command.depth + 1)


def scan_target(target_scan, target, depth):
    makefile = target_scan.makefile
    makefile_key = target_scan.makefile_key
    scan = target_scan.scan
    visit_key = (*makefile_key, target)
    # A target scanned at a shallower depth has had all of its prerequisites and recipe read.
    scanned_depth = scan.visited_depths.get(visit_key)
    if scanned_depth is not None and scanned_depth <= depth:
        return

    if depth > MAX_MAKE_DEPTH:
        scan.note("unresolved")
        return
    scan.visited_depths[visit_key] = depth

    # A prerequisite with no rule is a file, not a target.
    for prerequisite in makefile.all_prerequisites(target):
        if makefile.has_rule(prerequisite):
            scan_target(target_scan, prerequisite, depth + 1)
        elif scan.extra_whole and not (makefile_key[0] / prerequisite).is_file():
            scan.note("unresolved")

    directory = makefile_key[0]
    for recipe_command in makefile.recipe_commands(target):
        scan_command(recipe_command, directory, scan, depth, (target_scan.make_call, target))


def scanned_command(command, cwd, *, extra_whole=None):
    scan = CheckScan(extra_whole)
    scan_command(command, cwd, scan)
    return scan


def command_check_scope(command, cwd):
    # "whole" when the command runs a whole test suite, lint or build, "targeted" when it runs one on named files,
    # "unresolved" when what it runs cannot be read from the text (the coder gate refuses it), else "none". A make
    # target or docker exec is judged by the commands it runs.
    return scanned_command(command, cwd).scope


def step_check_scope(step, cwd):
    """The check scope of one step. A step that joins commands with `;`, `||` or a pipe, inside a group, `if` or loop
    too, is "targeted" when any of its test commands is targeted, since the scan keeps only the widest scope and a
    whole lint would hide a test run on one file. Each command is judged in the directory the earlier `cd X` commands
    moved to."""
    statement_cwd = cwd
    for text in statement_texts_outside_substitutions(step):
        if runs_tests(text) and command_check_scope(text, statement_cwd) == "targeted":
            return "targeted"
        statement_cwd = cwd_after_command(text, statement_cwd)
    return command_check_scope(step, cwd)


def statement_texts_outside_substitutions(command):
    # The text of each simple command, those inside a compound included; [] when the text cannot be read. A command
    # inside `$(...)` is part of the text of the command that holds it.
    parsed = bash_ast.read_command(command)
    texts = []
    for statement in parsed.statements:
        if any(kind in bash_ast.SUBSTITUTION_KINDS for kind, _part, _number in statement.compound):
            continue
        texts.append(parsed.text[statement.span.start : statement.span.end])
    return texts


def and_step_scopes(command, cwd):
    """[(step, its check scope)] for each && step of the command (the whole command when it joins its steps another
    way). A `cd X` step moves the directory the later steps are judged in."""
    step_scopes = []
    parsed = bash_ast.read_command(command)
    and_steps = bash_ast.and_step_texts(parsed)
    for step in and_steps or [command.strip()]:
        step_scopes.append((step, step_check_scope(step, cwd)))
        cwd = cwd_after_command(step, cwd)
    return step_scopes


def runs_whole_check(command, cwd):
    # True when the command runs a whole test suite, lint or build.
    return scanned_command(command, cwd).runs_whole()


def is_readable(command):
    # False when the text cannot be parsed, so nothing can be said about what it runs.
    return simple_command_words(command) is not None


def runs_cargo_clippy(command):
    # True when a step of the command runs `cargo clippy` once its wrappers are peeled: `cd crate && cargo clippy`,
    # `nice -n 19 cargo +nightly clippy`. A quoted "cargo clippy" is one word of another command, so it is no run.
    for words in step_words_after_wrappers(command):
        if os.path.basename(words[0]) != "cargo":
            continue

        subcommand_words = without_flag_values(words[1:], RUNNER_VALUE_FLAGS["cargo"])
        cargo_words = [word for word in subcommand_words if not word.startswith(("+", "-"))]
        if cargo_words[:1] == ["clippy"]:
            return True
    return False


def runs_tests(command):
    """True when a step of the shell command runs tests: a word that is `pytest`, `vitest`, `jest` or `mocha`, or
    `test`, `nextest` or a script or target name that starts `test:` or `test-`, given to a script runner (`npm test`,
    `make test-unit`, `pnpm --filter api test`, `python manage.py test`, `cargo nextest run`). A search, a file
    check, a `cd`, a tool whose argument merely names a test folder, or a package-verb step whose `test-` word names
    a package (`npm install test-x`) is not. False for text that cannot be read."""
    simple_command_list = simple_command_words(command)
    if simple_command_list is None:
        return False

    return any(step_runs_tests(without_assignments(words)) for words in simple_command_list)


NODE_SEPARATOR = "::"


def named_test_targets(command):
    """The words of the command's test-running steps that name a test file or a `file::name` node id, in order."""
    targets = []
    for words in step_words_after_wrappers(command):
        if not step_runs_tests(without_assignments(words)):
            continue
        for word in words:
            path = word.split(NODE_SEPARATOR, 1)[0]
            if not word.startswith("-") and source_paths.is_test_path(path):
                targets.append(word)
    return targets


def prints_own_runner_summary(command):
    """False when no step of the shell command can print a runner summary of its own: every step is a search, a file
    print, a `cd` or similar program, or is negated with `!`, so the answer gates only the no-test-matched check. True
    for any other step (a test runner or a script wrapper such as `bash tests/run.sh`) and for text that cannot be
    read."""
    parsed = bash_ast.read_command(command)
    if not parsed.readable:
        return True

    for statement in program_statements(parsed):
        words = without_assignments(list(statement.all_words))
        if statement.negated or not words:
            continue
        if words[0] not in NON_TEST_PROGRAMS:
            return True
    return False


def cargo_test_runs(command):
    # (the words after `cargo test`, the option words before any `--`) for each `cargo test` step of the command.
    for words in step_words_after_wrappers(command):
        arguments = cargo_test_arguments(words)
        if arguments is not None:
            yield arguments, options_before_separator(arguments)


def names_test_filter(command):
    # True when the command names which tests to run: a filter flag, or a `cargo test` with a name or any word after
    # `--`. A cargo option's value (`-p core`) is no filter.
    if TEST_FILTER.search(command):
        return True

    cargo_value_flags = RUNNER_VALUE_FLAGS["cargo"] | RUNNER_SELECTOR_VALUE_FLAGS["cargo"]
    for arguments, option_words in cargo_test_runs(command):
        if "--" in arguments[:-1]:
            return True
        run_words = without_flag_values(option_words, cargo_value_flags)
        if any(not word.startswith("-") for word in run_words):
            return True
    return False


def words_run_a_check(words):
    # True when the step is a test, lint, typecheck or build run: a program of CHECK_PROGRAMS, a subcommand of
    # CHECK_SUBCOMMANDS, a package script of CHECK_SCRIPTS, or anything direct_check_scope reads as a check.
    _, words = package_folder_split(words)
    words = launched_runner(words)
    if not words:
        return False

    program = os.path.basename(words[0])
    if program in CHECK_PROGRAMS:
        return True

    arguments = [word for word in words[1:] if not word.startswith("+")] if program == "cargo" else words[1:]
    if program in CHECK_SUBCOMMANDS:
        return bool(arguments) and arguments[0] in CHECK_SUBCOMMANDS[program]

    if program in PACKAGE_SCRIPT_RUNNERS:
        script_words = arguments[1:] if arguments[:1] == ["run"] else arguments
        if script_words[:1] and script_words[0] in CHECK_SCRIPTS:
            return True
    return direct_check_scope(words) != "none"


def is_check(command):
    # True when a step of the command is a test, lint, typecheck or build run, whole or on named files, or a
    # script runner given a test word, or any other step that runs tests (a runner word anywhere in the step). A
    # `PACKAGE_MANAGERS` step with a verb of `PACKAGE_VERBS_AND_LOOKUPS`, a `LOOKUP_PROGRAMS` step, or `command -v`
    # is no check, even when it names a runner.
    return any(
        not step_installs_or_looks_up(words) and (words_run_a_check(words) or step_runs_tests(words))
        for words in step_words_after_wrappers(command)
    )


def names_cargo_test_target(command):
    # True when a `cargo test` in the command names a test target for the repeat cap: --lib, --doc, --test, --bin,
    # --example or --bench with a name, or a test-name filter. A run of a whole workspace, of every target kind, of a
    # chosen crate (-p) or with no scope is a full suite. Words after `--` are the test binary's, not a target.
    for _arguments, option_words in cargo_test_runs(command):
        if CARGO_WHOLE_TREE_FLAGS & set(option_words):
            continue

        target_words = without_crate_wide_flags(option_words)
        if runner_names_part_of_suite(["cargo", "test", *target_words]):
            return True
    return False
