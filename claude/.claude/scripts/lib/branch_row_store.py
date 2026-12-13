"""branch_row_store.py: the newest `branch_recap` row of a repo and branch, read from the local stream file."""

import pathlib
import subprocess
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent)]
import script_utils

APPEND_ROW = pathlib.Path(__file__).resolve().parent.parent / "telemetry" / "append-jsonl-row"
BRANCH_ROW_TYPE = "branch_recap"


def newest_row(top, branch):
    """The newest branch row of this repo and branch; None when the branch has none or the stream has no path."""
    located = subprocess.run(
        ["bash", str(APPEND_ROW), "--local-path", BRANCH_ROW_TYPE], capture_output=True, text=True, check=False
    )
    if located.returncode != 0:
        return None

    repo_name = script_utils.repo_name(top)
    rows = [
        row
        for row in script_utils.read_jsonl(located.stdout.strip())
        if row.get("repo") == repo_name and row.get("branch") == branch
    ]
    return rows[-1] if rows else None
