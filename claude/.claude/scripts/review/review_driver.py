#!/usr/bin/env python3
"""Thin dual-harness shell over review_core.py for Claude Code and Antigravity (agy).

Both harnesses share the same headless interface:
  <claude|agy> -p <prompt> --output-format json [--json-schema <schema>] [--model <model>] [--effort <effort>]
claude alone also takes [--tools <names>] and [--append-system-prompt <text>].

This shell holds zero loop state of its own; review_core.py owns all state transitions, guards, and round caps.
"""

import argparse
import concurrent.futures
import contextlib
import json
import os
import pathlib
import shlex
import subprocess
import sys
import tempfile

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent / folder)
                for folder in (".", "../lib", "../code", "../tools")]
import ci_run
import code_wait
import coder_report
import format_files
import full_check
import full_check_base
import full_check_receipt
import github_run
import merge_free_base
import plan_format
import review_core
import review_credit
import review_loop_plan
import reviewed_tree
import script_utils
import session_registry
import suite_receipt
import suites_on_github
import verifier_rows


class LaunchError(ValueError):
    """A launch flag (--base, --plan) that cannot be resolved against the repo."""

HERE = os.path.dirname(os.path.abspath(__file__))
CORE = os.path.join(HERE, "review_core.py")
FULL_CHECK = os.path.join(HERE, "full_check.py")
FULL_CHECK_LOG_NAME = "review-full-check.log"
DEFAULT_AGENTS_DIR = str(pathlib.Path(__file__).resolve().parents[2] / "agents")
CREDITED_REASONS = (
    review_core.NO_ACTIONABLE_FINDINGS,
    review_core.ALL_ASKS_REJECTED,
    review_core.ALL_FIXES_SKIPPED,
    review_core.MAX_ROUNDS_REACHED,
)
CREDIT_RECORDED = "recorded"

HARNESS_BIN = {
    "claude": "claude",
    "agy": "agy",
}

HARNESS_PROTECTED_FILES = {
    "claude": (*sorted(format_files.PROMPT_MARKDOWN_NAMES), "settings.json"),
    "agy": ("AGENTS.md", "GEMINI.md"),
}


HARNESS_REVIEW_FLAGS = {
    "agy": ("--mode", "plan"),
}

COMMENT_FINDING_RULE = (
    "When an issue says a code comment is wrong, stale or misleading, fix it by editing or deleting the comment. "
    "Never change code behavior to make a comment true. When an issue says the code is wrong and the comment is "
    "right, it is a code issue: fix the code."
)

RULINGS_SCHEMA = {
    "type": "object",
    "required": ["rulings"],
    "additionalProperties": False,
    "properties": {
        "rulings": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["id", "decision", "reason"],
                "additionalProperties": False,
                "properties": {
                    "id": {"type": "string", "minLength": 1},
                    "decision": {"type": "string", "enum": [*review_core.VALID_DECISIONS, "user"]},
                    "reason": {"type": "string", "minLength": 1},
                },
            },
        }
    },
}


def read_role_file(agents_dir, role):
    """The raw text of the role's agent file, or "" with no agents dir or no such file."""
    if not agents_dir:
        return ""
    role_path = os.path.join(agents_dir, f"{role}.md")
    if not os.path.isfile(role_path):
        return ""
    with open(role_path, encoding="utf-8") as handle:
        return handle.read()


def load_role_tools(agents_dir, role):
    tools_value = script_utils.frontmatter_value(read_role_file(agents_dir, role), "tools")
    if not tools_value:
        return None
    names = [part.strip() for part in tools_value.split(",") if part.strip()]
    return ",".join(names) if names else None


