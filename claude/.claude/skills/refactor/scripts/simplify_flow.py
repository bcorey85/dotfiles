"""The simplify mode of refactor_flow: `simplify-prep` (what the complexity-reviewer is asked, the slice it gets, the
branch diff measured before the pass) and `simplify-growth`, the check that runs after the fixes.

The branch diff is the work tree plus untracked files against the merge base of HEAD and the base. The prep takes
the work tree as a git tree object and prints its id in the growth command; `simplify-growth` measures the work tree
again, compares it with that tree, and ends in STOP when the branch's net lines (added minus deleted) rose. The
files it names are those whose net lines rose, leaving out lines git's move detection marks as moved; when that leaves
none, those whose net lines rose. Nothing is saved outside git's object store.
"""
import os
from typing import NamedTuple

import change_added_ranges
import diff_ranges
import moved_lines
import numstat
import simplify_slices
import worktree_snapshot
from flow_common import (
    NoBaseError,
    NoSharedHistoryError,
    RefactorFlowError,
    diff_output,
    git,
    next_line,
    pick_base,
    ref_exists,
    require_repo,
    run_row_line,
    target_files,
    target_line_count,
    work_tree_merge_base,
)
from review_scope_names import SCOPE_STANDALONE

MAX_SIMPLIFY_FILES = 25
GROWTH_COMMAND = "python3 ~/.claude/skills/refactor/scripts/refactor_flow.py simplify-growth"
SIMPLIFY_BOUND = ("Simplify mode: review the full contents of the listed files in `{target}`. "
                  "Pre-existing shape IS the target.")
SIMPLIFY_DIFF_BOUND = ("Simplify mode, diff-scoped: your bound is the added lines since `{base}` (merge base "
                       "`{merge_base}`), listed per file above. Every finding needs a site on a listed line; shape "
                       "outside those lines is not a finding, even when it causes the shape inside them. Read the "
                       "rest of a file for context only.")
SIMPLIFY_ASK = ("Find what could be deleted if this module were shaped differently: branching a data model "
                "collapses, indirection with one implementation, configurability nothing configures, guards a "
                "stronger invariant kills, values with more than one owner. Your oracle and magnitude floor are "
                "hard gates (quantified disappearance, enabling change, unreachability proof, cost clause).")
WHOLE_FILE_LABEL = "untracked, whole file"
AFTER_RULING = "After they rule: log the rows, then hand off to /review."


class SpanBase(NamedTuple):
    ref: str
    source: str
    merge_base: str


class BranchStat(NamedTuple):
    merge_base: str
    files: dict  # root-relative path -> (added lines, deleted lines)
    moved: dict  # root-relative path -> added lines git marks as moved


def read_span_base(requested):
    """The base and the merge base of HEAD against it. `requested` is the --diff ref, or None for the branch-base
    helper's pick. Raises NoBaseError or NoSharedHistoryError when there is none."""
    if requested:
        if not ref_exists(requested):
            raise RefactorFlowError(f"--diff {requested} is not a commit")
        try:
            return SpanBase(requested, "--diff", work_tree_merge_base(requested))
        except NoSharedHistoryError as error:
            raise NoSharedHistoryError(
                f"STOP: {requested} and HEAD share no history; ask the user for another --diff ref.") from error
    ref, source = pick_base(None)
    return SpanBase(ref, source, work_tree_merge_base(ref))


def snapshot_tree(root):
    """The git tree id of the work tree, untracked files included."""
    try:
        return worktree_snapshot.work_tree_tree(root)
    except worktree_snapshot.WorkTreeTreeError as error:
        raise RefactorFlowError(f"cannot snapshot the work tree: {error}") from error


def tree_stat(root, merge_base, tree):
    """Added and deleted lines per file of a tree against the merge base, and the added lines git marks as moved. A
    binary file is left out."""
    span = f"{merge_base}..{tree}"
    numstat_text = diff_output(span, "--numstat", "-z")
    moved = moved_lines.moved_added_lines(root, span)
    if moved is None:
        raise RefactorFlowError(f"`git diff --color-moved {span}` failed")
    return BranchStat(merge_base, numstat.changed_lines_by_path(numstat_text), moved)


def file_net(stat, name):
    added, deleted = stat.files.get(name, (0, 0))
    return added - deleted


def unmoved_file_net(stat, name):
    return file_net(stat, name) - stat.moved.get(name, 0)


def stat_totals(stat):
    added = sum(counts[0] for counts in stat.files.values())
    deleted = sum(counts[1] for counts in stat.files.values())
    return added, deleted


