"""Recovery of direct test commands that fail before executing any tests."""

import os
import pathlib
import re
import shlex

import check_output
import check_scope
import memory_cap_scope
import script_utils
from command_words import options_before_separator, without_assignments, words_with_operators
from source_paths import is_runnable_test_file
from test_run_output import vitest_test_counts

# Only literal shell words: an argv round trip must not change expansion, redirection or compound commands.
LITERAL_COMMAND = re.compile(r"""(?:[\w./:=,@%+ \t-]|'[^']*'|"[^"$`\\]*")*""")
CACHE_FLAG = "--experimental.fsModuleCache"
FILES_PLACEHOLDER = re.compile(r"\{(files|tests|jest-tests)(?::([^{}]*))?\}")


def vitest_run_without_module_cache(command):
    if not LITERAL_COMMAND.fullmatch(command):
        return None
    words = words_with_operators(command)
    if not words:
        return None
    _, bare = check_scope.package_folder_split(words)
    program = os.path.basename(bare[0])
    if (program == "yarn" and bare[1:2] not in (["exec"], ["dlx"])) or (
        program == "npm" and bare[1:3] != ["exec", "--"]
    ):
        return None
    runner = check_scope.launched_runner([program, *bare[1:]])
    if runner[1:2] != ["run"] or os.path.basename(runner[0]) != "vitest":
        return None
    options = options_before_separator(runner[2:])
    if any(option.partition("=")[0] in (CACHE_FLAG, "--no-experimental.fsModuleCache") for option in options):
        return None
    words.insert(len(words) - len(runner) + 2, CACHE_FLAG + "=false")
    return shlex.join(words)


def retry_stale_vitest(command, repo_root, environment, timeout, code, output):
    """Retry a zero-test missing import, keeping the first result unless the retry passed tests."""
    if timeout is None or code != 1 or "Cannot find module" not in output or vitest_test_counts(output) != "no tests":
        return code, output
    retry = vitest_run_without_module_cache(command)
    if retry is None:
        return code, output
    # Merge streams before execution so a diagnostic cannot move after the runner's final summary.
    retry_code, retry_output = memory_cap_scope.run_capped_command(retry + " 2>&1", repo_root, environment, timeout)
    if (
        re.search(r"\b[1-9]\d* passed\b", vitest_test_counts(retry_output))
        and check_output.check_verdict(command, retry_code, retry_output) == check_output.PASSED
    ):
        return retry_code, retry_output
    return code, output  # Older Vitest may reject the flag, or the underlying failure may be real.


def command_directory(command, repo_root):
    # A leading `cd <dir> &&` or `cd <dir> ;`, or a package manager's folder flag (`pnpm -C <dir>`,
    # `npm --prefix <dir>`, `yarn --cwd <dir>`), sets the directory that {files} or {tests} is relative to.
    words = words_with_operators(command)
    if words is None:
        return repo_root
    if len(words) >= 3 and words[0] == "cd" and words[2] in ("&&", ";"):
        return str((pathlib.Path(repo_root) / words[1]).resolve())

    flag_folder, _ = check_scope.package_command_folder(without_assignments(words))
    if flag_folder:
        return str((pathlib.Path(repo_root) / flag_folder).resolve())
    return repo_root


def scoped_file_names(command, repo_root, directory, paths):
    root, folder = pathlib.Path(repo_root), pathlib.Path(directory)
    package = folder / "package.json" if "js" in check_scope.runner_family(command) else None
    names = []
    for name in paths:
        path = root / name
        if not path.is_relative_to(folder):
            continue
        if package and script_utils.nearest_file_upward(path.parent, "package.json", root) != package:
            continue
        names.append(str(path.relative_to(folder)))
    return names


def fill_files(command, repo_root, *, base="HEAD", paths=None):
    # Returns the command with each {files}, {tests} or {jest-tests} filled, or None when a placeholder keeps no file.
    if not FILES_PLACEHOLDER.search(command):
        return command

    directory = command_directory(command, repo_root)
    changed_file_list = (
        script_utils.changed_files(directory, base)
        if paths is None
        else scoped_file_names(command, repo_root, directory, paths)
    )

    filled_command = command
    for match in FILES_PLACEHOLDER.finditer(command):
        keeps_only_tests = match.group(1) != "files"
        counts_jest_tests_folder = match.group(1) == "jest-tests"
        suffixes = tuple(suffix for suffix in (match.group(2) or "").split(",") if suffix)
        kept_files = [
            name
            for name in changed_file_list
            if (not suffixes or name.endswith(suffixes))
            and (not keeps_only_tests or is_runnable_test_file(name, counts_jest_tests_folder))
        ]
        if not kept_files:
            return None
        quoted_files = " ".join(shlex.quote(name) for name in kept_files)
        filled_command = filled_command.replace(match.group(0), quoted_files, 1)
    return filled_command
