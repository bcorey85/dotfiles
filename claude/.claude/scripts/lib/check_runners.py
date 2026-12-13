"""Test/lint runner tables and per-step runner predicates for lib/check_scope.py."""

import os
import pathlib
import re

from command_words import contains_word_run, without_flag_values, word_set


def _words(text):
    return tuple(text.split())


PYTHON_PROGRAM = re.compile(r"python(3(\.\d+)?)?")
# `manage.py test` options that take the next word as their value, which is not a test label.
MANAGE_TEST_VALUE_OPTIONS = word_set(
    "-v --verbosity --settings --pythonpath --parallel --testrunner -t --top-level-directory -p --pattern --tag "
    "--exclude-tag"
)
# By runner: the flags that leave files or tests out of a `manage.py test` or CHECK_RUN_PREFIXES run. For the
# CHECK_RUN_PREFIXES runners their space form already reads its value as a scope word; this list reads the `=` form.
# ruff's --ignore takes rule codes, so it is no leave-out flag there. A script run through npm, yarn, pnpm or bun reads
# the flags of every runner but ruff.
LEAVES_OUT_FLAGS = {
    "manage.py": {"--exclude-tag"},
    "pytest": word_set("--ignore --ignore-glob --deselect --lf --last-failed --sw --stepwise --co --collect-only"),
    "vitest": {"--exclude"},
    "jest": {"--testPathIgnorePatterns"},
    "eslint": {"--ignore-pattern", "--ignore-path"},
    "ruff": {"--exclude", "--extend-exclude"},
}
# The leave-out flags read for every CHECK_RUN_PREFIXES run but `ruff check`.
NON_RUFF_LEAVE_OUT_FLAG_SETS = [flags for runner, flags in LEAVES_OUT_FLAGS.items() if runner != "ruff"]
CHECK_RUN_LEAVES_OUT_FLAGS = set().union(*NON_RUFF_LEAVE_OUT_FLAG_SETS)
PYTEST_MODULE_WORDS = ["-m", "pytest"]