def net_lines(stat):
    added, deleted = stat_totals(stat)
    return added - deleted


def stat_summary(stat):
    added, deleted = stat_totals(stat)
    moved = sum(stat.moved.values())
    return (f"{len(stat.files)} file(s) changed, {added} insertion(s)(+), {deleted} deletion(s)(-), net "
            f"{added - deleted:+d}, {moved} of the insertions moved")


def files_that_rose(before, after, measure):
    """(path, lines gained) for each file whose `measure` rose, in path order."""
    rose = []
    # A file restored to its base content is only in `before`.
    for name in sorted({*before.files, *after.files}):
        gained = measure(after, name) - measure(before, name)
        if gained > 0:
            rose.append((name, gained))
    return rose


def grown_files(before, after):
    """The files whose net lines rose with moved lines left out. When every rise is moved lines (a deleted block that
    comes back in another file), the files whose net lines rose."""
    unmoved = files_that_rose(before, after, unmoved_file_net)
    if unmoved:
        return unmoved
    return files_that_rose(before, after, file_net)


def growth_stop_line(before, after):
    grown = ", ".join(f"{name} (+{gained})" for name, gained in grown_files(before, after))
    return (f"STOP: the pass raised net lines on the branch diff from {net_lines(before)} to "
            f"{net_lines(after)}; files that "
            f"grew: {grown}. Tell the user, name those files, and do not report the pass as a simplification "
            f"until they rule. {AFTER_RULING}")


def simplify_growth(opts):
    """Measure the work tree again against the prep's merge base and tree, and compare the branch's net lines (added
    minus deleted)."""
    root = require_repo()
    if not ref_exists(opts.merge_base):
        raise RefactorFlowError(f"--merge-base {opts.merge_base} is not a commit; re-run simplify-prep")
    tree_check = git("cat-file", "-e", f"{opts.before_tree}^{{tree}}", check=False)
    if tree_check.returncode != 0:
        raise RefactorFlowError(f"--before-tree {opts.before_tree} is not a tree in this repo (git may have pruned "
                                f"it); re-run simplify-prep")

    after_tree = snapshot_tree(root)
    before = tree_stat(root, opts.merge_base, opts.before_tree)
    after = tree_stat(root, opts.merge_base, after_tree)
    print(f"Branch diff against merge base `{opts.merge_base}`:")
    print(f"- at prep: {stat_summary(before)}")
    print(f"- now:     {stat_summary(after)}")

    if net_lines(after) <= net_lines(before):
        print(next_line("net lines did not rise; go on with step 5: log the rows, then hand off to /review."))
        return 0
    print(growth_stop_line(before, after))
    return 0


def added_line_numbers(merge_base, root):
    """{root-relative path: added line ranges text such as `3-5, 9`} of the work tree against the merge base; an
    untracked text file maps to WHOLE_FILE_LABEL."""
    try:
        ranges_by_path = change_added_ranges.change_added_ranges(root, merge_base, literal_pathspecs=True,
                                                                 text_only=True)
    except ValueError as error:
        raise RefactorFlowError(f"cannot parse the diff against {merge_base}: {error}") from error
    if ranges_by_path is None:
        raise RefactorFlowError(f"`git diff {merge_base}` failed or git could not list the untracked files")

    added = {}
    for path, ranges in ranges_by_path.items():
        if ranges == change_added_ranges.WHOLE_FILE:
            added[path] = WHOLE_FILE_LABEL
        elif ranges:
            added[path] = diff_ranges.ranges_text(ranges)
    return added


def scope_to_added(found, added, prefix):
    """{file: its added-lines text} for the files (relative to the cwd; `prefix` is the cwd's path below the repo
    root) that hold an added line."""
    scoped = {}
    for name in found:
        text = added.get(os.path.normpath(prefix + name))
        if text:
            scoped[name] = text
    return scoped


def print_complexity_prompt(chosen, bound, ranges):
    print("## complexity-reviewer dispatch prompt (pinned; omit `model`; never +fast)")
    print("Files:")
    for name in chosen:
        suffix = f" (added lines: {ranges[name]})" if ranges else ""
        print(f"- {name}{suffix}")
    print(bound)
    print(SIMPLIFY_ASK)
    print("Add any project constraint you know that makes a shape mandatory (a required layer, a framework "
          "seam, a public contract).")


