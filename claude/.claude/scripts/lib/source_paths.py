"""Which file paths count as source: not a test, a lockfile or a generated file. The one owner of the two test-file
rules every gate reads: `is_test_path` (the file belongs to the tests) and `is_runnable_test_file` (a test runner
can take it alone as a target). It also owns `is_index_file` (a folder's re-export file) and `is_style_file` (a
stylesheet), which simplify slicing leaves out of its counts. It also owns the check-part path kinds
`is_package_path` (JS/TS/CSS/HTML/JSON), `is_shared_path` (HTML and JSON, which both kinds of code read) and
`is_python_path` (.py and Python project config), which check discovery narrows the full check by."""
import pathlib

import notes_paths

LOCKFILE_NAMES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "uv.lock", "Cargo.lock",
                  "Gemfile.lock", "composer.lock", "go.sum", "bun.lockb"}
SCRIPT_SUFFIXES = (".ts", ".tsx", ".mts", ".js", ".jsx", ".mjs")
INDEX_NAMES = {"index.js", "index.jsx", "index.ts", "index.tsx", "index.mjs", "index.cjs", "__init__.py"}
STYLE_SUFFIXES = (".css", ".scss", ".sass", ".less", ".styl", ".pcss")
UI_SUFFIXES = (".tsx", ".jsx", ".vue", ".svelte", ".html", ".htm", *STYLE_SUFFIXES)
UI_FOLDERS = frozenset({"frontend", "web", "client", "ui", "components", "pages", "views"})
SHARED_SUFFIXES = (".html", ".json")
PACKAGE_SUFFIXES = (*SCRIPT_SUFFIXES, ".cjs", ".cts", *SHARED_SUFFIXES)
PYTHON_CONFIG_NAMES = {"pyproject.toml", "setup.py", "setup.cfg", "pytest.ini", "tox.ini", "Pipfile"}


def is_index_file(path):
    """Whether the file only re-exports a folder's contents: index.<script> or __init__.py."""
    return path.rsplit("/", 1)[-1] in INDEX_NAMES


def is_style_file(path):
    """Whether the file is a stylesheet, by suffix and ignoring case."""
    return path.lower().endswith(STYLE_SUFFIXES)


def is_ui_path(path):
    """Whether a path is a UI/frontend file: markup/component/stylesheet suffix, or a script under a UI folder."""
    lowered = path.lower()
    if lowered.endswith(UI_SUFFIXES):
        return True
    parts = lowered.split("/")[:-1]
    return lowered.endswith(SCRIPT_SUFFIXES) and any(part in UI_FOLDERS for part in parts)


def is_package_path(path):
    """Whether a changed path belongs to a package part: JS/TS/CSS/HTML/JSON files, package.json included."""
    return path.lower().endswith(PACKAGE_SUFFIXES) or is_style_file(path)


def is_shared_path(path):
    """Whether a changed path is read by both package code and Python code: an HTML template or a JSON file (a Django
    template or fixture, say), package.json excepted."""
    lowered = path.lower()
    if lowered.rsplit("/", 1)[-1] == "package.json":
        return False
    return lowered.endswith(SHARED_SUFFIXES)


def is_python_path(path):
    """Whether a changed path belongs to a Python part: a .py file or a Python project config file."""
    name = path.rsplit("/", 1)[-1]
    return name.endswith(".py") or name in PYTHON_CONFIG_NAMES or (name.startswith("requirements")
                                                                   and name.endswith(".txt"))


def is_test_path(path):
    """Whether the file belongs to the tests: test-named, or anywhere under a test folder, support files
    (conftest.py, factories, fixtures) included. It never counts toward source size. A file can be a test file and
    still not run alone; see `is_runnable_test_file`."""
    lowered = path.lower()
    name = lowered.rsplit("/", 1)[-1]
    parts = lowered.split("/")[:-1]
    return any(part in ("test", "tests", "__tests__", "spec", "specs") for part in parts) or is_test_name(name)


def is_test_name(name):
    return (name.startswith("test_") or ".test." in name or is_spec_name(name) or "_test." in name
            or name in ("test.py", "tests.py"))