# The command starts of a test or lint run. A simple command that starts with one covers the whole package when no
# path, test name, changed-files flag or exclude flag follows it. The words "test" and "lint" in a prefix also match
# script names such as "test:unit". A test root folder after a lint start (`ruff check tests`) is a path that limits
# the run, so it counts as scope.
CHECK_RUN_PREFIXES = [
    line.split()
    for line in (
        "npm test",
        "npm t",
        "npm run test",
        "yarn test",
        "yarn run test",
        "pnpm test",
        "pnpm run test",
        "bun test",
        "npx vitest",
        "npx jest",
        "vitest",
        "jest",
        "pytest",
        "python -m pytest",
        "npm run lint",
        "yarn lint",
        "yarn run lint",
        "pnpm lint",
        "pnpm run lint",
        "npx eslint",
        "eslint",
        "ruff check",
    )
]
# These are the only prefixes after which naming a test root folder is no scope.
PYTEST_RUN_PREFIXES = [["pytest"], ["python", *PYTEST_MODULE_WORDS]]
UNITTEST_PREFIX = ["python", "-m", "unittest"]
UNITTEST_NAME_FILTER_OPTIONS = ("-k",)
UNITTEST_PATTERN_OPTIONS = ("-p", "--pattern")
UNITTEST_START_OPTIONS = ("-s", "--start-directory")
UNITTEST_FLAG_OPTIONS = {"-v", "--verbose", "-q", "--quiet", "-f", "--failfast", "-b", "--buffer", "-c", "--catch"}
# The file patterns under which `unittest discover` still runs a whole folder's tests; any other pattern or a name
# filter narrows the run to some of them.
FULL_SUITE_PATTERNS = {"test*.py", "test_*.py"}
UNITTEST_SELECTION_FLAGS = (*UNITTEST_NAME_FILTER_OPTIONS, *UNITTEST_PATTERN_OPTIONS)
# `unittest discover` options that take the next word as their value, which is not a start directory or pattern.
DISCOVER_VALUE_OPTIONS = {*UNITTEST_START_OPTIONS, "-t", "--top-level-directory"}
# The words that make any step a unittest run, wherever the step puts them.
UNITTEST_MODULE_WORDS = ["-m", "unittest"]
# A build always covers the whole package.
BUILD_PREFIXES = [
    line.split()
    for line in ("npm run build", "yarn build", "yarn run build", "pnpm build", "pnpm run build", "bun run build")
]
# Runners read by their own flags, not by CHECK_RUN_PREFIXES. One runs on part of its suite when given a positional
# word (a file, a directory, a package or a test name) or a selector flag. By runner: the flags that take a value
# word, which is no scope. tsc's and dotnet's project flags name the build file, and a whole run with them reads none.
RUNNER_VALUE_FLAGS = {
    "cargo": word_set(
        "--manifest-path --target-dir --target -j --jobs --features -F --profile -D -A -W --test-threads --color "
        "--message-format --config -Z --retries --failure-output --success-output --status-level --final-status-level "
        "--max-fail --cargo-profile --archive-file --format --logfile -P --run-ignored"
    ),
    "go": word_set(
        "-p -coverprofile -o -count -timeout -parallel -tags -cpu -covermode -shuffle -mod -vet -gcflags -ldflags "
        "-asmflags -exec -modfile -overlay -coverpkg -bench -benchtime -blockprofile -blockprofilerate -cpuprofile "
        "-memprofile -memprofilerate -mutexprofile -mutexprofilefraction -trace -outputdir -testlogfile -fuzztime "
        "-fuzzminimizetime -pgo -buildmode -buildvcs -toolexec -compiler -installsuffix -list"
    ),
    "mypy": word_set(
        "--python-version --config-file --cache-dir --python-executable --platform --follow-imports "
        "--disable-error-code --enable-error-code --junit-xml --html-report --cobertura-xml-report --linecount-report "
        "--custom-typeshed-dir --always-true"
    ),
    "pyright": word_set(
        "-p --project --pythonversion --pythonpath --venvpath --level --typeshedpath --pythonplatform "
        "--createstub --verifytypes"
    ),
    "tsc": {"-p", "--project", "-t", "--target", "-m", "--module", "--outDir", "--lib"},
    "dotnet": word_set(
        "--project -c --configuration -f --framework --logger -v --verbosity -r --runtime -o --output --settings "
        "--collect -s --arch -a --os --test-adapter-path --diag --results-directory -e --environment "
        "--blame-hang-timeout"
    ),
    # bats' -p is --pretty, a switch that takes no value and names no tests.
    "bats": {"-j", "--jobs", "-F", "--formatter", "-o", "--output", "--report-formatter"},
    "rspec": word_set(
        "-f --format -r --require -I --seed --order --out --default-path --failure-exit-code --deprecation-out "
        "-O --options"
    ),
    "phpunit": word_set(
        "-c --configuration --log-junit --bootstrap -d --coverage-clover --coverage-html --coverage-xml "
        "--testdox-html --cache-result-file --order-by --random-order-seed --printer --test-suffix --extensions "
        "--cache-directory --processes --log-tap"
    ),
}
# By runner: the flags that pick part of the suite, or leave part of it out, and take a value, as `--flag value` or
# `--flag=value`.
RUNNER_SELECTOR_VALUE_FLAGS = {
    "cargo": word_set(
        "-p --package --test --bench --bin --example -E --filterset --filter-expr --skip --partition --exclude"
    ),
    "go": {"-run", "-skip", "-fuzz"},
    "mypy": {"-p", "--package", "-m", "--module", "--exclude"},
    "dotnet": {"--filter"},
    "rspec": {"-e", "--example", "-t", "--tag", "-P", "--pattern", "--exclude-pattern"},
    "phpunit": {"--filter", "--testsuite", "--group", "--exclude-group", "--exclude-filter", "--exclude-testsuite"},
    "bats": {"--filter", "-f", "--filter-tags", "--negative-filter"},
}
# By runner: the switches that pick part of the suite.
RUNNER_SELECTOR_SWITCHES = {
    "cargo": {"--lib", "--doc", "--bins", "--tests", "--benches", "--examples", "--ignored"},
    "rspec": {"--only-failures", "--next-failure"},
}
# nextest's --run-ignored runs only the ignored tests with one of these values; `all` and `default` stay whole.
NEXTEST_IGNORED_ONLY_VALUES = {"only", "ignored-only"}
# These runners take a subcommand first (cargo test, go vet, cargo nextest run), which is no scope.
SUBCOMMAND_RUNNERS = ("cargo", "go", "dotnet")
NEXTEST_SUBCOMMAND = ["nextest", "run"]
RUNNER_LAUNCHERS = (["npx"], ["bunx"], ["bundle", "exec"])
# The flag with which each package manager runs a command in another folder.
PACKAGE_FOLDER_FLAGS = {"npm": "--prefix", "pnpm": "-C", "yarn": "--cwd"}
# The words with which each package manager runs a dependency's binary as the next word.
PACKAGE_BINARY_LAUNCHERS = {"npm": ["exec", "--"], "pnpm": ["exec"], "yarn": ["run"]}
WHOLE_GO_MODULE = "./..."
SCRIPT_VARIANT_WORDS = ("test", "lint", "build")
SCOPE_RANK = {"none": 0, "targeted": 1, "unresolved": 2, "whole": 3}
MAKE_PROGRAMS = ("make", "gmake")
MAX_MAKE_DEPTH = 5
CHANGED_FILES_FLAGS = ("--changed", "--onlyChanged")
WHOLE_PACKAGE_PATHS = {".", "./"}

