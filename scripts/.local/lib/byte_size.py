"""A byte count as text, and the byte count of a folder."""
from __future__ import annotations

import subprocess


def folder_bytes(folder):
    """The bytes under `folder` from `du -sk`, or None when du cannot run or fails."""
    try:
        measured = subprocess.run(["du", "-sk", str(folder)], capture_output=True, text=True,
                                  errors="surrogateescape")
    except OSError:
        return None
    if measured.returncode != 0:
        return None
    fields = measured.stdout.split()
    if not fields or not fields[0].isdigit():
        return None
    return int(fields[0]) * 1024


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
