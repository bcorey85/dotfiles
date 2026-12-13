"""The full-check receipt: the one record that a full check ran on a tree, written only by review/full_check.py and
read by every gate that asks whether it did. A gate never matches a command's text or a result line to decide that.

Store: append-only JSON lines at `git rev-parse --git-path full-check/receipts.jsonl`, so each work tree keeps its own.
Every row carries the `run_id` of one run and a `kind`:

  started   before the check starts: ts, head, comparison_tree (for eligible unittest runs), configured (the
            resolved check command), source (local, repo, discovered, null when none; overridden when the
            review loop ran its `--test` commands in place
            of a default check that hit a setup-fault or an environment gap, or was itself overridden), command (the
            command run), left_out (the Expected red steps it left out: [{"command", "until"}]).
  step      one per && step of the command run, written from the parsed command before it starts: index, step (its
            text), runs_tests, scope (its lib/check_scope.py scope).
  finished  ts, result (full_check's result string), exit (of the whole command), timed_out, ci (the repo leaves its
            full suite to CI, or a caller's CI gate stood: full_check.standing_gate), satisfied (the run met the full
            check this phase owes: the command exited 0, there was no command to run, or a caller's CI gate stood
            (`not run (CI gate: <run>)`, only when lib/ci_run.py finds that the run verifies the tree; else
            `...; not verified: <reason>` and unsatisfied), or a caller or the suites-on-GitHub setting turned the check
            off (`not run (skipped by the caller)`, `not run (skipped by the suites-on-GitHub setting)`); a runner
            summary that reports failures, or output that says a test command ran no test and shows no passed test,
            voids an exit 0),
            ci_gate (present, true, only on a run where a caller's CI gate stood: full_check.standing_gate),
            skipped (present, true, only on a run the caller or the setting turned off; the review loop
            (review_driver, review_core) alone accepts such a receipt, so every other reader treats it as not run:
            SKIPPED_PROBLEM), skipped_by (`setting` on a
            skipped run the suites-on-GitHub setting turned off, absent on a caller's skip: SETTING_SKIPPED_PROBLEM),
            tree (the tree fingerprint after the check and its rewrites: the `tree:` line full_check prints), head (the
            commit HEAD named then; the fingerprint does not cover it), log (the check's log file as an absolute path,
            left out of the fingerprint), notes_base (the commit or empty tree `notes_tree` is taken against),
            notes_tree (the same tree's fingerprint against notes_base with the log and the notes paths of
            lib/notes_paths.py left out; null when it cannot be taken).

A receipt is valid for the current tree when the latest started run has a finished row that is satisfied, none of its
test steps has scope "targeted" unless the started row's source is `overridden` or `local` (`repo` and `discovered`
stay refused), and the current tree, fingerprinted against its notes_base with the same log and the notes paths left
out, equals its notes_tree. That holds whatever HEAD names, so a commit or an edit of plans and docs alone keeps the
receipt, and any other change voids it. A row with no
notes_tree is valid only while HEAD still names the commit in its head and its tree equals the current tree's.
A later started run with no finished row (a killed run) leaves no older receipt valid.
"""

import datetime
import hashlib
import json
import pathlib
import sys
import uuid

import bash_ast
import check_output
import notes_paths
import reviewed_tree
import script_utils
import unittest_scope
from iso_time import parse_zoned_iso_timestamp

