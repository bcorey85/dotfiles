#!/usr/bin/env python3
"""deferred_findings.py: print the deferred-findings queue of the current repo and branch from review-findings.jsonl.

Reads REVIEW_FINDINGS_FILE (default ~/.claude/review-findings.jsonl) and prints deferred finding rows
(`kind == "finding"`, `actioned == "deferred"`) for the current git checkout's repo and branch.
"""
import os
import pathlib
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent.parent / "lib")]
import script_utils


def findings_path():
    override = os.environ.get("REVIEW_FINDINGS_FILE")
    if override:
        return pathlib.Path(override)
    return pathlib.Path(os.environ.get("HOME", "")) / ".claude" / "review-findings.jsonl"


def read_deferred_rows(path, repo, branch):
    return [
        row for row in script_utils.read_jsonl(path)
        if isinstance(row, dict) and row.get("kind") == "finding" and row.get("actioned") == "deferred"
        and row.get("repo") == repo and row.get("branch") == branch
    ]


def main():
    top = script_utils.repo_root(os.getcwd())
    if not top:
        print("deferred: not inside a git repository")
        return 0
    branch = script_utils.current_branch(top)
    if not branch:
        print("deferred: detached HEAD")
        return 0
    repo = script_utils.repo_name(top)
    path = findings_path()
    if not path.is_file():
        print("deferred: none (no review-findings.jsonl)")
        return 0
    rows = read_deferred_rows(path, repo, branch)
    if not rows:
        print(f"deferred: none for {repo}@{branch}")
        return 0
    print("# deferred")
    for row in rows:
        cols = [
            str(row.get("finding_id") or row.get("date") or ""),
            str(row.get("gate") or ""),
            str(row.get("class") or ""),
            str(row.get("file") or ""),
            str(row.get("line") or ""),
            str(row.get("desc") or ""),
        ]
        print("\t".join(cols))
    return 0


if __name__ == "__main__":
    sys.exit(main())
