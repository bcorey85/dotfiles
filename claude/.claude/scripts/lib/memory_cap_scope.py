"""Whether a Bash command starts a test run outside a memory-capped scope, and the capped form to run instead.

A test run that allocates without bound takes the whole machine's memory and the kernel ends every session on it. A
run inside `systemd-run --user --scope --slice=tests.slice -p MemoryMax=... -p MemorySwapMax=0` dies alone at its own
cap, and the shared slice (the unit in the stowed systemd package) caps all test runs together. uncapped_test_run
names such a command: a step that runs tests (check_scope.step_runs_tests), `tests/run.sh`, or a test program named
by a path (`./pytest`), with no systemd-run wrapper in front of it, or with a systemd-run wrapper that names no shared
slice. Heredoc bodies and comments are not read (`bash_ast.read_command`). A step that asks for usage (`--help`,
`-h`, `--version`, `-V`) runs nothing and is not one. Text `bash_ast.read_command` cannot read is not one either.
cap_available says whether this machine can run the scope: Linux, systemd-run on PATH and a user bus.

is_rewritable_test_run names the case the hook fixes itself: each uncapped test step of the command is a plain
step that runs a test runner or the repo's tests/run.sh, and capped_command puts CAPPED_PREFIX (which carries the
shared slice) in front of the program of each, after any leading reserved word and literal NAME=value words
(script_utils.ENV_ASSIGNMENTS). The hook blocks other uncapped test runs with DENY_TEXT;
gates/inline_interpreter_hint.py says which block answers first.

foreground_full_suite names a command with a full-suite step (tests/run.sh, `unittest discover`, a bare runner),
capped or not: a main session's tool call must run it with run_in_background so the conversation stays open. A run
of one or a few named test files is not one."""

import os
import re
import shlex
import shutil
import sys
import uuid

import bash_ast
import command_words
import launched_command

MEMORY_MAX = "8G"
TEST_SLICE = "tests.slice"
CAPPED_PREFIX_WORDS = (
    "systemd-run",
    "--user",
    "--scope",
    "--quiet",
    f"--slice={TEST_SLICE}",
    "-p",
    f"MemoryMax={MEMORY_MAX}",
    "-p",
    "MemorySwapMax=0",
)
CAPPED_PREFIX = " ".join(CAPPED_PREFIX_WORDS)
# The front of the scope unit name a capped command runs in. systemd-run's own name is built from the pid it runs as,
# and `--scope` and `sh -c` both exec in place: a command that is a single capped-prefix command (no pipe or list, so
# `sh -c` execs it) would get the same name and fail with "Unit ... was already loaded".
CAPPED_UNIT_PREFIX = "capped"
# The shell a capped command runs in: the one subprocess's shell=True uses.
CAPPED_SHELL = "/bin/sh"
SHELLS = {"bash", "sh", "zsh"}
# Assigning either name changes where the shell looks up systemd-run: zsh ties lowercase `path` to PATH.
LOOKUP_PATH_NAMES = {"PATH", "path"}
RUN_SCRIPT_NAME = "run.sh"
RUN_SCRIPT = re.compile(r"(^|/)tests/" + re.escape(RUN_SCRIPT_NAME) + "$")
# A command that holds none of these words runs no test: skip the heavy check_scope import for it.
TEST_WORDS = re.compile(r"test|jest|mocha|run\.sh", re.I)
HELP_FLAGS = {"--help", "-h", "--version", "-V"}
# The log every check block text names; gates import it, never a second copy.
CHECK_LOG = "/tmp/check.log"
LOG_REDIRECT = f"> {CHECK_LOG} 2>&1"
# Each example sends the output to the log with no pipe and no later step, so the call exits with the runner's code.
# The first names one test module (passes in the foreground); the second is the full suite (needs run_in_background in
# a main session).
EXAMPLE_COMMANDS = (
    f"{CAPPED_PREFIX} python3 -m unittest test_x {LOG_REDIRECT}",
    f"{CAPPED_PREFIX} bash tests/run.sh {LOG_REDIRECT}",
)
EXIT_CODE_CLAUSE = (
    f"Send the output to the log with `{LOG_REDIRECT}`, with no pipe and no later step, and read "
    f"the log in a later call: a pipe into tail or a later step in the same call can hide a "
    f"failing exit. "
    f"When another session may be running checks, use a log name of your own in place of the "
    f"shared one."
)
DENY_TEXT = (
    f"A test run outside a memory cap can take all the memory on this machine and end every session on it. "
    f"Put `{CAPPED_PREFIX}` in front of the test program in each test step: the run must go in the "
    f"shared slice {TEST_SLICE}, which caps all test runs together. For example "
    f"`{EXAMPLE_COMMANDS[0]}` or `{EXAMPLE_COMMANDS[1]}` (in a main session the full suite needs "
    f"run_in_background set to true). "
    f"A run that goes past {MEMORY_MAX} is then killed alone and your session survives. "
    f"{EXIT_CODE_CLAUSE}"
)
# systemd appends `.slice` to a slice name that lacks it.
SHARED_SLICE_NAMES = {TEST_SLICE, TEST_SLICE.removesuffix(".slice")}
# Every systemd-run option that takes its value as the next word (`systemd-run --help`); the program starts after them.
SYSTEMD_RUN_VALUE_OPTIONS = {
    "-p",
    "--property",
    "-u",
    "--unit",
    "--slice",
    "-E",
    "--setenv",
    "--description",
    "--working-directory",
    "--root-directory",
    "--uid",
    "--gid",
    "--nice",
    "-M",
    "--machine",
    "-H",
    "--host",
    "-C",
    "--capsule",
    "--service-type",
    "--expand-environment",
    "--output",
    "--json",
    "--job-mode",
    "--background",
    "--path-property",
    "--socket-property",
    "--on-active",
    "--on-boot",
    "--on-startup",
    "--on-unit-active",
    "--on-unit-inactive",
    "--on-calendar",
    "--timer-property",
}