# What runs tests. A word that is one of these runs tests wherever it stands in a step.
TEST_RUNNER_WORDS = ("pytest", "vitest", "jest", "mocha")
# A repo's own runner script, which takes the names of the test files to run (`python3 tests/parallel_tests.py x.py`).
TEST_RUNNER_SCRIPT = "parallel_tests.py"
# The wide text reading of a test runner: a runner word, `cargo test`, `go test`, `bun test`, or a package manager
# with a `test` word anywhere after it. A search or print step that names a runner matches it too.
TEST_RUNNER = re.compile(
    r"\b(?:" + "|".join(TEST_RUNNER_WORDS) + r"|cargo\s+test|go\s+test|bun\s+test"
    r"|(?:npm|pnpm|yarn|npx)\b.*\btest\b)\b"
)
# The flags that select tests by name or path and take a value.
SELECTION_VALUE_FLAGS = _words("-k -m -t -run --testNamePattern --test-name-pattern --testPathPattern --grep --filter")
# A command-line flag that names which tests to run. `-m` is left out: `python -m pytest` is no filter.
TEST_FILTER_FLAGS = [flag for flag in SELECTION_VALUE_FLAGS if flag != "-m"] + ["--skip"]
TEST_FILTER = re.compile(
    r"(?:^|\s)(?:" + "|".join(re.escape(flag) for flag in TEST_FILTER_FLAGS) + r")(?:[\s=]|$)|\S::\w"
)
TEST_WORD = re.compile(r"^(?:test(?:[:-][\w:.-]*)?|nextest)$")
# Programs that run a named script or target, and Django's `manage.py`: a `test` word given to one runs tests.
SCRIPT_RUNNERS = ("npm", "pnpm", "yarn", "bun", "make", "just", "task", "cargo", "go", "deno", "manage.py")
# Programs whose arguments only name a test: a search, a file check, a print, a directory change.
NON_TEST_PROGRAMS = _words(
    "test cd git rg grep echo cat ls find diff head tail sed less more tac nl awk cut sort uniq wc jq strings bat"
)
NON_PROGRAM_KINDS = ("test", "declaration", "unset")
DJANGO_TEST_RUN = re.compile(r"\bmanage\.py\s+test\b")
# The runner families a test command can run, read from its text.
RUNNER_FAMILY_PATTERNS = {
    "js": re.compile(r"\b(?:vitest|jest|mocha)\b|\b(?:npm|pnpm|yarn|bun|npx)\b.*\btest\b"),
    "python": re.compile(rf"\bpytest\b|{DJANGO_TEST_RUN.pattern}"),
    "cargo": re.compile(r"\bcargo\s+(?:test|nextest)\b"),
}

