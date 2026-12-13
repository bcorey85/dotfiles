"""ci_run.py — whether a CI run that a caller names verifies the reviewed tree.

`run_verdict(repo, text, log)` gives a kind and a one-line reason: `RUN_VERIFIED` (reason "") when GitHub reports the
named run completed, successful and on the commit HEAD names, and the work tree equals HEAD apart from `log` and the
notes paths; `RUN_BEHIND_TREE` for a green run the tree moved past (another commit, or a changed work tree);
`RUN_UNVERIFIED` for everything else: a run that is red, unfinished, unnamed or unreadable, or a HEAD or work tree
that cannot be read.
`head_tree_run_state(repo)` and `head_tree_runs_reason(repo)` read the newest run of every workflow on HEAD or on a
commit that differs from the work tree only in notes paths.
`head_run_reason(repo, workflow)` finds the run itself: the newest push or workflow_dispatch run of the workflow on
HEAD, or with none there on a commit of the branch that differs from the work tree only in notes paths, through
`gh run list`, and returns "" when that run is green. All four are read-only: `gh run view` or `gh run list` calls in
the repo and git reads, no credential file, no token.
"""

import itertools
import json
import os
import pathlib
import re
import shutil
import sys
from typing import NamedTuple

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import full_check_receipt
import github_run
import reviewed_tree
import script_utils

GH_TIMEOUT_SECONDS = 30
RUN_FIELDS = ("status", "conclusion", "headSha")
GH_QUIET_ENVIRONMENT = {"GH_PROMPT_DISABLED": "1", "GH_NO_UPDATE_NOTIFIER": "1"}
# `run <digits>`, `/runs/<digits>`; the whole stripped text as digits is read apart.
RUN_ID_PATTERN = re.compile(r"(?:\brun\s+|/runs/)([0-9]+)(?![\w-])")
RUN_VERIFIED = "verified"
RUN_BEHIND_TREE = "behind_tree"
RUN_UNVERIFIED = "unverified"


class RunVerdict(NamedTuple):
    kind: str
    reason: str


def run_ids(text):
    """The distinct run ids that `text` names, in order of first appearance."""
    stripped = text.strip()
    if re.fullmatch(r"[0-9]+", stripped):
        return [stripped]

    found = RUN_ID_PATTERN.findall(text)
    return list(dict.fromkeys(found))


def gh_label(arguments):
    """`gh` and the words of the gh arguments before the first option, for a message: `gh run view 7`."""
    words = list(itertools.takewhile(lambda word: not word.startswith("--"), arguments))
    return " ".join(["gh", *words])


def read_gh_json(repo, arguments, timeout):
    """Run `gh <arguments>` in the repo with no prompt, no update notice and an empty stdin, and read its JSON.
    (the parsed value, "") or (None, why it could not be read); a JSON `null` also parses to None with no why, so a
    caller tells a failure by the why. A gh that runs past `timeout` seconds is killed with its process group."""
    label = gh_label(arguments)
    environment = {**os.environ, **GH_QUIET_ENVIRONMENT}
    try:
        finished = script_utils.run_process(["gh", *arguments], repo, stdin="", timeout=timeout, env=environment)
    except OSError as error:
        return None, f"gh could not start: {error}"

    if finished.code is None:
        return None, f"{label} ran past {round(timeout, 1):g} seconds"

    if finished.code != 0:
        detail = script_utils.one_line(finished.stderr.strip() or finished.stdout)
        return None, f"{label} exited {finished.code}: {detail}"

    try:
        return json.loads(finished.stdout), ""
    except ValueError as error:
        return None, f"{label} printed no JSON: {error}"


def read_run(repo, run_id):
    """(the run's fields as a dict, "") or (None, why it could not be read)."""
    arguments = ["run", "view", run_id, "--json", ",".join(RUN_FIELDS)]
    fields, why = read_gh_json(repo, arguments, GH_TIMEOUT_SECONDS)
    if why:
        return None, why

    if not isinstance(fields, dict) or not all(isinstance(fields.get(name), str) for name in RUN_FIELDS):
        return None, f"gh run view {run_id} printed no object with string {', '.join(RUN_FIELDS)}"

    return fields, ""


def _run_result_reason(run_id, fields):
    """One-line reason why a CI run's status or conclusion is not a green finish, or "" when it is."""
    if fields["status"] != "completed":
        return f"CI run {run_id} is {fields['status']}, not completed"
    if not fields["conclusion"]:
        return f"CI run {run_id} is completed with no conclusion"
    if fields["conclusion"] != "success":
        return f"CI run {run_id} concluded {fields['conclusion']}, not success"
    return ""


