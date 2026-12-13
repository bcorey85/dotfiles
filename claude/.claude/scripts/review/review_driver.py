#!/usr/bin/env python3
"""Headless review loop over review_core.py for Claude Code, Antigravity and Pi; harness_call.py makes each call.

This shell holds zero loop state of its own; review_core.py owns all state transitions, guards, and round budgets.
"""

import argparse
import concurrent.futures
import json
import os
import pathlib
import shlex
import subprocess
import sys
import tempfile

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent / folder)
                for folder in (".", "../lib", "../code", "../tools")]
import code_wait
import coder_report
import format_files
import full_check
import full_check_receipt
import harness_call
import loop_credit
import merge_free_base
import notes_paths
import plan_format
import review_core
import review_credit
import review_loop_plan
import review_row_vocab
import script_utils
import session_registry
import stray_guard
import verifier_rows
import worktree_snapshot
from harness_call import invoke_harness


class LaunchError(ValueError):
    """A launch flag (--base, --plan) that cannot be resolved against the repo."""

HERE = os.path.dirname(os.path.abspath(__file__))
CORE = os.path.join(HERE, "review_core.py")
FULL_CHECK = os.path.join(HERE, "full_check.py")
FULL_CHECK_LOG_NAME = "review-full-check.log"
DEFAULT_AGENTS_DIR = str(pathlib.Path(__file__).resolve().parents[2] / "agents")
CREDITED_REASONS = loop_credit.CREDITED_REASONS
CREDIT_RECORDED = loop_credit.CREDIT_RECORDED

RULINGS_SCHEMA = {
    "type": "object",
    "required": ["rulings"],
    "additionalProperties": False,
    "properties": {
        "rulings": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["id", "ruling", "reason"],
                "additionalProperties": False,
                "properties": {
                    "id": {"type": "string", "minLength": 1},
                    "ruling": {"type": "string", "enum": [*review_core.VALID_RULINGS, "user"]},
                    "reason": {"type": "string", "minLength": 1},
                },
            },
        }
    },
}