RECEIPTS_GIT_PATH = "full-check/receipts.jsonl"
TARGETED_EVIDENCE_GIT_PATH = "full-check/targeted-evidence.jsonl"
STARTED, STEP, FINISHED = "started", "step", "finished"
# The started row's source for a run whose command the review loop took from `--test` arguments after a setup-fault in
# the default check, or an environment gap in it, or an earlier overridden run: its test steps are targeted by design,
# so they do not void the receipt.
SOURCE_OVERRIDDEN = "overridden"
# The started row's source for a command from the user's own `Quality check (<repo>)` entry in CLAUDE.local.md. The
# user named it, so a targeted test step in it does not void the receipt; one from a repo CLAUDE.md line or from
# discovery does.
SOURCE_LOCAL = "local"
SCOPE_ACCEPTING_SOURCES = (SOURCE_OVERRIDDEN, SOURCE_LOCAL)
SKIPPED_PROBLEM = "the caller skipped the full check"
UNREADABLE_COMMAND_PROBLEM = (
    "the latest full check run's command text cannot be read as bash, so what it ran is unknown"
)
# The finished row's `skipped_by` for a run the suites-on-GitHub setting turned off, and the reader's text for it.
SKIPPED_BY_SETTING = "setting"
SETTING_SKIPPED_PROBLEM = "the suites-on-GitHub setting skipped the full check"
# The finished row's result when the repo leaves its full suite to CI and the check ran nothing.
NOT_RUN_CI = "not run (CI)"


def receipts_path(repo):
    """The receipts file of the work tree that holds `repo`, or None outside a git work tree."""
    return script_utils.git_path(repo, RECEIPTS_GIT_PATH)


def current_tree(repo, log=None):
    """The fingerprint (lib/reviewed_tree.py) of the work tree that holds `repo` now, `log` left out, or None when it
    cannot be taken."""
    try:
        return reviewed_tree.work_tree_fingerprint(repo, log)
    except (reviewed_tree.TreeFingerprintError, OSError):
        return None


def notes_free_tree(repo, base, log=None):
    """The fingerprint of the work tree that holds `repo` now against `base`, with `log` and the notes paths left out,
    or None when it cannot be taken. A bad committed notes list leaves only docs/ out, which voids more, never less."""
    top = script_utils.repo_root(repo)
    if top is None or not base:
        return None

    entries, _errors = notes_paths.committed_notes_list(top, timeout=reviewed_tree.GIT_TIMEOUT_SECONDS)
    try:
        return reviewed_tree.work_tree_fingerprint(repo, log, base=base, notes_entries=entries)
    except (reviewed_tree.TreeFingerprintError, OSError):
        return None


def notes_base(repo):
    """The base `notes_free_tree` is taken against at finish time: HEAD's commit, or the empty tree before the first
    commit; None when it cannot be read."""
    top = script_utils.repo_root(repo)
    if top is None:
        return None

    found = reviewed_tree.fingerprint_base(top)
    return found[1] if found else None


def current_head(repo):
    """The commit HEAD names in the work tree that holds `repo` ("unborn" before the first commit), or None when it
    cannot be read."""
    top = script_utils.repo_root(repo)
    if top is None:
        return None

    found = reviewed_tree.fingerprint_base(top)
    return found[0] if found else None


def append(repo, row):
    """Append one row to the repo's receipts file in a single write. A repo outside git keeps no receipts."""
    path = receipts_path(repo)
    if path is None:
        return
    stamp = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    script_utils.append_jsonl(path, {"ts": stamp, **row})


def write_started_row(repo, configured, command, left_out=(), source=None, *, comparison_tree=None):
    """Write the started row, before the check process starts. Returns the run id. `source` says where `configured`
    came from: `local`, `repo` or `discovered`; None when there is none."""
    run_id = uuid.uuid4().hex
    append(
        repo,
        {
            "kind": STARTED,
            "run_id": run_id,
            "configured": configured,
            "command": command,
            "source": source,
            "left_out": [{"command": entry["command"], "until": entry["until"]} for entry in left_out],
            "head": current_head(repo),
            "comparison_tree": comparison_tree,
        },
    )
    return run_id


def write_step_row(repo, run_id, index, step, runs_tests, scope):
    """Write the row of one && step of the command about to run. `scope` is the step's lib/check_scope.py scope."""
    append(
        repo, {"kind": STEP, "run_id": run_id, "index": index, "step": step, "runs_tests": runs_tests, "scope": scope}
    )


