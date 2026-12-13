"""Markdown table blocks."""

import re

TABLE_SEPARATOR = re.compile(r"^\|[\s:|-]+\|?\s*$")


def table_blocks(lines):
    """The tables of `lines`, each a list of its rows (header first), a row being one line that starts with `|`."""
    blocks = []
    current = []
    for line in lines:
        if line.lstrip().startswith("|"):
            current.append(line.strip())
            continue
        if current:
            blocks.append(current)
            current = []
    if current:
        blocks.append(current)
    return blocks