def run_core(*args):
    proc = subprocess.run([sys.executable, CORE, *args], capture_output=True, text=True)
    if proc.returncode != 0 and not proc.stdout.strip():
        raise RuntimeError(f"review_core.py {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.returncode, json.loads(proc.stdout)


def invoke_harness(
    harness,
    repo,
    prompt,
    schema_json=None,
    model=None,
    effort=None,
    tools=None,
    skip_permissions=False,
    read_only=False,
    system_append="",
):
    binary = HARNESS_BIN[harness]
    if system_append and harness != "claude":
        prompt = f"{system_append}\n\n---\n\n{prompt}"
    cmd = [binary, "-p", prompt, "--output-format", "json"]
    if system_append and harness == "claude":
        cmd += ["--append-system-prompt", system_append]
    cmd += option_flags(harness, schema_json, model, effort, tools)
    if read_only:
        cmd += list(HARNESS_REVIEW_FLAGS.get(harness, ()))
    if skip_permissions:
        cmd += ["--dangerously-skip-permissions"]
    proc = subprocess.run(cmd, cwd=repo, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"{binary} failed (rc={proc.returncode}): {proc.stderr.strip()}")
    raw = json.loads(proc.stdout)
    return harness_reply(raw, schema_json)


def option_flags(harness, schema_json, model, effort, tools):
    flags = []
    if schema_json:
        flags += ["--json-schema", schema_json]
    if model:
        flags += ["--model", model]
    if effort:
        flags += ["--effort", effort]
    if harness == "claude" and tools:
        flags += ["--tools", tools]
    return flags


def harness_reply(raw, schema_json):
    """The structured output of a harness reply, else its result text: as text with no schema, else parsed as JSON."""
    if not isinstance(raw, dict):
        return raw
    if isinstance(raw.get("structured_output"), dict):
        return raw["structured_output"]
    result = raw.get("result")
    if not isinstance(result, str):
        return raw
    if not schema_json:
        return result
    try:
        return json.loads(result)
    except json.JSONDecodeError:
        return {"text": result}


def strip_output_format(text):
    kept = []
    skipping = False
    in_fence = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            if not skipping:
                kept.append(line)
            continue
        if not in_fence and line.startswith("## "):
            heading = line[3:].strip().lower()
            skipping = heading.startswith(("output format", "report format", "hand-back", "handoff"))
        if not skipping:
            kept.append(line)
    return "\n".join(kept).strip()


def base_role(role):
    return role.split("@", 1)[0]


def preloaded_skills(agents_dir, role):
    """The skills the agent's frontmatter preloads, as live hands them to `claude -p --agent`."""
    if not agents_dir:
        return ""
    claude_home = pathlib.Path(agents_dir).resolve().parent
    return script_utils.preloaded_skills_prompt(role, claude_home=claude_home)


def plan_lines(action, repo):
    plan_path = os.path.join(repo, action["plan"])
    with open(plan_path, encoding="utf-8") as handle:
        return handle.read().splitlines()


def plan_read_line(repo, plan, phase):
    """The brief line naming the phase's section in the plan on disk, or None."""
    if not phase:
        return None
    plan_file = pathlib.Path(repo) / plan
    if not plan_file.is_file():
        return None
    lines = plan_file.read_text(errors="replace").splitlines()
    line_range = plan_format.phase_line_range(lines, phase)
    if line_range is None:
        return None
    first, last = line_range
    heading = lines[first - 1].strip()
    return (
        f"Phase {phase} is the `{heading}` section of the plan, lines {first}-{last} at the run's start. "
        "Read only that section of it."
    )


def reviewer_brief(header, handoff, repo):
    """The plan brief every reviewer of the run gets, keeping plan documents out of review scope."""
    plan = header.get("plan", "")
    lines = [f"{key}: {header[key]}" for key in ("plan", "phase") if header.get(key)]
    plan_folder = plan_format.plan_folder(plan)
    read_line = plan_read_line(repo, plan, header.get("phase"))
    if read_line:
        lines.append(read_line)
    if plan_folder:
        plan_part = "the plan section named here" if read_line else f"`{plan}`"
        has_decisions = (pathlib.Path(repo) / plan_folder / plan_format.DECISION_LOG_NAME).is_file()
        names = [plan_part, f"`{plan_format.CRITERIA_FILE_NAME}`", f"`{plan_format.TICKET_FILE_NAME}`"]
        if has_decisions:
            names.append(f"`{plan_format.DECISION_LOG_NAME}`")
        openable = ", ".join(names[:-1]) + " and " + names[-1]
        lines.append(
            f"The files under {plan_folder} are plan documents, not the change: do not review them, and "
            f"open none of them but {openable}."
        )
        if has_decisions:
            lines.append(
                f"A question that a ruling recorded in `{plan_format.DECISION_LOG_NAME}` or in the plan "
                "answers is not an ask: do not file it."
            )
    lines += ["Handoff:", handoff]
    return "\n".join(lines)


def context_block(role, action, repo):
    """Live /review's reviewer context: prior issues, the plan brief with the notes as its handoff, and the plan's
    test strategy for the test-reviewer."""
    notes = action.get("notes")
    parts = []
    prior_issues = action.get("prior_issues") or []
    if prior_issues:
        scope_lines = review_loop_plan.review_scope_lines(repo, action["files"], prior_issues)
        parts.append("\n".join(scope_lines))
    if action.get("fix_diff"):
        parts.append(review_loop_plan.FIX_DIFF_LINE + action["fix_diff"])
    if not action.get("plan"):
        if notes:
            parts.append(f"Caller notes: {notes}")
        return parts
    header = {"plan": action["plan"], "phase": action.get("phase")}
    parts.append(reviewer_brief(header, notes or "", repo))
    if base_role(role) == "test-reviewer":
        strategy = plan_format.test_strategy_section(plan_lines(action, repo))
        if strategy:
            parts.append(review_loop_plan.TEST_STRATEGY_RULE + strategy)
    return parts


def role_review_prompt(role, action, repo, agents_dir=None):
    files = action["files"]
    base_commit = action["base_commit"]
    file_list = ", ".join(files)
    context = context_block(role, action, repo)
    note_line = "".join(f"\n{part}\n" for part in context)
    lens = action.get("lenses", {}).get(role)
    lens_line = f"\n{lens}\n" if lens else ""
    agent = base_role(role)
    role_text = read_role_file(agents_dir, agent)
    instructions = script_utils.FRONTMATTER.sub("", role_text, count=1)
    prefix = f"{instructions}\n\n---\n\n" if instructions else f"You are {agent}. "
    return (
        f"{prefix}Inspect git diff {base_commit} and read any untracked new files in: {file_list}."
        f"{note_line}{lens_line}"
        "\nYou are read-only: do NOT edit any files and do NOT spawn subagents."
        "\nReturn ONLY JSON matching the enforced schema (ignore any prose report format). "
        "Severity mapping: 'fix' for verified defects with a clear correction, 'ask' when a premise is unconfirmed "
        "or multiple corrections are defensible, 'advisory' for minor nits. "
        "Return an empty findings list if there are no issues."
    )


def fix_prompt(repo, issues, action, list_dir, agents_dir=None):
    """Live /review's coder brief for the `issues` texts (fence, SKIPPED line, scoped tests, files in scope,
    out-of-scope rule), with the coder role text and the comment rule."""
    brief = review_loop_plan.coder_prompt(
        repo, issues, action["files"], pathlib.Path(list_dir), run_notes=action.get("notes") or ""
    )
    coder_text = read_role_file(agents_dir, "coder")
    coder_body = script_utils.FRONTMATTER.sub("", coder_text, count=1)
    instructions = strip_output_format(coder_body)
    prefix = f"{instructions}\n\n---\n\n" if instructions else ""
    return f"{prefix}{brief}\n\n{COMMENT_FINDING_RULE}\n"


def skipped_fixes(report, fixes):
    """Finding id -> the coder's reason, for each issue its report marks SKIPPED and is not covered by another."""
    skips = coder_report.skipped_issues(report, len(fixes))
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


def run_fix_step(harness, repo, action, coder_opts, tmpdir, state_path, agents_dir):
    list_dir = os.path.join(tmpdir, f"fix-round-{action['round']}")
    os.makedirs(list_dir, exist_ok=True)
    issues = [f"{f['file']}:{f['line']} {f['title']}: {f['detail']}" for f in action["fixes"]]
    prompt = fix_prompt(repo, issues, action, list_dir, agents_dir=agents_dir)
    exit_if_checkout_held(repo)
    report = invoke_harness(harness, repo, prompt, **coder_opts)
    exit_if_checkout_held(repo)
    report_text = report if isinstance(report, str) else json.dumps(report)
    skips_file = os.path.join(list_dir, "skipped.json")
    script_utils.write_text_atomically(skips_file, json.dumps({"skipped": skipped_fixes(report_text, action["fixes"])}))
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
    role_text = read_role_file(opts.get("agents_dir"), role)
    return script_utils.frontmatter_value(role_text, "model")


def reviewer_findings(harness, repo, role, action, schema_json, opts):
    """The reviewer's findings list. A reply with no findings list is retried once, then fails the step: a prose
    reply never counts as a clean review."""
    prompt = role_review_prompt(role, action, repo, agents_dir=opts.get("agents_dir"))
    agent = base_role(role)
    for _attempt in range(2):
        reply = invoke_harness(
            harness,
            repo,
            prompt,
            schema_json=schema_json,
            model=model_for_role(agent, opts),
            effort=opts["effort"],
            tools=load_role_tools(opts.get("agents_dir"), agent),
            skip_permissions=opts["skip_permissions"],
            read_only=True,
            system_append=preloaded_skills(opts.get("agents_dir"), agent),
        )
        findings = reply.get("findings") if isinstance(reply, dict) else None
        if isinstance(findings, list):
            return findings
    raise RuntimeError(f"{role} returned no findings list twice; round {action['round']} not recorded")


def run_review_step(harness, repo, action, schema_json, opts, tmpdir, state_path):
    roles = action["reviewers"]
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(len(roles), 1)) as pool:
        futures = [pool.submit(reviewer_findings, harness, repo, role, action, schema_json, opts) for role in roles]
        results = [future.result() for future in futures]
    combined = []
    for role, findings in zip(roles, results, strict=True):
        for item in findings:
            item.setdefault("reviewer", role)
            combined.append(item)
    findings_file = os.path.join(tmpdir, f"round-{action['round']}.json")
    script_utils.write_text_atomically(findings_file, json.dumps({"findings": combined}))
    format_review_files(repo, state_path)
    _, rec = run_core("record", "--state", state_path, "--in", findings_file)
    return rec["next"]