def systemd_run_path():
    """The absolute path of systemd-run found on this process's PATH, or None."""
    return shutil.which("systemd-run")


# Twin: scripts/.local/lib/viewer-memory.bash memory_cap_available. Change one, change both.
# One deliberate difference: the bash side also needs systemctl (for its OOM read); do not copy that here.
def cap_available():
    """True on a machine that can run a systemd user scope."""
    if not sys.platform.startswith("linux") or systemd_run_path() is None:
        return False
    runtime_dir = os.environ.get("XDG_RUNTIME_DIR")
    return bool(runtime_dir) and os.path.exists(os.path.join(runtime_dir, "bus"))


def background_deny_text():
    """The block text for a full suite run in the foreground: it names the memory cap only where cap_available."""
    cap_clause = f", inside the cap (`{CAPPED_PREFIX} <test command>`)" if cap_available() else ""
    scoped_cap_clause = " (still inside the cap)" if cap_available() else ""
    return (
        f"A full test suite in the foreground blocks the conversation until it ends. Rerun the test command "
        f"with the Bash tool's run_in_background set to true{cap_clause}, "
        f"then go on with other work or end the turn until the completion notice arrives. "
        f"{EXIT_CODE_CLAUSE} A run of one or a few named test files may stay in the foreground{scoped_cap_clause}."
    )


def capped_shell_argv(program, command):
    """The argv that runs a shell command text inside the capped scope, in the shared slice.

    `program` is systemd-run's absolute path, so a PATH in the env a caller passes to Popen cannot hide it. Each call
    names a unit of its own."""
    unit_name = f"{CAPPED_UNIT_PREFIX}-{os.getpid()}-{uuid.uuid4().hex}"
    return [program, *CAPPED_PREFIX_WORDS[1:], f"--unit={unit_name}", CAPPED_SHELL, "-c", command]


def shell_popen_args(command):
    """(what to hand Popen, its shell flag) to run a shell command text in the shared capped slice.

    Fail-open: with no systemd user manager (macOS, no user bus) the command text runs through the shell, uncapped."""
    if not cap_available():
        return command, True
    return capped_shell_argv(systemd_run_path(), command), False


def run_capped_command(command, cwd, env, timeout):
    import script_utils

    # Each attempt needs a fresh scope unit, even when retrying the same command.
    argv, _ = shell_popen_args(command)
    code, stdout, stderr = script_utils.run_process(argv, cwd, env=env, timeout=timeout)
    return code, stdout + stderr


