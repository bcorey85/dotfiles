"""suite_receipts.py: the reader half of the suite receipts file (`suite-receipts.jsonl` in a repo's common git dir):
the work tree's hash, the latest receipt row for a tree, and whether a row is green. Standard library only.
Owner of suite receipt reading. Import it; the writer is tools/suite_receipt.py."""
import json
import os
import pathlib
import subprocess
import tempfile

RECEIPTS_FILE = "suite-receipts.jsonl"
# The keys is_green reads from every row.
REQUIRED_ROW_KEYS = ("exit", "failed", "tests")


class ReceiptError(Exception):
    """A git call or a receipt file could not give its answer."""


class ReceiptRowError(ReceiptError):
    """A row of the receipts file is corrupt; the row is the thing to repair or remove."""


def receipt_git(repo, *args, env=None):
    """Standard output of `git <args>` in repo without its trailing newline; raise ReceiptError when git fails."""
    try:
        finished = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, env=env,
                                  stdin=subprocess.DEVNULL)
    except OSError as error:
        raise ReceiptError(f"cannot run git: {error}") from error
    if finished.returncode != 0:
        raise ReceiptError(f"git {' '.join(args)} failed in {repo}: {finished.stderr.strip()}")
    return finished.stdout.rstrip("\n")


def git_succeeds(repo, *args):
    """True when `git <args>` exits 0 in repo."""
    finished = subprocess.run(["git", *args], cwd=repo, capture_output=True, stdin=subprocess.DEVNULL)
    return finished.returncode == 0


def work_tree_hash(repo):
    """The tree hash of the work tree as it stands, ignored files left out, built in a temporary index so the repo's
    own index stays as it is."""
    top = receipt_git(repo, "rev-parse", "--show-toplevel")
    with tempfile.TemporaryDirectory() as scratch:
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        env["GIT_INDEX_FILE"] = str(pathlib.Path(scratch) / "index")
        # An unborn branch has no HEAD tree to start from; the empty index then takes every file from `add`.
        if git_succeeds(top, "rev-parse", "--verify", "--quiet", "HEAD"):
            receipt_git(top, "read-tree", "HEAD", env=env)
        receipt_git(top, "add", "--all", env=env)
        return receipt_git(top, "write-tree", env=env)


def suite_receipts_file(repo):
    """The receipts file in the common git dir of repo, shared by all of its worktrees."""
    common_dir = receipt_git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return pathlib.Path(common_dir) / RECEIPTS_FILE


def missing_row_keys(row):
    """The keys a receipt row must hold that `row` lacks; every key when the row is no object."""
    if not isinstance(row, dict):
        return list(REQUIRED_ROW_KEYS)
    return [key for key in REQUIRED_ROW_KEYS if key not in row]


def latest_suite_receipt(repo, tree):
    """The last row in the receipts file for `tree`, or None when no row names it."""
    path = suite_receipts_file(repo)
    if not path.exists():
        return None
    found = None
    for number, line in enumerate(path.read_text().splitlines(), start=1):
        try:
            row = json.loads(line)
        except ValueError as error:
            raise ReceiptRowError(f"{path}:{number} is not a JSON receipt row: {error}") from error
        missing = missing_row_keys(row)
        if missing:
            raise ReceiptRowError(f"{path}:{number} is not a JSON receipt row: expected an object with "
                                  f"{', '.join(missing)}")
        if row.get("tree") == tree:
            found = row
    return found


def is_green(row):
    """True when the receipt row is a passing run that ran at least one test."""
    return row["exit"] == 0 and row["failed"] == 0 and row["tests"] > 0