def rule_asks_prompt(asks, notes=None):
    bullets = "\n".join(f"- [{a['id']}] {a['file']}:{a['line']} {a['title']}: {a['detail']}" for a in asks)
    note_line = f"\nCaller notes: {notes}\n" if notes else ""
    return (
        "Nobody is at the keyboard: decide each review ask on its own merits from the codebase and diff."
        f"{note_line}\nYou are read-only: do NOT edit files and do NOT spawn subagents.\n"
        "Return ONLY JSON matching the schema with decision 'accept' (fix it), 'reject' (leave as is) or "
        "'user' (only the user can settle it: a product, scope or acceptance-criteria choice the code and plan "
        f"do not answer) and a short reason for each id:\n{bullets}\n"
    )


def run_rule_asks_step(harness, repo, action, opts, state_path, user_asks):
    """Rules each ask not yet handed to the user; an ask on a protected file and each id the ruler hands to the user go
    to `user_asks`."""
    protected = HARNESS_PROTECTED_FILES.get(harness, ())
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
        rule_asks_prompt(asks, notes=action.get("notes")),
        schema_json=schema_json,
        model=model_for_role("coder", opts),
        effort=opts["effort"],
        tools="Read,Glob,Grep",
        skip_permissions=opts["skip_permissions"],
        read_only=True,
    )
    if not isinstance(reply, dict):
        user_asks.update(ask["id"] for ask in asks)
        return action
    rulings = reply.get("rulings", [])
    if not isinstance(rulings, list):
        rulings = []
    by_id = {r["id"]: r for r in rulings if isinstance(r, dict) and "id" in r}
    last_next = action
    for ask in asks:
        ruling = by_id.get(ask["id"])
        if not ruling or ruling.get("decision") not in review_core.VALID_DECISIONS:
            user_asks.add(ask["id"])
            continue
        decision = ruling["decision"]
        reason = ruling.get("reason") or "no reason given"
        _, res = run_core(
            "rule", "--state", state_path, "--id", ask["id"], "--decision", decision, "--reason", reason
        )
        last_next = res["next"]
    return last_next


