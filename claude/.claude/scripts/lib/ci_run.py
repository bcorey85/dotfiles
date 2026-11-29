"""ci_run.py — whether a CI run that a caller names verifies the reviewed tree.

`unverified_reason(repo, text, log)` returns "" when GitHub reports the named run completed, successful and on the
commit HEAD names, and the work tree equals HEAD apart from `log` and the notes paths. Otherwise it returns a one-line
reason. It is read-only: one `gh run view` call in the repo and git reads, no credential file, no token.
"""
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import full_check_receipt
import reviewed_tree
import script_utils

GH_TIMEOUT_SECONDS = 30
RUN_FIELDS = ("status", "conclusion", "headSha")
# `run <digits>`, `/runs/<digits>`; the whole stripped text as digits is read apart.
RUN_ID_PATTERN = re.compile(r"(?:\brun\s+|/runs/)([0-9]+)(?![\w-])")


def run_ids(text):
    """The distinct run ids that `text` names, in order of first appearance."""
    stripped = text.strip()
    if re.fullmatch(r"[0-9]+", stripped):
        return [stripped]

    found = RUN_ID_PATTERN.findall(text)
    return list(dict.fromkeys(found))


def read_run(repo, run_id):
    """(the run's fields as a dict, "") or (None, why it could not be read)."""
    command = ["gh", "run", "view", run_id, "--json", ",".join(RUN_FIELDS)]
    try:
        finished = script_utils.run_process(command, repo, timeout=GH_TIMEOUT_SECONDS)
    except OSError as error:
        return None, f"gh could not start: {error}"

    if finished.code is None:
        return None, f"gh run view {run_id} ran past {GH_TIMEOUT_SECONDS} seconds"

    if finished.code != 0:
        detail = script_utils.one_line(finished.stderr.strip() or finished.stdout)
        return None, f"gh run view {run_id} exited {finished.code}: {detail}"

    try:
        fields = json.loads(finished.stdout)
    except ValueError as error:
        return None, f"gh run view {run_id} printed no JSON: {error}"

    if not isinstance(fields, dict) or not all(isinstance(fields.get(name), str) for name in RUN_FIELDS):
        return None, f"gh run view {run_id} printed no object with string {', '.join(RUN_FIELDS)}"

    return fields, ""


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

    if fields["status"] != "completed":
        return f"CI run {ids[0]} is {fields['status']}, not completed"

    if not fields["conclusion"]:
        return f"CI run {ids[0]} is completed with no conclusion"

    if fields["conclusion"] != "success":
        return f"CI run {ids[0]} concluded {fields['conclusion']}, not success"

    if fields["headSha"] != head:
        return f"CI run {ids[0]} ran on {fields['headSha']}, not on HEAD {head}"

    tree = full_check_receipt.notes_free_tree(repo, head, log)
    if tree is None:
        return "the work tree cannot be read"

    if tree != reviewed_tree.NO_CHANGE_FINGERPRINT:
        return f"the work tree differs from HEAD {head}, so CI run {ids[0]} did not run on it"

    return ""
