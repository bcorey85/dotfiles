#!/usr/bin/env python3
"""log_branch_row.py: append the branch row of a branch, summed from its facts file and the other local sources.

usage: log_branch_row.py --repo <root> --base <sha> [--task-dir <dir>] [--check]

Sources: the per-branch facts file (and the files of the branch's earlier names), the review-findings rows of the
branch, the verifier state, the full-check receipt, the plan folder's ticket and plan, and git. No transcript is read.
A fact whose source failed is named in the row's `failed`; the row is still written with everything else.

--check prints the row and writes nothing, whatever the telemetry switch says. Otherwise stdout reports
`appended` and `problems` as JSON. With telemetry off no row is appended and the command exits 0. Exit 4 on a
source or append failure, with the reason also on stderr.
"""
import argparse
import json
import pathlib
import re
import subprocess
import sys
from typing import NamedTuple

TELEMETRY_DIR = pathlib.Path(__file__).resolve().parent
SCRIPTS_DIR = TELEMETRY_DIR.parent
# lib goes first so that `import branch_facts` is the lib module, not the hook script beside this file.
sys.path[:0] = [str(SCRIPTS_DIR / "lib"), str(SCRIPTS_DIR / "review"), str(TELEMETRY_DIR)]
import branch_facts
import branch_identity
import branch_row_store
import full_check_receipt
import git_reflog
import iso_time
import log_escape
import numstat
import plan_criteria
import plan_sections
import review_findings_file
import review_row_vocab
import review_scope_names
import script_utils
import source_paths
import verifier_rows
import worktree_snapshot

BRANCH_ROW = "branch_recap"
EXIT_FAILED = 4
CLOSE_LANE = "verify"
FAILED_ORDER = ("session", "hook", "full_check", "criteria_state", "review_rows", "branch",
                "size", "commits", "plan", "ticket", "prior_recap")
LEVEL_SUFFIXES = tuple((level, level.replace("-", "_")) for level in review_row_vocab.LEVELS)
MODEL_FAMILIES = ("opus", "sonnet", "haiku")
OTHER_FAMILY = "other"
TOKEN_NAMES = ("fresh", "cache_write", "cache_read", "output")
UNKNOWN_KIND = "unknown"
BUG_KIND = "bug"
FEATURE_KIND = "feature"
BUG_LABELS = ("bug",)
FEATURE_LABELS = ("feature", "enhancement")
JIRA_FEATURE_TYPES = ("story", "feature", "enhancement", "improvement")
BUG_PREFIXES = ("fix/", "bugfix/", "hotfix/")
FEATURE_PREFIXES = ("feature/",)
RENAME_SUBJECT = re.compile(r"^Branch: renamed refs/heads/(.+) to refs/heads/(.+)$")
JIRA_TYPE_LINE = re.compile(r"^(?:[-*]\s+)?(?:\*\*)?issue ?type(?:\*\*)?:?\s*(\w+)", re.IGNORECASE)
OPEN_ACTIONED = ("none", "ask")
OPEN_DISPOSITIONS = ("fix", "ask")
NO_CRITERIA = "none"


class SourceProblemError(Exception):
    """A source the row needs could not be read; the message is printed and the exit is 4."""


class BuiltRow(NamedTuple):
    row: dict
    problems: list


def attempt(label, failed, problems, source, *arguments):
    try:
        return source(*arguments)
    except (SourceProblemError, OSError, ValueError, plan_criteria.PlanFormatError) as error:
        failed.append(label)
        problems.append(f"{label}: {error}")
        return {}


# ---- size

def diff_numstat(repo, base, tree):
    """(added, deleted, path) per changed file; binary files have None counts."""
    listing = script_utils.git_output(repo, "diff", "--numstat", "-z", base, tree)
    if listing is None:
        raise SourceProblemError(f"git diff --numstat {base} failed")

    return list(numstat.numstat_rows(listing))


def new_file_count(repo, base, tree):
    listing = script_utils.git_output(repo, "diff", "--diff-filter=A", "--name-only", "-z", base, tree)
    if listing is None:
        raise SourceProblemError(f"git diff --name-only {base} failed")

    return len(listing.split("\0")) - 1