def run_core(*args):
    proc = subprocess.run([sys.executable, CORE, *args], capture_output=True, text=True)
    if proc.returncode != 0 and not proc.stdout.strip():
        raise RuntimeError(f"review_core.py {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.returncode, json.loads(proc.stdout)


def skipped_fixes(report, fixes):
    """Finding id -> the coder's reason, for each finding its report marks SKIPPED and is not covered by another."""
    skips = coder_report.skipped_findings(report, len(fixes))
    return {fixes[number - 1]["id"]: line for number, line in skips.items()}


def format_review_files(repo, state_path):
    """Run the repo's configured formatters on the files changed since the review base, so the check sees the tree
    already formatted, as the old loop did before each check."""
    with open(state_path, encoding="utf-8") as state_file:
        state = json.load(state_file)
    paths = script_utils.changed_files(repo, state["base_commit"])
    format_files.run_formatters(
        repo, paths, include_python=True, configured_only=True, check_command=state.get("check_cmd") or ""
    )


def exit_if_checkout_held(repo):
    """Stops the run, touching nothing, when another live session holds the checkout: its edits would join the
    scope, and a fix pass or a put-back would revert them."""
    session_id = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    holder_refusal = session_registry.checkout_holder_refusal(repo, session_id, "review_driver")
    if holder_refusal is not None:
        sys.exit(holder_refusal)


def run_fix_step(harness, repo, action, opts, tmpdir, state_path):
    """One fix pass: on the round's fix findings, or on a fix_checks action on the failing check's output."""
    agents_dir = opts.get("agents_dir")
    fixes = action.get("fixes", [])
    check = action.get("check") or {}
    finding_texts = [review_loop_plan.finding_text(finding) for finding in fixes] or [
        f"The check command fails. Fix the cause. Its whole output, with the failing files, is in "
        f"{check.get('log')}.\nThe end of its output:\n{check.get('tail')}"]
    list_dir = os.path.join(tmpdir, f"{action['action']}-round-{action['round']}")
    os.makedirs(list_dir, exist_ok=True)
    prompt = review_loop_plan.fix_prompt(repo, finding_texts, action, list_dir, agents_dir=agents_dir)
    exit_if_checkout_held(repo)
    report = invoke_harness(
        harness,
        repo,
        prompt,
        model=model_for_role("coder", opts),
        effort=opts.get("effort"),
        tools=harness_call.load_role_tools(agents_dir, "coder"),
        skip_permissions=opts.get("skip_permissions", False),
        system_append=harness_call.preloaded_skills(agents_dir, "coder"),
    )
    exit_if_checkout_held(repo)
    report_text = report if isinstance(report, str) else json.dumps(report)
    skips_file = os.path.join(list_dir, "skipped.json")
    script_utils.write_text_atomically(skips_file, json.dumps({"skipped": skipped_fixes(report_text, fixes)}))
    format_review_files(repo, state_path)
    _, ver = run_core("verify", "--state", state_path, "--skipped", skips_file)
    return ver["next"]


def model_for_role(role, opts):
    if opts.get("model"):
        return opts["model"]
    if role == "coder" and opts.get("fix_model"):
        return opts["fix_model"]
    if role != "coder" and opts.get("review_model"):
        return opts["review_model"]
    role_text = harness_call.read_role_file(opts.get("agents_dir"), role)
    return script_utils.frontmatter_value(role_text, "model")


def reviewer_findings(harness, repo, role, action, schema_json, opts):
    """Retry once if finding-payload validation raises ValueError."""
    prompt = review_loop_plan.role_review_prompt(role, action, repo, agents_dir=opts.get("agents_dir"))
    agent = review_loop_plan.base_role(role)
    for _attempt in range(2):
        reply = invoke_harness(
            harness,
            repo,
            prompt,
            schema_json=schema_json,
            model=model_for_role(agent, opts),
            effort=opts["effort"],
            tools=harness_call.load_role_tools(opts.get("agents_dir"), agent),
            skip_permissions=opts["skip_permissions"],
            read_only=True,
            system_append=harness_call.preloaded_skills(opts.get("agents_dir"), agent),
        )
        try:
            return review_core.validate_finding_payload(reply, reviewer=role)
        except ValueError as error:
            if isinstance(reply, dict) and isinstance(reply.get("findings"), list):
                prompt += (f"\n\nRejected findings: {json.dumps(reply['findings'])}\n"
                           f"Correct the previous findings response: {error}. "
                           "Keep valid findings and return the complete findings list.")
    raise RuntimeError(f"{role} returned two invalid replies; round {action['round']} not recorded")


def run_review_step(harness, repo, action, schema_json, opts, tmpdir, state_path):
    roles = action["reviewers"]
    if harness == "pi":
        patch = pathlib.Path(tmpdir) / f"round-{action['round']}.diff"
        with patch.open("wb") as output:
            subprocess.run(["git", "diff", "--no-ext-diff", "--no-textconv", action["base_commit"], "--"],
                           cwd=repo, check=True, stdout=output)
        action = {**action, "tracked_diff": str(patch.resolve())}
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(len(roles), 1)) as pool:
        futures = [pool.submit(reviewer_findings, harness, repo, role, action, schema_json, opts) for role in roles]
        results = [future.result() for future in futures]
    combined = []
    for findings in results:
        combined.extend(findings)
    findings_file = os.path.join(tmpdir, f"round-{action['round']}.json")
    script_utils.write_text_atomically(findings_file, json.dumps({"findings": combined}))
    format_review_files(repo, state_path)
    _, rec = run_core("record", "--state", state_path, "--in", findings_file)
    return rec["next"]


