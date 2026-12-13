#!/usr/bin/env python3
"""refactor-flow: the read-only prep steps of the /refactor skill, one call per mode.

  refactor_flow.py branch-prep [--head REF] [--base REF] [--jscpd-timeout SECONDS]
  refactor_flow.py helpers [--base REF] -- <edited-file...>   work-tree helper search (default base HEAD)
  refactor_flow.py audit-prep <dir> [--jscpd-timeout SECONDS]
  refactor_flow.py simplify-prep <dir|file...> [--slice N] [--diff BASE]
  refactor_flow.py simplify-growth --merge-base SHA --before-tree TREE

Every verb prints its report and ends with one `NEXT:` line naming what the model still does, or a `STOP:` line with
the reason. Each prep verb prints a `Run row:` line: the run-row writer command with the measured size of what the
finder reads. `simplify-prep` also prints the growth command that `simplify-growth` answers after the fixes.
Read-only, except that `simplify-prep` (with a base) and `simplify-growth` write git objects (blobs and trees) for a
snapshot of the work tree to the object store, and nothing else.
Exit codes: 0 ok or a clean stop, 1 a RefactorFlowError (stderr `refactor-flow: <message>`), 2 an argparse error.
"""
import argparse
import re
import sys
from pathlib import Path, PurePosixPath
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts" / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import change_added_ranges
import clone_pairs
import numstat
import plan_format
import script_utils
import shape_clones
import simplify_flow
import single_caller_census
import source_text
import sweep_markers
import ts_dead_weight
import untracked_listing
from flow_common import (
    NoBaseError,
    NoSharedHistoryError,
    RefactorFlowError,
    diff_output,
    empty_tree,
    git,
    ls_files,
    next_line,
    pick_base,
    ref_exists,
    require_repo,
    run_row_line,
    target_files,
    target_line_count,
    work_tree_merge_base,
)
from review_scope_names import SCOPE_BRANCH_EXIT, SCOPE_STANDALONE

PLAN_STRUCTURE_TAG = "[plan-structure]"

SMELL_BOUND = ("Your review bound for this run is the whole branch diff (`git diff {base}...{head}`), "
               "not a phase diff.")
SMELL_BOUND_WORK_TREE = ("Your review bound for this run is the whole branch against the work tree "
                         "(`git diff {merge_base}`, committed and uncommitted changes) plus the untracked files "
                         "listed above, not a phase diff.")
UNTRACKED_LABEL = "untracked"
SMELL_PRIORITY = ("Prioritize cross-phase smells — things no single-phase view could see (multi-task "
                  "duplication, drifted naming, orphaned dead code, idiom divergence from unchanged siblings). "
                  "Every finding must carry `file:line` (and the sibling/prior-art `file:line` for duplication).")
PLAN_STRUCTURE_RULE = (f"A finding that would remove, rename, move or reshape anything the plan names (its files, "
                       f"exports, layers) or that a Plan Deviations line records goes under `### Ask` with the "
                       f"`{PLAN_STRUCTURE_TAG}` tag, never under `### Fix`. Read the plan for the exports and "
                       f"layers it names.")
AUDIT_BOUND = ("Audit mode: your bound is the existing code of `{target}` — pre-existing smells ARE the target "
               "this run, per your audit-bound clause.")
AUDIT_ASK = ("Find duplication across files, pattern/idiom drift between sibling modules, and wrong-altitude code. "
             "Each finding carries both `file:line` sites and the consolidation it proposes. Cross-module "
             "consolidations or anything moving a public contract are `[design-decision]`.")
AUDIT_CANDIDATES = ("Judge each candidate against the anti-churn line — must-stay-in-sync (flag, name the "
                    "extraction) vs looks-a-bit-similar (suppress).")