def size_fields(repo, base):
    """Size from the merge base to the work tree, untracked files included, as run rows measure `diff_loc`."""
    try:
        tree = worktree_snapshot.work_tree_tree(repo)
    except (worktree_snapshot.WorkTreeTreeError, script_utils.GitCallError, OSError) as error:
        raise SourceProblemError(f"work tree: {error}") from error

    rows = diff_numstat(repo, base, tree)
    counted = [(added, deleted, path) for added, deleted, path in rows if added is not None and deleted is not None]
    test_lines = sum(added for added, _deleted, path in counted if source_paths.is_test_path(path))
    code_lines = sum(added for added, _deleted, path in counted if source_paths.is_gate_counted(path))
    return {"diff_loc": sum(added + deleted for added, deleted, _path in counted), "files_changed": len(rows),
            "new_files": new_file_count(repo, base, tree), "test_lines": test_lines, "code_lines": code_lines,
            "tests_per_code": round(test_lines / code_lines, 2) if code_lines else None}


def full_check_fields(repo, failed, problems):
    try:
        problem, finished = full_check_receipt.latest_receipt(repo, accepts_skipped=True)
        if finished and finished.get("result") and recorded_check_result(finished, problem):
            return {"full_check": finished["result"]}
        reason = problem or "the finished receipt recorded no result"
    except (OSError, ValueError) as error:
        reason = str(error)
    failed.append("full_check")
    problems.append(f"full check: {reason}")
    return {"full_check": None}


def recorded_check_result(finished, problem):
    return not problem or finished.get("skipped") or not finished.get("satisfied")


# ---- branch names and facts

def earlier_names(repo, branch):
    """The branch and each name it was renamed from, newest first, from `git reflog show refs/heads/<branch>`."""
    listing = script_utils.git_output(repo, "reflog", "show", "--format=%gs", f"refs/heads/{branch}")
    renamed_from = {}
    for subject in (listing or "").splitlines():
        match = RENAME_SUBJECT.match(subject)
        if match:
            renamed_from.setdefault(match.group(2), match.group(1))

    names = [branch]
    while names[-1] in renamed_from and renamed_from[names[-1]] not in names:
        names.append(renamed_from[names[-1]])
    return names


def read_all_facts(repo, names, failed, problems):
    facts = []
    for name in names:
        try:
            facts.extend(branch_facts.read_facts(repo, name))
        except (branch_facts.BranchFactsError, OSError, ValueError) as error:
            failed.append("session")
            problems.append(f"facts for {name}: {error}")

    return sorted(facts, key=lambda fact: fact.get("at") or "")


def parse_moment(text):
    try:
        return iso_time.parse_zoned_iso_timestamp(text)
    except (iso_time.IsoTimestampError, TypeError):
        return None


def fact_window(facts):
    moments = [moment for moment in (parse_moment(fact.get("at")) for fact in facts) if moment is not None]
    if not moments:
        return None

    return min(moments), max(moments)


def failure_marks_branch(entry, names, window):
    if entry.get("branch"):
        return entry["branch"] in names

    moment = parse_moment(entry.get("at"))
    if window is None or moment is None:
        return False

    return window[0] <= moment <= window[1]


def latest_hook_failure(repo, names, facts):
    failures = branch_facts.facts_in_file(branch_facts.facts_dir(repo) / branch_facts.FAILED_NAME)
    window = fact_window(facts)
    return next((entry for entry in reversed(failures) if failure_marks_branch(entry, names, window)), None)


# ---- session facts

def family_of(model):
    lowered = model.lower()
    for family in MODEL_FAMILIES:
        if family in lowered:
            return family
    return OTHER_FAMILY


def summed_tokens(turns):
    tokens = {}
    for turn in turns:
        for model, usage in (turn.get("usage") or {}).items():
            family_tokens = tokens.setdefault(family_of(model), dict.fromkeys(TOKEN_NAMES, 0))
            family_tokens["fresh"] += usage.get("input") or 0
            family_tokens["cache_write"] += usage.get("cache_write") or 0
            family_tokens["cache_read"] += usage.get("cache_read") or 0
            family_tokens["output"] += usage.get("output") or 0
    return tokens


def turn_seconds(turn):
    start = parse_moment(turn.get("start"))
    end = parse_moment(turn.get("end"))
    if start is None or end is None:
        return 0.0

    return max(0.0, (end - start).total_seconds())