def valid_rulings(reply):
    if not isinstance(reply, dict) or reply.keys() != RULINGS_SCHEMA["properties"].keys():
        return False
    if not isinstance(reply["rulings"], list):
        return False
    fields = RULINGS_SCHEMA["properties"]["rulings"]["items"]["properties"]
    for ruling in reply["rulings"]:
        if not isinstance(ruling, dict) or ruling.keys() != fields.keys():
            return False
        if not all(isinstance(value, str) and value for value in ruling.values()):
            return False
        if ruling["ruling"] not in fields["ruling"]["enum"]:
            return False
    return True


def run_rule_asks_step(harness, repo, action, opts, state_path, user_asks):
    """Rules each ask not yet handed to the user; an ask on a protected file and each id the ruler hands to the user go
    to `user_asks`."""
    protected = harness_call.HARNESS_PROTECTED_FILES.get(harness, ())
    for ask in action["asks"]:
        if review_core.is_protected_file(ask["file"], protected):
            user_asks.add(ask["id"])
    asks = [ask for ask in action["asks"] if ask["id"] not in user_asks]
    if not asks:
        return action
    schema_json = json.dumps(RULINGS_SCHEMA, separators=(",", ":"))
    reply = invoke_harness(
        harness,
        repo,
        review_loop_plan.rule_asks_prompt(asks, notes=action.get("notes")),
        schema_json=schema_json,
        model=model_for_role("coder", opts),
        effort=opts["effort"],
        tools="Read,Glob,Grep",
        skip_permissions=opts["skip_permissions"],
        read_only=True,
    )
    if not valid_rulings(reply):
        user_asks.update(ask["id"] for ask in asks)
        return action
    by_id = {r["id"]: r for r in reply["rulings"]}
    last_next = action
    for ask in asks:
        ruling = by_id.get(ask["id"])
        if not ruling or ruling.get("ruling") not in review_core.VALID_RULINGS:
            user_asks.add(ask["id"])
            continue
        verdict = ruling["ruling"]
        reason = ruling["reason"]
        _, res = run_core(
            "rule", "--state", state_path, "--id", ask["id"], "--ruling", verdict, "--reason", reason,
            "--ruled-by", review_core.RULED_BY_SESSION,
        )
        last_next = res["next"]
    return last_next


def refuse_unscoped_check(repo, check_cmd, scope, state_path, resume):
    if not scope:
        return
    saved = review_core.load_state(state_path) if resume and os.path.isfile(state_path) else {}
    command = check_cmd or saved.get("check_cmd")
    if command and not full_check.is_builtin_targeted_check(command):
        sys.exit("review_driver: scoped reviews need a targeted check; use --full-check for targeted routing")


def start_action(
    harness, repo, base_ref, state_path, max_rounds, check_cmd, notes, plan, phase, resume, findings_path=None,
    lane=None, scope=None,
):
    """The first action of the run: the saved run's next action on a resume (its lane and scope stay as saved), else
    a new run's (seeded with `findings_path` as round-one findings when given, and writing rows when `lane` and
    `scope` are given). Refuses a checkout another live session holds: its edits would
    join the scope, and a fix pass or a put-back would revert them."""
    exit_if_checkout_held(repo)
    refuse_unscoped_check(repo, check_cmd, scope, state_path, resume)
    if resume and os.path.isfile(state_path):
        format_review_files(repo, state_path)
        resume_args = ["check-final", "--state", state_path]
        if scope and check_cmd:
            resume_args += ["--check", check_cmd]
        _, step = run_core(*resume_args)
        return step["next"]
    start_args = ["start", "--repo", repo, "--base", base_ref, "--state", state_path, "--max-rounds", str(max_rounds)]
    optional = (("--check", check_cmd), ("--notes", notes), ("--plan", plan), ("--phase", phase))
    for flag, value in optional:
        if value:
            start_args += [flag, value]
    if lane:
        start_args += ["--lane", lane, "--scope", scope]
    if findings_path:
        start_args.append("--seeded-findings-follow")
    protected = harness_call.HARNESS_PROTECTED_FILES.get(harness, ())
    if protected:
        start_args += ["--protected-files", *protected]
    _, step = run_core(*start_args)
    if findings_path:
        _, rec = run_core("record", "--state", state_path, "--in", os.path.abspath(findings_path), "--seeded")
        return rec["next"]
    return step["next"]