def runs_test_script(words):
    """True when the step runs tests/run.sh, directly or through a shell."""
    script_word = run_script_word(words)
    return script_word is not None and bool(RUN_SCRIPT.search(script_word))


def run_script_word(words):
    """The word that would be tests/run.sh: the program word, or the word after a shell. None when there is none."""
    if not words:
        return None
    if os.path.basename(words[0]) in SHELLS:
        return words[1] if len(words) > 1 else None
    return words[0]


def is_systemd_run(words):
    """True when the step's program word is `systemd-run`, bare or by a path. False for no words."""
    return bool(words) and os.path.basename(words[0]) == "systemd-run"


def step_is_uncapped_test_run(words):
    words = command_words.without_assignments(words)
    if not words or HELP_FLAGS.intersection(words):
        return False

    wrapped_words = launched_command.command_after_wrappers(words)
    if is_systemd_run(wrapped_words) and systemd_run_slice(wrapped_words) in SHARED_SLICE_NAMES:
        return False
    return runs_tests_in(program_words(words))


def program_words(words):
    """The words of the program a step runs, with wrappers and a `systemd-run` front peeled off."""
    wrapped_words = launched_command.command_after_wrappers(words)
    if not wrapped_words:
        return wrapped_words

    after_systemd = program_after_systemd_run(wrapped_words)
    return launched_command.command_after_wrappers(after_systemd)


def runs_tests_in(words):
    import check_scope  # pylint: disable=import-outside-toplevel

    return check_scope.step_runs_tests(words) or runs_test_script(words) or check_scope.path_program_runs_tests(words)


def is_own_tests_path(word, name):
    """True when the word names the repo's own tests/<name> by a relative path (`tests/<name>`, `./tests/<name>`)."""
    return word in (f"tests/{name}", f"./tests/{name}")


def _heredoc_runs_as_shell_code(parsed, index, statement):
    if not statement.heredocs:
        return False
    if launched_command.runs_shell(list(statement.all_words)):
        return True
    nxt = bash_ast.next_in_pipeline(parsed, index)
    return nxt is not None and launched_command.runs_shell(list(nxt.all_words))


def uncapped_test_run(command):
    """True when a statement of the command (`bash_ast.read_command`: heredoc bodies and comments excluded)
    is an uncapped test run. Unreadable text gives False."""
    if not TEST_WORDS.search(command):
        return False
    parsed = bash_ast.read_command(command)
    if not parsed.readable:
        return False
    for index, statement in enumerate(parsed.statements):
        if step_is_uncapped_test_run(list(statement.all_words)):
            return True
        if _heredoc_runs_as_shell_code(parsed, index, statement) and any(
            uncapped_test_run(heredoc.body) for heredoc in statement.heredocs
        ):
            return True
    return False


def capped_command(command):
    """The command with the capped prefix in front of the program of each uncapped test step, or None when the hook
    cannot cap them all in place (see is_rewritable_test_run)."""
    if not TEST_WORDS.search(command):
        return None
    parsed = bash_ast.read_command(command)
    if not parsed.readable:
        return None
    if any(c.kind in ("command_substitution", "process_substitution") for c in parsed.compounds):
        return None

    insert_at = []
    for statement in parsed.statements:
        if not step_is_uncapped_test_run(list(statement.all_words)):
            continue
        if statement.name_start < 0 or not _is_rewritable_step(statement):
            return None
        insert_at.append(statement.name_start)
    if not insert_at:
        return None

    capped = command
    for offset in sorted(insert_at, reverse=True):
        capped = capped[:offset] + CAPPED_PREFIX + " " + capped[offset:]
    if capped == command or uncapped_test_run(capped):
        return None
    return capped


def has_only_literal_assignments(assignments):
    """True when every assignment is a literal NAME=value word (script_utils.ENV_ASSIGNMENT) and none sets PATH or
    zsh's `path` (the shell would look systemd-run up on it)."""
    if not assignments:
        return True
    import script_utils  # pylint: disable=import-outside-toplevel

    for assignment in assignments:
        if assignment.name in LOOKUP_PATH_NAMES:
            return False
        if script_utils.ENV_ASSIGNMENT.fullmatch(assignment.raw) is None:
            return False
    return True


