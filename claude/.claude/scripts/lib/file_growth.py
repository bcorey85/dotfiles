"""Files the merge gate flags for growth past the line limit or fix-commit threshold."""
import pathlib
from typing import NamedTuple

from fix_churn import COLLAPSE_THRESHOLD, fix_commit_counts
from moved_lines import moved_pairs
from numstat import changed_lines_by_path
from script_utils import git_output
from source_paths import is_code_path

GODFILE_LINE_LIMIT = 800
TEST_HELPER_SINK_LIMIT = 500
TEST_HELPER_SINK_BASENAMES = frozenset({"conftest.py", "testutils.ts", "testutils.tsx", "test_utils.py",
                                        "test_helpers.py"})


class CollapseFinding(NamedTuple):
    path: str
    net_growth: int
    line_count: int
    fix_commits: int

    @property
    def limit(self):
        name = pathlib.PurePosixPath(self.path).name.lower()
        if name in TEST_HELPER_SINK_BASENAMES or self.path == "tests/common/mod.rs":
            return TEST_HELPER_SINK_LIMIT
        return GODFILE_LINE_LIMIT

    @property
    def oversized(self):
        return self.line_count > self.limit

    @property
    def churned(self):
        return self.fix_commits >= COLLAPSE_THRESHOLD


def _moved_to_new(pairs, new_paths):
    """({source: lines moved to a new file}, {new path: {source: lines}}) for the unambiguous moved pairs."""
    moved_out = {}
    moved_in = {}
    for (source, destination), count in pairs.items():
        if destination not in new_paths or source in new_paths:
            continue
        moved_out[source] = moved_out.get(source, 0) + count
        moved_in.setdefault(destination, {})[source] = count
    return moved_out, moved_in


def _flag_growth(repo_dir, path, *, growth, fixes, moved_out=0):
    text = git_output(repo_dir, "show", f"HEAD:{path}")
    if text is None:
        return None
    finding = CollapseFinding(path=path, net_growth=growth + moved_out,
                              line_count=len(text.splitlines()) + moved_out, fix_commits=fixes)
    return finding if finding.oversized or finding.churned else None


def collapse_findings(repo_dir, base):
    """Check the committed diff, or return None on a failed diff or churn read. Restore moved lines to the source
    before checking its size. A new file inherits the highest fix count of its flagged sources or its own."""
    diff = f"{base}...HEAD"
    numstat = git_output(repo_dir, "diff", "--numstat", "-z", "--no-renames", diff)
    added = git_output(repo_dir, "diff", "--numstat", "-z", "--no-renames", "--diff-filter=A", diff)
    pairs = moved_pairs(repo_dir, "--no-renames", diff)
    if numstat is None or added is None or pairs is None:
        return None

    new_paths = set(changed_lines_by_path(added))
    moved_out, moved_in = _moved_to_new(pairs, new_paths)
    sources = {path: plus - minus for path, (plus, minus) in changed_lines_by_path(numstat).items()
               if path not in new_paths and (plus > minus or path in moved_out) and is_code_path(path)}
    destinations = [path for path in moved_in if is_code_path(path)]
    if not sources and not destinations:
        return []
    counts = fix_commit_counts(repo_dir, paths=[*sources, *destinations])
    if counts is None:
        return None

    flagged = {}
    for path, growth in sources.items():
        finding = _flag_growth(repo_dir, path, growth=growth, fixes=counts.get(path, 0),
                               moved_out=moved_out.get(path, 0))
        if finding:
            flagged[path] = finding
    for path in destinations:
        inherited = moved_in[path].keys() & flagged.keys()
        if not inherited:
            continue
        growth = sum(moved_in[path][source] for source in inherited)
        fixes = max(counts.get(path, 0), *(flagged[source].fix_commits for source in inherited))
        finding = _flag_growth(repo_dir, path, growth=growth, fixes=fixes)
        if finding:
            flagged[path] = finding
    return [flagged[path] for path in sorted(flagged)]