def start_action(
    harness, repo, base_ref, state_path, max_rounds, check_cmd, notes, plan, phase, resume, findings_path=None
):
    """The first action of the run: the saved run's next action on a resume, else a new run's (seeded with
    `findings_path` as round-one findings when given). Refuses a checkout another live session holds: its edits would
    join the scope, and a fix pass or a put-back would revert them."""
    exit_if_checkout_held(repo)
    if resume and os.path.isfile(state_path):
        format_review_files(repo, state_path)
        _, step = run_core("check-final", "--state", state_path)
        return step["next"]
    start_args = ["start", "--repo", repo, "--base", base_ref, "--state", state_path, "--max-rounds", str(max_rounds)]
    optional = (("--check", check_cmd), ("--notes", notes), ("--plan", plan), ("--phase", phase))
    for flag, value in optional:
        if value:
            start_args += [flag, value]
    protected = HARNESS_PROTECTED_FILES.get(harness, ())
    if protected:
        start_args += ["--protected-files", *protected]
    _, step = run_core(*start_args)
    if findings_path:
        _, rec = run_core("record", "--state", state_path, "--in", os.path.abspath(findings_path))
        return rec["next"]
    return step["next"]


def run_fix_checks_step(harness, repo, action, coder_opts, state_path, tmpdir, agents_dir):
    list_dir = os.path.join(tmpdir, f"fix-checks-round-{action['round']}")
    os.makedirs(list_dir, exist_ok=True)
    issue = f"The check command fails. Fix the cause. Its output:\n{action['check']['tail']}"
    prompt = fix_prompt(repo, [issue], action, list_dir, agents_dir=agents_dir)
    exit_if_checkout_held(repo)
    invoke_harness(harness, repo, prompt, **coder_opts)
    exit_if_checkout_held(repo)
    format_review_files(repo, state_path)
    _, ver = run_core("verify", "--state", state_path)
    return ver["next"]