def session_fields(facts):
    turns = [fact for fact in facts if fact.get("kind") == "turn"]
    main_turns = [turn for turn in turns if turn.get("agent") == "main"]
    models = {model for turn in turns for model in (turn.get("usage") or {})}
    versions = {turn["version"] for turn in turns if turn.get("version")}
    return {"asks_user": sum(1 for fact in facts if fact.get("kind") == "ask"), "tokens": summed_tokens(turns),
            "wall_seconds": round(sum(turn_seconds(turn) for turn in main_turns)), "models": sorted(models),
            "cc_versions": sorted(versions)}


def missing_merge_shas(commits, commit_facts):
    missing = set()
    for fact in commit_facts:
        sha = fact.get("sha")
        patch = fact.get("patch_id")
        if sha and sha not in commits and (not patch or patch.startswith(branch_facts.MERGE_PATCH_PREFIX)):
            missing.add(sha)
    return missing


def owned_merge_rewrites(repo, branch, uncredited, missing):
    if not uncredited or not missing:
        return set()

    try:
        return branch_facts.rewritten_merges(repo, f"refs/heads/{branch}", missing)
    except (branch_facts.BranchFactsError, git_reflog.GitReflogError) as error:
        raise SourceProblemError(str(error)) from error


def commit_split(repo, branch, base, facts):
    """Credit recorded SHAs, unambiguous merge replays and matching ordinary patches."""
    listing = script_utils.git_output(repo, "rev-list", "--parents", f"{base}..HEAD")
    if listing is None:
        raise SourceProblemError(f"git rev-list {base}..HEAD failed")

    commits = {sha: parents for sha, *parents in map(str.split, listing.splitlines())}
    commit_facts = [fact for fact in facts if fact.get("kind") == "commit"]
    known_shas = {fact.get("sha") for fact in commit_facts}
    known_patch_ids = {fact["patch_id"] for fact in commit_facts if fact.get("patch_id")}
    owned = commits.keys() & known_shas
    merges = {sha for sha, parents in commits.items() if len(parents) > 1}
    uncredited = merges - owned
    owned.update(owned_merge_rewrites(repo, branch, uncredited, missing_merge_shas(commits, commit_facts)) & uncredited)
    for sha, parents in commits.items():
        if sha in owned or len(parents) > 1:
            continue
        try:
            if branch_facts.patch_id(repo, sha) in known_patch_ids:
                owned.add(sha)
        except (subprocess.SubprocessError, OSError) as error:
            raise SourceProblemError(f"patch-id of {sha}: {error}") from error

    return {"user_commits": len(commits) - len(owned), "agent_commits": len(owned)}


# ---- review rows

def branch_review_rows(repo_name, names):
    rows = script_utils.read_jsonl(review_findings_file.findings_path(), strict_read=True)
    return [row for row in rows if row.get("repo") == repo_name and row.get("branch") in names]


def round_key(row):
    session, scope, phase, iteration = row.get("session"), row.get("scope"), row.get("phase"), row.get("iter")
    if row.get("diff_base"):
        return (session, row["diff_base"], scope, phase, iteration)

    return (session, scope, phase, iteration, (row.get("date") or "")[:13])


def round_count(run_rows):
    return len({round_key(row) for row in run_rows})


def is_close_run(row):
    return row.get("scope") == review_scope_names.SCOPE_BRANCH_EXIT and row.get("lane") == CLOSE_LANE


def latest_findings(rows):
    """The newest row of each finding id; a row with no id stands for itself."""
    latest = {}
    for index, row in enumerate(row for row in rows if row.get("kind") == "finding"):
        latest[row.get("finding_id") or f"row-{index}"] = row
    return list(latest.values())


def level_counts(findings, prefix, keep):
    counts = {}
    for level, suffix in LEVEL_SUFFIXES:
        counts[f"{prefix}_{suffix}"] = sum(1 for finding in findings if finding.get("level") == level and keep(finding))
    return counts


def is_anything(_finding):
    return True


def is_fixed(finding):
    return finding.get("actioned") == "fixed"


def is_open(finding):
    return finding.get("actioned") in OPEN_ACTIONED and finding.get("disposition") in OPEN_DISPOSITIONS


