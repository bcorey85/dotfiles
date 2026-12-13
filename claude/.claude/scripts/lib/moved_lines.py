"""Added lines that git's move detection marks as moved, per file, and the unambiguous moved pairs behind them.

`git diff --color-moved=blocks` marks a block of at least 20 alphanumeric characters that the same diff deletes in one
place and adds in another; indentation changes still count as a move. Readers that measure growth subtract these lines
from the added lines, so a behavior-neutral split does not read as new code.
"""

import pathlib
import re
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent)]
from diff_ranges import NEW_FILE_HEADER, OLD_FILE_HEADER
from script_utils import git_output

MOVED_COLOR = "\x1b[35m"
ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;]*m")
COLOR_ARGS = (
    "-c",
    "color.diff.new=green",
    "-c",
    "color.diff.newMoved=magenta",
    "-c",
    "color.diff.newMovedAlternative=magenta",
    "-c",
    "color.diff.newMovedDimmed=magenta",
    "-c",
    "color.diff.newMovedAlternativeDimmed=magenta",
    "-c",
    "color.diff.oldMoved=magenta",
    "-c",
    "color.diff.oldMovedAlternative=magenta",
    "-c",
    "color.diff.oldMovedDimmed=magenta",
    "-c",
    "color.diff.oldMovedAlternativeDimmed=magenta",
)
DIFF_ARGS = (
    "diff",
    "--color=always",
    "--color-moved=blocks",
    "--color-moved-ws=allow-indentation-change",
    "--no-ext-diff",
    "--no-textconv",
    "--no-relative",
    "--src-prefix=a/",
    "--dst-prefix=b/",
)


def moved_added_lines(repo_dir, *diff_args):
    """{path: added lines git marks as moved} for `git diff <diff_args>` run in `repo_dir`, or None when git cannot
    diff. A file with no moved line is left out."""
    diff_text = git_output(repo_dir, *COLOR_ARGS, *DIFF_ARGS, *diff_args)
    if diff_text is None:
        return None

    moved = {}
    path = None
    in_header = False
    for line in diff_text.splitlines():
        plain = ANSI_ESCAPE.sub("", line)
        if plain.startswith("diff --git "):
            path = None
            in_header = True
            continue
        if in_header:
            match = NEW_FILE_HEADER.match(plain)
            if match:
                path = match.group(1)
            elif plain.startswith("@@"):
                in_header = False
            continue

        if path is not None and line.startswith(MOVED_COLOR + "+"):
            moved[path] = moved.get(path, 0) + 1
    return moved


def _moved_blocks(diff_text):
    """[(path, sign, lines)] for each run of consecutive lines git marks as moved: the destination path and '+' for an
    added block, the source path and '-' for a deleted one. Lines are stripped, so an indentation-only change keeps
    the block's identity."""
    blocks = []
    block = None
    old_path = new_path = None
    in_header = False
    for line in diff_text.splitlines():
        plain = ANSI_ESCAPE.sub("", line)
        if plain.startswith("diff --git "):
            old_path = new_path = None
            in_header = True
            block = None
            continue
        if in_header:
            old_match = OLD_FILE_HEADER.match(plain)
            if old_match and old_match.group(1) != "/dev/null":
                old_path = old_match.group(1)
            new_match = NEW_FILE_HEADER.match(plain)
            if new_match and new_match.group(1) != "/dev/null":
                new_path = new_match.group(1)
            elif plain.startswith("@@"):
                in_header = False
            continue

        if line.startswith(MOVED_COLOR + "+") and new_path is not None:
            path, sign = new_path, "+"
        elif line.startswith(MOVED_COLOR + "-") and old_path is not None:
            path, sign = old_path, "-"
        else:
            block = None
            continue
        if block is not None and block[0] == path and block[1] == sign:
            block[2].append(plain[1:].strip())
        else:
            block = [path, sign, [plain[1:].strip()]]
            blocks.append(block)
    return [(path, sign, tuple(texts)) for path, sign, texts in blocks]


def moved_pairs(repo_dir, *diff_args):
    """{(source, destination): lines} for the moved blocks whose stripped text occurs exactly once among the deleted
    moved blocks and exactly once among the added moved blocks of `git diff <diff_args>`, or None when git cannot
    diff. A block text seen more than once on either side is left out unattributed, never guessed."""
    diff_text = git_output(repo_dir, *COLOR_ARGS, *DIFF_ARGS, *diff_args)
    if diff_text is None:
        return None

    blocks = _moved_blocks(diff_text)
    deleted = {}
    duplicated = set()
    added_counts = {}
    for path, sign, texts in blocks:
        if sign == "-":
            if texts in deleted:
                duplicated.add(texts)
            deleted[texts] = path
        else:
            added_counts[texts] = added_counts.get(texts, 0) + 1

    pairs = {}
    for destination, sign, texts in blocks:
        if sign != "+" or texts in duplicated or added_counts[texts] != 1:
            continue
        source = deleted.get(texts)
        if source is not None and source != destination:
            pairs[(source, destination)] = pairs.get((source, destination), 0) + len(texts)
    return pairs