def drive_review(
    harness,
    repo,
    base_ref,
    state_path,
    check_cmd=None,
    notes=None,
    plan=None,
    phase=None,
    max_rounds=review_core.DEFAULT_MAX_ROUNDS,
    model=None,
    review_model=None,
    fix_model=None,
    effort=None,
    agents_dir=DEFAULT_AGENTS_DIR,
    skip_permissions=False,
    rule_asks=False,
    resume=False,
    findings_path=None,
):
    if resume and notes and os.path.exists(state_path):
        run_core("set-notes", "--state", state_path, "--notes", notes)
    action = start_action(
        harness, repo, base_ref, state_path, max_rounds, check_cmd, notes, plan, phase, resume, findings_path
    )
    opts = {
        "model": model,
        "review_model": review_model,
        "fix_model": fix_model,
        "effort": effort,
        "agents_dir": agents_dir,
        "skip_permissions": skip_permissions,
    }
    coder_opts = {
        "model": model_for_role("coder", opts),
        "effort": effort,
        "tools": load_role_tools(agents_dir, "coder"),
        "skip_permissions": skip_permissions,
        "system_append": preloaded_skills(agents_dir, "coder"),
    }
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
            elif kind == "fix":
                action = run_fix_step(harness, repo, action, coder_opts, tmpdir, state_path, agents_dir)
            elif kind == "fix_checks":
                action = run_fix_checks_step(harness, repo, action, coder_opts, state_path, tmpdir, agents_dir)
            else:
                raise RuntimeError(f"unexpected action: {kind}")

    return action


NO_PASSED_CHECK = "no passed full check covers the final tree"


def local_suite_problem(repo):
    """None when the newest suite receipt (tools/suite_receipt.py) for the work tree as it stands is green, else
    why not."""
    try:
        tree = suite_receipt.work_tree_hash(repo)
        row = suite_receipt.latest_suite_receipt(repo, tree)
    except suite_receipt.ReceiptError as error:
        return f"no suite receipt can be read: {error}"
    if row is None:
        return "no local suite run is recorded on this tree"
    if not suite_receipt.is_green(row):
        return "the last local suite run on this tree failed"
    return None