# What is a check: a test, lint, typecheck or build run. A program here is a check with any arguments.
CHECK_PROGRAMS = word_set(
    "tsc eslint ruff mypy golangci-lint rspec phpunit shellcheck luacheck stylua bats pyright"
) | set(TEST_RUNNER_WORDS)
# By program: the subcommands that make it a check.
CHECK_SUBCOMMANDS = {
    "go": {"test", "vet"},
    "cargo": {"test", "nextest", "clippy", "check"},
    "dotnet": {"test"},
    "mvn": {"test"},
    "gradle": {"test"},
    "make": {"test", "lint", "check", "typecheck"},
}
PACKAGE_SCRIPT_RUNNERS = {"npm", "pnpm", "yarn", "bun"}
# Package-manager verbs that add, remove or change a package: a test word after one names a package.
PACKAGE_VERBS = {"install", "i", "ci", "add", "remove", "uninstall", "rm", "update", "link", "upgrade", "up", "un"}
# Programs that add a package or look one up. One of these programs given a verb of PACKAGE_VERBS_AND_LOOKUPS is a
# package step.
PACKAGE_MANAGERS = word_set("pip pip3 uv npm pnpm yarn bun poetry pipenv pdm cargo pipx brew apt apt-get dnf yum apk")
PACKAGE_VERBS_AND_LOOKUPS = PACKAGE_VERBS | word_set("show list ls info view download search why outdated")
# The package-manager flags that take a value word, which is no verb. `-w` takes one in npm only; elsewhere it is a
# switch (pnpm `--workspace-root`).
PACKAGE_VALUE_FLAGS = {"--prefix", "--filter", "-F", "--dir", "-w", "--workspace", "--cwd", "-C"}
LOOKUP_PROGRAMS = {"which", "whereis", "type"}
# The words besides the PACKAGE_BINARY_LAUNCHERS word with which a package manager runs the next word as a program
# (`bun x vitest`, `pnpm dlx vitest`).
PACKAGE_EXTRA_EXEC_WORDS = {"npm": ["x"], "pnpm": ["dlx"], "yarn": ["dlx", "exec"], "bun": ["exec", "x"]}
CHECK_SCRIPTS = {"test", "lint", "typecheck", "type-check", "check", "build"}
# A `cargo test` run of a whole workspace or of every target kind is no named target.
CARGO_WHOLE_TREE_FLAGS = {"--workspace", "--all", "--all-targets"}
# The `cargo test` flags that pick a crate or a target kind, which still runs a crate's whole suite. A run limited by
# them alone is no named target for the repeat cap. The first three take a value.
CARGO_CRATE_VALUE_FLAGS = {"-p", "--package", "--exclude"}
CARGO_CRATE_WIDE_FLAGS = CARGO_CRATE_VALUE_FLAGS | {"--tests", "--bins", "--benches", "--examples", "--ignored"}


def step_runs_tests(words):
    # True when one step (assignments already removed) runs tests, by a runner word, a `-m unittest` module run or a
    # script runner's test word.
    if not words or words[0] in NON_TEST_PROGRAMS:
        return False

    return (
        any(word in TEST_RUNNER_WORDS for word in words)
        or contains_word_run(words, UNITTEST_MODULE_WORDS)
        or step_runs_test_script(words)
        or step_runs_test_runner_script(words)
    )


def program_runs_tests(words):
    # True when words[0] itself is the test program: a runner binary, `python -m pytest|unittest`, a python program
    # running a file named parallel_tests.py, or a script runner whose subcommand is a test word (`npm test`). A
    # wrapper word first (`sudo pytest`) is False, and so is a program named by a path (`./pytest`): that file is not
    # known to be the runner.
    if not words or "/" in words[0]:
        return False

    program = words[0]
    if program in TEST_RUNNER_WORDS:
        return True

    if PYTHON_PROGRAM.fullmatch(program) and words[1:3] in (UNITTEST_MODULE_WORDS, PYTEST_MODULE_WORDS):
        return True

    if step_runs_test_runner_script(words):
        return True

    return program in SCRIPT_RUNNERS and test_word_is_subcommand(program, words)


def path_program_runs_tests(words):
    # True when the program word is a path (`./pytest`) whose file name is a test program. The file may not be the
    # runner, so callers must not rewrite such a step.
    if not words or "/" not in words[0]:
        return False

    named_by_file = [os.path.basename(words[0]), *words[1:]]
    return program_runs_tests(named_by_file)


def test_word_is_subcommand(program, words):
    # True when the test word is the runner's own subcommand (`npm test`, `make test-unit`) or the script named by
    # `run`/`run-script` of a package runner (`npm run test`). A later word (`npm exec evil test`) names an argument.
    if len(words) > 1 and TEST_WORD.match(words[1]):
        return True

    if program in PACKAGE_SCRIPT_RUNNERS and len(words) > 2 and words[1] in ("run", "run-script"):
        return bool(TEST_WORD.match(words[2]))

    return False