AUDIT_NO_PAIRS_TEXT = "jscpd ran and found no clone pairs"
BRANCH_PAIR_SCOPE = " on changed lines"
BRANCH_NO_PAIRS_TEXT = "jscpd found no clone pair on changed lines"
BRANCH_CANDIDATES = ("Each pair has a site on a line this branch changed. A new helper that repeats a helper "
                     "elsewhere in the repo is a duplication finding: name the existing one to reuse. "
                     "Apply the anti-churn line before you flag a pair.")


def helper_trial(shapes):
    """One reporting protocol for the coder and the branch reviewer."""
    warning = shapes.skipped or "; ".join(shapes.notes)
    coverage = f"Incomplete helper search: {warning}. " if warning else ""
    return (coverage + "Helper search trial: use the shape results alongside your own search, not as a checklist. "
            "A match doesn't prove equivalence; silence doesn't rule out duplicates. Check behavior at both sites. "
            "Before findings or handoff, give one HELPER TRIAL: line. Include useful (verified lead), false positive "
            "(misleading match) and miss (unlisted duplicate found independently) as observed, with both sites "
            "and why. Use none for no evidence. Include incomplete and the reason for a partial or failed scan.")


def parse_branch_diff(diff_text):
    """The parsed diff files (source_text.FileDiff) of the branch diff."""
    try:
        return source_text.parse_unified_diff(diff_text)
    except ValueError as error:
        raise RefactorFlowError(f"cannot parse the branch diff: {error}") from error


def post_image_reader(root, head):
    """A function path -> the file's lines after the branch's change: the work tree file, or the file at `head`.
    None for a work-tree symlink, whose diff lines are not file text."""
    def read_post_image(file_path):
        if head:
            return git("show", "--no-textconv", f"{head}:{file_path}").stdout.split("\n")
        full_path = Path(root) / file_path
        if full_path.is_symlink():
            return None
        try:
            return full_path.read_bytes().decode("utf-8", errors="replace").split("\n")
        except OSError as error:
            raise RefactorFlowError(f"cannot read {full_path} for the sweep: {error}") from error
    return read_post_image


def binary_paths(numstat_text):
    """Paths git reports as binary in `diff --numstat -z`."""
    return {path for added, _deleted, path in numstat.numstat_rows(numstat_text) if added is None}


def labelled_span_files(span):
    """(path, label) for each file in the span; the label names deleted, renamed, copied and binary files."""
    tokens = diff_output(span, "--name-status", "-z").split("\0")
    binary = binary_paths(diff_output(span, "--numstat", "-z"))
    entries = []
    index = 0
    while index < len(tokens) and tokens[index]:
        code = tokens[index][0]
        if code in "RC":
            old_path, path = tokens[index + 1], tokens[index + 2]
            labels = [("renamed" if code == "R" else "copied") + f" from {old_path}"]
            index += 3
        else:
            path = tokens[index + 1]
            labels = ["deleted"] if code == "D" else []
            index += 2
        if path in binary:
            labels.append("binary")
        entries.append((path, ", ".join(labels)))
    return entries


def untracked_label(entry):
    if entry.kind == change_added_ranges.UNTRACKED_TEXT:
        return UNTRACKED_LABEL
    return f"{UNTRACKED_LABEL}, {entry.kind}"


def file_line(path, label):
    return f"- {path} ({label})" if label else f"- {path}"


def span_plans(files):
    """The plan files the branch commits; a git-ignored plan is not listed."""
    return [path for path, label in files
            if "deleted" not in label and PurePosixPath(path).match(plan_format.PLAN_FILES_GLOB)]


def read_plan_text(plan_path, head, root):
    """A plan as of `head`; with no head, the plan as it sits in the work tree."""
    if head is None:
        try:
            return (Path(root) / plan_path).read_text()
        except (OSError, UnicodeDecodeError) as error:
            raise RefactorFlowError(f"cannot read the plan {plan_path}: {error}") from error
    return git("show", f"{head}:{plan_path}").stdout


