"""Whether the uncommitted change of a toolkit checkout is one script and its test file, and the deny text that names
the scoped run for it. Owner of that rule; gates/inline_interpreter_hint.py asks it before a full suite runs.

The pair is one script under claude/.claude/scripts (not its lib/ folder, not a Markdown file) and the test file named
for it, and nothing else in the change outside docs/. Any doubt reads as no pair."""
import os
import shlex

import memory_cap_scope
import notes_paths
import script_utils
import worktree_snapshot

SCRIPTS_FOLDER = "claude/.claude/scripts/"
LIB_FOLDER = SCRIPTS_FOLDER + "lib/"
TEST_FOLDER = "tests/scripts/"
CHECKOUT_FILES = ("tests/run.sh", "tests/parallel_tests.py", "tests/lint.sh")
# A path the change may hold: modified, added (staged or not) or untracked.
PAIR_CODES = {" M", "M ", "MM", "A ", "AM", " A", "??"}
MAIN_SESSION_CLAUSE = ("When the user asked for the full suite, a subagent or lane session reports that to its "
                       "caller and stops; only the main session gives the user the command to run it.")


def is_toolkit_checkout(root):
    """True when the top level holds the suite runner, the test runner, the lint script and the scripts folder."""
    has_files = all(os.path.isfile(os.path.join(root, name)) for name in CHECKOUT_FILES)
    return has_files and os.path.isdir(os.path.join(root, SCRIPTS_FOLDER))


def test_file_for(script):
    """The test file of a script path: tests/scripts/test_<stem>.py, each `-` of the stem read as `_`."""
    stem = os.path.splitext(os.path.basename(script))[0]
    return f"{TEST_FOLDER}test_{stem.replace('-', '_')}.py"


def is_script_path(path):
    """True for a script under the scripts folder that is not in its lib/ folder and not a Markdown file."""
    if not path.startswith(SCRIPTS_FOLDER) or path.startswith(LIB_FOLDER):
        return False
    return not path.endswith(".md")


def changed_paths_outside_docs(root):
    """{path: code} of the change without its docs/ paths, or None when a rename moves a path out of or into docs/
    or between other paths."""
    codes, origins = worktree_snapshot.status_entries(root, strict=True)
    remaining = {}
    for path, code in codes.items():
        origin = origins.get(path)
        in_docs = path.startswith(notes_paths.DOCS_FOLDER)
        origin_in_docs = origin is None or origin.startswith(notes_paths.DOCS_FOLDER)
        if in_docs and origin_in_docs:
            continue
        if origin is not None:
            return None
        remaining[path] = code
    return remaining


def script_and_test(root):
    """The (script, test) paths when the uncommitted change of the repo is exactly that pair, else None. A failing
    `git status` raises script_utils.GitCallError; no commit yet reads as None."""
    if script_utils.git_output(root, "rev-parse", "--verify", "-q", "HEAD") is None:
        return None

    remaining = changed_paths_outside_docs(root)
    if remaining is None or len(remaining) != 2:
        return None
    if not set(remaining.values()) <= PAIR_CODES:
        return None

    for script in remaining:
        if not is_script_path(script):
            continue
        test = test_file_for(script)
        if test in remaining and os.path.isfile(os.path.join(root, test)):
            return script, test
    return None


def scoped_run_text(root, script, test, cap_available):
    """The deny text: the two paths of the pair, the scoped test run and the lint call (absolute quoted paths), and
    what to do for a user-asked full suite. The test run carries the capped prefix only with `cap_available`."""
    runner = shlex.quote(os.path.join(root, "tests", "parallel_tests.py"))
    lint = shlex.quote(os.path.join(root, "tests", "lint.sh"))
    script_path = shlex.quote(os.path.join(root, script))
    test_path = shlex.quote(os.path.join(root, test))
    prefix = f"{memory_cap_scope.CAPPED_PREFIX} " if cap_available else ""
    test_run = f"{prefix}python3 {runner} {os.path.basename(test)}"
    lint_run = f"bash {lint} {script_path} {test_path}"
    return (f"The uncommitted change is the script {script} and its test {test}: a full test suite is not needed. "
            f"Run the test file with `{test_run}`, then lint the two files with `{lint_run}`. "
            f"{MAIN_SESSION_CLAUSE}")


def deny_text(places, cap_available):
    """The scoped-run deny text for the first place whose repo is a toolkit checkout with a pair, else None."""
    for place in places:
        root = script_utils.work_tree_top(place)
        if root is None or not is_toolkit_checkout(root):
            continue
        pair = script_and_test(root)
        if pair is not None:
            return scoped_run_text(root, *pair, cap_available)
    return None
