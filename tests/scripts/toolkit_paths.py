"""Where the toolkit files these tests call live: the claude/.claude folder of the agent-toolkit submodule, or the
folder TOOLKIT_CLAUDE_DIR names.

Importing it also guards the real review row files (see guard_real_review_files), and sets MISE_OFFLINE (see
set_mise_offline)."""

import os
import pathlib
import sys
import tempfile

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
_SUBMODULE_CLAUDE_DIR = REPO_ROOT / "agent-toolkit" / "claude" / ".claude"
CLAUDE_DIR = pathlib.Path(os.environ.get("TOOLKIT_CLAUDE_DIR") or _SUBMODULE_CLAUDE_DIR)
RIPGREP_CONFIG = REPO_ROOT / "ripgrep" / ".config" / "ripgrep" / "config"
ZSHENV_DIR = REPO_ROOT / "zsh"
SCRIPTS_DIR = CLAUDE_DIR / "scripts"
LIB_DIR = SCRIPTS_DIR / "lib"
TOOLS_DIR = SCRIPTS_DIR / "tools"
# The interpreter running the tests, never a version-manager shim: sys.executable is the shim when Python found itself
# through one on PATH, and a test's python3 stub that execs the shim loops back into itself.
REAL_PYTHON = str(pathlib.Path(sys.base_prefix) / "bin" / f"python{sys.version_info.major}.{sys.version_info.minor}")


# The env var that names the folder of the review row files, so a child test process reuses it.
REVIEW_FILES_GUARD_VARIABLE = "TOOLKIT_TEST_REVIEW_FILES_GUARD"


def guard_real_review_files():
    """Point REVIEW_FINDINGS_FILE and REVIEW_METRICS_FILE at files in a temp folder, so a test that runs a review row
    writer with the real HOME never appends to the real ~/.claude files. A value the caller set stays. Runs once per
    process tree: a child process inherits the guard."""
    guard_folder = os.environ.get(REVIEW_FILES_GUARD_VARIABLE)
    if not guard_folder or not os.path.isdir(guard_folder):
        global _review_files_guard
        _review_files_guard = tempfile.TemporaryDirectory(prefix="review-files-guard-")
        guard_folder = _review_files_guard.name
        os.environ[REVIEW_FILES_GUARD_VARIABLE] = guard_folder

    os.environ.setdefault("REVIEW_FINDINGS_FILE", os.path.join(guard_folder, "review-findings.jsonl"))
    os.environ.setdefault("REVIEW_METRICS_FILE", os.path.join(guard_folder, "review-metrics.jsonl"))
    return pathlib.Path(guard_folder)


SETTING_OFF_ENV = {"SUITES_ON_GITHUB_OFF": "1"}


def force_suites_setting_off():
    """Turn the user-level suites-on-GitHub setting off for every test process, so a machine that has the setting file
    never changes a result. A test of the setting itself clears the variable for its own run."""
    os.environ.update(SETTING_OFF_ENV)


def absolutize_import_paths():
    """Make each relative entry of PYTHONPATH and NODE_PATH absolute against the current folder. A test that runs a
    check in a nested fixture repo would otherwise read `tests/scripts` as a path inside that repo."""
    for variable in ("PYTHONPATH", "NODE_PATH"):
        entries = os.environ.get(variable)
        if not entries:
            continue
        os.environ[variable] = os.pathsep.join(
            os.path.abspath(entry) if entry else entry for entry in entries.split(os.pathsep)
        )


def set_mise_offline():
    """Tell mise not to reach the network, so a mise shim that a test script runs never waits on one. A value the
    caller set stays."""
    os.environ.setdefault("MISE_OFFLINE", "1")


guard_real_review_files()
force_suites_setting_off()
absolutize_import_paths()
set_mise_offline()