def _run_head_reason(run_id, fields, head):
    if fields["headSha"] != head:
        return f"CI run {run_id} ran on {fields['headSha']}, not on HEAD {head}"
    return ""


def run_verdict(repo, text, log):
    """Whether the CI run `text` names verifies the tree of `repo` now. RUN_BEHIND_TREE only for a green, completed run
    on another commit than HEAD or on a HEAD the work tree differs from; every other reason is RUN_UNVERIFIED."""
    ids = run_ids(text)
    if not ids:
        return RunVerdict(RUN_UNVERIFIED, "the text names no CI run id")

    if len(ids) > 1:
        return RunVerdict(RUN_UNVERIFIED, f"the text names more than one CI run id: {', '.join(ids)}")

    head = full_check_receipt.current_head(repo)
    if head is None:
        return RunVerdict(RUN_UNVERIFIED, "HEAD cannot be read")

    fields, why = read_run(repo, ids[0])
    if fields is None:
        return RunVerdict(RUN_UNVERIFIED, why)

    result_reason = _run_result_reason(ids[0], fields)
    if result_reason:
        return RunVerdict(RUN_UNVERIFIED, result_reason)

    head_reason = _run_head_reason(ids[0], fields, head)
    if head_reason:
        return RunVerdict(RUN_BEHIND_TREE, head_reason)

    return _work_tree_verdict(repo, head, ids[0], log)


def _work_tree_verdict(repo, head, run_id, log):
    """RUN_VERIFIED when the work tree equals HEAD apart from the log and the notes paths, else why not."""
    tree = full_check_receipt.notes_free_tree(repo, head, log)
    if tree is None:
        return RunVerdict(RUN_UNVERIFIED, "the work tree cannot be read")

    if tree != reviewed_tree.NO_CHANGE_FINGERPRINT:
        reason = f"the work tree differs from HEAD {head}, so CI run {run_id} did not run on it"
        return RunVerdict(RUN_BEHIND_TREE, reason)

    return RunVerdict(RUN_VERIFIED, "")


def _counted_workflow_runs(repo, workflow, selector):
    """(the counted `workflow` runs that `gh run list <selector>` gives, newest first, "") or (None, why they cannot
    be read)."""
    arguments = ["run", "list", "--workflow", workflow, *selector, "--json", github_run.RUN_FIELDS]
    runs, why = read_gh_json(repo, arguments, GH_TIMEOUT_SECONDS)
    if why:
        return None, why

    if not isinstance(runs, list):
        return None, f"gh run list printed no list of {workflow} runs"

    try:
        counted = github_run.counted_event_runs(runs)
        # Every later read of a run: a row without one of them is refused here, not raised there.
        for run in counted:
            _read = run["headSha"], run["status"], run["conclusion"]
        return counted, ""
    except (KeyError, TypeError) as error:
        return None, f"gh run list printed {workflow} runs that are not the expected JSON ({error!r})"


def _differs_only_in_notes(repo, sha):
    """True when the work tree equals the commit `sha` apart from the notes paths."""
    tree = full_check_receipt.notes_free_tree(repo, sha)
    return tree == reviewed_tree.NO_CHANGE_FINGERPRINT


def _notes_only_run_reason(repo, workflow, head):
    """ "" when the newest counted `workflow` run on the branch whose commit differs from the work tree only in notes
    paths is green, else why not. For a workflow with a push path filter, a push with no matching changes can leave
    HEAD without a run."""
    events = "/".join(github_run.COUNTED_EVENTS)
    no_run = (
        f"no {events} {workflow} run on HEAD {head} or on a commit of the branch that differs from the work "
        "tree only in notes paths"
    )
    branch = script_utils.current_branch(repo)
    if not branch:
        return no_run

    selector = ["--branch", branch, "--limit", str(github_run.RUN_LIMIT)]
    runs, why = _counted_workflow_runs(repo, workflow, selector)
    if runs is None:
        return why

    matches = {}
    for run in runs:
        if run["conclusion"] == github_run.SKIPPED:
            continue
        sha = run["headSha"]
        if sha not in matches:
            matches[sha] = _differs_only_in_notes(repo, sha)
        if matches[sha]:
            return _run_result_reason(str(run["databaseId"]), run)

    return no_run