def write_finished_row(
    repo,
    run_id,
    result,
    exit_code,
    timed_out,
    ci,
    satisfied,
    tree,
    log,
    skipped=False,
    skipped_by="",
    ci_gate=False,
    failure_signature=None,
    base_failure=None,
):
    """Write the finished row. `tree` is the fingerprint of the work tree after the check and its rewrites; `head` is
    the commit HEAD names when the row is written, which the fingerprint does not cover; `skipped` marks a run the
    caller or the setting turned off and `skipped_by` is `setting` for the latter; `notes_tree` is the same tree
    against `notes_base` with the notes paths left out, which a later commit of notes alone leaves as it is."""
    log_file = str(pathlib.Path(log).resolve()) if log else ""
    base = notes_base(repo)
    notes_tree = notes_free_tree(repo, base, log_file) if tree else None
    row = {
        "kind": FINISHED,
        "run_id": run_id,
        "result": result,
        "exit": exit_code,
        "timed_out": timed_out,
        "ci": ci,
        "satisfied": satisfied,
        "tree": tree,
        "head": current_head(repo),
        "log": log_file,
        "notes_base": base,
        "notes_tree": notes_tree,
    }
    if skipped:
        row["skipped"] = True
    if skipped_by:
        row["skipped_by"] = skipped_by
    if ci_gate:
        row["ci_gate"] = True
    if failure_signature:
        row["failure_signature"] = failure_signature
    if base_failure:
        row["base_failure"] = base_failure
    append(repo, row)


def comparison_ancestor(repo, base):
    if not base:
        return None
    sha = script_utils.git_output(repo, "rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}")
    return sha if sha and script_utils.is_ancestor(repo, sha, "HEAD") else None


def evidence_runs(path):
    """Read started and finished pairs without silently skipping torn or conflicting evidence."""
    runs = {}
    if not path.exists():
        return runs
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            run_id = row["run_id"]
            kind = row["kind"]
            if not isinstance(run_id, str) or not run_id:
                raise ValueError(f"missing run ID in {path}")
            if kind == STARTED and run_id not in runs:
                runs[run_id] = (row, None)
            elif kind == FINISHED and run_id in runs and runs[run_id][1] is None:
                runs[run_id] = (runs[run_id][0], row)
            elif kind != STEP or run_id not in runs:
                raise ValueError(f"unexpected {kind!r} row for run {run_id!r} in {path}")
    return runs


def base_store_paths(repo):
    local = receipts_path(repo)
    main = script_utils.main_checkout_dir(repo)
    if local is None or main is None:
        return set()
    if main.is_bare:
        return {local}
    main_path = receipts_path(main.folder)
    return {local, main_path} if main_path else set()


def may_be_base_run(started, finished, sha):
    """A known dirty checkout is not a clean base run. Unknown or unfinished attempts can supersede evidence."""
    clean = reviewed_tree.NO_CHANGE_FINGERPRINT
    if finished and finished.get("head") == sha and finished.get("tree") == clean:
        return True
    head = started.get("head") or (finished or {}).get("head")
    tree = started.get("comparison_tree")
    return head in (None, sha) and tree in (None, clean)


def newest_base_run(repo, sha):
    candidates = []
    run_ids = set()
    for path in base_store_paths(repo):
        runs = evidence_runs(path)
        if run_ids.intersection(runs):
            return None
        run_ids.update(runs)
        previous = None
        for started, finished in runs.values():
            if not may_be_base_run(started, finished, sha):
                continue
            stamp = parse_zoned_iso_timestamp(started["ts"])
            if previous is not None and stamp < previous:
                return None
            previous = stamp
            candidates.append((stamp, started, finished))
    candidates.sort(key=lambda run: run[0], reverse=True)
    if not candidates or (len(candidates) > 1 and candidates[0][0] == candidates[1][0]):
        return None
    stamp, started, finished = candidates[0]
    if finished is None:
        return None
    finished_at = parse_zoned_iso_timestamp(finished["ts"])
    if finished_at < stamp or any(finishes_at_or_after(run[2], finished_at) for run in candidates[1:]):
        return None
    return started, finished


