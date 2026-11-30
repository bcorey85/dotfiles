"""merged_ranges.py: ranges that share a point joined into one. Standard library only.
Owner of range merging. Import it; never merge ranges another way."""


def merged_ranges(ranges):
    """The `(first, last)` pairs of `ranges` (inclusive ends, any comparable values) sorted, with pairs that share a
    point joined. `1-3` and `4-6` share no point and stay apart. The input is not changed."""
    merged = []
    for first, last in sorted(ranges):
        if not merged or first > merged[-1][1]:
            merged.append((first, last))
            continue
        joined_first, joined_last = merged[-1]
        merged[-1] = (joined_first, max(joined_last, last))
    return merged
