"""Where the toolkit files under test live: the claude/.claude folder of the tree these tests sit in, or the folder
TOOLKIT_CLAUDE_DIR names.

Importing it also guards the real ledger (see guard_real_ledger) and the real review row files (see
guard_real_review_files), and sets MISE_OFFLINE (see set_mise_offline)."""
import os
import pathlib
import shutil
import subprocess
import tempfile

TREE_CLAUDE_DIR = pathlib.Path(__file__).resolve().parents[2] / "claude" / ".claude"
CLAUDE_DIR = pathlib.Path(os.environ.get("TOOLKIT_CLAUDE_DIR") or TREE_CLAUDE_DIR)
REPO_ROOT = TREE_CLAUDE_DIR.parents[1]
# The TOOLKIT_CLAUDE_DIR override moves only the Claude side; the opencode ports always come from this tree.
OPENCODE_AGENTS_DIR = REPO_ROOT / "opencode" / ".config" / "opencode" / "agents"
RIPGREP_CONFIG = REPO_ROOT / "ripgrep" / ".config" / "ripgrep" / "config"
ZSHENV_DIR = REPO_ROOT / "zsh"
SCRIPTS_DIR = CLAUDE_DIR / "scripts"
CODE_DIR = SCRIPTS_DIR / "code"
REVIEW_DIR = SCRIPTS_DIR / "review"
TELEMETRY_DIR = SCRIPTS_DIR / "telemetry"
LIB_DIR = SCRIPTS_DIR / "lib"
TOOLS_DIR = SCRIPTS_DIR / "tools"
GATES_DIR = SCRIPTS_DIR / "gates"
LAND_LANE_SCRIPT = pathlib.Path(os.environ.get("LAND_LANE_SCRIPT") or TOOLS_DIR / "land_lane.py")
MERGE_GATE_PATHS_SCRIPT = pathlib.Path(os.environ.get("MERGE_GATE_PATHS_SCRIPT") or LIB_DIR / "merge_gate_paths.py")
MERGE_GATE_SCRIPT = pathlib.Path(os.environ.get("MERGE_GATE_SCRIPT") or TOOLS_DIR / "merge_gate.py")
MERGE_GATE_REVERT_SCRIPT = pathlib.Path(
    os.environ.get("MERGE_GATE_REVERT_SCRIPT") or TOOLS_DIR / "merge_gate_revert.py")
CODE_SKILL_FILE = CLAUDE_DIR / "skills" / "code" / "SKILL.md"
CODE_PHASE_END_FILE = CLAUDE_DIR / "skills" / "code" / "phase-end-block.md"
CODE_FORK_AGENT_FILE = CLAUDE_DIR / "agents" / "code-fork.md"
# The hooks come from the work repo's CB Security Hooks package and are not tested here, except
# agent-model-guard.sh: it carries a local fork pass and a code-fork deny, both tested in
# test_agent_model_guard.py, that the package must carry too.
WORK_HOOKS = ("scripts/bash-safety-gate.sh", "scripts/block-credential-read.sh", "scripts/write-edit-safety-gate.sh",
              "scripts/agent-model-guard.sh", "scripts/warn-skip-hooks.sh")
# The lib modules a copied hook_input.py imports.
HOOK_INPUT_LIB_MODULES = (
    "hook_input.py", "script_utils.py", "script_core.py",
    "script_state_io.py", "import_guard.py", "gate_refusal.py",
    "shell_command.py", "shell_options.py", "shell_directory.py", "shell_quoting.py", "code_text.py",
)
# The lib modules a copied coder_gate.py imports.
CODER_GATE_LIB_MODULES = (
    "criteria_verdict.py", "shell_command.py", "shell_options.py",
    "shell_directory.py", "shell_quoting.py",
                          "makefile_text.py",
                          "test_run_output.py", "check_output.py", "check_scope.py", "numstat.py", "source_paths.py",
                          "linked_installs.py", "worktree_snapshot.py", "expected_red.py", "full_check_receipt.py",
                          "reviewed_tree.py", "review_credit.py", "file_lock.py", "git_raw_diff.py",
                          "pytest_config.py", "notes_paths.py",
                          "ansi_text.py", "path_list.py", "code_text.py",
                          "gate_env.py", "plan_format.py", "plan_sections.py", "plan_criteria.py",
                          "source_text.py", "collision_retry.py",
                          "ask_outcome_words.py", "import_guard.py", "shell_command_words.py", "code_run_names.py",
                          "fork_review.py", "stored_result.py", "loop_transcript.py", "transcript_time.py",
                          "iso_time.py",
                          "stop_file_names.py", "shell_statements.py", "shell_expansion.py", "memory_cap_scope.py",
                          "message_text.py", "agent_names.py", "fork_close_pass.py", "close_pass_boxes.py",
                          "session_registry.py", "process_group.py", "file_lock.py", "bash_ast.py",
                          "repo_file_writes.py", "command_file_writes.py", "inline_python_writes.py",
                          "python_calls.py",
                          "tree_sitter_xml.py")


