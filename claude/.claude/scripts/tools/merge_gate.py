"""Usage: merge_gate.py <lane worktree> [--base master] [--remote origin] [--local-tests]
       merge_gate.py --help

Lands a lane when every check passes. A GitHub issue PR uses the repository's approved path for the tested head
and is confirmed merged before branch cleanup. If confirmation is unavailable after publication,
exit 1 without cleanup or pulling main. Rerun after GitHub confirms the merge; an already-merged PR skips the
lane pull and credit checks.
The gate checkout is the top of the
repo that holds this script; <main> is the main checkout of the lane's repo, read from the lane's git common dir.
Steps, in order:
  1. The script's repo must not be a linked worktree, and no file the gate runs (this file, every module it imports
     from the scripts folder, repo-name, rule-anchors.sh, .githooks/change-file-check) may be untracked at HEAD or have
     local changes in the gate checkout; else the run stops.
  2. The lane must be inside a git work tree other than <main>, clean, and have no running review.
  3. `git pull --rebase=merges --no-autostash` runs on `<lane>`, so commits pushed to the lane's upstream are read
     by the checks below.
  4. The saved merge-base review credit of the lane (lib/review_credit.py) is read once, before any merge.
  5. land_lane's steps run (see land_lane.py), with these checks between the merge and the test result, on every pass
     (the protected set and the diff are read again after a rejected push). When <remote>/<base> already holds the
     lane HEAD, nothing is landed. Every check runs and prints, unless a git or tool call cannot run, which stops the
     run:
       excluded       no changed path is protected: a landing script (merge_gate.py, push_branch.py ...),
                      settings.json, a PreToolUse hook that settings.json registers, a git hook or CI file
                      (new ones included) or a file one names, all as committed at <remote>/<base>; or a
                      scripts CLAUDE.md edit beyond owner lines
       verify-branch  a review credit is recorded for this tree, measured from a commit
                      <remote>/<base> holds
       change-file    a toolkit change adds or edits a docs/changes/notes file (.githooks/change-file-check)
       kind-fields    `build_changes.py --check` of ~/agent-evals (or $AGENT_EVALS_DIR) passes on docs/changes
       rule-meter     any rule-prose diff carries rule-meter on/off counts in its change note's Result (or is a
                      kind: fix wiring edit, or names a procedure rule's proof run in `proof`), and the note
                      names that exact repo path, backticked, in its `## Change` section
       rule-anchors   `rule-anchors.sh check` passes in the lane
       collapse       no file the branch grows by net lines is over its line limit or has 5 fix commits in 90 days
                      (concentration.py, fix_churn.py), unless a queue issue of the lane is a hotfix; a collapse issue
                      for each such file is opened or updated first, and a queue that cannot be reached fails
       settled        no component a change note lists has a newest finding of disposition HOLD or a newest settled
                      finding of kind avoid, unless a note
                      for it records a user ruling dated after that finding in `asked` or cites a newer finding
                      in `proof` (settled_ruling.py; the component pages are rebuilt first; a component with no
                      finding passes, a failed build or read fails)
     When any check fails the test result is not asked for and nothing is pushed to <base>.
  6. The test result comes from land_lane.tests_pass: a green script-tests GitHub run on the exact merged commit (a
     failed run the first read finds already finished gets its failed jobs rerun once; the new attempt must end
     green); with --local-tests (hotfix lanes only) the local suite stands in for that run, as in land_lane.py.
  7. `git pull --no-rebase --ff-only` runs on `<main>` after landing.
Exit codes: 0 landed (or nothing to land), 1 failed, 2 bad arguments (this text on stderr), 3 only the user can go on
(`excluded` failed: the output names the land_lane.py command the session runs; or the GitHub run cannot be started:
the output has its own `user:` line, which says to start the run by hand on the lane branch), 4 landed but the pull
of the main checkout failed (retry the pull, not the landing). Every stop except 0, 2 and 4 ends with
`rerun: <command>`. Every line the gate itself prints starts with `merge_gate: `; land_lane's preflight names, a local
suite's log tail and the pull's output are passed through."""
import argparse
import contextlib
import json
import os
import pathlib
import re
import shlex
import sys
from typing import NamedTuple

