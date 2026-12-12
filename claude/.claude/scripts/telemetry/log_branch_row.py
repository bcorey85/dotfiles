#!/usr/bin/env python3
"""log_branch_row.py: append the branch row of a branch, summed from its facts file and the other local sources.

usage: log_branch_row.py --repo <root> --base <sha> [--task-dir <dir>] [--check]

Sources: the per-branch facts file (and the files of the branch's earlier names), the review-findings rows of the
branch, the verifier state, the full-check receipt, the task dir's ticket and plan, and git. No transcript is read.
A fact whose source failed is named in the row's `failed`; the row is still written with everything else.

--check prints the row and writes nothing, whatever the telemetry switch says. With telemetry off it prints
`not logged` and exits 0. Exit 4 when `failed` is not empty or a source could not be read, with the reason on stderr.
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
TICKET_FILE = "00-ticket.md"
PLAN_FILE = "spec.md"
CRITERIA_FILE = "acceptance-criteria.md"
FAILED_ORDER = ("session", "hook", "full_check", "criteria_state", "review_rows", "branch")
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


def attempt(problems, source, *arguments):
    try:
        return source(*arguments)
    except SourceProblemError as error:
        problems.append(str(error))
        return {}


# ---- size

def diff_numstat(repo, base, tree):
    """(added, deleted, path) per changed file; binary files have None counts."""
    listing = script_utils.git_output(repo, "diff", "--numstat", "-z", "--no-renames", base, tree)
    if listing is None:
        raise SourceProblemError(f"git diff --numstat {base} failed")

    return list(numstat.numstat_rows(listing))


def new_file_count(repo, base, tree):
    listing = script_utils.git_output(repo, "diff", "--diff-filter=A", "--name-only", "--no-renames", base, tree)
    if listing is None:
        raise SourceProblemError(f"git diff --name-only {base} failed")

    return len(listing.splitlines())


def size_fields(repo, base):
    """Size from the merge base to the work tree, untracked files included, as run rows measure `diff_loc`."""
    try:
        tree = worktree_snapshot.work_tree_tree(repo)
    except (worktree_snapshot.WorkTreeTreeError, script_utils.GitCallError, OSError) as error:
        raise SourceProblemError(f"work tree: {error}") from error

    rows = diff_numstat(repo, base, tree)
    counted = [(added, deleted, path) for added, deleted, path in rows if added is not None]
    test_lines = sum(added for added, _deleted, path in counted if source_paths.is_test_path(path))
    code_lines = sum(added for added, _deleted, path in counted if source_paths.is_gate_counted(path))
    return {"diff_loc": sum(added + deleted for added, deleted, _path in counted), "files_changed": len(rows),
            "new_files": new_file_count(repo, base, tree), "test_lines": test_lines, "code_lines": code_lines,
            "tests_per_code": round(test_lines / code_lines, 2) if code_lines else None}


def full_check_result(repo, failed):
    _problem, finished = full_check_receipt.latest_receipt(repo)
    if finished is None:
        failed.append("full_check")
        return None

    return finished.get("result")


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
    try:
        for name in names:
            facts.extend(branch_facts.read_facts(repo, name))
    except (branch_facts.BranchFactsError, OSError) as error:
        failed.append("session")
        problems.append(f"facts: {error}")
        return []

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


def hook_failed(repo, names, facts):
    failures = branch_facts.facts_in_file(branch_facts.facts_dir(repo) / branch_facts.FAILED_NAME)
    window = fact_window(facts)
    return any(failure_marks_branch(entry, names, window) for entry in failures)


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


def commit_split(repo, base, facts):
    """Branch commits are an agent's when their sha or patch id matches a `commit` fact; the rest are the user's."""
    listing = script_utils.git_output(repo, "rev-list", "--no-merges", f"{base}..HEAD")
    if listing is None:
        raise SourceProblemError(f"git rev-list {base}..HEAD failed")

    commit_facts = [fact for fact in facts if fact.get("kind") == "commit"]
    known_shas = {fact.get("sha") for fact in commit_facts}
    known_patch_ids = {fact["patch_id"] for fact in commit_facts if fact.get("patch_id")}
    agent_commits = 0
    user_commits = 0
    for sha in listing.splitlines():
        try:
            is_agent = sha in known_shas or branch_facts.patch_id(repo, sha) in known_patch_ids
        except (subprocess.SubprocessError, OSError) as error:
            raise SourceProblemError(f"patch-id of {sha}: {error}") from error

        if is_agent:
            agent_commits += 1
        else:
            user_commits += 1
    return {"user_commits": user_commits, "agent_commits": agent_commits}


# ---- review rows

def branch_review_rows(repo_name, names):
    rows = script_utils.read_jsonl(review_findings_file.findings_path())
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

def criteria_fields(repo, branch, task_dir, failed):
    """The verdict of the verifier state, when the state's head is HEAD or one of its ancestors."""
    state = script_utils.read_json_object(verifier_rows.state_path(script_utils.repo_name(repo), branch)) or {}
    head = state.get("head")
    if head and script_utils.is_ancestor(repo, head, "HEAD"):
        return {"criteria": state.get("result") or NO_CRITERIA, "criteria_gaps": len(state.get("gaps") or []),
                "criteria_head": head}

    if not state and task_dir is not None and (task_dir / CRITERIA_FILE).is_file():
        failed.append("criteria_state")
    return {"criteria": NO_CRITERIA, "criteria_gaps": 0, "criteria_head": None}