def runner_script_arguments(words):
    # The words after the repo's runner script when a python program runs it (`python3 tests/parallel_tests.py x.py`),
    # else None.
    if len(words) < 2 or not PYTHON_PROGRAM.fullmatch(os.path.basename(words[0])):
        return None

    if os.path.basename(words[1]) != TEST_RUNNER_SCRIPT:
        return None

    return words[2:]


def step_runs_test_runner_script(words):
    # True when a python program runs the repo's runner script.
    return runner_script_arguments(words) is not None


def step_installs_or_looks_up(words):
    # True when the step is a `PACKAGE_MANAGERS` step with a verb of `PACKAGE_VERBS_AND_LOOKUPS`, a
    # `LOOKUP_PROGRAMS` step, or `command -v` (`pip install pytest`, `pip show pytest`,
    # `npm install -D jest`, `uv add pytest`, `which pytest`, `command -v pytest`): a runner word there names a
    # package, not a run.
    program = os.path.basename(words[0])
    if program in LOOKUP_PROGRAMS:
        return True

    if program == "command":
        return bool({"-v", "-V"}.intersection(words[1:2]))

    return package_manager_verb(words) in PACKAGE_VERBS_AND_LOOKUPS


def package_manager_verb(words):
    # The verb of a package-manager step: the first word after the program that is no flag, or the second after
    # `uv pip` or `uv tool`. `python -m pip` is `pip`. None when the step is no package-manager step.
    program = os.path.basename(words[0])
    arguments = words[1:]
    if PYTHON_PROGRAM.fullmatch(program):
        if arguments[:2] != ["-m", "pip"]:
            return None
        arguments = arguments[2:]
    elif program not in PACKAGE_MANAGERS:
        return None

    value_flags = PACKAGE_VALUE_FLAGS if program == "npm" else PACKAGE_VALUE_FLAGS - {"-w"}
    flagless_arguments = without_flag_values(arguments, value_flags)
    verb_words = [word for word in flagless_arguments if not word.startswith("-")]
    if program == "uv" and verb_words[:1] in (["pip"], ["tool"]):
        verb_words = verb_words[1:]
    if program == "yarn" and verb_words[:1] == ["global"]:
        verb_words = verb_words[1:]
    elif program == "yarn" and verb_words[:1] == ["workspace"]:
        verb_words = verb_words[2:]
    return verb_words[0] if verb_words else None


def step_runs_test_script(words):
    # True when a script runner in the step is followed by a test word (`npm test`, `make test-unit`, `cargo nextest`).
    # A package manager's verb in command position (`npm install test-x`) names a package to change, not a test.
    if package_manager_verb(words) in PACKAGE_VERBS:
        return False

    runner_seen = False
    for word in words:
        if runner_seen and TEST_WORD.match(word):
            return True
        if pathlib.PurePosixPath(word).name in SCRIPT_RUNNERS:
            runner_seen = True
    return False


def names_test_runner(command):
    # True when the command text names a test runner anywhere, a search or print step included. runs_tests is the
    # narrower reading; a caller that must not miss a runner takes either.
    return bool(TEST_RUNNER.search(command))


def names_django_test_run(command):
    # True when the command text names `manage.py test`, a command that only names it included.
    return bool(DJANGO_TEST_RUN.search(command))


def runner_family(command):
    # The runner families the command runs, as a set of "js", "python" and "cargo", read from its text. Empty when it
    # names none of them, such as `make test-consistency` or `just test`.
    return {family for family, runs_family in RUNNER_FAMILY_PATTERNS.items() if runs_family.search(command)}


def cargo_test_arguments(words):
    # The words after `cargo [+toolchain] test`, or None when the step is no `cargo test`.
    if not words or os.path.basename(words[0]) != "cargo":
        return None
    cargo_words = [word for word in words[1:] if not word.startswith("+")]
    return cargo_words[1:] if cargo_words[:1] == ["test"] else None


def without_crate_wide_flags(flag_words):
    # The cargo flags without the CARGO_CRATE_WIDE_FLAGS, as `-p core`, `--package=core` or `--tests`.
    value_free_words = without_flag_values(flag_words, CARGO_CRATE_VALUE_FLAGS)
    return [word for word in value_free_words if word.split("=", 1)[0] not in CARGO_CRATE_WIDE_FLAGS]