TOOLS_DIR = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(TOOLS_DIR.parent / "lib"), str(TOOLS_DIR), str(TOOLS_DIR.parent / "code")]
import collapse_queue
import concentration
import file_lock
import fix_churn
import git_raw_diff
import land_lane
import merge_gate_paths
import merge_gate_state
import review_credit
import script_utils
import settled_ruling

EXIT_LANDED = 0
EXIT_FAILED = 1
EXIT_USAGE = 2
EXIT_USER = 3
EXIT_PULL_FAILED = 4

EXCLUDED = "excluded"
VERIFY_BRANCH = "verify-branch"
CHANGE_FILE = "change-file"
KIND_FIELDS = "kind-fields"
RULE_METER = "rule-meter"
RULE_ANCHORS = "rule-anchors"
COLLAPSE = "collapse"
SETTLED = "settled"
USER_CHECKS = (EXCLUDED,)

PREFIX = "merge_gate: "
OUTPUT_TAIL_LINES = 20
CHANGE_FILE_CHECK = ".githooks/change-file-check"
SCRIPTS_RELATIVE = "claude/.claude/scripts"
RULE_ANCHORS_RELATIVE = f"{SCRIPTS_RELATIVE}/tools/rule-anchors.sh"
COLLAPSE_NOT_HOTFIX_DETAIL = (
    "land it as a hotfix (a queue issue of the lane needs the hotfix label) or delete more than the branch adds in "
    "that file"
)
SETTLED_RULING_DETAIL = (
    "the change note's `asked` needs a user ruling dated after that finding, or its `proof` a newer finding"
)
RUN_CLOSE_BRANCH = "run /close-branch or review_driver.py --base <base>"
NO_CREDIT_DETAIL = f"no branch review is logged for this tree; {RUN_CLOSE_BRANCH}"
RULE_METER_DETAIL = (
    "a rule edit needs meter evidence in its change note's Result section (on/off counts), "
    "or a procedure rule's proof run in `proof`, and the note must name each edited rule file by its exact "
    "repo path, in backticks, in its `## Change` section"
)
CHANGE_NOTE_PATTERN = re.compile(r"^docs/changes/notes/20[^/]*\.md$")
RATIO_PATTERN = re.compile(r"\b(\d+)\s*(?:of|/)\s*(\d+)\b", re.IGNORECASE)
VERDICT_PATTERN = re.compile(r"\b(COMPLIED|VIOLATED)\b")
ARM_ON_PATTERN = re.compile(r"\b(on|with the rule|new text|rule[- ]on)\b", re.IGNORECASE)
ARM_OFF_PATTERN = re.compile(r"\b(off|without(?: it| the rule)?|master'?s|rule[- ]off)\b", re.IGNORECASE)
METER_WORD_PATTERN = re.compile(r"\brule[- ]meter\b", re.IGNORECASE)
RESULT_SECTION_PATTERN = re.compile(r"^## Result\s*\n(.*?)(?=^## |\Z)", re.MULTILINE | re.DOTALL)
CHANGE_SECTION_PATTERN = re.compile(r"^## Change\s*\n(.*?)(?=^## |\Z)", re.MULTILINE | re.DOTALL)
BACKTICKED_PATTERN = re.compile(r"`([^`\n]+)`")


class NothingToLandError(Exception):
    """<remote>/<base> already holds the lane HEAD; the message is the line to print."""


class GateFailed(land_lane.LandError):
    """One or more static checks failed and were printed already. `user_checks` names the failed checks that are a
    stop the gate does not clear; `to_user` is True when there are any."""

    def __init__(self, message, user_checks=()):
        super().__init__(message, to_user=bool(user_checks))
        self.user_checks = list(user_checks)


class CheckResult(NamedTuple):
    name: str
    details: list

    @property
    def passed(self):
        return not self.details


def say(text):
    for line in text.splitlines():
        print(f"{PREFIX}{line}")


def print_check(result):
    if result.passed:
        say(f"check {result.name}: pass")
        return
    say(f"check {result.name}: FAIL")
    for detail in result.details:
        say(f"  {detail}")


def output_lines(finished):
    """The lines of what a finished command printed."""
    return (finished.stdout + finished.stderr).strip().splitlines()


def run_tool(argv, cwd, stdin=None, env=None):
    """The finished command; one that cannot start stops the run as a git-step failure."""
    return script_utils.run_or_raise(argv, land_lane.GitStepError, cwd=cwd, stdin=stdin, env=env)