def setting_skip_coverage_problem(repo):
    """None when a green local suite run or a green GitHub test run covers the tree whose full check the
    suites-on-GitHub setting skipped, else why neither does."""
    local_problem = local_suite_problem(repo)
    if local_problem is None:
        return None
    ci_problem = ci_run.head_run_reason(repo, github_run.WORKFLOW)
    if not ci_problem:
        return None
    push_command = suites_on_github.push_branch_command(repo)
    return (f"{NO_PASSED_CHECK}: the suites-on-GitHub setting skipped it, {local_problem}, and {ci_problem}. "
            f"Commit the branch and push it with `{push_command}`, wait for "
            f"the green {github_run.WORKFLOW} run on HEAD, then rerun review_driver.py with the same arguments and "
            "--resume to record the credit")


def round_cap_coverage_problem(repo):
    """None when a check covers the final tree of a loop that hit the round cap: a passed full check, or, when the
    suites-on-GitHub setting skipped it, a green local suite run or GitHub test run on the tree, or, when the full
    check deferred to CI, green GitHub runs of every workflow on the tree. Else why none does."""
    if not repo:
        return NO_PASSED_CHECK
    problem, finished = full_check_receipt.latest_receipt(repo, accepts_skipped=True)
    if problem is not None or finished is None:
        return NO_PASSED_CHECK
    if finished.get("skipped_by") == full_check_receipt.SKIPPED_BY_SETTING:
        return setting_skip_coverage_problem(repo)
    if finished.get("result") == full_check_base.NOT_RUN_CI:
        if ci_run.head_tree_runs_reason(repo):
            return NO_PASSED_CHECK
        return None
    if finished.get("skipped") or finished.get("result") != full_check.PASSED:
        return NO_PASSED_CHECK
    return None


def ci_deferral_problem(repo):
    """"" unless the newest receipt defers the full check to CI; then "" when GitHub shows green runs on the tree,
    else why it does not."""
    _, finished = full_check_receipt.latest_receipt(repo, accepts_skipped=True)
    if finished is None or finished.get("result") != full_check_base.NOT_RUN_CI:
        return ""
    return ci_run.head_tree_runs_reason(repo)


def credit_refusal(action, repo):
    """None when the loop's last action earns the reviewed-tree credit, else why it does not. Every credited ending
    needs a valid full-check receipt for the final tree: at the round cap a passed one, or a green local suite or GitHub
    test run on a tree the setting skipped; else any the live loop's hand-back gate accepts. A receipt that defers
    to CI counts only when every unskipped GitHub run on the tree is green, at the round cap and elsewhere."""
    if action["action"] != "done":
        return f"the loop stopped on {action['action']}"
    if action["blocker"]:
        return "the loop stopped on a blocker"
    if action["open"]:
        return "findings are still open"
    reason = action["reason"]
    if reason not in CREDITED_REASONS:
        return f"the loop ended {reason}"
    if reason == review_core.MAX_ROUNDS_REACHED:
        return round_cap_coverage_problem(repo)
    problem = full_check_receipt.receipt_problem(repo, accepts_skipped=True)
    if problem:
        return f"no valid full check covers the final tree: {problem}"
    ci_problem = ci_deferral_problem(repo)
    if ci_problem:
        return f"the full check defers to CI and {ci_problem}"
    return None


def review_base(state_path):
    """The base commit the loop's state file says the review measured from, or None when it holds none."""
    base = script_utils.read_json_object(state_path).get("base_commit")
    return base if isinstance(base, str) and base else None


def record_review_credit(action, repo, base_ref, harness):
    """'recorded', or the reason no credit was recorded. `base_ref` is the base the review measured from."""
    refusal = credit_refusal(action, repo)
    if refusal:
        return refusal
    session = os.environ.get("CLAUDE_CODE_SESSION_ID")
    if session:
        recorded = reviewed_tree.record_reviewed(session, repo, base_ref=base_ref)
    else:
        recorded = review_credit.write_credit(repo, base_ref=base_ref, open_asks=0, by=f"review-driver/{harness}")
    if not recorded:
        return "the tree could not be fingerprinted"
    return CREDIT_RECORDED


