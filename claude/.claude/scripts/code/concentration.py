#!/usr/bin/env python3
"""concentration.py <base-sha>: the concentration gate of the refactor closing phase.

Prints the added source lines of the branch's largest module and of the whole branch (`git diff <base-sha>...HEAD`),
leaving out the lines git's move detection marks as moved, then either the module to run `/refactor simplify` on and
why, or that the gate does not trigger. A module is a directory; tests, lockfiles, generated files (migration
snapshots and journals included), Markdown, data/config files (.json, .jsonl, .yml, .yaml, .toml) and anything under a
docs folder do not count. Only committed work counts: uncommitted and untracked changes are left out, so commit the
finished phase before running the gate.

A second line splits the same committed diff's added lines into docs, tests and code:
`Diff split: docs <n> (<p>%), tests <n> (<p>%), code <n> (<p>%) of <total> added lines.` A test file is tests, any other
Markdown file or file under a docs folder is docs, every other file is code; lockfiles, generated files and binary files
count nowhere. When the split's total is at least 300 added lines and the docs or the tests lines in files the branch
adds are over 40% of that total, the line ends with `OVERSIZED: new <part> files <p>% (limit 40%): ...` for each such
part, docs first; otherwise with `No part over 40%.` Lines added to a file that already exists never make a part
oversized.

Then the churn lines of `fix_churn.py` for the files the branch touches: fix commits per file in the last 90 days since
the file's last collapse pass, for the files the gate counts.

  concentration.py churn [<path>...]   only the churn lines: for the given paths, or with none for the repo's files
                                       with 5 or more fix commits. Prints that no file qualifies when none does.
"""
import pathlib
import re
import sys
from typing import NamedTuple

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent.parent / "lib")]
from fix_churn import COLLAPSE_THRESHOLD, churn_summary, fix_commit_counts
from moved_lines import moved_added_lines, moved_pairs
from numstat import added_lines_by_group, changed_lines_by_path
from script_utils import git_output, rounded_percent
from source_paths import is_code_path, is_doc_path, is_gate_counted, is_test_path, is_uncounted_path, module_of

MODULE_TRIGGER_LINES = 100
BRANCH_TRIGGER_LINES = 300
SPLIT_SHARE_LIMIT = 40
GODFILE_LINE_LIMIT = 800
TEST_HELPER_SINK_LIMIT = 500
TEST_HELPER_SINK_BASENAMES = frozenset({"conftest.py", "testutils.ts", "testutils.tsx", "test_utils.py",
                                        "test_helpers.py"})
RUST_MOD_COMMON = re.compile(r"\bmod\s+common\s*;")
SPLIT_PARTS = ("docs", "tests", "code")
OVERSIZED_PARTS = ("docs", "tests")
USAGE = "usage: concentration.py <base-sha>\n       concentration.py churn [<path>...]"


def concentration_gate(repo_dir, base):
    """{"module", "largest", "branch", "trigger", "split", "new_split"} for the diff `base...HEAD`, or None when git
    cannot read it. `largest` and `branch` leave out the added lines git marks as moved. `trigger` is "concentrated",
    "distributed" or None. `split` is the added-line counts
    {"docs": n, "tests": n, "code": n}; `new_split` counts only the files the branch adds."""
    numstat_text = git_output(repo_dir, "diff", "--numstat", "-z", "--no-renames", f"{base}...HEAD")
    new_files_numstat = git_output(repo_dir, "diff", "--numstat", "-z", "--no-renames", "--diff-filter=A",
                                   f"{base}...HEAD")
    moved = moved_added_lines(repo_dir, "--no-renames", f"{base}...HEAD")
    if numstat_text is None or new_files_numstat is None or moved is None:
        return None

    by_module = added_lines_by_group(numstat_text, module_of, lambda path: not is_gate_counted(path), moved)
    module, largest = max(by_module.items(), key=lambda pair: pair[1], default=("-", 0))
    branch = sum(by_module.values())
    trigger = None
    if largest >= MODULE_TRIGGER_LINES:
        trigger = "concentrated"
    elif branch >= BRANCH_TRIGGER_LINES:
        trigger = "distributed"
    new_paths = set(changed_lines_by_path(new_files_numstat))
    return {
        "module": module,
        "largest": largest,
        "branch": branch,
        "trigger": trigger,
        "split": split_counts(numstat_text),
        "new_split": split_counts(new_files_numstat),
        "test_fanout": rust_test_fanout_warnings(repo_dir, new_paths),
        "numstat": numstat_text,
    }