def read_diff(lane, base_ref, head):
    """Return the raw diff entries between `base_ref` and `head`."""
    raw = land_lane.land_git(lane, "diff", "--raw", "-z", "--no-abbrev", "--no-renames", base_ref, head).stdout
    try:
        return git_raw_diff.raw_entries(raw)
    except git_raw_diff.RawDiffError as error:
        raise land_lane.GitStepError(str(error)) from error


def diff_entry_paths(entries):
    """The sorted old and new paths of the diff entries."""
    return sorted({path for entry in entries for path in entry.paths})


def commits_after_credit(lane, base_ref, credited_head, head):
    """True when the commit to push holds a commit of its own that the credited lane HEAD does not: the credit is for
    the credited head, not for work made after it."""
    if not script_utils.is_ancestor(lane, credited_head, head):
        return True
    later = land_lane.land_git_text(lane, "rev-list", "--no-merges", f"{credited_head}..{head}", f"^{base_ref}")
    return bool(later)


def read_branch_credit(lane):
    """The saved merge-base review credit of the lane."""
    return review_credit.check_credit(lane)


def check_excluded(lane, base_ref, entries):
    def blob_text(sha):
        return land_lane.land_git(lane, "cat-file", "blob", sha).stdout

    try:
        protected = merge_gate_paths.protected_paths(lane, base_ref)
    except merge_gate_paths.MergeGatePathsError as error:
        return CheckResult(EXCLUDED, str(error).splitlines())
    found = merge_gate_paths.excluded_entries(entries, protected, blob_text)
    return CheckResult(EXCLUDED, [f"{path}: {reason}" for path, reason in found])


def check_verify_branch(credit, credited_head, lane, base_ref, head):
    if credit.status != review_credit.CREDIT_MATCHED:
        return CheckResult(VERIFY_BRANCH, [NO_CREDIT_DETAIL])
    merge_base = credit.record.get("merge_base")
    if not merge_base:
        return CheckResult(VERIFY_BRANCH, ["the saved review names no base it was measured from; " + RUN_CLOSE_BRANCH])
    if not script_utils.is_ancestor(lane, merge_base, base_ref):
        return CheckResult(VERIFY_BRANCH, [f"the review was measured from {merge_base}, which {base_ref} "
                                           f"does not contain; {RUN_CLOSE_BRANCH}"])
    if commits_after_credit(lane, base_ref, credited_head, head):
        return CheckResult(VERIFY_BRANCH, [NO_CREDIT_DETAIL])
    return CheckResult(VERIFY_BRANCH, [])


def check_change_file(lane, gate_checkout, base_ref, head):
    stream = land_lane.land_git(lane, "diff", "--name-status", "-z", "--no-renames", base_ref, head).stdout
    finished = run_tool(["bash", str(gate_checkout / CHANGE_FILE_CHECK)], lane, stdin=stream)
    if finished.returncode == 0:
        return CheckResult(CHANGE_FILE, [])
    stderr = finished.stderr.strip()
    if finished.returncode == 1:
        return CheckResult(CHANGE_FILE, stderr.splitlines() or ["change-file-check exited 1"])
    return CheckResult(CHANGE_FILE, [f"malformed diff stream: {stderr}"])


def check_kind_fields(lane):
    root = pathlib.Path(lane) / "docs" / "changes"
    try:
        finished = script_utils.run_agent_evals("build_changes.py", ["--check", "--root", str(root)],
                                               land_lane.GitStepError, lane)
    except FileNotFoundError as error:
        return CheckResult(KIND_FIELDS, [f"not checked: {error}"])
    if finished.returncode == 0:
        return CheckResult(KIND_FIELDS, [])
    tail = output_lines(finished)[-OUTPUT_TAIL_LINES:]
    return CheckResult(KIND_FIELDS, tail or [f"build_changes.py exited {finished.returncode}"])


class ChangeNote(NamedTuple):
    meta: dict
    result: str
    change: str


EMPTY_NOTE = ChangeNote({}, "", "")


