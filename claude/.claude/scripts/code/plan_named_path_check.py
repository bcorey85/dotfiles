"""The marked-new check of a plan: a backticked path that an open, non-closing phase marks `(new` and that the plan's
base tree already holds fails the plan, unless a phase earlier in Phase Status order lists it (the base of an
uncommitted plan is HEAD, which holds what earlier phases landed). Exact path match only. A plan with no mark
never reads the base tree. Fail-open: a base tree that cannot be read gives one not-read line and no failure."""
import pathlib
import sys
from typing import NamedTuple

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(SCRIPTS_DIR / "lib"), str(SCRIPTS_DIR / "code")]
import plan_file_entries
from git_tree_files import GitTreeError
from plan_base import CheckRows, base_not_read, located_row


class NewMark(NamedTuple):
    line: int            # 1-based line of the mark in the plan
    path: str            # the marked path, leading `./` cut
    earlier: list        # the sections of the phases before the marking phase, in Phase Status order


def new_marks(plan_lines, plan):
    """The NewMark of each path an open, non-closing phase marks new, in Phase Status order."""
    marks = []
    earlier = []
    for entry in plan["entries"]:
        section = plan["sections"].get(entry["number"])
        if section is None:
            continue
        if entry["open"] and not entry["closing"]:
            for index, path in plan_file_entries.marked_new_paths(plan_lines, section):
                tree_path = path.removeprefix("./")
                earlier_sections = list(earlier)
                mark = NewMark(index + 1, tree_path, earlier_sections)
                marks.append(mark)
        earlier.append(section)
    return marks


def named_path_rows(plan_lines, plan, plan_path, base):
    """The CheckRows of the marked-new paths that the base tree holds and no earlier phase lists."""
    marks = new_marks(plan_lines, plan)
    if not marks:
        return CheckRows([], [])
    failures = []
    try:
        tree_paths = base.paths()
        for mark in marks:
            if mark.path not in tree_paths:
                continue
            listing = plan_file_entries.listing_of(plan_lines, mark.earlier)
            if mark.path in plan_file_entries.listed_tree_paths(listing, tree_paths):
                continue
            text = (f"`{mark.path}` is marked (new) and exists in the base tree ({base.short()}). Remove the mark, "
                    "or name the new file.")
            failures.append(located_row(plan_path, mark.line, text))
    except GitTreeError as error:
        return base_not_read(plan_path, error)
    return CheckRows(failures, [])
