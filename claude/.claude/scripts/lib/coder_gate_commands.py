"""Recovery of direct test commands that fail before executing any tests."""
import os
import re
import shlex

import check_output
import check_scope
import memory_cap_scope
import shell_command
from test_run_output import vitest_test_counts

# Only literal shell words: an argv round trip must not change expansion, redirection or compound commands.
LITERAL_COMMAND = re.compile(r'''(?:[\w./:=,@%+ \t-]|'[^']*'|"[^"$`\\]*")*''')
CACHE_FLAG = "--experimental.fsModuleCache"


def vitest_run_without_module_cache(command):
    if not LITERAL_COMMAND.fullmatch(command):
        return None
    words = shell_command.closed_segment_words(command)
    if not words:
        return None
    _, bare = check_scope.package_folder_split(words)
    program = os.path.basename(bare[0])
    if ((program == "yarn" and bare[1:2] not in (["exec"], ["dlx"]))
            or (program == "npm" and bare[1:3] != ["exec", "--"])):
        return None
    runner = check_scope.launched_runner([program, *bare[1:]])
    if runner[1:2] != ["run"] or os.path.basename(runner[0]) != "vitest":
        return None
    options = shell_command.options_before_separator(runner[2:])
    if any(option.partition("=")[0] in (CACHE_FLAG, "--no-experimental.fsModuleCache") for option in options):
        return None
    words.insert(len(words) - len(runner) + 2, CACHE_FLAG + "=false")
    return shlex.join(words)


def retry_stale_vitest(command, repo_root, environment, timeout, code, output):
    """Retry a zero-test missing import, keeping the first result unless the retry passed tests."""
    if (timeout is None or code != 1 or "Cannot find module" not in output
            or vitest_test_counts(output) != "no tests"):
        return code, output
    retry = vitest_run_without_module_cache(command)
    if retry is None:
        return code, output
    # Merge streams before execution so a diagnostic cannot move after the runner's final summary.
    retry_code, retry_output = memory_cap_scope.run_capped_command(retry + " 2>&1", repo_root, environment, timeout)
    if (re.search(r"\b[1-9]\d* passed\b", vitest_test_counts(retry_output))
            and check_output.check_verdict(command, retry_code, retry_output) == check_output.PASSED):
        return retry_code, retry_output
    return code, output  # Older Vitest may reject the flag, or the underlying failure may be real.