def parse_change_note(text):
    """Return a change note's frontmatter and the text of its Result and Change sections."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return EMPTY_NOTE
    meta = {}
    body_start = None
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            body_start = index + 1
            break
        if ":" not in lines[index]:
            continue
        key, raw_value = lines[index].split(":", 1)
        try:
            meta[key.strip()] = json.loads(raw_value.strip())
        except ValueError:
            continue
    if body_start is None:
        return EMPTY_NOTE
    body = "\n".join(lines[body_start:])
    result_match = RESULT_SECTION_PATTERN.search(body)
    change_match = CHANGE_SECTION_PATTERN.search(body)
    return ChangeNote(
        meta,
        result_match.group(1).strip() if result_match else "",
        change_match.group(1).strip() if change_match else "",
    )


def paths_named_in_change(note):
    """The backticked words of a note's Change section, which is where a note names the files it changes."""
    return set(BACKTICKED_PATTERN.findall(note.change))


def names_procedure_proof_run(meta):
    """True when a note's `proof` names a real run, which is how a procedure rule is proved. A structured or open
    note's `proof` holds meter finding stems, so it never stands in for the run."""
    if meta.get("kind") in ("structured", "open"):
        return False
    proof = meta.get("proof")
    return isinstance(proof, list) and bool(proof) and all(isinstance(item, str) and item.strip() for item in proof)


def note_has_rule_meter_evidence(note):
    """True when a change note is a non-rule `fix` wiring edit, names a procedure proof run, or carries valid
    rule-meter counts in Result."""
    meta, result = note.meta, note.result
    if meta.get("kind") == "fix":
        return True
    if names_procedure_proof_run(meta):
        return True
    if not result:
        return False
    ratios = [
        (int(num), int(den))
        for num, den in RATIO_PATTERN.findall(result)
        if int(den) >= 1 and int(num) <= int(den)
    ]
    verdicts = VERDICT_PATTERN.findall(result)
    if len(ratios) < 2 and len(verdicts) < 2:
        return False
    evidence = meta.get("evidence", [])
    if not isinstance(evidence, list):
        return False
    evidence_names_meter = any(isinstance(item, str) and METER_WORD_PATTERN.search(item) for item in evidence)
    names_both_arms = bool(ARM_ON_PATTERN.search(result) and ARM_OFF_PATTERN.search(result))
    return evidence_names_meter or names_both_arms


def changed_note_entries(entries):
    """Raw diff entries that add or modify a change note under docs/changes/notes/20*.md."""
    return [
        entry for entry in entries
        if entry.status in ("A", "M") and any(CHANGE_NOTE_PATTERN.match(path) for path in entry.paths)
    ]


def check_rule_meter(lane, entries, paths):
    prose = merge_gate_paths.rule_prose_paths(paths)
    if not prose:
        return CheckResult(RULE_METER, [])
    covered = set()
    for entry in changed_note_entries(entries):
        text = land_lane.land_git(lane, "cat-file", "blob", entry.new_sha).stdout
        note = parse_change_note(text)
        if note_has_rule_meter_evidence(note):
            covered |= paths_named_in_change(note)
    uncovered = [path for path in prose if path not in covered]
    if not uncovered:
        return CheckResult(RULE_METER, [])
    return CheckResult(RULE_METER, [*uncovered, RULE_METER_DETAIL])


def check_rule_anchors(lane, gate_checkout):
    environment = {name: value for name, value in os.environ.items() if name != "RULE_ANCHORS"}
    finished = run_tool([str(gate_checkout / RULE_ANCHORS_RELATIVE), "check"], lane, env=environment)
    if finished.returncode == 0:
        return CheckResult(RULE_ANCHORS, [])
    return CheckResult(RULE_ANCHORS, output_lines(finished) or [f"rule-anchors.sh exited {finished.returncode}"])


def collapse_detail(finding, issue_ref):
    reasons = []
    if finding.oversized:
        reasons.append(f"{finding.line_count} lines, limit {finding.limit}")
    if finding.churned:
        reasons.append(f"{finding.fix_commits} fix commits in {fix_churn.CHURN_WINDOW_DAYS} days")
    grown = f"{finding.path}: +{finding.net_growth} net lines on a file with {', '.join(reasons)}"
    return f"{grown}; collapse issue {issue_ref}"


