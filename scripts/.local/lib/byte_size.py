"""A byte count as text."""
from __future__ import annotations


def human_size(size):
    """`512 B`, `2.0 KiB`, `1.5 TiB`, or `size unknown` for None."""
    if size is None:
        return "size unknown"
    if size < 1024:
        return f"{size} B"
    value = float(size)
    for unit in ("KiB", "MiB", "GiB"):
        value /= 1024
        if value < 1024:
            return f"{value:.1f} {unit}"
    value /= 1024
    return f"{value:.1f} TiB"
