"""number_runs.py: whole numbers as `[first, last]` runs of neighbours, and back. Standard library only."""


def runs_of(numbers):
    """The `[first, last]` runs (inclusive ends) of the distinct whole numbers, sorted."""
    runs = []
    for number in sorted(numbers):
        if runs and number == runs[-1][1] + 1:
            runs[-1][1] = number
            continue
        runs.append([number, number])
    return runs


def numbers_of(runs):
    """The set of numbers that the `[first, last]` runs hold."""
    numbers = set()
    for first, last in runs:
        numbers.update(range(first, last + 1))
    return frozenset(numbers)