def check_collapse(lane, base_ref):
    findings = concentration.collapse_findings(pathlib.Path(lane), base_ref)
    if findings is None:
        return CheckResult(COLLAPSE, ["not checked: git could not read the diff or the fix-commit log"])
    if not findings:
        return CheckResult(COLLAPSE, [])
    try:
        branch = land_lane.land_git_text(lane, "rev-parse", "--abbrev-ref", "HEAD")
        issues = collapse_queue.read_open_issues(lane)
        details = []
        for finding in findings:
            issue_ref = collapse_queue.record_collapse(lane, issues, branch, finding)
            details.append(collapse_detail(finding, issue_ref))
    except collapse_queue.QueueError as error:
        return CheckResult(COLLAPSE, [f"not checked: {error}"])
    claimed = collapse_queue.issues_claimed_on(issues, branch)
    if any(collapse_queue.is_hotfix(issue) for issue in claimed):
        return CheckResult(COLLAPSE, [])
    return CheckResult(COLLAPSE, [*details, COLLAPSE_NOT_HOTFIX_DETAIL])


def note_components(meta):
    listed = meta.get("components")
    return [item for item in listed if isinstance(item, str)] if isinstance(listed, list) else []


def check_settled(lane, entries):
    notes = []
    for entry in changed_note_entries(entries):
        text = land_lane.land_git(lane, "cat-file", "blob", entry.new_sha).stdout
        notes.append(parse_change_note(text).meta)
    components = []
    for meta in notes:
        components.extend(name for name in note_components(meta) if name not in components)
    if not components:
        return CheckResult(SETTLED, [])
    try:
        settled_ruling.build_component_pages(lane)
        blocking = {name: settled_ruling.read_blocking_finding(lane, name) for name in components}
    except settled_ruling.SettledError as error:
        return CheckResult(SETTLED, [f"not checked: {error}"])
    details = []
    for component, finding in blocking.items():
        if finding is None:
            continue
        reason, finding_day = finding
        ruled = [meta for meta in notes if component in note_components(meta)
                 and settled_ruling.records_ruling_after(meta, finding_day)]
        if not ruled:
            details.append(f"{component}: {reason} on {finding_day}; {SETTLED_RULING_DETAIL}")
    return CheckResult(SETTLED, details)


def static_checks(credit, credited_head, gate_checkout):
    """The check_pass closure for land_lane.land: it runs and prints every check against the diff of this pass and
    raises GateFailed when any fails, NothingToLandError when there is nothing to push. Fail-closed: a check whose
    tool exits non-zero or is missing from agent-evals counts as failed; a git or tool call that cannot run stops the
    run as a git-step failure, and nothing is pushed to <base>."""

    def run_checks(lane, remote_base, vouched):
        base_ref = land_lane.remote_base_ref(remote_base)
        if vouched.head == land_lane.land_git_text(lane, "rev-parse", base_ref):
            raise NothingToLandError(f"nothing to land; {lane} holds nothing {remote_base} lacks; nothing pushed")
        entries = read_diff(lane, base_ref, vouched.head)
        paths = diff_entry_paths(entries)
        results = [
            check_excluded(lane, base_ref, entries),
            check_verify_branch(credit, credited_head, lane, base_ref, vouched.head),
            check_change_file(lane, gate_checkout, base_ref, vouched.head),
            check_kind_fields(lane),
            check_rule_meter(lane, entries, paths),
            check_rule_anchors(lane, gate_checkout),
            check_collapse(lane, base_ref),
            check_settled(lane, entries),
        ]
        for result in results:
            print_check(result)
        failed = [result for result in results if not result.passed]
        if not failed:
            return
        say(f"suite: not run ({len(failed)} checks failed)")
        user_checks = [result.name for result in failed if result.name in USER_CHECKS]
        names = ", ".join(result.name for result in failed)
        raise GateFailed(f"{len(failed)} checks failed: {names}", user_checks)

    return run_checks


def script_repo_top():
    top = script_utils.repo_root(TOOLS_DIR)
    if top is None:
        raise land_lane.LandError(f"{TOOLS_DIR} is not inside a git repository")
    return top


def trusted_files(main):
    """The repo-relative paths of every file the gate runs, imports or launches."""
    main_top = main.resolve()
    scripts = (main / SCRIPTS_RELATIVE).resolve()
    found = {pathlib.Path(__file__).resolve()}
    for module in list(sys.modules.values()):
        module_file = getattr(module, "__file__", None)
        if module_file is None:
            continue
        module_path = pathlib.Path(module_file).resolve()
        if scripts in module_path.parents:
            found.add(module_path)
    found.add(scripts / "tools" / "repo-name")
    found.add(main_top / RULE_ANCHORS_RELATIVE)
    found.add(main_top / CHANGE_FILE_CHECK)
    relative_names = [str(path.relative_to(main_top)) for path in found]
    return sorted(relative_names)