def _has_allowed_rewritable_paths(words):
    """True when the program and any test script paths in `words` are permitted for an automatic cap rewrite."""
    # A shell or program named by a path may not be the real one: only tests/run.sh itself may be a path.
    if "/" in words[0] and not is_own_tests_path(words[0], RUN_SCRIPT_NAME):
        return False
    script_word = run_script_word(words)
    names_other_run_script = (
        script_word is not None
        and RUN_SCRIPT.search(script_word)
        and not is_own_tests_path(script_word, RUN_SCRIPT_NAME)
    )
    if names_other_run_script:
        return False
    import check_scope  # pylint: disable=import-outside-toplevel

    runs_runner_script = check_scope.step_runs_test_runner_script(words)
    return not (runs_runner_script and not is_own_tests_path(words[1], check_scope.TEST_RUNNER_SCRIPT))


def _is_rewritable_step(statement):
    """True when one statement is a plain test runner command (with optional leading literal NAME=value assignments and
    plain output/fd redirections)."""
    if statement.negated:
        return False
    if any("<" in redirect.operator for redirect in statement.redirects):
        return False
    if not has_only_literal_assignments(statement.assignments):
        return False
    words = list(statement.words)
    if not words or HELP_FLAGS.intersection(words):
        return False
    if not _has_allowed_rewritable_paths(words):
        return False
    if any(kind in ("subshell", "compound_statement") for kind, _part, _index in statement.compound):
        return False

    import check_scope  # pylint: disable=import-outside-toplevel

    return check_scope.program_runs_tests(words) or runs_test_script(words)


def is_rewritable_test_run(command):
    """True when the hook can cap the command itself: it has an uncapped test step, and each one is a plain step that
    putting the capped prefix in front of its program changes nothing else in. A plain step may open with
    NAME=value words (none setting PATH or zsh's `path`), and carry
    output and fd-merge redirections (`> log`, `2>&1`); it has no wrapper word (`sudo`, `exec`, `time`, `env`),
    subshell, brace group, input redirection or heredoc, and no usage flag. Steps that run no tests are left as they
    are, in any list, loop or pipe, and so are heredoc bodies. A path is accepted only for the repo's own tests/run.sh
    (`tests/run.sh` or `./tests/run.sh`, alone or after a shell) and tests/parallel_tests.py
    (`tests/parallel_tests.py` or `./tests/parallel_tests.py`, after a python program). A command with a
    substitution, or one whose capped form still holds an uncapped test run, is False. The caller sends
    the rewritten command back for the normal permission check, so any doubt is False."""
    return capped_command(command) is not None


def systemd_run_options_end(words):
    """The index of the first word after the options of a `systemd-run` step."""
    _options, index = command_words.command_options(words, SYSTEMD_RUN_VALUE_OPTIONS)
    return index


def program_after_systemd_run(words):
    """The words of the program a `systemd-run` step runs, or the words unchanged for any other step."""
    if not is_systemd_run(words):
        return words

    return words[systemd_run_options_end(words) :]


def systemd_run_slice(words):
    """The slice a `systemd-run` step names (`--slice=X` or `--slice X`), or None when it names none."""
    options, _index = command_words.command_options(words, SYSTEMD_RUN_VALUE_OPTIONS)
    slice_names = list(command_words.option_values(options, "--slice"))
    if not slice_names:
        return None
    return slice_names[-1]


def _discover_pattern(words, discover_value_options):
    """The file pattern given to `unittest discover` (`-p`/`--pattern` or 2nd positional), or None."""
    after = words[words.index("discover") + 1 :]
    for idx, word in enumerate(after):
        if word in ("-p", "--pattern") and idx + 1 < len(after):
            return after[idx + 1]
        if word.startswith("--pattern="):
            return word.split("=", 1)[1]
        if word.startswith("-p") and len(word) > 2:
            return word[2:]
    positionals = [w for w in command_words.without_flag_values(after, discover_value_options) if not w.startswith("-")]
    return positionals[1] if len(positionals) > 1 else None


def is_full_unittest_run(words):
    """True for `python -m unittest` with no module name, or `discover` without a concrete one-file pattern."""
    import check_scope  # pylint: disable=import-outside-toplevel

    if len(words) < 3 or words[1:3] != check_scope.UNITTEST_MODULE_WORDS:
        return False

    positional_words = [word for word in words[3:] if not word.startswith("-")]
    if not positional_words:
        return True
    if positional_words[0] != "discover":
        return False
    pattern = _discover_pattern(words[3:], check_scope.DISCOVER_VALUE_OPTIONS)
    return not pattern or any(ch in pattern for ch in "*?[")