def finishes_at_or_after(finished, cutoff):
    return finished is not None and parse_zoned_iso_timestamp(finished["ts"]) >= cutoff


def signed_failure(started, finished):
    """The signature of a supported failed run on a stable tree; legacy receipts do not attest to this."""
    command = started.get("command")
    if not isinstance(command, str) or not check_output.UNITTEST_COMMAND.fullmatch(command):
        return None
    if command != started.get("configured") or started.get("left_out") or started.get("source") == SOURCE_OVERRIDDEN:
        return None
    if not finished.get("tree") or started.get("comparison_tree") != finished["tree"]:
        return None
    if not started.get("head") or started["head"] != finished.get("head"):
        return None
    if finished.get("exit") != 1 or any(finished.get(key) is not False for key in ("ci", "timed_out", "satisfied")):
        return None
    if finished.get("ci_gate") or finished.get("skipped"):
        return None
    signature = finished.get("failure_signature")
    return signature if isinstance(signature, str) and signature else None


def matching_base_run(repo, base, command, signature):
    """Use the newest clean matching receipt on this ancestor only when the diff is outside unittest's scope."""
    sha = comparison_ancestor(repo, base)
    if not sha or not signature or not unittest_scope.outside_dependencies(repo, sha):
        return None
    try:
        run = newest_base_run(repo, sha)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"full check: cannot read base evidence for {sha}: {error}", file=sys.stderr)
        return None
    if not run:
        return None
    started, finished = run
    if finished.get("head") != sha or finished.get("tree") != reviewed_tree.NO_CHANGE_FINGERPRINT:
        return None
    if started.get("command") != command or signed_failure(started, finished) != signature:
        return None
    return {"commit": sha, "run_id": started["run_id"]}


def confirmed_base_failure(repo, base):
    """Revalidate the same clean base run before granting review credit, never a passing suite receipt."""
    started, rows = latest_run(repo)
    finished = finished_row(rows)
    if not started or not finished or not finished.get("base_failure"):
        return False
    signature = signed_failure(started, finished)
    if not signature:
        return False
    match = matching_base_run(repo, base, started["command"], signature)
    if match != finished["base_failure"] or finished["head"] != current_head(repo):
        return False
    return finished["tree"] == current_tree(repo, finished.get("log")) and started["run_id"] == latest_run_id(repo)


def latest_run(repo):
    """(started row, the rest of that run's rows) of the latest started run, or (None, [])."""
    path = receipts_path(repo)
    rows = script_utils.read_jsonl(path) if path else []
    starts = [index for index, row in enumerate(rows) if row.get("kind") == STARTED]
    if not starts:
        return None, []

    started = rows[starts[-1]]
    return started, [row for row in rows[starts[-1] + 1 :] if row.get("run_id") == started.get("run_id")]


def latest_run_id(repo):
    """The run id of the latest started run, or None."""
    started, _rows = latest_run(repo)
    return started.get("run_id") if started else None


def rows_of_run_since(repo, run_id_before):
    """The rows after the started row of the latest run, or None when no run started after `run_id_before`."""
    started, rows = latest_run(repo)
    if started is None or started.get("run_id") == run_id_before:
        return None
    return rows


def finished_row(rows):
    """The finished row among one run's rows, or None when the run never finished."""
    return next((row for row in reversed(rows) if row.get("kind") == FINISHED), None)


def run_tested_tree(repo, run_id_before):
    """Whether the full check run started after `run_id_before` finished satisfied, not skipped, with a step that runs
    tests; None when no run started since (the check is not full_check.py)."""
    rows = rows_of_run_since(repo, run_id_before)
    if rows is None:
        return None
    finished = finished_row(rows)
    if finished is None or finished.get("skipped") or not finished.get("satisfied"):
        return False
    return any(row.get("kind") == STEP and row.get("runs_tests") for row in rows)