def print_plan_structure(plan_paths, head, root):
    for plan_path in plan_paths:
        plan_text = read_plan_text(plan_path, head, root)
        structure = plan_format.required_structure(plan_text.splitlines())
        print(f"## Plan-required structure (`{plan_path}`)")
        print("Files the plan's phases name:")
        for named_path in structure["files"]:
            print(f"- {named_path}")
        if not structure["files"]:
            print("- none")
        print(f"{plan_format.DEVIATIONS_HEADING}:")
        for deviation in structure["deviations"]:
            print(deviation)
        if not structure["deviations"]:
            print("- none")
    print(PLAN_STRUCTURE_RULE)


def _sweep_text(matches):
    lines = [f"## Mechanical sweep ({len(matches)} match(es)) — straight onto the work list"]
    for path, line, kind, text in matches:
        lines.append(f"- {path}:{line} [{kind}] {text[:120]}")
    if not matches:
        lines.append("- none")
    return "\n".join(lines)


def _smell_bound(base, opts_head, diff_ref):
    if opts_head:
        return SMELL_BOUND.format(base=base, head=opts_head)
    return SMELL_BOUND_WORK_TREE.format(merge_base=diff_ref)


def _print_smell_prompt(files, bound, plan_head, root):
    print("## smell-reviewer dispatch prompt (pinned; omit `model` unless +fast)")
    print("Changed files:")
    for path, label in files:
        print(file_line(path, label))
    print(bound)
    print(SMELL_PRIORITY)
    plan_paths = span_plans(files)
    if plan_paths:
        print_plan_structure(plan_paths, plan_head, root)
    elif script_utils.is_git_ignored(Path(root) / "docs/plans/probe"):
        print("## Plan-required structure")
        print("Plan structure was not read: `docs/plans` is git-ignored so branch-prep cannot tell which plan "
              "belongs to this branch.")


class BranchSpan(NamedTuple):
    """What branch-prep reads: committed changes, plus the work tree and untracked files when no --head is named."""
    diff_ref: str  # `base...head` for --head, else the merge-base commit (git diff <commit> reads the work tree)
    files: list  # (path, label)
    diff_text: str  # the -U0 diff of committed (and, with no --head, uncommitted) changes
    shortstat: str
    untracked: list  # UntrackedFile entries; empty with --head


def work_tree_change(root, base, paths=()):
    """The tracked diff and untracked files for the shape search and branch audit."""
    if paths:
        untracked = [untracked_listing.classify_untracked(root, path) for path in ls_files(paths, "--others")]
    else:
        untracked = untracked_listing.untracked_files(root, error_type=RefactorFlowError)
    return diff_output(base, "-U0", pathspecs=paths), untracked


def read_branch_span(base, opts_head, root):
    if opts_head:
        diff_ref = f"{base}...{opts_head}"
        diff_text = diff_output(diff_ref, "-U0")
        untracked = []
    else:
        diff_ref = work_tree_merge_base(base)
        diff_text, untracked = work_tree_change(root, diff_ref)

    files = labelled_span_files(diff_ref)
    files += [(entry.path, untracked_label(entry)) for entry in untracked]
    shortstat_parts = [diff_output(diff_ref, "--shortstat").strip()]
    if untracked:
        shortstat_parts.append(f"{len(untracked)} untracked file(s)")
    shortstat = "; ".join(part for part in shortstat_parts if part)
    return BranchSpan(diff_ref, files, diff_text, shortstat, untracked)


def committed_diff_loc(base, head):
    """The committed branch diff size, not the uncommitted or untracked work the finder also reads."""
    stat = diff_output(f"{base}...{head}", "--shortstat")
    return sum(int(count) for count in re.findall(r"(\d+) (?:insertion|deletion)", stat))


