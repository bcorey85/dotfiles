"""Added lines that git's move detection marks as moved, per file.

`git diff --color-moved=blocks` marks a block of at least 20 alphanumeric characters that the same diff deletes in one
place and adds in another; indentation changes still count as a move. Readers that measure growth subtract these lines
from the added lines, so a behavior-neutral split does not read as new code.
"""
import pathlib
import re
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent)]
from diff_ranges import NEW_FILE_HEADER
from script_utils import git_output

ADDED_COLOR = "\x1b[32m"
MOVED_COLOR = "\x1b[35m"
ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;]*m")
COLOR_ARGS = (
    "-c", "color.diff.new=green",
    "-c", "color.diff.newMoved=magenta",
    "-c", "color.diff.newMovedAlternative=magenta",
    "-c", "color.diff.newMovedDimmed=magenta",
    "-c", "color.diff.newMovedAlternativeDimmed=magenta",
)
DIFF_ARGS = ("diff", "--color=always", "--color-moved=blocks", "--color-moved-ws=allow-indentation-change",
             "--no-ext-diff", "--no-textconv", "--no-relative", "--src-prefix=a/", "--dst-prefix=b/")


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
