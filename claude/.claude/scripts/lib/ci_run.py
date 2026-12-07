"""ci_run.py — whether a CI run that a caller names verifies the reviewed tree.

`unverified_reason(repo, text, log)` returns "" when GitHub reports the named run completed, successful and on the
commit HEAD names, and the work tree equals HEAD apart from `log` and the notes paths. Otherwise it returns a one-line
reason.
`head_run_reason(repo, workflow)` finds the run itself: the newest push or workflow_dispatch run of the workflow on
HEAD, through `gh run list`, and returns "" when that run is green. Both are read-only: one `gh run view` or
`gh run list` call in the repo and git reads, no credential file, no token.
"""
import itertools
import json
import os
import pathlib
import re
import sys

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


def _run_fields_reason(run_id, fields, head):
    """One-line reason why a CI run's status, conclusion or headSha does not verify `head`, or "" when it does."""
    if fields["status"] != "completed":
        return f"CI run {run_id} is {fields['status']}, not completed"
    if not fields["conclusion"]:
        return f"CI run {run_id} is completed with no conclusion"
    if fields["conclusion"] != "success":
        return f"CI run {run_id} concluded {fields['conclusion']}, not success"
    if fields["headSha"] != head:
        return f"CI run {run_id} ran on {fields['headSha']}, not on HEAD {head}"
    return ""


def unverified_reason(repo, text, log):
    """"" when the CI run `text` names verifies the tree of `repo` now, else one line that says why not."""
    ids = run_ids(text)
    if not ids:
        return "the text names no CI run id"

    if len(ids) > 1:
        return f"the text names more than one CI run id: {', '.join(ids)}"

    head = full_check_receipt.current_head(repo)
    if head is None:
        return "HEAD cannot be read"

    fields, why = read_run(repo, ids[0])
    if fields is None:
        return why

    fields_reason = _run_fields_reason(ids[0], fields, head)
    if fields_reason:
        return fields_reason

    return _work_tree_reason(repo, head, ids[0], log)


def _work_tree_reason(repo, head, run_id, log):
    """"" when the work tree equals HEAD apart from the log and the notes paths, else one line that says why not."""
    tree = full_check_receipt.notes_free_tree(repo, head, log)
    if tree is None:
        return "the work tree cannot be read"

    if tree != reviewed_tree.NO_CHANGE_FINGERPRINT:
        return f"the work tree differs from HEAD {head}, so CI run {run_id} did not run on it"

    return ""


def head_run_reason(repo, workflow):
    """"" when the newest push or workflow_dispatch `workflow` run on the commit HEAD names is completed and successful
    and verifies the tree of `repo` now (`unverified_reason`), else one line that says why not. The run rule is
    github_run's: a pull_request run never counts and a newer failed run is not skipped for an older green one."""
    head = full_check_receipt.current_head(repo)
    if head is None:
        return "HEAD cannot be read"

    arguments = ["run", "list", "--workflow", workflow, "--commit", head, "--json", github_run.RUN_FIELDS]
    runs, why = read_gh_json(repo, arguments, GH_TIMEOUT_SECONDS)
    if why:
        return why

    if not isinstance(runs, list):
        return f"gh run list printed no list of {workflow} runs"

    try:
        counted = github_run.counted_runs(runs, head)
    except (KeyError, TypeError) as error:
        return f"gh run list printed {workflow} runs that are not the expected JSON ({error!r})"

    if not counted:
        return f"no {'/'.join(github_run.COUNTED_EVENTS)} {workflow} run on HEAD {head}"

    newest = counted[0]
    run_id = newest["databaseId"]
    fields_reason = _run_fields_reason(str(run_id), newest, head)
    if fields_reason:
        return fields_reason

    return _work_tree_reason(repo, head, str(run_id), None)