def test_subject_stem(name):
    """The name a test file is named for (test_x.py, x_test.py, test-x.py, x.test.ts, x.spec.ts all give x), or None
    when the name is no test name of those forms."""
    base = name.split(".", 1)[0]
    if ".test." in name or is_spec_name(name):
        return base
    for prefix in ("test_", "test-"):
        if base.startswith(prefix):
            return base[len(prefix):]
    for suffix in ("_test", "-test"):
        if base.endswith(suffix):
            return base[: -len(suffix)]
    return None


def is_spec_name(name):
    return ".spec." in name.lower()


def names_spec_file(text):
    """Whether any word of the text, such as a failing check's log tail, names a spec file."""
    return any(is_spec_name(word.rsplit("/", 1)[-1]) for word in text.split())


def is_runnable_test_file(path, counts_jest_tests_folder=False, discovers_django_tests=False):
    """Whether a test runner can take the file alone as a target: test-named, or, for jest, which runs every script
    file under __tests__/ by default, such a file. Support files under tests/ (__init__.py, conftest.py, factories)
    are test files but do not run alone. The test_ prefix, _test. infix and test.py/tests.py names are Python
    conventions; .test. and .spec. hold for every language. `manage.py test` finds only modules that match its
    default pattern, test*.py."""
    name = path.rsplit("/", 1)[-1]
    if discovers_django_tests:
        return name.startswith("test") and name.endswith(".py")

    lowered_name = name.lower()
    if ".test." in lowered_name or is_spec_name(lowered_name):
        return True

    if lowered_name.endswith(".py") and is_test_name(lowered_name):
        return True

    if not counts_jest_tests_folder:
        return False

    parts = path.split("/")[:-1]
    return "__tests__" in parts and lowered_name.endswith(SCRIPT_SUFFIXES)


def is_migration_metadata(lowered_path):
    # drizzle-kit writes `meta/_journal.json` and `meta/NNNN_snapshot.json` beside its migrations; nobody edits them.
    folders = lowered_path.split("/")[:-1]
    name = lowered_path.rsplit("/", 1)[-1]
    if not folders or folders[-1] != "meta":
        return False

    return name == "_journal.json" or name.endswith("_snapshot.json")


def is_uncounted_path(path):
    lowered = path.lower()
    name = lowered.rsplit("/", 1)[-1]
    return (path.rsplit("/", 1)[-1] in LOCKFILE_NAMES or name.endswith(".lock") or "__snapshots__" in lowered
            or name.endswith(".snap") or "generated" in lowered or ".generated." in name or ".gen." in name
            or name.endswith(".min.js") or "dist" in lowered.split("/")[:-1] or is_migration_metadata(lowered))


def is_counted_source(path):
    return not is_test_path(path) and not is_uncounted_path(path)


def is_gate_counted(path):
    # Source the concentration gate and fix churn count: counted source outside any docs folder (plans, ADRs).
    folders = pathlib.PurePosixPath(path).parts[:-1]
    return is_counted_source(path) and "docs" not in folders


# A change that adds this many lines to files that count toward size (`counts_toward_size`) is large: it gets the
# structure pass.
LARGE_ADDED_LINES = 40


def counts_toward_size(path):
    """Whether a changed file's added lines count toward the LARGE_ADDED_LINES bar: counted source, and not a doc."""
    return is_counted_source(path) and not path.endswith(".md")


def is_doc_path(path):
    """Whether a path is a Markdown file or sits under a docs/ folder, at the top or nested."""
    if path.endswith(notes_paths.NOTES_SUFFIX):
        return True
    return path.startswith(notes_paths.DOCS_FOLDER) or f"/{notes_paths.DOCS_FOLDER}" in path


def is_large_change(added_lines, new_paths):
    """Whether a change is large: it adds LARGE_ADDED_LINES lines to files that count toward size, or it creates a
    new counted source file (untracked or added to the index)."""
    return added_lines >= LARGE_ADDED_LINES or any(is_counted_source(path) for path in new_paths)


def module_of(path):
    # A module is the directory a file sits in; a file at the repo root is the module ".".
    return str(pathlib.PurePosixPath(path).parent)