def is_test_helper_sink(path):
    pure = pathlib.PurePosixPath(path)
    if pure.name.lower() in TEST_HELPER_SINK_BASENAMES:
        return True
    return path == "tests/common/mod.rs"


def committed_file_text(repo_dir, path):
    return git_output(repo_dir, "show", f"HEAD:{path}")


class GrownFile(NamedTuple):
    path: str
    net_growth: int
    line_count: int
    limit: int


def _limit_of(path):
    return TEST_HELPER_SINK_LIMIT if is_test_helper_sink(path) else GODFILE_LINE_LIMIT


def net_grown_files(repo_dir, numstat_text, new_paths):
    """The existing counted files the diff grows by net lines, with each one's committed line count and limit."""
    grown = []
    for path, (added, deleted) in sorted(changed_lines_by_path(numstat_text).items()):
        net_growth = added - deleted
        if path in new_paths or net_growth <= 0:
            continue
        if not is_code_path(path):
            continue

        text = committed_file_text(repo_dir, path)
        if text is None:
            continue
        limit = _limit_of(path)
        grown.append(GrownFile(path, net_growth, len(text.splitlines()), limit))
    return grown


class CollapseFinding(NamedTuple):
    path: str
    net_growth: int
    line_count: int
    limit: int
    fix_commits: int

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
        if destination not in new_paths or source in new_paths or source == destination:
            continue
        moved_out[source] = moved_out.get(source, 0) + count
        moved_in.setdefault(destination, {})[source] = count
    return moved_out, moved_in


def _effective_grown(path, net_growth, moved_out_lines, line_count):
    """A GrownFile whose growth and line count still include the lines moved out of it to a new file."""
    return GrownFile(path, net_growth + moved_out_lines, line_count + moved_out_lines, _limit_of(path))


def _moved_source_files(repo_dir, changed, moved_out, grown_paths):
    """The effective GrownFile of each existing file that moved lines to a new file without itself net-growing."""
    sources = []
    for path in sorted(moved_out):
        if path in grown_paths or path not in changed or not is_code_path(path):
            continue
        text = committed_file_text(repo_dir, path)
        if text is None:
            continue
        added, deleted = changed[path]
        sources.append(_effective_grown(path, added - deleted, moved_out[path], len(text.splitlines())))
    return sources


def _inherited_findings(repo_dir, destinations, moved_in, flagged, counts):
    """The findings of the new files that received lines from a flagged source: the fix count is the largest of
    those sources' counts and the new file's own, so a split inherits churn instead of resetting it to zero."""
    findings = []
    for path in destinations:
        from_flagged = {source: lines for source, lines in moved_in[path].items() if source in flagged}
        if not from_flagged:
            continue
        text = committed_file_text(repo_dir, path)
        if text is None:
            continue
        inherited = max([counts.get(source, 0) for source in from_flagged] + [counts.get(path, 0)])
        finding = CollapseFinding(path, sum(from_flagged.values()), len(text.splitlines()), _limit_of(path),
                                  inherited)
        if finding.oversized or finding.churned:
            findings.append(finding)
    return findings


def collapse_findings(repo_dir, base):
    """The CollapseFinding of each file the diff `base...HEAD` grows by net lines that is over its line limit or has
    COLLAPSE_THRESHOLD fix commits since its last collapse pass, or None when git cannot read the diff or the log.
    Lines git unambiguously moved from an existing file to a new file count as growth of the source, and a new file
    that received lines from a flagged source inherits its fix count, so moving a flagged file's lines into a new
    file cannot dodge the check. A moved block whose text is duplicated on either side is unattributed."""
    numstat_text = git_output(repo_dir, "diff", "--numstat", "-z", "--no-renames", f"{base}...HEAD")
    new_files_numstat = git_output(repo_dir, "diff", "--numstat", "-z", "--no-renames", "--diff-filter=A",
                                   f"{base}...HEAD")
    pairs = moved_pairs(repo_dir, "--no-renames", f"{base}...HEAD")
    if numstat_text is None or new_files_numstat is None or pairs is None:
        return None

    new_paths = set(changed_lines_by_path(new_files_numstat))
    moved_out, moved_in = _moved_to_new(pairs, new_paths)
    grown = net_grown_files(repo_dir, numstat_text, new_paths)
    grown = [_effective_grown(file.path, file.net_growth, moved_out.get(file.path, 0), file.line_count)
             for file in grown]
    changed = changed_lines_by_path(numstat_text)
    sources = grown + _moved_source_files(repo_dir, changed, moved_out, {file.path for file in grown})
    destinations = [path for path in sorted(moved_in) if is_code_path(path)]
    candidates = [file.path for file in sources] + destinations
    if not candidates:
        return []
    counts = fix_commit_counts(repo_dir, paths=candidates)
    if counts is None:
        return None

    findings = [CollapseFinding(*file, counts.get(file.path, 0)) for file in sources]
    findings = [finding for finding in findings if finding.oversized or finding.churned]
    flagged = {finding.path for finding in findings}
    findings += _inherited_findings(repo_dir, destinations, moved_in, flagged, counts)
    return sorted(findings, key=lambda finding: finding.path)