def drive_review(
    harness,
    repo,
    base_ref,
    state_path,
    opts,
    check_cmd=None,
    notes=None,
    plan=None,
    phase=None,
    max_rounds=review_core.DEFAULT_MAX_ROUNDS,
    rule_asks=False,
    resume=False,
    findings_path=None,
    lane=None,
    scope=None,
):
    if resume and notes and os.path.exists(state_path):
        run_core("set-notes", "--state", state_path, "--notes", notes)
    action = start_action(
        harness, repo, base_ref, state_path, max_rounds, check_cmd, notes, plan, phase, resume, findings_path,
        lane, scope,
    )
    user_asks = set()

    with tempfile.TemporaryDirectory() as tmpdir:
        _, schema_obj = run_core("schema")
        schema_json = json.dumps(schema_obj, separators=(",", ":"))

        while action["action"] != "done":
            kind = action["action"]
            if kind == "review":
                action = run_review_step(harness, repo, action, schema_json, opts, tmpdir, state_path)
            elif kind == "ask":
                if not rule_asks:
                    return action
                action = run_rule_asks_step(harness, repo, action, opts, state_path, user_asks)
                if action["action"] == "ask" and all(ask["id"] in user_asks for ask in action["asks"]):
                    return action
            elif kind in ("fix", "fix_checks"):
                action = run_fix_step(harness, repo, action, opts, tmpdir, state_path)
            else:
                raise RuntimeError(f"unexpected action: {kind}")

    return action


def credit_refusal(action, repo, criteria_run=False, base_ref=None):
    """None when the last action earns review credit, else why it does not. The shared loop_credit gate checks
    the final tree, including any confirmed base failure outside the round cap."""
    if action["action"] != "done":
        return f"the loop stopped on {action['action']}"
    if action["blocker"]:
        return "the loop stopped on a blocker"
    if action["open"]:
        return "findings are still open"
    return loop_credit.reason_refusal(repo, action["reason"], criteria_run, base_ref)


def state_base_commit(state_path):
    """The base commit the loop's state file says the review measured from, or None when it holds none."""
    base = script_utils.read_json_object(state_path).get("base_commit")
    return base if isinstance(base, str) and base else None


def state_review(state_path):
    """The credit row's `review` entry: the loop's scope and the reviewers that ran, from its state file."""
    state = script_utils.read_json_object(state_path)
    return {"scope": state.get("review_scope"), "reviewers": state.get("reviewers_run", [])}


def record_review_credit(action, repo, base_ref, harness, criteria_run=False, review=None):
    """'recorded', or the reason no credit was recorded. `base_ref` is the base the review measured from."""
    refusal = credit_refusal(action, repo, criteria_run, base_ref)
    if refusal:
        return refusal
    credit_args = {"base_ref": base_ref, "target": None, "review": review}
    credit_args["by"] = os.environ.get("CLAUDE_CODE_SESSION_ID") or f"review-driver/{harness}"
    if review_credit.write_credit(repo, **credit_args) is None:
        return loop_credit.NO_WRITE_TEXT
    return CREDIT_RECORDED


def moved_credit_paths(repo, saved_tree, now_tree):
    """The paths that differ between the two trees and count for review credit."""
    notes_entries = notes_paths.reported_notes_list(repo, "review-credit")
    changed = stray_guard.changed_paths(repo, saved_tree, now_tree)
    return [path for path in changed if review_credit.counts_for_credit(path, notes_entries)]


def read_seed(findings_path):
    try:
        with open(findings_path, encoding="utf-8") as handle:
            return review_core.validate_finding_payload(json.load(handle))
    except (OSError, ValueError) as error:
        raise LaunchError(f"--findings {findings_path}: {error}") from error