def review_fields(repo, names, failed, problems):
    try:
        rows = branch_review_rows(script_utils.repo_name(repo), names)
    except OSError as error:
        failed.append("review_rows")
        problems.append(f"review rows: {error}")
        return {}

    runs = [row for row in rows if row.get("kind") == "run"]
    findings = latest_findings(rows)
    close_runs = [row for row in runs if is_close_run(row)]
    fields = {"review_rounds": round_count(runs), "close_rounds": round_count(close_runs)}
    fields.update(level_counts(findings, "found", is_anything))
    fields.update(level_counts(findings, "fixed", is_fixed))
    fields["deferred"] = sum(1 for finding in findings if finding.get("actioned") == "deferred")
    fields["open"] = sum(1 for finding in findings if is_open(finding))
    fields["review_asks_user"] = sum(1 for finding in findings if finding.get("ask_decided_by") == "user")
    return fields


# ---- criteria, plan and ticket

def criteria_fields(repo, branch, plan_folder, failed, problems):
    """The verifier verdict when the recorded head is HEAD or its ancestor."""
    path = verifier_rows.state_path(script_utils.repo_name(repo), branch)
    try:
        state = script_utils.read_json_object(path, strict=True)
        head = state.get("head")
        if state.get(verifier_rows.PENDING_RECORD):
            raise SourceProblemError("the latest verifier recording did not finish")
        if head and script_utils.is_ancestor(repo, head, "HEAD"):
            return {"criteria": state.get("result") or NO_CRITERIA, "criteria_gaps": len(state.get("gaps") or []),
                    "criteria_head": head}
        if plan_folder is not None and plan_folder.criteria:
            failed.append("criteria_state")
            problems.append(f"criteria: no verdict for the current ancestry in {path}")
    except (SourceProblemError, OSError, ValueError) as error:
        failed.append("criteria_state")
        problems.append(f"criteria: {path}: {error}")
    return {"criteria": NO_CRITERIA, "criteria_gaps": 0, "criteria_head": None}


def phase_fields(plan_folder):
    plan = plan_folder.plan
    if not plan.is_file():
        return {"phases": None}

    spans, failures = plan_sections.phase_spans(plan.read_text(encoding="utf-8").splitlines())
    if failures:
        raise SourceProblemError(f"plan {plan}: {failures[0]['detail']}")
    return {"phases": len(spans)}


def kind_of_labels(labels):
    for label in labels:
        word = label.lower()
        if word in BUG_LABELS:
            return BUG_KIND
        if word in FEATURE_LABELS:
            return FEATURE_KIND
    return None


def kind_of_jira_type(lines):
    for line in lines:
        match = JIRA_TYPE_LINE.match(line.strip())
        if not match:
            continue

        word = match.group(1).lower()
        if word == BUG_KIND:
            return BUG_KIND
        if word in JIRA_FEATURE_TYPES:
            return FEATURE_KIND
    return None


def kind_of_prefix(branch):
    if branch.startswith(BUG_PREFIXES):
        return BUG_KIND
    if branch.startswith(FEATURE_PREFIXES):
        return FEATURE_KIND
    return None


def ticket_kind(plan_folder, branch):
    """Labels, then the Jira type line, then the branch prefix, then `unknown`."""
    text = plan_folder.ticket_text if plan_folder is not None else None
    if text is not None:
        lines = text.splitlines()
        labels = [label for _number, _url, issue_labels in plan_criteria.issue_source_lines(lines)
                  for label in issue_labels]
        found = kind_of_labels(labels) or kind_of_jira_type(lines)
        if found:
            return found

    return kind_of_prefix(branch) or UNKNOWN_KIND


# ---- the row

def session_and_commit_fields(repo, names, base, failed, problems):
    facts = read_all_facts(repo, names, failed, problems)
    fields = session_fields(facts)
    if not any(fact.get("kind") == "turn" for fact in facts) and "session" not in failed:
        failed.append("session")
        problems.append(f"session: no turn facts for {', '.join(names)}")

    if base:
        fields.update(attempt("commits", failed, problems, commit_split, repo, names[0], base, facts))
    try:
        hook_failure = latest_hook_failure(repo, names, facts)
        if hook_failure:
            failed.append("hook")
            failure_log = branch_facts.facts_dir(repo) / branch_facts.FAILED_NAME
            problems.append(f"hook: {hook_failure.get('mode')}: {hook_failure.get('reason')} (see {failure_log})")
    except (branch_facts.BranchFactsError, OSError, ValueError) as error:
        failed.append("hook")
        problems.append(f"hook failures: {error}")
    return fields