def branch_prep(opts):
    root = require_repo()
    head = opts.head or "HEAD"
    if not ref_exists(head):
        if opts.head:
            raise RefactorFlowError(f"--head {head} is not a commit")
        print("Branch audit: HEAD is unborn, the repository has no commits yet.")
        print("STOP: tell the user there are no commits to audit. Dispatch nothing.")
        return 0

    try:
        base, base_source = pick_base(opts.base, opts.head)
    except NoBaseError as err:
        print(err)
        return 0

    try:
        span = read_branch_span(base, opts.head, root)
    except NoSharedHistoryError as err:
        print(f"Branch audit: `{base}` and `{head}` have no merge base.")
        print(err)
        return 0
    if not span.files:
        no_untracked = "" if opts.head else " and no file is untracked"
        print(f"Branch audit: `git diff --name-only {span.diff_ref}` is empty{no_untracked} "
              f"(base `{base}` from {base_source}).")
        print("STOP: tell the user the branch diff is empty. Dispatch nothing.")
        return 0

    _print_branch_report(span, base, base_source, opts.head, root, opts.jscpd_timeout)
    return 0


def _print_branch_report(span, base, base_source, opts_head, root, jscpd_timeout):
    diff_files = parse_branch_diff(span.diff_text)
    read_post_image = post_image_reader(root, opts_head)
    try:
        tracked_matches = sweep_markers.sweep_matches(diff_files, read_post_image)
        untracked_matches = sweep_markers.untracked_matches(span.untracked)
    except sweep_markers.PostImageMismatchError as error:
        raise RefactorFlowError(f"the sweep cannot trust the file it read: {error}") from error
    matches = tracked_matches + untracked_matches
    scope_head = f"head `{opts_head}`" if opts_head else "the work tree"
    if opts_head:
        pairs, note = [], clone_pairs.HEAD_MODE_NOTE
        shapes = shape_clones.skipped_result(clone_pairs.HEAD_MODE_NOTE)
    else:
        pairs, note = clone_pairs.branch_pairs(diff_files, span.untracked, root, jscpd_timeout)
        shapes = shape_clones.branch_shapes(diff_files, span.untracked, root)
    clone_line = clone_pairs.clone_summary_line(pairs, note, BRANCH_NO_PAIRS_TEXT, BRANCH_PAIR_SCOPE)

    print(f"## Branch audit scope (base `{base}` from {base_source}, {scope_head})")
    print(f"Changed files ({len(span.files)}); {span.shortstat}")
    print(clone_line)
    print(shape_clones.shape_summary_line(shapes))
    print(f"\n{_sweep_text(matches)}\n")
    bound = _smell_bound(base, opts_head, span.diff_ref)
    _print_smell_prompt(span.files, bound, opts_head, root)
    if not opts_head:
        print(helper_trial(shapes))
    if pairs:
        clone_pairs.print_candidate_pairs(pairs, BRANCH_CANDIDATES)
    shape_clones.print_candidates(shapes)
    if opts_head:
        print(single_caller_census.CENSUS_HEADING)
        print("The census reads only the work tree; it was not run for --head.")
    else:
        census_lines = single_caller_census.census_report_lines(root, span.diff_ref)
        print("\n".join(census_lines))
        ts_lines = ts_dead_weight.ts_dead_weight_lines(root, span.diff_ref)
        if ts_lines:
            print("\n".join(ts_lines))
    print(run_row_line(SCOPE_BRANCH_EXIT, "smell-reviewer", committed_diff_loc(base, opts_head or "HEAD")))
    print()
    print(_branch_next())


def _branch_next():
    return next_line("dispatch ONE smell-reviewer with the prompt above; make the work list = findings + sweep "
                     "matches (`[design-decision]` and every `### Ask` finding go to the user); then dispatch the "
                     "coder, run the step-5 test audit when the refactor could change test guarantees, log the "
                     "run row above and the finding and escape rows (refactor-rows.md), and hand off to /review. "
                     "Nothing found: log the run row with n_findings=0 and stop.")