def has_new_findings(state, incoming):
    known_ids = {fid for item in state["findings"] for fid in (item["id"], *item.get("merged_ids", []))}
    return any(review_core.finding_id(item) not in known_ids for item in incoming)


def resume_refusal(repo, state_path, incoming):
    """None when --resume may continue the saved run, else why it cannot: a done run continues only when it ended on a
    credited reason, the findings file holds nothing the saved run lacks (except a run a `rule` call just ended on
    all_asks_rejected, which this resume finishes), and no path that counts for credit changed since."""
    state = review_core.load_state(state_path)
    if state["phase"] != "done":
        return None
    reason = state.get("done_reason")
    ended = f"ended {reason}"
    if has_new_findings(state, incoming) and not state.get("rejected_pending_resume"):
        return f"{ended} and new findings were given"
    if reason not in CREDITED_REASONS:
        return ended
    creditable = {state.get("review_tree")}
    # The round budget ends after a verified fix pass that no later round reviews.
    if reason == review_core.MAX_ROUNDS_REACHED:
        creditable.add(state.get("accepted_tree"))
    try:
        now_tree = worktree_snapshot.work_tree_tree(repo)
        for saved_tree in filter(None, creditable):
            if not moved_credit_paths(repo, saved_tree, now_tree):
                return None
    except (script_utils.GitCallError, worktree_snapshot.WorkTreeTreeError) as error:
        return f"{ended} and its tree cannot be compared ({error})"
    return f"{ended} and the work tree moved past the code it reviewed"


def criteria_inputs(repo, target):
    """The CriteriaInputs for --criteria, or a LaunchError naming what cannot be read."""
    try:
        return verifier_rows.resolve_inputs(repo, target)
    except verifier_rows.CriteriaError as error:
        raise LaunchError(f"--criteria {target}: {error}") from error


def verifier_harness_reply(harness, repo, prompt, opts):
    """The plan-verifier's reply object: a harness run of its role file with the verdict schema, not read-only."""
    instructions = harness_call.role_body(opts.get("agents_dir"), "plan-verifier")
    return invoke_harness(
        harness,
        repo,
        prompt,
        schema_json=json.dumps(verifier_rows.VERDICT_SCHEMA),
        model=model_for_role("plan-verifier", opts),
        effort=opts.get("effort"),
        tools=harness_call.load_role_tools(opts.get("agents_dir"), "plan-verifier"),
        skip_permissions=opts.get("skip_permissions", False),
        system_append=instructions.strip(),
    )


def verified_criteria(harness, repo, base, inputs, opts, entry):
    """Fill `entry` from one plan-verifier run against `base`, and log its rows. Raises CriteriaError, RuntimeError,
    ValueError or OSError. A failure before the writes start logs nothing; a logger failure during them names the rows
    not logged."""
    if not base:
        raise verifier_rows.CriteriaError("the review state holds no base commit to verify against")
    choice = verifier_rows.branch_for_rows(repo)
    if choice.problem:
        print("review_driver: branch unresolved; any criteria rows written will carry failed=[branch]: "
              f"{choice.problem}", file=sys.stderr)
    head = script_utils.git_output(repo, "rev-parse", "HEAD") or ""
    prompt = verifier_rows.verifier_prompt(inputs, repo, head, base)
    reply = verifier_harness_reply(harness, repo, prompt, opts)
    record = verifier_rows.record_verdict(repo, choice.name, base, inputs, reply)
    entry["checklist"] = [] if record.not_applicable else verifier_rows.checklist(
        inputs, record.rows, verifier_rows.hotspots(repo, base))
    entry.update(result=record.result, rows=record.rows, gaps=record.gaps, deferred=record.deferred, logged=True)