def rust_test_fanout_warnings(repo_dir, new_paths):
    if not (repo_dir / "Cargo.toml").is_file():
        return []

    warnings = []
    for path in sorted(new_paths):
        parts = pathlib.PurePosixPath(path).parts
        if len(parts) != 2 or parts[0] != "tests" or not path.endswith(".rs"):
            continue
        text = committed_file_text(repo_dir, path)
        if text is not None and RUST_MOD_COMMON.search(text):
            warnings.append(
                f"TEST-FANOUT: {path} adds a standalone Rust integration binary importing mod common; "
                "add a submodule under an existing tests/<domain>/main.rs instead."
            )
    return warnings


def split_counts(numstat_text):
    split = added_lines_by_group(numstat_text, part_of, is_uncounted_path)
    return {part: split.get(part, 0) for part in SPLIT_PARTS}


def part_of(path):
    # Tests come first, so a test file under a docs folder counts as tests.
    if is_test_path(path):
        return "tests"
    if is_doc_path(path):
        return "docs"
    return "code"


def split_line(split, new_split):
    """The `Diff split:` line for the {"docs": n, "tests": n, "code": n} counts of every file and of new files only."""
    total = sum(split.values())
    shares = {part: rounded_percent(split[part], total) for part in SPLIT_PARTS}
    counts = ", ".join(f"{part} {split[part]} ({shares[part]}%)" for part in SPLIT_PARTS)
    line = f"Diff split: {counts} of {total} added lines."

    oversized = []
    if total >= BRANCH_TRIGGER_LINES:
        new_shares = {part: rounded_percent(new_split[part], total) for part in OVERSIZED_PARTS}
        oversized = [(part, new_shares[part]) for part in OVERSIZED_PARTS if new_shares[part] > SPLIT_SHARE_LIMIT]
    if not oversized:
        return f"{line} No part over {SPLIT_SHARE_LIMIT}%."

    verdicts = [
        f"OVERSIZED: new {part} files {share}% (limit {SPLIT_SHARE_LIMIT}%): check each new {part} file against a "
        "phase, AC or finding, and cut the rest."
        for part, share in oversized
    ]
    return f"{line} {' '.join(verdicts)}"


def gate_line(gate):
    counts = (f"largest module {gate['module']} {gate['largest']} added lines (trigger {MODULE_TRIGGER_LINES}), "
              f"branch {gate['branch']} added lines (trigger {BRANCH_TRIGGER_LINES}), moved lines left out")
    if gate["trigger"] is None:
        return f"Concentration gate: {counts}. Not triggered: no simplify run needed."
    return (f"Concentration gate: {counts}. TRIGGERED ({gate['trigger']}): run `/refactor simplify {gate['module']}` "
            "on that one module.")


def churn_lines(repo_dir, paths):
    """The churn lines for `paths`, or with none for the repo's files at the collapse threshold; a stop when git cannot
    read the log."""
    minimum = 1 if paths else COLLAPSE_THRESHOLD
    counts = fix_commit_counts(repo_dir, paths=paths)
    if counts is None:
        sys.exit("concentration: git could not read the log, so the churn counts cannot be computed.")
    return churn_summary(counts, minimum) or [f"Churn: no file has {minimum} or more fix commits in the window."]


def main(argv):
    if argv[:1] == ["churn"]:
        print("\n".join(churn_lines(pathlib.Path.cwd(), argv[1:])))
        return
    if len(argv) != 1:
        sys.exit(USAGE)

    gate = concentration_gate(pathlib.Path.cwd(), argv[0])
    if gate is None:
        sys.exit(f"concentration: git could not diff {argv[0]}...HEAD, so the counts cannot be computed. Give a base "
                 "commit that exists in this repo.")

    print(gate_line(gate))
    print(split_line(gate["split"], gate["new_split"]))
    for warning in gate["test_fanout"]:
        print(warning)
    touched = sorted(changed_lines_by_path(gate["numstat"]))
    if touched:
        print("\n".join(churn_lines(pathlib.Path.cwd(), touched)))


if __name__ == "__main__":
    main(sys.argv[1:])
