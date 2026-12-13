"""The local row files the telemetry writers append to, for tests of those writers.

`install(directory)` returns the environment entries that point every writer file at `directory`, so a test
never touches the real `~/.claude` rows. `local_rows(env)` reads the review rows back, each with `_type` added,
and `file_rows(env, variable)` reads one file by the variable that names it.
"""

import json
import pathlib

ROW_FILES = {
    "REVIEW_FINDINGS_FILE": "review-findings.jsonl",
    "REVIEW_METRICS_FILE": "review-metrics.jsonl",
    "REVIEW_ESCAPES_FILE": "review-escapes.jsonl",
    "ESCAPE_TEXT_FILE": "escape-text.jsonl",
    "SPEC_RUNS_FILE": "spec-runs.jsonl",
    "SCAN_RUNS_FILE": "scan-runs.jsonl",
    "SKILL_USAGE_FILE": "skill-usage.jsonl",
    "SECOND_DRAFT_FILE": "second-draft.jsonl",
    "BRANCH_RECAP_FILE": "branch-recap-receipts.jsonl",
}


def install(directory):
    """The env entries that put every writer file in `directory`."""
    return {variable: str(pathlib.Path(directory) / file_name) for variable, file_name in ROW_FILES.items()}


def file_rows(env, variable):
    """The rows the writer appended to the file `variable` names, oldest first."""
    rows_path = pathlib.Path(env[variable])
    if not rows_path.is_file():
        return []
    return [json.loads(line) for line in rows_path.read_text().splitlines() if line.strip()]


def local_rows(env, row_type=None):
    """The review rows the writers appended to the findings and metrics files, oldest first (findings file, then
    metrics file), each with `_type` added: review_finding or review_run by its kind, review_metrics for the metrics
    file. Only those of `row_type` when given."""
    rows = []
    for row in file_rows(env, "REVIEW_FINDINGS_FILE"):
        rows.append({**row, "_type": f"review_{row['kind']}"})
    for row in file_rows(env, "REVIEW_METRICS_FILE"):
        rows.append({**row, "_type": "review_metrics"})
    return [row for row in rows if row_type is None or row["_type"] == row_type]