def first_python_that_starts(names):
    """The real path of the first named Python that starts, or None.

    A version manager leaves a shim on PATH for a Python it no longer runs, and a shim that runs here can still fail
    under a test's own HOME. So each one found is started, and the path it reports for itself is the one returned."""
    for name in names:
        found = shutil.which(name)
        if not found:
            continue
        started = subprocess.run([found, "-c", "import sys; print(sys.executable)"],
                                 capture_output=True, text=True, check=False)
        if started.returncode != 0:
            continue
        return started.stdout.strip()
    return None


# A Python older than 3.14, or None: its pathlib raises on a path test of a word longer than a file name may be, where
# 3.14 returns False, so a long-text test runs the script under it.
PRE_314_PYTHON = first_python_that_starts(("python3.13", "python3.12", "python3.11"))
# The sweeps that parse every real plan under ~/dev run only with REAL_PLANS=1: a stale plan in some worktree is not a
# toolkit break, so it never fails the default suite.
REAL_PLANS_ENABLED = os.environ.get("REAL_PLANS") == "1"
REAL_PLANS_SKIP_REASON = "set REAL_PLANS=1 to parse the real plans under ~/dev"


def script_in(scripts_root, name):
    """The file called `name` in whichever folder of `scripts_root` holds it."""
    found = sorted(pathlib.Path(scripts_root).glob(f"*/{name}"))
    if not found:
        raise FileNotFoundError(f"{name} is in no folder of {scripts_root}")
    return found[0]


SENTINEL_BOX_READER = '\n\ndef open_criteria_boxes(plan_lines, entry):\n    return [(99, "sentinel box")]\n'


def scripts_copy_with_sentinel_boxes(source, target):
    """Copy the scripts folder `source` to `target`, with the shared close-pass box reader replaced by one that
    returns the single box `(99, "sentinel box")`. A gate run from the copy names that box only when it reads the
    boxes through the shared reader."""
    shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__"))
    with open(pathlib.Path(target) / "lib" / "close_pass_boxes.py", "a", encoding="utf-8") as reader_file:
        reader_file.write(SENTINEL_BOX_READER)


# The env var that names the guard folder, so a reload or a child test process reuses it.
LEDGER_GUARD_VARIABLE = "TOOLKIT_TEST_LEDGER_GUARD"
# The exit code of the guard's `ledger`: EX_SOFTWARE, so a script that reaches it reports a failed ledger call.
LEDGER_GUARD_EXIT = 70
LEDGER_GUARD_SOURCE = f"""#!/bin/sh
echo "ledger: a test reached the real ledger; install fake_ledger or hide the ledger from PATH" >&2
exit {LEDGER_GUARD_EXIT}
"""


def guard_real_ledger():
    """Put a `ledger` that always fails first on PATH and point CARGO_HOME at a folder with no ledger, so a test that
    plants no stand-in can never write rows to the ledger this machine installed. A stand-in from fake_ledger.install
    goes ahead of the guard on PATH. Runs once per process tree: a child process inherits the guard."""
    guard_folder = os.environ.get(LEDGER_GUARD_VARIABLE)
    if guard_folder and os.path.isfile(os.path.join(guard_folder, "ledger")):
        return pathlib.Path(guard_folder)

    global _ledger_guard
    _ledger_guard = tempfile.TemporaryDirectory(prefix="ledger-guard-")
    guard_ledger = pathlib.Path(_ledger_guard.name) / "ledger"
    guard_ledger.write_text(LEDGER_GUARD_SOURCE)
    guard_ledger.chmod(0o755)

    os.environ[LEDGER_GUARD_VARIABLE] = _ledger_guard.name
    os.environ["PATH"] = f"{_ledger_guard.name}{os.pathsep}{os.environ.get('PATH', '')}"
    os.environ["CARGO_HOME"] = _ledger_guard.name
    return pathlib.Path(_ledger_guard.name)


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
            os.path.abspath(entry) if entry else entry for entry in entries.split(os.pathsep))


def set_mise_offline():
    """Tell mise not to reach the network, so a mise shim that a test script runs never waits on one. A value the
    caller set stays."""
    os.environ.setdefault("MISE_OFFLINE", "1")


guard_real_ledger()
guard_real_review_files()
force_suites_setting_off()
absolutize_import_paths()
set_mise_offline()