def step_is_full_suite(words):
    words = command_words.without_assignments(words)
    if not words or HELP_FLAGS.intersection(words):
        return False

    final_words = program_words(words)
    if not final_words:
        return False

    if runs_test_script(final_words):
        return True

    import check_scope  # pylint: disable=import-outside-toplevel

    if not check_scope.step_runs_tests(final_words):
        return False

    if os.path.basename(final_words[0]).startswith("python"):
        final_words = ["python", *final_words[1:]]
    return is_full_unittest_run(final_words) or check_scope.direct_check_scope(final_words) == "whole"


def foreground_full_suite(command):
    """True when the command has a full-suite test step. The caller has checked the call is not in the background."""
    if not TEST_WORDS.search(command):
        return False
    parsed = bash_ast.read_command(command)
    if not parsed.readable:
        return False
    return any(step_is_full_suite(list(statement.all_words)) for statement in parsed.statements)


# Wrappers that run the next program in the folder the shell is in.
def scoped_whole_step(words):
    import check_scope  # pylint: disable=import-outside-toplevel

    words = check_scope.launched_runner(words)
    if not words:
        return False
    if step_is_full_suite(words):
        return True
    program = os.path.basename(words[0])
    if program == "go" and check_scope.step_runs_tests(words):
        return check_scope.WHOLE_GO_MODULE in words and not check_scope.runner_names_part_of_suite(words)
    runs_named_runner = program in {"rspec", "phpunit", "bats"} or (program == "dotnet" and words[1:2] == ["test"])
    if program in check_scope.RUNNER_VALUE_FLAGS and (runs_named_runner or check_scope.step_runs_tests(words)):
        return not check_scope.runner_names_part_of_suite(words)
    has_package = any(word in {"-p", "--package"} or word.startswith("--package=") for word in words)
    return (
        program == "cargo"
        and "--all-targets" in words
        and not has_package
        and check_scope.runs_cargo_clippy(shlex.join(words))
    )


def whole_verification_command(command, start_dir):
    """Recognize whole suites in both direct checks and resolved Make recipes."""
    import check_scope  # pylint: disable=import-outside-toplevel

    scan = check_scope.scanned_command(command, start_dir, extra_whole=scoped_whole_step)
    return scan.runs_whole() or scan.scope == "unresolved"


STAYING_WRAPPERS = frozenset(
    {
        "env",
        "timeout",
        "nice",
        "nohup",
        "time",
        "command",
        "exec",
        "builtin",
        "stdbuf",
        "setsid",
        "detach",
        "ionice",
        "unbuffer",
        "taskset",
        "nocorrect",
        "noglob",
        "-",
    }
)
# The systemd-run flags (options with no value) a scope may carry and still run the program in the shell's folder.
SCOPE_FLAG_OPTIONS = {"--user", "--scope", "--quiet"}
CURRENT_FOLDER = "."


def wrappers_stay_in_folder(words):
    """True when every wrapper in front of the command moves nothing: each is in STAYING_WRAPPERS or a group word,
    and no `env` among them is followed by an option (`env -C dir`)."""
    chain = launched_command.wrapper_chain(words)
    allowed = STAYING_WRAPPERS | launched_command.GROUP_WORDS
    if any(name not in allowed for name in chain[:-1]):
        return False

    program = launched_command.command_after_wrappers(words)
    wrapper_words = words[: len(words) - len(program)]
    for index, word in enumerate(wrapper_words):
        if os.path.basename(word) == "env" and words[index + 1].startswith("-"):
            return False
    return True


def scope_option_stays_in_folder(option, value):
    """True for one systemd-run option that leaves the program in the shell's folder, in the `--x v` or `--x=v`
    spelling only."""
    if option in SCOPE_FLAG_OPTIONS:
        return True

    name, equals, joined_value = option.partition("=")
    if name == "--slice":
        return True
    if option == "-p":
        return value.startswith("Memory")
    if name == "--property":
        property_value = joined_value if equals else value
        return property_value.startswith("Memory")
    return False