def trusted_gate_checkout():
    """The checkout this script runs from, after the checks that it is a main checkout whose gate files are the
    committed ones."""
    gate_top = script_repo_top()
    checkout = script_utils.main_checkout_dir(gate_top)
    if checkout is None:
        raise land_lane.GitStepError(f"git rev-parse --git-common-dir failed in {gate_top}")
    if checkout.folder.resolve() != gate_top.resolve():
        raise land_lane.LandError(f"{gate_top} is a linked worktree; the gate runs only from the main checkout "
                                  f"(the lane's own copy is not trusted)")
    listed = land_lane.land_git(gate_top, "ls-tree", "-r", "--name-only", "-z", "HEAD").stdout
    tracked = set(listed.split("\0"))
    dirty = land_lane.dirty_files(gate_top)
    untrusted = [name for name in trusted_files(gate_top) if name not in tracked or name in dirty]
    if untrusted:
        raise land_lane.LandError("files the gate trusts are untracked at HEAD or changed in "
                                  f"{gate_top}: {', '.join(untrusted)}; commit or restore them there")
    return gate_top


def lane_top_and_main(lane):
    """The lane's top level and the main checkout of its repo; stops when the lane is that main checkout."""
    top = script_utils.repo_root(lane)
    if top is None:
        raise land_lane.LandError(f"{lane} is not inside a git repository")
    main = pathlib.Path(land_lane.lane_main_checkout(str(top)))
    if top.resolve() == main:
        raise land_lane.LandError(f"{lane} is the main checkout; the gate lands a lane worktree")
    return str(top), main


def pull_lane(lane):
    land_lane.stop_on_active_review(lane)
    pulled_code = land_lane.pull_checkout(lane)
    if pulled_code != 0:
        raise land_lane.LandError(f"the pull of {lane} failed (exit {pulled_code}); its output above names the "
                                  "recovery")


def read_gate_arguments(argv):
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("lane")
    parser.add_argument("--base", default=land_lane.DEFAULT_BASE)
    parser.add_argument("--remote", default=land_lane.DEFAULT_REMOTE)
    parser.add_argument(land_lane.LOCAL_TESTS_FLAG, action="store_true")
    return parser.parse_args(argv)


def user_line(lane, args, user_checks):
    """The land_lane.py line that lands the lane the way this run was asked to, for a stop the gate does not clear.
    `user_checks` names the failed checks behind the stop."""
    command = f"python3 ~/.claude/scripts/tools/land_lane.py {shlex.quote(lane)}"
    if args.base != land_lane.DEFAULT_BASE:
        command += f" --base {shlex.quote(args.base)}"
    if args.remote != land_lane.DEFAULT_REMOTE:
        command += f" --remote {shlex.quote(args.remote)}"
    if args.local_tests:
        command += f" {land_lane.LOCAL_TESTS_FLAG}"
    checks = " and ".join(user_checks)
    noun = "checks" if len(user_checks) > 1 else "check"
    return (f"user: {lane} stopped at the {checks} {noun}, which the gate does not clear; run: {command}")


def refused_dispatch_line(lane):
    return (f"user: {lane} has no script-tests run and the gate cannot start one; start it by hand on "
            "the lane branch, then rerun")


def main_gate_path():
    """The gate script path in the main checkout, even when invoked from a linked worktree's copy."""
    script = pathlib.Path(__file__).resolve()
    top = script_utils.repo_root(TOOLS_DIR)
    if top is None:
        return str(script)
    checkout = script_utils.main_checkout_dir(top)
    if checkout is None:
        return str(script)
    try:
        relative = script.relative_to(top.resolve())
    except ValueError:
        return str(script)
    return str(checkout.folder.resolve() / relative)


def rerun_line(lane, args):
    """The line that reruns the gate on the lane, the way this run was asked to."""
    script_path = main_gate_path()
    words = ["python3", script_path, lane, "--base", args.base, "--remote", args.remote]
    if args.local_tests:
        words.append(land_lane.LOCAL_TESTS_FLAG)
    command = shlex.join(words)
    return f"rerun: {command}"