def phase_count(task_dir):
    plan = task_dir / PLAN_FILE if task_dir is not None else None
    if plan is None or not plan.is_file():
        return None

    matches = (plan_sections.PHASE_HEADING.match(line) for line in plan.read_text(encoding="utf-8").splitlines())
    return len({match.group(2) for match in matches if match})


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


def ticket_kind(task_dir, branch):
    """Labels, then the Jira type line, then the branch prefix, then `unknown`."""
    ticket = task_dir / TICKET_FILE if task_dir is not None else None
    if ticket is not None and ticket.is_file():
        lines = ticket.read_text(encoding="utf-8").splitlines()
        labels = [label for _number, _url, issue_labels in plan_criteria.issue_source_lines(lines)
                  for label in issue_labels]
        found = kind_of_labels(labels) or kind_of_jira_type(lines)
        if found:
            return found

    return kind_of_prefix(branch) or UNKNOWN_KIND


# ---- the row

def branch_fields(repo, branch, base, task_dir, failed, problems):
    names = earlier_names(repo, branch)
    facts = read_all_facts(repo, names, failed, problems)
    fields = session_fields(facts)
    if not any(fact.get("kind") == "turn" for fact in facts) and "session" not in failed:
        failed.append("session")

    fields.update(attempt(problems, commit_split, repo, base, facts))
    try:
        if hook_failed(repo, names, facts):
            failed.append("hook")
    except (branch_facts.BranchFactsError, OSError) as error:
        failed.append("hook")
        problems.append(f"hook failures: {error}")

    fields.update(review_fields(repo, names, failed, problems))
    fields.update(criteria_fields(repo, branch, task_dir, failed))
    if task_dir is None:
        fields.update(plan_fields_of_prior_row(repo, branch, fields, failed))
        return fields

    fields["phases"] = phase_count(task_dir)
    fields["ticket_kind"] = ticket_kind(task_dir, branch)
    return fields


def plan_fields_of_prior_row(repo, branch, fields, failed):
    """A rerun with no task folder, as after a push: the plan facts of the branch's newest row, which a later commit
    does not change, and its criteria_state failure while the verifier state is still missing."""
    prior = branch_row_store.newest_row(repo, branch) or {}
    if "criteria_state" in (prior.get("failed") or []) and fields.get("criteria_head") is None:
        failed.append("criteria_state")
    return {"phases": prior.get("phases"), "ticket_kind": prior.get("ticket_kind") or ticket_kind(None, branch)}


def failed_in_order(failed):
    return [name for name in FAILED_ORDER if name in failed]


def build_row(repo, base, task_dir):
    problems = []
    failed = []
    row = {"base": base, "head": script_utils.head_commit(repo)}
    row.update(attempt(problems, size_fields, repo, base))
    row["full_check"] = full_check_result(repo, failed)
    try:
        branch = branch_identity.branch_of(repo)
    except branch_identity.BranchUnresolvedError as error:
        failed.append("branch")
        problems.append(f"branch: {error}")
        branch = None

    if branch is not None:
        row["branch"] = branch
        row.update(branch_fields(repo, branch, base, task_dir, failed, problems))
    if failed:
        row["failed"] = failed_in_order(failed)
    return BuiltRow(row, problems)


def run(args):
    if not args.check and not script_utils.telemetry_switch_on():
        print(log_escape.TELEMETRY_OFF_TEXT)
        return 0

    root = script_utils.repo_root(args.repo)
    if root is None:
        print(f"log_branch_row: {args.repo} is not inside a git work tree", file=sys.stderr)
        return EXIT_FAILED

    task_dir = (root / args.task_dir) if args.task_dir else None
    built = build_row(root, args.base, task_dir)
    for problem in built.problems:
        print(f"log_branch_row: {problem}", file=sys.stderr)
    if args.check:
        print(json.dumps(built.row, sort_keys=True))
    elif log_escape.append_row(root, BRANCH_ROW, built.row):
        return EXIT_FAILED

    return EXIT_FAILED if built.row.get("failed") or built.problems else 0


def branch_row_parser():
    parser = argparse.ArgumentParser(prog="log_branch_row.py", description="Append the branch row of a branch.")
    parser.add_argument("--repo", required=True, help="the repo root")
    parser.add_argument("--base", required=True, help="the merge-base sha the branch's diff is measured from")
    parser.add_argument("--task-dir", help="the plan folder, relative to the repo root")
    parser.add_argument("--check", action="store_true", help="print the row and write nothing")
    return parser


def main(argv):
    return run(branch_row_parser().parse_args(argv))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
