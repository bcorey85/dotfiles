#!/usr/bin/env python3
"""Where the review-row logger scripts are, and one call of a logger script."""

import script_utils

FAILURE_DETAIL_CHARACTERS = 400


def finding_logger():
    return script_utils.toolkit_script("LOG_REVIEW_FINDING_SCRIPT", "skills/review/log-review-finding")


def metrics_logger():
    return script_utils.toolkit_script("LOG_REVIEW_METRICS_SCRIPT", "skills/review/log-review-metrics")


def call_logger(argv, cwd, timeout=None):
    """None when the logger exited 0, else a failure text with the end of its output."""
    try:
        code, output = script_utils.run_command(argv, cwd=cwd, timeout=timeout)
    except OSError as error:
        return f"logger failed: cannot run {argv[0]}: {error}"
    if code == 0:
        return None
    detail = script_utils.one_line(output[-FAILURE_DETAIL_CHARACTERS:], FAILURE_DETAIL_CHARACTERS)
    return f"logger failed (exit {code}): {detail}"