def helpers(opts):
    """The same shape search as branch-prep, without a branch audit or reviewer dispatch."""
    root = require_repo()
    if Path(root).resolve() != Path.cwd():
        raise RefactorFlowError("run helpers from the repo root with repo-relative file names")
    if opts.base is not None:
        base = git("rev-parse", "--verify", "--end-of-options", f"{opts.base}^{{commit}}").stdout.strip()
    else:
        base = "HEAD" if ref_exists("HEAD") else empty_tree()
    paths = {str(Path(path)) for path in opts.paths}
    diff_text, untracked = work_tree_change(root, base, sorted(paths))
    diff_files = [file for file in parse_branch_diff(diff_text) if file.path in paths]
    untracked = [entry for entry in untracked
                 if entry.path in paths and entry.kind == change_added_ranges.UNTRACKED_TEXT]
    if not diff_files and not untracked:
        raise RefactorFlowError(f"helpers: no text changes for {sorted(paths)}; check the repo-relative files")
    shapes = shape_clones.branch_shapes(diff_files, untracked, root)
    missing = paths.difference(file.path for file in diff_files).difference(entry.path for entry in untracked)
    if missing:
        shapes.notes.append(f"no text changes for {sorted(missing)}")
    shape_clones.print_candidates(shapes)
    if not shapes.pairs and not shapes.listings and not shapes.skipped:
        print("No helper candidates shown.")
    print(next_line(helper_trial(shapes)))
    return 0


def audit_prep(opts):
    require_repo()
    target = opts.target
    files = target_files([target])
    if not files:
        print(f"STOP: `{target}` holds no tracked or untracked (not ignored) file; ask the user for a dir or module.")
        return 0
    pairs, note = clone_pairs.run_jscpd(target, opts.jscpd_timeout)

    print(f"## Audit target `{target}` ({len(files)} file(s))")
    print()
    print(f"## Mechanical clone detection (jscpd, --min-tokens {clone_pairs.AUDIT_MIN_TOKENS})")
    print(clone_pairs.clone_summary_line(pairs, note, AUDIT_NO_PAIRS_TEXT))
    print()
    print("## smell-reviewer dispatch prompt (omit `model` unless +fast)")
    print(AUDIT_BOUND.format(target=target))
    if pairs:
        clone_pairs.print_candidate_pairs(pairs, AUDIT_CANDIDATES)
    print(AUDIT_ASK)
    print(run_row_line(SCOPE_STANDALONE, "smell-reviewer", target_line_count([target])))
    print()
    print(next_line("dispatch ONE smell-reviewer with the prompt above; report the work list with each "
                    "finding's route (targeted /refactor, or /eng-spec for design-decision); then log the run "
                    "row above and one finding row per finding (refactor-rows.md; no escape rows, no coders, "
                    "no /review)."))
    return 0


def parse_arguments():
    parser = argparse.ArgumentParser(prog="refactor-flow")
    sub = parser.add_subparsers(dest="verb", required=True)
    branch = sub.add_parser("branch-prep")
    branch.add_argument("--head")
    branch.add_argument("--base")
    branch.add_argument("--jscpd-timeout", type=int, default=clone_pairs.JSCPD_TIMEOUT_SECONDS)
    search = sub.add_parser("helpers")
    search.add_argument("--base")
    search.add_argument("paths", nargs="+")
    audit = sub.add_parser("audit-prep")
    audit.add_argument("target")
    audit.add_argument("--jscpd-timeout", type=int, default=clone_pairs.JSCPD_TIMEOUT_SECONDS)
    simplify = sub.add_parser("simplify-prep")
    simplify.add_argument("target", nargs="+")
    simplify.add_argument("--slice", type=int, default=1)
    simplify.add_argument("--diff", metavar="BASE")
    growth = sub.add_parser("simplify-growth")
    growth.add_argument("--merge-base", required=True)
    growth.add_argument("--before-tree", required=True)
    return parser.parse_args()


def main():
    opts = parse_arguments()
    handlers = {"branch-prep": branch_prep, "helpers": helpers, "audit-prep": audit_prep,
                "simplify-prep": simplify_flow.simplify_prep, "simplify-growth": simplify_flow.simplify_growth}
    try:
        return handlers[opts.verb](opts)
    except RefactorFlowError as err:
        print(f"refactor-flow: {err}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