def stop_reason_text(stop, lane, main):
    """The line that says why a LandError stopped the run; None for a failed check, which printed its own lines."""
    if isinstance(stop, land_lane.GithubRunStopError):
        return f"suite: {stop}"
    if isinstance(stop, GateFailed):
        return None
    if main is None:
        return str(stop)
    return land_lane.stop_message(stop, lane, main)


def print_stop(stop, lane, main, args):
    """Print a LandError the way its kind asks; the exit code. `main` is None when the main checkout is unknown."""
    reason = stop_reason_text(stop, lane, main)
    if reason is not None:
        say(reason)
    if isinstance(stop, land_lane.GithubRunStopError) and stop.to_user:
        say(refused_dispatch_line(lane))
    elif stop.to_user:
        say(user_line(lane, args, stop.user_checks))
    say(rerun_line(lane, args))
    return EXIT_USER if stop.to_user else EXIT_FAILED


@contextlib.contextmanager
def hold_gate_lock():
    """Hold the merge gate's lock, turning a timeout into a LandError."""
    try:
        with merge_gate_state.hold_lock():
            yield
    except file_lock.LockTimeoutError as error:
        raise land_lane.LandError(str(error)) from error


def finish_landing(landed, main, args, *, record=True):
    """Print the summary of a pushed pass, record the gate merge and pull the main checkout; the exit code."""
    landing = land_lane.landing_summary(landed, args.remote, args.base)
    try:
        with merge_gate_state.hold_lock():
            if record:
                merge_gate_state.record_merge(landed.commit, args.base, main)
            say(landing)
            pull_code = land_lane.pull_main(str(main))
    except file_lock.LockTimeoutError as error:
        if record:
            merge_gate_state.record_merge(landed.commit, args.base, main)
        say(landing)
        say(str(error))
        pull_code = 1
    if pull_code == 0:
        return EXIT_LANDED
    quoted_command = shlex.join(["git", "-C", str(main), *land_lane.MAIN_PULL])
    label = f"{args.base} landed" if landed.pr else f"{args.base} pushed"
    say(f"{label} {landed.commit[:7]}; main checkout pull failed: {quoted_command}")
    return EXIT_PULL_FAILED


def stop_if_paused():
    """Raise LandError when the pause file exists or the 30-day revert rate triggers a self-pause."""
    pause_path = merge_gate_state.pause_file_path()
    reason = merge_gate_state.pause_reason()
    if reason is None:
        _reading, reason = merge_gate_state.check_and_self_pause()
    if reason is None:
        return
    raise land_lane.LandError(
        f"merge gate is paused ({reason}); pause file: {pause_path} "
        "(run `merge_gate_revert.py resume` or remove the file to resume)")


def land_with_checks(lane, args):
    """Steps 1 to 6, the push and the pull of the main checkout; the exit code."""
    main = None
    try:
        stop_if_paused()
        gate_checkout = trusted_gate_checkout()
        lane, main = lane_top_and_main(lane)
        land_lane.stop_unless_main_has_base(main, args.base)
        land_lane.stop_on_dirty_lane(lane)
        state = land_lane.read_lane_state(lane)
        resumed = land_lane.resume_pr_landing(lane, args.remote, args.base, state)
        if resumed is not None:
            return finish_landing(resumed, main, args, record=False)
        pull_lane(lane)
        credited_head = land_lane.land_git_text(lane, "rev-parse", "HEAD")
        credit = read_branch_credit(lane)
        checks = static_checks(credit, credited_head, gate_checkout)
        test_source = land_lane.test_source_for(args.local_tests)
        landed = land_lane.land(lane, str(main), args.remote, args.base, check_pass=checks,
                                before_push=stop_if_paused, push_guard=hold_gate_lock, test_source=test_source,
                                on_pr_publish=lambda commit: merge_gate_state.record_merge(commit, args.base, main))
    except NothingToLandError as nothing:
        say(str(nothing))
        return EXIT_LANDED
    except land_lane.LandError as stop:
        return print_stop(stop, lane, main, args)
    return finish_landing(landed, main, args, record=not landed.pr)


def main(argv):
    if script_utils.help_requested(argv):
        print(__doc__)
        return EXIT_LANDED
    try:
        args = read_gate_arguments(argv)
    except SystemExit:
        print(__doc__, file=sys.stderr)
        return EXIT_USAGE
    lane = str(pathlib.Path(args.lane).expanduser().resolve())
    return land_with_checks(lane, args)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
