"""Fix-commit churn: how many bug-fix commits touched each file in a recent window.

A fix commit is one whose subject starts with fix, fixes or fixed, after an optional `<prefix>:`.
"""
import pathlib
import re
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent)]
from script_utils import git_output, repo_root
from source_paths import is_gate_counted, module_of

CHURN_WINDOW_DAYS = 90
DEFAULT_SINCE = f"{CHURN_WINDOW_DAYS} days ago"
COLLAPSE_THRESHOLD = 5
LISTED_FILES = 10
FIX_SUBJECT = re.compile(r"^(?:[^\s:]+:\s*)?fix(?:e[sd])?\b", re.IGNORECASE)
COMMIT_START = "\x1e"


def fix_commit_counts(repo_dir, paths=()):
    """{path: fix commits in the default window} for the gate-counted files under `paths` (the whole repo when empty)
    that still exist, or None when git cannot read the log."""
    args = ["log", "--no-merges", f"--since={DEFAULT_SINCE}", f"--format={COMMIT_START}%s", "--name-only"]
    if paths:
        args += ["--", *paths]
    log_text = git_output(repo_dir, *args)
    work_tree = repo_root(repo_dir)
    if log_text is None or work_tree is None:
        return None

    counts = {}
    for commit in log_text.split(COMMIT_START):
        lines = [line.strip() for line in commit.splitlines() if line.strip()]
        if not lines or not FIX_SUBJECT.search(lines[0]):
            continue
        for file_path in set(lines[1:]):
            if is_gate_counted(file_path) and (work_tree / file_path).exists():
                counts[file_path] = counts.get(file_path, 0) + 1
    return counts


def churn_summary(counts, minimum=1):
    """The churn lines for the files with at least `minimum` fix commits, most first, or [] when none has."""
    ranked = sorted((-count, path) for path, count in counts.items() if count >= minimum)
    if not ranked:
        return []

    lines = [f"Churn: fix commits per file in the last {CHURN_WINDOW_DAYS} days. A file with {COLLAPSE_THRESHOLD} or "
             "more shows Accretion: a change to it weighs a Collapse pass against one more patch."]
    for negative_count, path in ranked[:LISTED_FILES]:
        count = -negative_count
        mark = f"  Collapse pass: `/refactor simplify {module_of(path)}`" if count >= COLLAPSE_THRESHOLD else ""
        lines.append(f"  {count:3d}  {path}{mark}")
    if len(ranked) > LISTED_FILES:
        lines.append(f"  ... and {len(ranked) - LISTED_FILES} more")
    return lines

