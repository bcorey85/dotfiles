"""The base tree of a plan: the parent of the commit that first added the plan file, or HEAD when the plan is not
committed or lies outside the repo. Owner of the base commit resolution and of the one-line "not read" text."""
import os
import pathlib
import sys
from typing import NamedTuple

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(SCRIPTS_DIR / "lib")]
import git_tree_files
import path_summary
import script_utils
from git_tree_files import GitTreeError

SHORT_LENGTH = 12


class CheckRows(NamedTuple):
    failures: list
    not_read: list


def not_read_line(plan_path, what, reason):
    """`<plan>: base tree not read: <what>: <reason>`, with the first line of the reason only."""
    return f"{plan_path}: base tree not read: {what}: {script_utils.first_line(reason)}"


def located_row(plan_path, line, text):
    """`<plan>:<line>: ` and the text, with the plan's words escaped to one printable line."""
    return f"{plan_path}:{line}: {path_summary.printable_name(text)}"


def base_not_read(plan_path, error, what="git read of the base"):
    return CheckRows([], [not_read_line(plan_path, what, error)])


def _rev_parse(repo_dir, rev, no_commit_message):
    argv = ["git", "rev-parse", "--verify", "--quiet", rev]
    finished = script_utils.run_or_raise(argv, GitTreeError, cwd=repo_dir, check=True, ok_codes=(0, 1),
                                         timeout=git_tree_files.TIMEOUT_SECONDS)
    if finished.returncode == 1:
        raise GitTreeError(no_commit_message)
    return finished.stdout.strip()


class PlanBase:
    def __init__(self, repo_dir, plan_path):
        self.repo_dir = pathlib.Path(repo_dir).resolve()
        self.plan_path = plan_path
        self._cache = {}

    def _cached(self, key, compute):
        if key not in self._cache:
            try:
                self._cache[key] = (compute(), None)
            except GitTreeError as error:
                self._cache[key] = (None, error)
        value, error = self._cache[key]
        if error is not None:
            raise error
        return value

    def _find_commit(self):
        head = _rev_parse(self.repo_dir, "HEAD^{commit}", "the repo has no commit")
        try:
            relative = pathlib.Path(os.path.realpath(self.plan_path)).relative_to(self.repo_dir)
        except ValueError:
            return head

        literal_path = f":(literal){relative.as_posix()}"
        argv = ["git", "log", "--no-follow", "--root", "--diff-filter=A", "--format=%H", "--", literal_path]
        finished = script_utils.run_or_raise(argv, GitTreeError, cwd=self.repo_dir, check=True,
                                             timeout=git_tree_files.TIMEOUT_SECONDS)
        added = finished.stdout.split()
        if not added:
            return head
        adding = added[-1]
        message = f"{adding[:SHORT_LENGTH]} has no readable parent (first commit or shallow clone)"
        return _rev_parse(self.repo_dir, f"{adding}^^{{commit}}", message)

    def commit(self):
        return self._cached("commit", self._find_commit)

    def short(self):
        return self.commit()[:SHORT_LENGTH]

    def files(self):
        return self._cached("files", lambda: git_tree_files.list_files(self.repo_dir, self.commit()))

    def paths(self):
        return self._cached("paths", lambda: frozenset(item.path for item in self.files()))


def open_phases(plan):
    """(entry, section, earlier) of each phase that is open, not closing and has a section, in Phase Status order.
    `earlier` is a new list of the sections of the phases before it, open or not."""
    earlier = []
    for entry in plan["entries"]:
        section = plan["sections"].get(entry["number"])
        if section is None:
            continue
        if entry["open"] and not entry["closing"]:
            yield entry, section, list(earlier)
        earlier.append(section)