def branch_fields(repo, branch, base, plan_folder, failed, problems):
    names = earlier_names(repo, branch)
    fields = session_and_commit_fields(repo, names, base, failed, problems)
    fields.update(review_fields(repo, names, failed, problems))
    fields.update(criteria_fields(repo, branch, plan_folder, failed, problems))
    if plan_folder is None:
        prior_fields = attempt("prior_recap", failed, problems, plan_fields_of_prior_row,
                               repo, branch, fields, failed, problems)
        fields.update(prior_fields)
    else:
        fields.update(attempt("plan", failed, problems, phase_fields, plan_folder))
        try:
            fields["ticket_kind"] = ticket_kind(plan_folder, branch)
        except (OSError, ValueError, plan_criteria.PlanFormatError) as error:
            failed.append("ticket")
            problems.append(f"ticket: {error}")
            fields["ticket_kind"] = ticket_kind(None, branch)
    return fields


def plan_fields_of_prior_row(repo, branch, fields, failed, problems):
    """Carry plan facts from the branch's newest row when a refresh did not pass --task-dir."""
    prior = branch_row_store.newest_row(repo, branch) or {}
    missing_criteria = fields.get("criteria_head") is None and "criteria_state" not in failed
    prior_failures = prior.get("failed") or []
    if missing_criteria and "criteria_state" in prior_failures:
        failed.append("criteria_state")
        problems.append("criteria: the previous recap had no current verifier verdict")
    for source in ("plan", "ticket"):
        if source in prior_failures:
            failed.append(source)
            problems.append(f"{source}: the previous recap could not read this source; rerun with --task-dir")
    return {"phases": prior.get("phases"), "ticket_kind": prior.get("ticket_kind") or ticket_kind(None, branch)}


def failed_in_order(failed):
    return [name for name in FAILED_ORDER if name in failed]


def build_row(repo, base_ref, plan_folder):
    problems = []
    failed = []
    head = script_utils.head_commit(repo)
    base = script_utils.git_output(repo, "merge-base", "--", "HEAD", base_ref)
    row: dict = {"base": base, "head": head}
    if base:
        row.update(attempt("size", failed, problems, size_fields, repo, base))
    else:
        failed.extend(("size", "commits"))
        problems.append(f"git merge-base HEAD {base_ref} failed; cannot measure size or count commits")
    row.update(full_check_fields(repo, failed, problems))
    try:
        branch = branch_identity.branch_of(repo)
    except (branch_identity.BranchUnresolvedError, OSError, ValueError) as error:
        failed.append("branch")
        problems.append(f"branch: {error}")
        branch = None

    if branch is not None:
        row["branch"] = branch
        row.update(branch_fields(repo, branch, base, plan_folder, failed, problems))
    if failed:
        row["failed"] = failed_in_order(failed)
    return BuiltRow(row, problems)


def print_outcome(appended, problems):
    print(json.dumps({"appended": appended, "problems": problems}))


def run(args):
    if not args.check and not script_utils.telemetry_switch_on():
        print_outcome(False, [])
        return 0

    root = script_utils.repo_root(args.repo)
    if root is None:
        problem = f"{args.repo} is not inside a git work tree"
        print(f"log_branch_row: {problem}", file=sys.stderr)
        if not args.check:
            print_outcome(False, [problem])
        return EXIT_FAILED

    plan_folder = plan_criteria.PlanFolder(root / args.task_dir) if args.task_dir else None
    built = build_row(root, args.base, plan_folder)
    for problem in built.problems:
        print(f"log_branch_row: {problem}", file=sys.stderr)
    if args.check:
        print(json.dumps(built.row, sort_keys=True))
    else:
        append_problem = log_escape.append_row(root, BRANCH_ROW, built.row)
        if append_problem:
            built.problems.append(append_problem)
        print_outcome(not append_problem, built.problems)

    return EXIT_FAILED if built.row.get("failed") or built.problems else 0


def branch_row_parser():
    parser = argparse.ArgumentParser(prog="log_branch_row.py", description="Append the branch row of a branch.")
    parser.add_argument("--repo", required=True, help="the repo root")
    parser.add_argument("--base", required=True, help="a ref or commit used to resolve the branch's merge base")
    parser.add_argument("--task-dir", help="the plan folder, relative to the repo root")
    parser.add_argument("--check", action="store_true", help="print the row and write nothing")
    return parser


def main(argv):
    return run(branch_row_parser().parse_args(argv))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