def criteria_inputs(repo, target):
    """The CriteriaInputs for --criteria, or a LaunchError naming what cannot be read."""
    try:
        return verifier_rows.resolve_inputs(repo, target)
    except verifier_rows.CriteriaError as error:
        raise LaunchError(f"--criteria {target}: {error}") from error


def verifier_harness_reply(harness, repo, prompt, opts):
    """The plan-verifier's reply object: a harness run of its role file with the verdict schema, not read-only."""
    role_text = read_role_file(opts.get("agents_dir"), "plan-verifier")
    return invoke_harness(
        harness,
        repo,
        prompt,
        schema_json=json.dumps(verifier_rows.VERDICT_SCHEMA),
        model=opts.get("review_model") or script_utils.frontmatter_value(role_text, "model"),
        effort=opts.get("effort"),
        tools=load_role_tools(opts.get("agents_dir"), "plan-verifier"),
        skip_permissions=opts.get("skip_permissions", False),
        system_append=script_utils.FRONTMATTER.sub("", role_text, count=1).strip(),
    )


def verified_criteria(harness, repo, base, inputs, opts, entry):
    """Fill `entry` from one plan-verifier run against `base`, and log its rows. Raises CriteriaError, RuntimeError,
    ValueError or OSError. A failure before the writes start logs nothing; a logger failure during them names the rows
    not logged."""
    branch = script_utils.current_branch(repo)
    if not branch:
        raise verifier_rows.CriteriaError("detached HEAD: check out the branch")
    if not base:
        raise verifier_rows.CriteriaError("the review state holds no base commit to verify against")
    head = script_utils.git_output(repo, "rev-parse", "HEAD") or ""
    prompt = verifier_rows.verifier_prompt(inputs, repo, head, base)
    reply = verifier_harness_reply(harness, repo, prompt, opts)
    rows, deferred = verifier_rows.checked_rows(reply, inputs, verifier_rows.plan_lines_of(inputs))
    not_applicable = not rows and not deferred
    result = verifier_rows.verdict_result(rows, not_applicable)
    entry["checklist"] = [] if not_applicable else verifier_rows.checklist(
        inputs, rows, verifier_rows.hotspots(repo, base))
    verifier_rows.log_rows(repo, branch, base, inputs, rows, result)
    entry.update(result=result, rows=rows, gaps=[row for row in rows if verifier_rows.is_gap(row)],
                 deferred=deferred, logged=True)


def run_criteria_stage(harness, repo, base, inputs, opts):
    """The result's `criteria` entry. The plan-verifier runs only when the loop ended `done` with no blocker (opts
    carries that `action`). A failed run sets `error` and prints it to stderr. A failure before the ledger writes
    start logs nothing; a logger failure during them names the rows not logged."""
    entry = {"result": None, "rows": [], "gaps": [], "deferred": [], "checklist": [], "logged": False,
             "skipped": None, "error": None}
    action = opts["action"]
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


def default_base(repo):
    """(base, reason) for a launch with no --base in a clean work tree, or None when HEAD needs no review."""
    state = reviewed_tree.push_credit_state(repo)
    if state == reviewed_tree.PUSH_REVIEWED:
        return None
    if state == reviewed_tree.PUSH_CHANGED:
        found = reviewed_tree.reviewable_base(repo)
        if found:
            base, recorded = found
            if recorded:
                return base, "the last reviewed base"
            return base, "the merge base with the branch's upstream"
    parents = script_utils.commit_parents(repo, "HEAD")
    if parents is None or len(parents) < 2:
        return None
    return parents[0], (
        "the first parent of the HEAD merge commit; only the merge's own change is reviewed, "
        "merged-in commits folded out"
    )


def clean_tree_base(repo, plan):
    """The --base when the work tree has no change in scope against HEAD (plan-folder files do not count), else None."""
    changed = sorted(review_loop_plan.base_scope(repo, "HEAD"))
    if plan_format.outside_plan_folder(changed, plan):
        return None
    picked = default_base(repo)
    if picked is None:
        return None
    base, reason = picked
    print(
        f"No --base was given and the work tree has no change in scope: reviewing every change since {base} ({reason})."
    )
    return base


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
    """The plan path relative to the repo root, or '' for no plan."""
    if not given:
        return ""
    relative = script_utils.repo_relative(repo, given)
    if relative is None or not (repo / relative).is_file():
        raise LaunchError(f"--plan {given} is not a file inside the repo {repo}")
    return relative