def targeted_evidence_rows(repo):
    path = script_utils.git_path(repo, TARGETED_EVIDENCE_GIT_PATH)
    return script_utils.read_jsonl(path) if path else []


def latest_targeted_evidence(repo):
    rows = targeted_evidence_rows(repo)
    return rows[-1] if rows else {}


def start_targeted_evidence(repo, base, plan, phase):
    """Invalidate prior targeted evidence before a new attempt can fail or be interrupted."""
    path = script_utils.git_path(repo, TARGETED_EVIDENCE_GIT_PATH)
    run_id = uuid.uuid4().hex
    if path:
        script_utils.append_jsonl(
            path,
            {
                "run_id": run_id,
                "base": base,
                "phase": phase,
                "plan": targeted_plan_path(repo, plan),
                "at": datetime.datetime.now(datetime.timezone.utc).timestamp(),
            },
        )
    return run_id


def targeted_plan_path(repo, plan):
    return str((pathlib.Path(repo) / plan).resolve()) if plan else None


def plan_digest(plan):
    if not plan:
        return None
    try:
        return hashlib.sha256(pathlib.Path(plan).read_bytes()).hexdigest()
    except OSError:
        return None


def write_targeted_evidence(repo, run_id, log, tree, base, plan, phase, tested):
    """Record completed targeted verification separately from full-check receipts."""
    log = str(pathlib.Path(log).resolve())
    path = script_utils.git_path(repo, TARGETED_EVIDENCE_GIT_PATH)
    if path and tree:
        note_tree = notes_free_tree(repo, base, log)
        script_utils.append_jsonl(
            path,
            {
                "run_id": run_id,
                "tree": tree,
                "log": log,
                "tested": tested,
                "head": current_head(repo),
                "base": base,
                "plan": targeted_plan_path(repo, plan),
                "phase": phase,
                "plan_digest": plan_digest(targeted_plan_path(repo, plan)),
                "notes_tree": note_tree,
                "at": datetime.datetime.now(datetime.timezone.utc).timestamp(),
            },
        )


def targeted_tested_tree(repo, run_id_before):
    row = latest_targeted_evidence(repo)
    return bool(
        row.get("tested")
        and row.get("tree")
        and row["run_id"] != run_id_before
        and row.get("head") == current_head(repo)
        and row["tree"] == current_tree(repo, row["log"])
    )


def targeted_check_covers_tree(repo, base):
    """Whether the latest targeted check against `base` finished on the work tree and HEAD as they stand now."""
    row = latest_targeted_evidence(repo)
    if not row.get("tree") or row.get("base") != base:
        return False
    if row.get("head") != current_head(repo) or not row.get("notes_tree"):
        return False
    return row["notes_tree"] == notes_free_tree(repo, base, row["log"])


def check_run_ids(repo):
    """Capture both evidence streams before a review check runs."""
    return latest_run_id(repo), latest_targeted_evidence(repo).get("run_id")


def review_test_evidence(repo, before, scoped):
    """Whether the check gives enough test evidence to keep a fix after stray-file cleanup."""
    full_before, scoped_before = before
    tested = run_tested_tree(repo, full_before)
    if not scoped:
        return tested is not False
    return targeted_tested_tree(repo, scoped_before) if tested is None else tested


def current_phase_evidence(repo, plan, phase, base, started=0):
    """Find the latest check evidence only if it covers the current phase tree."""
    row = latest_phase_attempt(repo, plan, phase, base, started)
    if (
        row
        and row.get("plan_digest")
        and row["plan_digest"] == plan_digest(plan)
        and row.get("notes_tree")
        and row["notes_tree"] == notes_free_tree(repo, base, row["log"])
    ):
        return row
    return None


def record_phase_completion(repo, plan, phase, base):
    """Bind a clean phase-review decision to its exact targeted-check attempt, not to branch credit."""
    row = current_phase_evidence(repo, (pathlib.Path(repo) / plan).resolve(), phase, base)
    path = script_utils.git_path(repo, "code-phase/targeted-review.json")
    if not row or not path:
        return False
    script_utils.write_json_atomically(path, {"run_id": row["run_id"]})
    return True


