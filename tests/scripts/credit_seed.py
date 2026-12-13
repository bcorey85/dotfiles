"""Seeds the review-credit store and the review-findings rows that log_escape.py reads, for tests of its writers.

`seed(gate_dir, findings_file, top, credits, rows)` replaces the credit store of `top` and the review-findings file.
"""

import json
import pathlib

REPO_NAME = "repo"


def credit(at, by, merge_base):
    return {"at": at, "by": by, "merge_base": merge_base, "base_ref": merge_base, "fingerprint": f"fp-{at}"}


def run_row(session, date, run_id, branch, repo=REPO_NAME, **extra):
    return {
        "kind": "run",
        "session": session,
        "date": date,
        "run_id": run_id,
        "branch": branch,
        "repo": repo,
        "gate": "code-reviewer",
        "n_findings": 0,
        **extra,
    }


def finding_row(session, date, finding_id, branch, file, line, repo=REPO_NAME, **extra):
    return {
        "kind": "finding",
        "session": session,
        "date": date,
        "finding_id": finding_id,
        "branch": branch,
        "repo": repo,
        "file": file,
        "line": line,
        "disposition": "fix",
        "actioned": "none",
        **extra,
    }


def seed(gate_dir, findings_file, top, credits, rows):
    gate_path = pathlib.Path(gate_dir)
    gate_path.mkdir(parents=True, exist_ok=True)
    (gate_path / "credits.json").write_text(json.dumps({str(top): credits}))
    lines = [json.dumps(row) for row in rows]
    pathlib.Path(findings_file).write_text("".join(f"{line}\n" for line in lines))