def start_base(repo, base, plan):
    """The commit a new review diffs against: the given base, else the clean-tree default, else HEAD; then
    resolved with merge commits folded out."""
    if base is None:
        with contextlib.redirect_stdout(sys.stderr):
            base = clean_tree_base(pathlib.Path(repo), plan or "")
    if base is None:
        return "HEAD"
    return resolved_base(repo, base).used


def full_check_command(repo, state_path, base, plan, phase, ci_gate):
    """The shell command that runs full_check.py for this review. `base` is the folded base, or None when the caller
    gave no --base."""
    log_file = os.path.join(os.path.dirname(state_path), FULL_CHECK_LOG_NAME)
    argv = [sys.executable, FULL_CHECK, repo, "--log", log_file]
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


def main(argv=None):
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--harness", required=True, choices=sorted(HARNESS_BIN))
    parser.add_argument("--repo", default=".")
    parser.add_argument(
        "--base",
        default=None,
        help=("default: HEAD, or with no change in scope the last reviewed base or the branch's upstream merge base, "
              "as live /review"),
    )
    parser.add_argument("--state", required=True)
    check_group = parser.add_mutually_exclusive_group()
    check_group.add_argument("--check", default=None)
    check_group.add_argument(
        "--full-check",
        action="store_true",
        help="run full_check.py as the check command, with this run's base, plan and phase",
    )
    parser.add_argument("--ci-gate", default=None, help="with --full-check: a CI run the user ruled is the test gate")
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
    parser.add_argument("--resume", action="store_true", help="resume an existing state file without restarting")
    parser.add_argument(
        "--findings",
        default=None,
        help="JSON findings file matching review_core schema to seed round one (fix before review, for /fix)",
    )
    parser.add_argument(
        "--criteria",
        default=None,
        help="a ticket, task dir or plan: after a clean loop, plan-verifier checks its criteria and logs its verdicts",
    )
    args = parser.parse_args(argv)
    if args.max_rounds < review_core.MIN_ROUNDS:
        parser.error(f"--max-rounds must be at least {review_core.MIN_ROUNDS}")
    if args.ci_gate and not args.full_check:
        parser.error("--ci-gate needs --full-check")
    repo = os.path.abspath(args.repo)
    state_path = os.path.abspath(args.state)
    record_driver_pid(repo)
    notes = args.notes
    if args.notes_file:
        notes = pathlib.Path(args.notes_file).read_text(encoding="utf-8")
    base = args.base
    try:
        plan = launch_plan(pathlib.Path(repo), args.plan) or None
        if not (args.resume and os.path.isfile(state_path)):
            base = start_base(repo, args.base, plan)
        criteria = None if args.criteria is None else criteria_inputs(repo, args.criteria)
    except LaunchError as error:
        print(f"review_driver: {error}", file=sys.stderr)
        return 2
    check_cmd = args.check
    if args.full_check:
        folded_base = base if args.base else None
        check_cmd = full_check_command(repo, state_path, folded_base, plan, args.phase, args.ci_gate)
    result = drive_review(
        args.harness,
        repo,
        base,
        state_path,
        check_cmd=check_cmd,
        notes=notes,
        plan=plan,
        phase=args.phase,
        max_rounds=args.max_rounds,
        model=args.model,
        review_model=args.review_model,
        fix_model=args.fix_model,
        effort=args.effort,
        agents_dir=args.agents_dir,
        skip_permissions=args.skip_permissions,
        rule_asks=args.rule_asks,
        resume=args.resume,
        findings_path=args.findings,
    )
    reviewed_base = review_base(state_path)
    payload = dict(result)
    if criteria is not None:
        stage_opts = {"action": result, "review_model": args.review_model, "effort": args.effort,
                      "agents_dir": args.agents_dir, "skip_permissions": args.skip_permissions}
        payload["criteria"] = run_criteria_stage(args.harness, repo, reviewed_base, criteria, stage_opts)
    payload["credit"] = record_review_credit(result, repo, reviewed_base, args.harness)
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
