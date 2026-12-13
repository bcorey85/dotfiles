"""review_findings_file.py: the path of the local review-findings stream, REVIEW_FINDINGS_FILE or the default."""

import os
import pathlib


def findings_path():
    override = os.environ.get("REVIEW_FINDINGS_FILE")
    if override:
        return pathlib.Path(override)

    return pathlib.Path(os.environ.get("HOME", str(pathlib.Path.home()))) / ".claude" / "review-findings.jsonl"