def run_criteria_stage(harness, repo, base, inputs, opts, action):
    """The result's `criteria` entry. The plan-verifier runs only when the loop ended `done` with no blocker (`action`
    is the loop's last action). A failed run sets `error` and prints it to stderr. A failure before the row writes
    start logs nothing; a logger failure during them names the rows not logged."""
    entry = {"result": None, "rows": [], "gaps": [], "deferred": [], "checklist": [], "logged": False,
             "skipped": None, "error": None}
    blocker = action.get("blocker")
    if action["action"] != "done" or blocker:
        entry["skipped"] = f"the loop ended {action['action']}" + (" on a blocker" if blocker else "")
        return entry
    try:
        verified_criteria(harness, repo, base, inputs, opts, entry)
    except (verifier_rows.CriteriaError, RuntimeError, ValueError, OSError) as error:
        entry["error"] = str(error)
        print(f"review_driver: criteria stage failed: {error}", file=sys.stderr)
    return entry


def resolved_base(repo, base):
    """BaseResolution(given, commit, used) with later merge commits folded out."""
    commit = script_utils.git_output(repo, "rev-parse", "--verify", "--quiet", f"{base}^{{commit}}")
    if not commit:
        raise LaunchError(f"--base {base} names no commit in {repo}")
    try:
        resolution = merge_free_base.resolve_base(repo, commit.strip(), base)
        folded = merge_free_base.merge_free_base(repo, resolution.used)
        return resolution._replace(used=folded)
    except merge_free_base.MergeConflictError as error:
        raise LaunchError(
            f"--base {base}: {str(error).rstrip('.')}. Resolve or revert merge {error.merge}, or "
            "pass a --base that comes after it. Nothing was launched."
        ) from error
    except (merge_free_base.NoMergeBaseError, merge_free_base.MergeBaseGitError) as error:
        raise LaunchError(f"--base {base}: {str(error).rstrip('.')}. Nothing was launched.") from error


def launch_plan(repo, given):
    """The plan path relative to the repo root, or '' for no plan. A plan folder gives its plan file, and a folder
    with none (a ticket-only task dir) gives no plan."""
    if not given:
        return ""
    folder = repo / given
    if folder.is_dir():
        try:
            plan_file = plan_format.find_plan_in_dir(folder)
        except plan_format.PlanFormatError as error:
            raise LaunchError(f"--plan {given}: {error}") from error
        if plan_file is None:
            return ""
        given = plan_file
    relative = script_utils.repo_relative(repo, given)
    if relative is None or not (repo / relative).is_file():
        raise LaunchError(f"--plan {given} is not a file inside the repo {repo}")
    return relative


def start_base(repo, base):
    """The commit a new review diffs against, merge commits folded out: the given base, else the newest branch commit
    whose tree a recorded credit matches, else the branch's merge base with the default branch, else HEAD."""
    if base is not None:
        return resolved_base(repo, base).used
    branch_base = review_credit.review_base(repo)
    reviewed = review_credit.last_reviewed_commit(repo)
    if reviewed:
        try:
            used = resolved_base(repo, reviewed).used
        except LaunchError as error:
            conflict = error.__cause__
            if not isinstance(conflict, merge_free_base.MergeConflictError) or not branch_base:
                raise
            print(f"review_driver: No --base was given: the newest reviewed commit {reviewed} cannot be folded "
                  f"({str(conflict).rstrip('.')}); reviewing every change since {branch_base}, the branch's merge "
                  "base with the default branch (the whole branch).", file=sys.stderr)
            return resolved_base(repo, branch_base).used
        print(f"review_driver: No --base was given: reviewing every change since {reviewed}, the newest commit "
              "whose tree was reviewed.", file=sys.stderr)
        return used
    if branch_base:
        print(f"review_driver: No --base was given: reviewing every change since {branch_base}, the branch's merge "
              "base with the default branch (the whole branch).", file=sys.stderr)
        return resolved_base(repo, branch_base).used
    return "HEAD"