def base_note_for(err):
    """Why the prompt runs with no recorded branch diff."""
    if isinstance(err, NoBaseError):
        return "no base found"
    if isinstance(err, NoSharedHistoryError):
        return "the base shares no history with HEAD"
    return f"the base could not be read: {err}"


def simplify_prep(opts):
    root = require_repo()
    span_base, base_note = None, ""
    try:
        span_base = read_span_base(opts.diff)
    except RefactorFlowError as err:
        if opts.diff:
            if isinstance(err, (NoBaseError, NoSharedHistoryError)):
                print(err)
                return 0
            raise
        base_note = base_note_for(err)

    added = None
    prefix = ""
    if opts.diff:
        added = added_line_numbers(span_base.merge_base, root)
        prefix = git("rev-parse", "--show-prefix").stdout.strip()

    files_by_target = []
    ranges = {}
    for target in opts.target:
        found = target_files([target])
        if not found:
            print(f"STOP: `{target}` holds no tracked or untracked (not ignored) file; "
                  "ask the user for a dir or module.")
            return 0
        if added is not None:
            scoped = scope_to_added(found, added, prefix)
            if not scoped:
                print(f"STOP: `{target}` holds no file with a line added since `{opts.diff}`; "
                      "ask the user for a dir or module.")
                return 0
            ranges.update(scoped)
            found = list(scoped)
        files_by_target.append((target, found))
    return simplify_report(opts, files_by_target, root, span_base, base_note, ranges)


def simplify_report(opts, files_by_target, root, span_base, base_note, ranges):
    label = " ".join(target for target, _files in files_by_target)
    try:
        plan = simplify_slices.plan_slices(files_by_target, MAX_SIMPLIFY_FILES)
    except simplify_slices.SliceError as error:
        raise RefactorFlowError(f"simplify-prep: {error}") from error
    dropped_text = simplify_slices.dropped_summary(plan.dropped)
    index_note = ""
    if plan.dropped[simplify_slices.KIND_INDEX]:
        index_note = " Index files are excluded by name, even if they contain executable code."
    slices = plan.slices
    if not slices:
        print(f"STOP: `{label}` holds only test, index, style or generated files ({dropped_text} "
              f"dropped).{index_note} Ask the user for a source dir or module.")
        return 0
    if not 1 <= opts.slice <= len(slices):
        raise RefactorFlowError(f"--slice {opts.slice} out of range 1..{len(slices)}")
    chosen = slices[opts.slice - 1]

    print(f"## Simplify target `{label}` ({plan.kept} source file(s))")
    print(f"Excluded from simplify: {dropped_text} file(s).{index_note}")
    if len(slices) > 1:
        print(f"Over {MAX_SIMPLIFY_FILES} files: split into {len(slices)} slices along module folders. This run "
              f"is slice {opts.slice} of {len(slices)} ({len(chosen.files)} files); modules: "
              f"{', '.join(chosen.modules)}; tell the user which slice runs, "
              f"re-run with `--slice N` for the others.")
    print_branch_diff_record(span_base, base_note, root)
    print()
    bound = SIMPLIFY_BOUND.format(target=label)
    if ranges:
        bound = SIMPLIFY_DIFF_BOUND.format(base=span_base.ref, merge_base=span_base.merge_base)
    print_complexity_prompt(chosen.files, bound, ranges)
    print(run_row_line(SCOPE_STANDALONE, "complexity-reviewer", target_line_count(chosen.files)))
    print()
    print(next_line("do NOT read the files; dispatch ONE complexity-reviewer with the prompt above; triage "
                    "(drop oracle-failures, under-floor, irreducible; `[design-decision]` to the user); present "
                    "survivors; on chosen fixes follow step 5 with the test audit mandatory and run the growth "
                    "check above before /review; log the run row above and every finder finding "
                    "(refactor-rows.md): declined survivors actioned=none, triage drops actioned=skipped_fp. "
                    "Log only the run row when the finder returned nothing."))
    return 0


def print_branch_diff_record(span_base, base_note, root):
    """Print the branch diff as it stands before the pass, and the command that checks growth after it."""
    if span_base is None:
        print(f"Branch diff: not recorded ({base_note}); this run has no growth check.")
        return
    tree = snapshot_tree(root)
    stat = tree_stat(root, span_base.merge_base, tree)
    print(f"Branch diff at prep, against merge base `{span_base.merge_base}` (base `{span_base.ref}` from "
          f"{span_base.source}): {stat_summary(stat)}")
    print(f"Growth check after the fixes: {GROWTH_COMMAND} --merge-base {span_base.merge_base} "
          f"--before-tree {tree}")