def phase_review_completed(repo, plan, phase, base, started):
    row = current_phase_evidence(repo, plan, phase, base, started)
    path = script_utils.git_path(repo, "code-phase/targeted-review.json")
    return bool(row and path and script_utils.read_json_object(path).get("run_id") == row["run_id"])


def latest_phase_attempt(repo, plan, phase, base, started):
    return next(
        (
            row
            for row in reversed(targeted_evidence_rows(repo))
            if row.get("plan") == str(plan)
            and row.get("phase") == phase
            and row.get("base") == base
            and isinstance(row.get("at"), (int, float))
            and row["at"] >= started
        ),
        None,
    )


def phase_check_attempted(repo, plan, phase, base, started):
    return latest_phase_attempt(repo, plan, phase, base, started) is not None


def command_is_readable(started):
    """False when the started row names a command text that cannot be read as bash: its exit and summary then say
    nothing about what ran. A row with no command text is left to the other checks."""
    command = started.get("command")
    if not isinstance(command, str):
        return True
    return bash_ast.read_command(command).readable


def latest_receipt(repo, accepts_skipped=False):
    """(why no receipt is valid for the work tree of `repo` as it stands, or None when one is; the finished row of the
    latest run, or None when it never finished). Reads the receipts file once. A run the caller or the setting skipped
    is valid only with `accepts_skipped`; else SKIPPED_PROBLEM, or SETTING_SKIPPED_PROBLEM for the setting's."""
    started, rows = latest_run(repo)
    if started is None:
        return "no full check has run in this work tree", None

    finished = finished_row(rows)
    if finished is None:
        return "the latest full check run never finished (it was killed or is still running)", None
    if finished.get("skipped") and not accepts_skipped:
        by_setting = finished.get("skipped_by") == SKIPPED_BY_SETTING
        return (SETTING_SKIPPED_PROBLEM if by_setting else SKIPPED_PROBLEM), finished
    if not finished.get("satisfied"):
        return f"the latest full check run did not verify the tree: {finished.get('result')}", finished
    if not command_is_readable(started):
        return UNREADABLE_COMMAND_PROBLEM, finished

    # A targeted test step is refused unless the started row's source is in SCOPE_ACCEPTING_SOURCES. A step whose
    # scope cannot be read (a make call with a NAME=value argument) or that was scored none (cargo test, go test ./...,
    # unittest discover) is let through.
    scoped = next(
        (row for row in rows if row.get("kind") == STEP and row.get("runs_tests") and row.get("scope") == "targeted"),
        None,
    )
    if scoped is not None and started.get("source") not in SCOPE_ACCEPTING_SOURCES:
        return f"the latest full check run was scoped: `{scoped.get('step')}`", finished

    ran_on = finished.get("tree")
    if not ran_on:
        return "the latest full check run recorded no tree fingerprint", finished
    return tree_change_problem(repo, finished), finished


def tree_change_problem(repo, finished):
    """Why the work tree of `repo` is no longer the tree the `finished` run checked, or None when it still is."""
    log = finished.get("log")
    notes_tree = finished.get("notes_tree")
    if notes_tree and notes_free_tree(repo, finished.get("notes_base"), log) == notes_tree:
        return None

    head_moved = finished.get("head") != current_head(repo)
    if head_moved:
        return "HEAD moved after the latest full check run"
    if notes_tree or finished.get("tree") != current_tree(repo, log):
        return "the work tree changed after the latest full check run"
    return None


def defers_to_ci(finished):
    """True when the finished row of a run (None for a run that never finished) left the full check to CI."""
    return finished is not None and finished.get("result") == NOT_RUN_CI


def receipt_problem(repo, accepts_skipped=False):
    """Why no receipt is valid for the work tree of `repo` as it stands, or None when one is."""
    problem, _finished = latest_receipt(repo, accepts_skipped)
    return problem