def head_run_reason(repo, workflow):
    """ "" when the newest push or workflow_dispatch `workflow` run on the commit HEAD names is completed and successful
    and verifies the tree of `repo` now (`run_verdict`), else one line that says why not. When HEAD has no such run,
    the newest one on a commit of the branch that differs from the work tree only in notes paths stands for it. The
    run rule is github_run's: a pull_request run never counts and a newer failed run is not skipped for an older green
    one."""
    head = full_check_receipt.current_head(repo)
    if head is None:
        return "HEAD cannot be read"

    runs, why = _counted_workflow_runs(repo, workflow, ["--commit", head])
    if runs is None:
        return why

    on_head = github_run.counted_runs(runs, head)
    if not on_head:
        return _notes_only_run_reason(repo, workflow, head)

    newest = on_head[0]
    run_id = str(newest["databaseId"])
    result_reason = _run_result_reason(run_id, newest)
    if result_reason:
        return result_reason

    return _work_tree_verdict(repo, head, run_id, None).reason


def _github_run_result(run_row, passed):
    run_id_str = str(run_row["databaseId"])
    run_sha = run_row["headSha"]
    status = str(run_row.get("status") or "")
    conclusion = str(run_row.get("conclusion") or "")
    if passed:
        return {
            "valid": True,
            "passed": True,
            "source": "github",
            "runId": run_id_str,
            "status": status,
            "conclusion": conclusion,
            "reason": f"GitHub run {run_id_str} passed on {run_sha[:10]}",
        }
    state_label = conclusion or status or "unknown"
    return {
        "valid": False,
        "passed": False,
        "source": "github",
        "runId": run_id_str,
        "status": status,
        "conclusion": conclusion,
        "reason": f"GitHub run {run_id_str} is {state_label} on {run_sha[:10]}",
    }


def _matching_workflow_runs(repo, runs):
    sha_matches = {}
    newest_by_workflow = {}
    for run_row in runs:
        if not isinstance(run_row, dict):
            continue
        run_sha = run_row.get("headSha")
        run_id = run_row.get("databaseId")
        if not isinstance(run_sha, str) or not run_sha or run_id is None:
            continue
        if run_sha not in sha_matches:
            sha_matches[run_sha] = _differs_only_in_notes(repo, run_sha)
        if not sha_matches[run_sha] or str(run_row.get("conclusion") or "") == github_run.SKIPPED:
            continue
        workflow = run_row.get("workflowName") or run_row.get("name") or str(run_id)
        newest_by_workflow.setdefault(workflow, run_row)
    return list(newest_by_workflow.values())


def head_tree_run_state(repo):
    """GitHub Actions full-check state for `repo` when `gh` reports runs on HEAD or on a commit that differs from the
    current work tree only in notes paths; None when `gh` is absent, fails, or reports no matching run. Passes only
    when every workflow with an unskipped run on a matching commit succeeded."""
    if shutil.which("gh") is None:
        return None
    branch = script_utils.current_branch(repo)
    if not branch:
        return None
    runs, why = read_gh_json(
        repo,
        [
            "run",
            "list",
            "--branch",
            branch,
            "--limit",
            str(github_run.RUN_LIMIT),
            "--json",
            "databaseId,status,conclusion,headSha,name,workflowName",
        ],
        GH_TIMEOUT_SECONDS,
    )
    if why or not isinstance(runs, list):
        return None
    workflows = _matching_workflow_runs(repo, runs)
    if not workflows:
        return None
    failed = [
        row
        for row in workflows
        if row.get("status") == github_run.COMPLETED
        and row.get("conclusion") not in ("", github_run.SUCCESS)
        and row.get("conclusion") not in github_run.NO_VERDICT_CONCLUSIONS
    ]
    if failed:
        return _github_run_result(failed[0], passed=False)
    not_passed = [
        row
        for row in workflows
        if not (row.get("status") == github_run.COMPLETED and row.get("conclusion") == github_run.SUCCESS)
    ]
    if not_passed:
        return _github_run_result(not_passed[0], passed=False)
    return _github_run_result(workflows[0], passed=True)


def head_tree_runs_reason(repo):
    """ "" when every workflow with an unskipped GitHub run on a commit that matches the work tree passed, else one line
    that says why not. Fails closed: no gh, no run or an unreadable list is a reason."""
    state = head_tree_run_state(repo)
    if state is None:
        return "no GitHub run on this branch covers the work tree"
    if state["passed"]:
        return ""
    return state["reason"]