def scope_stays_in_folder(words):
    """True when a `systemd-run` step is a scope with only the options of SCOPE_FLAG_OPTIONS, a slice and a Memory
    property."""
    options, _end = command_words.command_options(words, SYSTEMD_RUN_VALUE_OPTIONS)
    if "--scope" not in [option for option, _value in options]:
        return False
    return all(scope_option_stays_in_folder(option, value) for option, value in options)


def step_stays_in_folder(words):
    """True when nothing in front of the step's program (wrappers, a `systemd-run` scope) can move its folder."""
    words = command_words.without_assignments(words)
    if not wrappers_stay_in_folder(words):
        return False

    wrapped_words = launched_command.command_after_wrappers(words)
    if not is_systemd_run(wrapped_words):
        return True
    if not scope_stays_in_folder(wrapped_words):
        return False
    return wrappers_stay_in_folder(program_after_systemd_run(wrapped_words))


def unittest_start_folder(words):
    """The folder `python -m unittest` starts in, from the words after `unittest` with one leading `discover` dropped:
    the last `-s` value, else the current folder. None when any word is not a known option or its value, when `-k` is
    given, or when a `-p` or `--pattern` value is not in FULL_SUITE_PATTERNS."""
    if words[:1] == ["discover"]:
        words = words[1:]

    import check_scope  # pylint: disable=import-outside-toplevel

    value_options = {*check_scope.UNITTEST_START_OPTIONS, *check_scope.UNITTEST_PATTERN_OPTIONS}
    options, end = command_words.command_options(["unittest", *words], value_options)
    if end != len(words) + 1:
        return None

    start_folder = CURRENT_FOLDER
    for option, value in options:
        if option not in check_scope.UNITTEST_FLAG_OPTIONS | value_options:
            return None
        if option in value_options and value is None:
            return None
        if option in check_scope.UNITTEST_PATTERN_OPTIONS and value not in check_scope.FULL_SUITE_PATTERNS:
            return None
        if option in check_scope.UNITTEST_START_OPTIONS:
            start_folder = value
    return start_folder


def suite_place_word(words):
    """The word that says which repo a full-suite step runs in: the run script, the runner script, the start folder
    of a `unittest` run, or the current folder for a bare pytest. None for any other program."""
    import check_scope  # pylint: disable=import-outside-toplevel

    if runs_test_script(words):
        return run_script_word(words)
    if check_scope.step_runs_test_runner_script(words):
        return words[1]

    program = os.path.basename(words[0])
    is_python = check_scope.PYTHON_PROGRAM.fullmatch(program) is not None
    if is_python and words[1:3] == check_scope.UNITTEST_MODULE_WORDS:
        return unittest_start_folder(words[3:])
    if is_python and words[1:] == check_scope.PYTEST_MODULE_WORDS:
        return CURRENT_FOLDER
    if words == ["pytest"]:
        return CURRENT_FOLDER
    return None


def suite_step_place(placed):
    """The absolute place of one placed command, or None when it is no full-suite step or its place is in doubt."""
    all_words = list(placed.statement.all_words)
    if placed.directory is None or not step_is_full_suite(all_words):
        return None
    if not step_stays_in_folder(all_words):
        return None

    words = command_words.without_assignments(all_words)
    word = suite_place_word(program_words(words))
    if word is None or command_words.UNREAD_FOLDER.search(word):
        return None

    relative_place = command_words.path_word(word)
    place = os.path.normpath(os.path.join(placed.directory, relative_place))
    if not os.path.isabs(place):
        return None
    return place


def full_suite_places(command, start_dir):
    """The absolute place of each full-suite step of the command, in order, judged from `start_dir`. A step whose
    place is in doubt has no place and is left out, as is every step of a command that holds a substitution or
    that the parser cannot read."""
    if not TEST_WORDS.search(command):
        return []
    parsed = bash_ast.read_command(command)
    if not parsed.readable or any(c.kind in ("command_substitution", "process_substitution") for c in parsed.compounds):
        return []
    placed_steps = list(launched_command.placed_statements(parsed, start_dir, warn_commands=()))

    places = [suite_step_place(placed) for placed in placed_steps]
    return [place for place in places if place is not None]