def full_check_command(repo, state_path, base, plan, phase, ci_gate, *, targeted=False):
    """The shell command that runs full_check.py for this review. `base` is the folded base, or None when the caller
    gave no --base."""
    log_file = os.path.join(os.path.dirname(state_path), FULL_CHECK_LOG_NAME)
    argv = [sys.executable, FULL_CHECK, repo, "--log", log_file]
    if targeted:
        argv.append("--targeted")
    if base:
        argv += ["--base", base]
    if plan and phase:
        argv += ["--plan", plan, "--phase", phase]
    if ci_gate:
        argv += ["--ci-gate", ci_gate]
    return shlex.join(argv)


def record_driver_pid(repo):
    """Write this process's pid to <git dir>/code-phase/pid, where fork_children.py finds a running review to stop."""
    folder = code_wait.phase_dir_or_none(repo)
    if folder is None:
        return
    folder.mkdir(parents=True, exist_ok=True)
    script_utils.write_text_atomically(folder / code_wait.PID_FILE, f"{os.getpid()}\n")


def parse_args(argv):
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--harness", required=True, choices=sorted(harness_call.HARNESS_PROTECTED_FILES))
    parser.add_argument("--repo", default=".")
    parser.add_argument(
        "--base",
        default=None,
        help=("default: the newest branch commit whose tree a recorded review credit matches, else the branch's "
              "merge base with the default branch (the whole branch), else HEAD; uncommitted work is always "
              "reviewed"),
    )
    parser.add_argument("--state", required=True)
    check_group = parser.add_mutually_exclusive_group()
    check_group.add_argument("--check", default=None)
    check_group.add_argument(
        "--full-check",
        action="store_true",
        help="run full_check.py (targeted when --scope is set), with this run's base, plan and phase",
    )
    parser.add_argument("--ci-gate", default=None,
                        help="with unscoped --full-check: a CI run the user ruled is the test gate")
    notes_group = parser.add_mutually_exclusive_group()
    notes_group.add_argument("--notes", default=None)
    notes_group.add_argument("--notes-file", default=None, help="a file whose text is the caller notes")
    parser.add_argument(
        "--plan",
        default=None,
        help="repo-relative plan path for the reviewer brief; default: the code-phase run file's plan, as live /review",
    )
    parser.add_argument("--phase", default=None, help="the plan phase under review")
    parser.add_argument("--max-rounds", type=int, default=review_core.DEFAULT_MAX_ROUNDS)
    parser.add_argument("--model", default=None, help="override model for all roles")
    parser.add_argument("--review-model", default=None, help="override model for reviewer roles")
    parser.add_argument("--fix-model", default=None, help="override model for coder fix passes")
    parser.add_argument("--effort", default=None)
    parser.add_argument(
        "--agents-dir",
        default=DEFAULT_AGENTS_DIR,
        help="directory of <role>.md prompt files (frontmatter stripped; Output Format also stripped for the coder)",
    )
    parser.add_argument("--skip-permissions", action="store_true")
    parser.add_argument(
        "--rule-asks",
        action="store_true",
        help="headless mode: a model rules each ask; an ask it hands to the user pauses the loop",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help=("continue the saved run when it is not done, or when it ended credited on an unmoved tree and no "
              "--findings is given; any other saved run is replaced by a new run (stderr says so)"),
    )
    parser.add_argument(
        "--findings",
        default=None,
        help="JSON findings file matching review_core schema to seed round one (fix before review)",
    )
    parser.add_argument(
        "--criteria",
        default=None,
        help="a ticket, task dir or plan: verify criteria after a clean unscoped loop; scoped runs defer to close",
    )
    parser.add_argument(
        "--lane",
        default=None,
        choices=review_row_vocab.LANES,
        help="the lane this loop's finding, run and metrics rows are written for; with no lane no rows are written",
    )
    parser.add_argument("--scope", default=None, choices=review_row_vocab.SCOPES, help="the scope of the rows")
    args = parser.parse_args(argv)
    if args.harness == "pi" and not args.model:
        parser.error("--harness pi requires --model (for example openai-codex/gpt-6.2-astra)")
    if (args.lane is None) != (args.scope is None):
        parser.error("--lane and --scope go together: give both or neither")
    if args.max_rounds < review_core.MIN_ROUNDS:
        parser.error(f"--max-rounds must be at least {review_core.MIN_ROUNDS}")
    if args.ci_gate and not args.full_check:
        parser.error("--ci-gate needs --full-check")
    return args


