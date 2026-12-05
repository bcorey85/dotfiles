"""steering_limit.py: the line limit of a steering file and the count of its lines. Owner of both: a gate and
`hillclimb_reads.py check` share them. Standard library only."""

LINE_LIMIT = 150


def is_over_limit(count):
    """Whether a line count is over the limit."""
    return count > LINE_LIMIT


def line_count(file_path):
    """Count of newline bytes, like `wc -l`. Raises OSError when the file cannot be opened."""
    with open(file_path, "rb") as handle:
        return handle.read().count(b"\n")