def record_phase_result(payload, repo, scope, plan, phase, base, saved):
    """Mark the completion only after a clean scoped review; never write publication credit here."""
    if scope != "phase" or not plan or not phase or payload.get("reason") not in CREDITED_REASONS:
        return
    if saved.get("phase") == "done" and not saved.get("final_check_due"):
        current = full_check_receipt.phase_review_completed(
            repo, (pathlib.Path(repo) / plan).resolve(), phase, base, 0,
        )
        if not current:
            payload["blocker"] = "the previous phase review no longer covers the targeted check; review again"
        return
    if payload.get("blocker") or payload.get("open"):
        return
    if not full_check_receipt.record_phase_completion(repo, plan, phase, base):
        payload["blocker"] = "phase review has no current targeted check evidence"


def main(argv=None):
    args = parse_args(argv)
    repo = os.path.abspath(args.repo)
    state_path = os.path.abspath(args.state)
    record_driver_pid(repo)
    notes = args.notes
    if args.notes_file:
        notes = pathlib.Path(args.notes_file).read_text(encoding="utf-8")
    base = args.base
    try:
        plan = launch_plan(pathlib.Path(repo), args.plan) or None
        resume = args.resume and os.path.isfile(state_path)
        incoming = read_seed(args.findings) if args.findings is not None else []
        refusal = resume_refusal(repo, state_path, incoming) if resume else None
        if refusal:
            print(f"review_driver: the saved run {refusal}; starting a new run: {state_path}", file=sys.stderr)
            resume = False
        if not resume:
            base = start_base(repo, args.base)
        criteria = None if args.criteria is None else criteria_inputs(repo, args.criteria)
    except LaunchError as error:
        print(f"review_driver: {error}", file=sys.stderr)
        return 2
    saved = review_core.load_state(state_path) if resume else {}
    scope = saved.get("review_scope") if resume else args.scope
    check_cmd = args.check
    if args.full_check and scope:
        check_cmd = full_check_command(repo, state_path, saved.get("base_commit", base),
                                       saved.get("plan", plan), saved.get("phase_name", args.phase), None,
                                       targeted=True)
    elif args.full_check:
        folded_base = base if args.base else None
        check_cmd = full_check_command(repo, state_path, folded_base, plan, args.phase, args.ci_gate)
    opts = {
        "model": args.model,
        "review_model": args.review_model,
        "fix_model": args.fix_model,
        "effort": args.effort,
        "agents_dir": args.agents_dir,
        "skip_permissions": args.skip_permissions,
    }
    result = drive_review(
        args.harness,
        repo,
        base,
        state_path,
        opts,
        check_cmd=check_cmd,
        notes=notes,
        plan=plan,
        phase=args.phase,
        max_rounds=args.max_rounds,
        rule_asks=args.rule_asks,
        resume=resume,
        findings_path=args.findings,
        lane=args.lane,
        scope=scope,
    )
    reviewed_base = state_base_commit(state_path)
    payload = dict(result)
    if criteria is not None and not scope:
        payload["criteria"] = run_criteria_stage(args.harness, repo, reviewed_base, criteria, opts, result)
    review = state_review(state_path)
    record_phase_result(payload, repo, scope, saved.get("plan", plan), saved.get("phase_name", args.phase),
                        reviewed_base, saved)
    if scope:
        payload["credit"] = loop_credit.CLOSE_CHECK_REQUIRED
    else:
        payload["credit"] = record_review_credit(
            result, repo, reviewed_base, args.harness, criteria is not None, review,
        )
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
