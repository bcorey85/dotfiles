#!/usr/bin/env python3
"""Deterministic, harness-agnostic review-loop state machine (Core of Core-plus-Shell).

Zero LLM calls, zero Claude Code or agy dependencies. Round one's lens text, the UI-path test and the plan's standing
rulings come from the live review loop's modules in this tree. Both harnesses call this plain CLI:

  start   --repo DIR --base REF --state FILE [--check CMD] [--max-rounds 2] [--notes TEXT] [--protected-files F ...]
          [--plan PATH --phase N]
  record  --state FILE --in FINDINGS_JSON
  rule    --state FILE --id FINDING_ID --decision accept|reject [--reason TEXT]
  verify  --state FILE [--skipped SKIPS_JSON]
  check-final --state FILE
  status  --state FILE
  schema
  escape  --state FILE --escape "file=<p>|class=<c>|severity=<s>|gate_missed=<g>|guard=<r>|desc=<one line>"...
          [--lane LANE]        (/fix) log an escape row per fixed file, once
  reply   --state FILE --aikido "<path>:<line>=<comment id>"... [--pr N]
                               (/fix) reply to each Aikido PR comment on the finished loop's outcome, once
"""

import argparse
import base64
import hashlib
import json
import os
import pathlib
import subprocess
import sys
from collections import Counter

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent / folder) for folder in (".", "../lib", "../code")]
import change_removal
import numstat
import review_loop_plan
import reviewed_tree
import script_utils
import source_paths
import standing_rulings
import worktree_snapshot

SMELL_MIN_ADDED_LINES = 40
DEFAULT_MAX_ROUNDS = 2
MIN_ROUNDS = 1
MAX_CHECK_FIX_PASSES = 2
CHECK_STILL_FAILING = "check_still_failing"
NO_ACTIONABLE_FINDINGS = "no_actionable_findings"
ALL_ASKS_REJECTED = "all_asks_rejected"
ALL_FIXES_SKIPPED = "all_fixes_skipped"
CHECK_SETUP_FAULT = "check_setup_fault"
MAX_ROUNDS_REACHED = "max_rounds_reached"
CHANGE_GUTTED = "fix_gutted_change"
STRAY_FILES = "stray_files"
SKIPPED = "skipped"
FIX = "fix"
FIXED = "fixed"
ASK = "ask"
REJECTED = "rejected"
ADVISORY = "advisory"
EMPTY_DIFF = "empty_diff"
CLEAN = "clean"
FIX_REMOVED_CHANGE = "fix_removed_change"
NO_CODE_CHANGE = "no_code_change"
LENSES = {
    "code-reviewer@ui-state": review_loop_plan.LENS_A,
    "code-reviewer@ui-inputs": review_loop_plan.LENS_B,
    "code-reviewer@backend-state": review_loop_plan.BACKEND_LENS_A,
    "code-reviewer@backend-inputs": review_loop_plan.BACKEND_LENS_B,
}
MAX_SNAPSHOT_BYTES = 256 * 1024
VALID_SEVERITIES = (FIX, ASK, ADVISORY)
ACCEPT = "accept"
REJECT = "reject"
VALID_DECISIONS = (ACCEPT, REJECT)
ESCAPE_KEYS = ("file", "class", "severity", "gate_missed", "guard", "desc")
LOG_ESCAPE = pathlib.Path(__file__).resolve().parents[1] / "telemetry" / "log-escape"
DEFAULT_ESCAPE_LANE = "code"

FINDINGS_SCHEMA = {
    "type": "object",
    "required": ["findings"],
    "additionalProperties": False,
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["file", "line", "severity", "title", "detail"],
                "additionalProperties": False,
                "properties": {
                    "file": {"type": "string", "minLength": 1},
                    "line": {"type": "integer", "minimum": 1},
                    "severity": {"type": "string", "enum": list(VALID_SEVERITIES)},
                    "title": {"type": "string", "minLength": 1},
                    "detail": {"type": "string", "minLength": 1},
                    "reviewer": {"type": "string"},
                },
            },
        }
    },
}


def core_git(repo, *args):
    output = script_utils.git_output(repo, *args)
    if output is None:
        raise script_utils.GitCallError(f"git {' '.join(args)} failed in {repo}")
    return output


def resolve_commit(repo, ref):
    return core_git(repo, "rev-parse", ref).strip()


def diff_summary(scope):
    """The files of a `base_scope` result, the untracked ones, the new ones (untracked or added) and the lines added."""
    return {
        "files": sorted(scope),
        "new_files": sorted(path for path, entry in scope.items() if entry[1] in ("??", "A")),
        "untracked": sorted(path for path, entry in scope.items() if entry[1] == "??"),
        "added_lines": sum(entry[0] for entry in scope.values()),
    }


def snapshot_untracked(repo, paths):
    snap = {}
    for rel_path in paths:
        abs_path = os.path.join(repo, rel_path)
        if not os.path.isfile(abs_path) or os.path.getsize(abs_path) > MAX_SNAPSHOT_BYTES:
            continue
        with open(abs_path, "rb") as handle:
            snap[rel_path] = base64.b64encode(handle.read()).decode("ascii")
    return snap


def code_reviewers(summary, round_num):
    """Round one splits code review into two lensed code-reviewers on a multi-file diff of enough added lines; any
    other round, or a smaller diff, sends one plain code-reviewer."""
    files = summary["files"]
    if round_num != 1 or len(files) <= 1 or summary["added_lines"] < review_loop_plan.LENS_SPLIT_MIN_LINES:
        return ["code-reviewer"]
    kind = "ui" if any(source_paths.is_ui_path(rel_path) for rel_path in files) else "backend"
    return [f"code-reviewer@{kind}-state", f"code-reviewer@{kind}-inputs"]


def select_reviewers(summary, round_num=1):
    """The reviewers for a `diff_summary` result: the code-reviewers, the test-reviewer when a test file changed,
    and in round one the smell-reviewer on a diff of SMELL_MIN_ADDED_LINES added lines or a new file."""
    reviewers = code_reviewers(summary, round_num)
    has_test = any("test" in os.path.basename(p).lower() or "/tests/" in f"/{p}" for p in summary["files"])
    if has_test:
        reviewers.append("test-reviewer")
    if round_num == 1 and (summary["added_lines"] >= SMELL_MIN_ADDED_LINES or summary["new_files"]):
        reviewers.append("smell-reviewer")
    return reviewers


def finding_id(item):
    key = f"{item['file']}:{item['line']}:{item['title'].strip().lower()}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:10]


def is_protected_file(rel_path, protected_files):
    base = os.path.basename(rel_path)
    return rel_path in protected_files or base in protected_files


def load_state(state_path):
    with open(state_path, encoding="utf-8") as handle:
        return json.load(handle)


def save_state(state_path, state):
    parent = os.path.dirname(os.path.abspath(state_path))
    os.makedirs(parent, exist_ok=True)
    script_utils.write_text_atomically(state_path, json.dumps(state, indent=2) + "\n")


def next_action(state):
    """Fixes, then the next review round, then the asks: an ask waits for the end of the loop, as in live /review."""
    pending_fixes = [f for f in state["findings"] if f["status"] == FIX]
    if pending_fixes and state["phase"] != "done":
        scope = set(state.get("scope_files", [])) | {f["file"] for f in pending_fixes}
        return {
            "action": "fix",
            "round": state["round"],
            "fixes": pending_fixes,
            "files": sorted(scope),
            "notes": state.get("notes"),
        }
    if state["phase"] == "review" and state["round"] <= state["max_rounds"]:
        return {
            "action": "review",
            "round": state["round"],
            "reviewers": state["reviewers"],
            "lenses": {role: LENSES[role] for role in state["reviewers"] if role in LENSES},
            "prior_issues": state.get("prior_issues", []),
            "fix_diff": state.get("fix_diff_path"),
            "plan": state.get("plan"),
            "phase": state.get("phase_name"),
            "files": state["diff"]["files"],
            "base_commit": state["base_commit"],
            "notes": state.get("notes"),
        }
    pending_asks = [f for f in state["findings"] if f["status"] == ASK]
    if pending_asks:
        return {"action": "ask", "round": state["round"], "asks": pending_asks, "notes": state.get("notes")}
    reason = state.get("done_reason", CLEAN)
    return {
        "action": "done",
        "round": state["round"],
        "reason": reason,
        "failed_check": state["checks"][-1] if reason == CHECK_STILL_FAILING else None,
        "blocker": state.get("blocker"),
        "fixed": [f for f in state["findings"] if f["status"] == FIXED],
        "skipped": [f for f in state["findings"] if f["status"] == SKIPPED],
        "open": [f for f in state["findings"] if f["status"] == FIX],
        "advisory": [f for f in state["findings"] if f["status"] == ADVISORY],
        "rejected": [f for f in state["findings"] if f["status"] == REJECTED],
    }


def change_at_start(repo):
    """What live /review's ChangeUnderReview measures at the loop start, kept in the state: the HEAD and the work
    tree then, and the source lines the change adds."""
    change = review_loop_plan.ChangeUnderReview(repo)
    return {
        "start": change.start,
        "tree": worktree_snapshot.work_tree_tree(repo),
        "added": {rel_path: dict(lines) for rel_path, lines in change.added.items()},
        "files": sorted(change.start_texts),
    }


def gutted_blocker(state):
    """Live /review's stop text when the fix passes removed half or more of the lines the change adds, else None."""
    saved = state.get("change_at_start")
    if not saved:
        return None
    added = {rel_path: Counter(lines) for rel_path, lines in saved["added"].items()}
    start_texts = {
        rel_path: script_utils.git_output(state["repo"], "show", f"{saved['tree']}:{rel_path}") or ""
        for rel_path in saved["files"]
    }
    change = review_loop_plan.ChangeUnderReview.from_saved(state["repo"], saved["start"], added, start_texts)
    removed, written = change.removal()
    if not change_removal.is_gutted(change.added, removed, written):
        return None
    return change_removal.removal_blocker(change.added, removed, written)


def command_start(args):
    if args.max_rounds < MIN_ROUNDS:
        print(f"--max-rounds must be at least {MIN_ROUNDS}", file=sys.stderr)
        return 2
    repo = os.path.abspath(args.repo)
    base_commit = resolve_commit(repo, args.base)
    scope = review_loop_plan.base_scope(repo, base_commit)
    summary = diff_summary(scope)
    state = {
        "repo": repo,
        "base_commit": base_commit,
        "last_fingerprint": reviewed_tree.work_tree_fingerprint(repo, base=base_commit),
        "accepted_tree": worktree_snapshot.work_tree_tree(repo),
        "scope_files": list(summary["files"]),
        "untracked_snapshot": snapshot_untracked(repo, summary["untracked"]),
        "change_at_start": change_at_start(repo) if summary["files"] else None,
        "check_cmd": args.check,
        "notes": args.notes,
        "plan": args.plan,
        "phase_name": args.phase,
        "prior_issues": [],
        "protected_files": sorted(set(args.protected_files or ())),
        "max_rounds": args.max_rounds,
        "round": 1,
        "phase": "review" if summary["files"] else "done",
        "done_reason": None if summary["files"] else EMPTY_DIFF,
        "diff": summary,
        "reviewers": select_reviewers(summary, round_num=1),
        "findings": [],
        "rulings": {},
        "checks": [],
        "failed_check_passes": 0,
    }
    save_state(args.state, state)
    out = {"state": os.path.abspath(args.state), "diff": summary, "next": next_action(state)}
    print(json.dumps(out, indent=2))
    return 0


def validate_one_finding(idx, raw):
    if not isinstance(raw, dict):
        raise ValueError(f"findings[{idx}] is not an object")
    for key in ("file", "line", "severity", "title", "detail"):
        if key not in raw:
            raise ValueError(f"findings[{idx}] missing required key {key!r}")
    if not isinstance(raw["file"], str) or not raw["file"].strip():
        raise ValueError(f"findings[{idx}].file must be a non-empty string")
    if type(raw["line"]) is not int or raw["line"] < 1:
        raise ValueError(f"findings[{idx}].line must be an integer >= 1")
    if raw["severity"] not in VALID_SEVERITIES:
        raise ValueError(f"findings[{idx}].severity {raw['severity']!r} not in {VALID_SEVERITIES}")
    return {
        "file": raw["file"].strip(),
        "line": raw["line"],
        "severity": raw["severity"],
        "title": str(raw["title"]).strip(),
        "detail": str(raw["detail"]).strip(),
        "reviewer": str(raw.get("reviewer", "reviewer")).strip() or "reviewer",
    }


def validate_finding_payload(payload):
    if not isinstance(payload, dict) or not isinstance(payload.get("findings"), list):
        raise ValueError("input must be a JSON object with a 'findings' list")
    return [validate_one_finding(idx, raw) for idx, raw in enumerate(payload["findings"])]


def resolve_finding_status(item, ruling, protected_files):
    if ruling == REJECT:
        return REJECTED
    if ruling == ACCEPT:
        return FIX
    if item["severity"] == FIX and is_protected_file(item["file"], protected_files):
        return ASK
    return item["severity"]


def standing_reword_ruling(state):
    """The plan's first standing ruling that covers rewords, or None with no plan."""
    if not state.get("plan"):
        return None
    plan_path = pathlib.Path(state["repo"]) / state["plan"]
    return standing_rulings.reword_ruling(plan_path)


def apply_standing_ruling(entry, ruling):
    """Settles an ask that only rewords a criterion as a fix when a standing ruling covers rewords."""
    if entry["status"] != ASK or ruling is None:
        return
    if not standing_rulings.impact_rewords_criterion(f"{entry['title']}\n{entry['detail']}"):
        return
    entry["status"] = FIX
    label = standing_rulings.ruling_label(ruling)
    entry["ruling_reason"] = f"covered by the standing ruling by {label}: {ruling['summary']}"


def command_record(args):
    state = load_state(args.state)
    with open(args.input, encoding="utf-8") as handle:
        incoming = validate_finding_payload(json.load(handle))
    standing = standing_reword_ruling(state)
    existing_ids = {item["id"] for item in state["findings"]}
    dropped_missing = []
    added = 0

    for item in incoming:
        if not os.path.isfile(os.path.join(state["repo"], item["file"])):
            dropped_missing.append(item["file"])
            continue
        fid = finding_id(item)
        if fid in existing_ids:
            continue
        status = resolve_finding_status(item, state["rulings"].get(fid), state.get("protected_files", ()))
        entry = {"id": fid, "round": state["round"], "status": status, **item}
        apply_standing_ruling(entry, standing)
        state["findings"].append(entry)
        existing_ids.add(fid)
        added += 1

    has_actionable = any(f["status"] in (FIX, ASK) for f in state["findings"])
    if has_actionable:
        state["phase"] = "fix"
        state["done_reason"] = None
    else:
        stop(state, NO_ACTIONABLE_FINDINGS, None)
        check_final_tree(state)
    state["review_tree"] = worktree_snapshot.work_tree_tree(state["repo"])
    save_state(args.state, state)
    out = {"added": added, "dropped_missing_files": dropped_missing, "next": next_action(state)}
    print(json.dumps(out, indent=2))
    return 0


def command_rule(args):
    state = load_state(args.state)
    matched = next((item for item in state["findings"] if item["id"] == args.id), None)
    if matched is None:
        print(f"unknown finding id: {args.id}", file=sys.stderr)
        return 1
    state["rulings"][args.id] = args.decision
    matched["status"] = FIX if args.decision == ACCEPT else REJECTED
    if args.reason:
        matched["ruling_reason"] = args.reason
    loop_stopped = state["phase"] == "done" and state.get("done_reason") != ALL_ASKS_REJECTED
    has_actionable = any(f["status"] in (FIX, ASK) for f in state["findings"])
    if loop_stopped and args.decision == ACCEPT and state["done_reason"] == MAX_ROUNDS_REACHED:
        state["resume_reason"] = MAX_ROUNDS_REACHED
        state["phase"] = "fix"
    elif not loop_stopped and has_actionable:
        state["phase"] = "fix"
        state["done_reason"] = None
    elif not loop_stopped:
        stop(state, ALL_ASKS_REJECTED, None)
        state["final_check_due"] = final_check_needed(state)
    save_state(args.state, state)
    print(json.dumps({"ruled": args.id, "decision": args.decision, "next": next_action(state)}, indent=2))
    return 0


def put_back(repo, base_commit, rel_paths):
    for rel_path in rel_paths:
        core_git(repo, "checkout", base_commit, "--", rel_path)


def read_pass_bytes(repo, rel_paths):
    """Each path's bytes as the pass left them; None for a file the pass deleted."""
    saved = {}
    for rel_path in rel_paths:
        abs_path = os.path.join(repo, rel_path)
        if not os.path.isfile(abs_path):
            saved[rel_path] = None
            continue
        with open(abs_path, "rb") as handle:
            saved[rel_path] = handle.read()
    return saved


def restore_pass_bytes(repo, saved, rel_paths):
    for rel_path in rel_paths:
        abs_path = os.path.join(repo, rel_path)
        if saved[rel_path] is None:
            if os.path.exists(abs_path):
                os.remove(abs_path)
            continue
        script_utils.write_text_atomically(abs_path, saved[rel_path])


def stray_text(strays, reason, diff_path):
    pronoun = "it" if len(strays) == 1 else "them"
    return (
        f"the fix pass changed existing lines of {', '.join(strays)} outside the review scope and "
        f"{reason.format(it=pronoun)}; the loop put the whole pass back, and its diff is in {diff_path}"
    )


def check_passes(repo, check_cmd):
    return run_check_cmd(repo, check_cmd, 0)["exit_code"] == 0


def paths_differing_from_head(repo, head, *diff_options):
    """The paths whose work tree text differs from `head`, a deleted file and both sides of a rename included."""
    if head is None:
        return set()
    listing = script_utils.git_output(repo, "diff", "--name-only", "-z", "--no-renames", *diff_options, head)
    if listing is None:
        raise script_utils.GitCallError(f"scope guard: `git diff {head}` failed in {repo}")
    return {path for path in listing.split("\0") if path}


def grown_files(repo, base_commit):
    """The files new or grown by added lines only against the base commit, untracked ones included: they are kept
    and join the scope."""
    numstat_text = script_utils.git_output(
        repo, "diff", "--numstat", "-z", "--no-renames", "--diff-filter=AM", base_commit
    )
    if numstat_text is None:
        raise script_utils.GitCallError(f"scope guard: `git diff --numstat {base_commit}` failed in {repo}")
    counts = numstat.changed_lines_by_path(numstat_text)
    grown = {path for path, (added_lines, deleted) in counts.items() if added_lines > 0 and deleted == 0}
    untracked = script_utils.untracked_paths(repo)
    if untracked is None:
        raise script_utils.GitCallError(f"scope guard: `git ls-files --others` failed in {repo}")
    grown.update(untracked)
    return grown


def stray_files(repo, base_commit, allowed_files):
    """The existing files outside the scope whose lines the pass changed or deleted."""
    changed = paths_differing_from_head(repo, base_commit, "--diff-filter=MDT")
    return sorted(changed - allowed_files)


def stray_put_back_reason(repo, base_commit, strays, check_cmd):
    """None when the check shows the fix needs the strays as one unit: it fails with them put back and passes with
    the pass whole. Otherwise why the whole pass goes back."""
    if not check_cmd:
        return "no gate ran to show that the fix needs {it}"
    saved = read_pass_bytes(repo, strays)
    put_back(repo, base_commit, strays)
    passes_without = check_passes(repo, check_cmd)
    restore_pass_bytes(repo, saved, strays)
    if passes_without:
        return "the gate passes without {it}"
    if not check_passes(repo, check_cmd):
        return "the gate fails with {it} and without {it}"
    return None


def put_back_pass(state, state_path):
    """Puts the work tree back to the last tree a verify accepted: every file changed since then, new files removed.
    Saves the diff it undoes beside the state. Returns (the paths put back, the diff path)."""
    repo = state["repo"]
    accepted = state.get("accepted_tree") or state["review_tree"]
    now_tree = worktree_snapshot.work_tree_tree(repo)
    diff_path = f"{os.path.abspath(state_path)}.round{state['round']}-put-back.diff"
    diff_text = core_git(repo, "diff", accepted, now_tree)
    script_utils.write_text_atomically(diff_path, diff_text + "\n")
    listing = core_git(repo, "diff", "--name-only", "-z", "--no-renames", accepted, now_tree)
    touched = sorted(path for path in listing.split("\0") if path)
    if not touched:
        return [], diff_path
    tree_listing = core_git(repo, "--literal-pathspecs", "ls-tree", "-r", "-z", "--name-only", accepted, "--", *touched)
    in_accepted = [path for path in tree_listing.split("\0") if path]
    if in_accepted:
        core_git(repo, "--literal-pathspecs", "restore", f"--source={accepted}", "--worktree", "--", *in_accepted)
    for rel_path in sorted(set(touched) - set(in_accepted)):
        abs_path = os.path.join(repo, rel_path)
        if os.path.lexists(abs_path):
            os.remove(abs_path)
    return touched, diff_path


def guard_outside_writes(state, state_path, allowed_files):
    """Live /review's stray-file gate. A pass that changed existing lines outside the scope is kept whole when the
    check shows the fix needs those files, and put back whole otherwise, so the loop never ends on a tree whose
    in-scope edits call code the put-back removed. Returns (the verify output fields, the stop text or None)."""
    repo, base_commit = state["repo"], state["base_commit"]
    strays = stray_files(repo, base_commit, allowed_files)
    reason = stray_put_back_reason(repo, base_commit, strays, state.get("check_cmd")) if strays else None
    if reason is None:
        return {"reverted_outside_scope": [], "kept_outside_scope": strays, "put_back_pass": []}, None
    touched, diff_path = put_back_pass(state, state_path)
    out = {"reverted_outside_scope": strays, "kept_outside_scope": [], "put_back_pass": touched}
    return out, stray_text(strays, reason, diff_path)


def restore_deleted_untracked(repo, snapshot, fix_targets):
    restored = []
    for rel_path, encoded in snapshot.items():
        if rel_path in fix_targets:
            continue
        abs_path = os.path.join(repo, rel_path)
        if os.path.exists(abs_path):
            continue
        os.makedirs(os.path.dirname(abs_path), exist_ok=True)
        script_utils.write_text_atomically(abs_path, base64.b64decode(encoded))
        restored.append(rel_path)
    return sorted(restored)


def run_check_cmd(repo, check_cmd, round_num):
    if not check_cmd:
        return None
    proc = subprocess.run(check_cmd, cwd=repo, shell=True, capture_output=True, text=True)
    return {
        "round": round_num,
        "cmd": check_cmd,
        "exit_code": proc.returncode,
        "tail": (proc.stdout + "\n" + proc.stderr).strip()[-1000:],
    }


def latest_check_run_id(repo):
    import full_check_receipt

    started, _rows = full_check_receipt.latest_run(repo)
    return started.get("run_id") if started else None


def final_check_needed(state):
    """True when the ending has a check command and no receipt valid for the tree."""
    import full_check_receipt

    if not state.get("check_cmd"):
        return False
    return full_check_receipt.receipt_problem(state["repo"], accepts_skipped=True) is not None


def command_check_final(args):
    """Runs the final check `rule` marked due, then clears the mark. The driver calls it on --resume: a ruling call
    is a short foreground command and must not run a suite."""
    state = load_state(args.state)
    if state.get("final_check_due"):
        check_final_tree(state)
        state["final_check_due"] = False
        save_state(args.state, state)
    print(json.dumps({"next": next_action(state)}, indent=2))
    return 0


def check_final_tree(state):
    """Runs the check command once at an ending no verify pass checked (zero findings, every ask rejected), so a
    full_check.py check leaves the receipt the credit needs. A receipt already valid for the tree, or no check
    command, runs nothing. The result never changes the ending: credit is refused when no valid receipt results."""
    if not final_check_needed(state):
        return
    check_result = run_check_cmd(state["repo"], state.get("check_cmd"), state["round"])
    if check_result is not None:
        state["checks"].append(check_result)


def unrunnable_check_result(repo, run_id_before):
    """The result line of a full_check.py run this verify started when it hit a setup fault, else None. A failure the
    fixer can act on, a check that is not full_check.py and a receipt left by an earlier run give None."""
    import full_check
    import full_check_receipt

    started, rows = full_check_receipt.latest_run(repo)
    if started is None or started.get("run_id") == run_id_before:
        return None
    finished = next((row for row in reversed(rows) if row.get("kind") == full_check_receipt.FINISHED), None)
    if finished is None:
        return None
    result = finished.get("result") or ""
    if full_check.is_setup_fault_result(result):
        return result
    return None


def record_check_failure(state, check_result):
    """A fix pass for the failing check, or past MAX_CHECK_FIX_PASSES in a row, done with the check named."""
    state["failed_check_passes"] = state.get("failed_check_passes", 0) + 1
    if state["failed_check_passes"] <= MAX_CHECK_FIX_PASSES:
        files = sorted(state.get("scope_files", []))
        return {"action": "fix_checks", "round": state["round"], "check": check_result, "files": files,
                "notes": state.get("notes")}
    stop(state, CHECK_STILL_FAILING, None)
    return next_action(state)


def round_prior_issues(findings, round_num):
    """The round's findings as the next reviewers' prior issues, in live /review's form: fixed, or skipped with the
    ruling's reason."""
    entries = []
    for item in findings:
        if item["round"] != round_num or item["status"] not in (FIXED, REJECTED, SKIPPED):
            continue
        entry = {"issue": f"{item['title']}: {item['detail']}", "status": FIXED, "file": item["file"]}
        if item["status"] == REJECTED:
            entry["status"] = SKIPPED
            entry["reason"] = item.get("ruling_reason") or "ruled reject"
        if item["status"] == SKIPPED:
            entry["status"] = SKIPPED
            entry["reason"] = item["skip_reason"]
        entries.append(entry)
    return entries


def read_skips(skips_path):
    """{finding id: the coder's SKIPPED line} from the --skipped JSON file; {} with none given."""
    if not skips_path:
        return {}
    with open(skips_path, encoding="utf-8") as handle:
        payload = json.load(handle)
    skips = payload.get("skipped") if isinstance(payload, dict) else None
    if not isinstance(skips, dict):
        raise ValueError(f"{skips_path}: expected a JSON object with a 'skipped' object of finding id to reason")
    return skips


def write_fix_diff(state, state_path):
    """The diff from the tree the round's reviewers read to the tree now, saved beside the state for the next
    round's reviewers, as live /review's plan_second_round does."""
    now_tree = worktree_snapshot.work_tree_tree(state["repo"])
    diff_text = core_git(state["repo"], "diff", state["review_tree"], now_tree)
    diff_path = f"{os.path.abspath(state_path)}.round{state['round']}-fix.diff"
    script_utils.write_text_atomically(diff_path, diff_text)
    return diff_path


def apply_skips(state, skips):
    """Marks each open fix finding the coder skipped as SKIPPED with its reason."""
    for item in state["findings"]:
        if item["status"] == FIX and item["id"] in skips:
            item["status"] = SKIPPED
            item["skip_reason"] = skips[item["id"]]


def settle_fixes(state, skips):
    apply_skips(state, skips)
    for item in state["findings"]:
        if item["status"] == FIX:
            item["status"] = FIXED


def fixed_files(state):
    return {item["file"] for item in state["findings"] if item["status"] == FIXED}


def failed_check_step(state, check_result, unrunnable):
    """The next action after a failing check: a stop naming the result when the check could not run, else a fix pass
    for it."""
    if not unrunnable:
        return record_check_failure(state, check_result)
    stop(state, CHECK_SETUP_FAULT, f"the check could not run, so no fix pass can make it pass: {unrunnable}")
    return next_action(state)


def end_unchanged_pass(state, pending_skips):
    """Stops a loop whose fix pass changed nothing: ALL_FIXES_SKIPPED when the coder skipped every open fix finding
    (the check, when there is one, has already run this pass), else NO_CODE_CHANGE."""
    had_fixes = any(f["status"] == FIX for f in state["findings"])
    apply_skips(state, pending_skips)
    every_fix_skipped = had_fixes and not any(f["status"] == FIX for f in state["findings"])
    resume_reason = state.pop("resume_reason", None)
    end_reason = ALL_FIXES_SKIPPED if every_fix_skipped else NO_CODE_CHANGE
    stop(state, resume_reason or end_reason, None)


def stop(state, reason, blocker):
    state["phase"] = "done"
    state["done_reason"] = reason
    state["blocker"] = blocker


def command_verify(args):
    state = load_state(args.state)
    pending_skips = state.setdefault("pending_skips", {})
    pending_skips.update(read_skips(args.skipped))
    repo = state["repo"]
    base_commit = state["base_commit"]
    fix_targets = {f["file"] for f in state["findings"] if f["status"] == FIX}
    grown = grown_files(repo, base_commit)
    allowed_files = set(state.get("scope_files", [])) | fix_targets | grown
    restored = restore_deleted_untracked(repo, state.get("untracked_snapshot", {}), fix_targets)
    out, stray_blocker = guard_outside_writes(state, args.state, allowed_files)
    out["restored_untracked"] = restored
    out["kept_grown_files"] = sorted(grown - set(state.get("scope_files", [])) - fix_targets)

    new_fp = reviewed_tree.work_tree_fingerprint(repo, base=base_commit)
    changed_since_review = new_fp != state["last_fingerprint"]
    out["changed_since_review"] = changed_since_review
    scope = review_loop_plan.base_scope(repo, base_commit)
    summary = diff_summary(scope)

    blocker = stray_blocker
    reason = STRAY_FILES
    if blocker is None:
        blocker = gutted_blocker(state)
        reason = CHANGE_GUTTED
    if blocker is not None:
        stop(state, reason, blocker)
        save_state(args.state, state)
        print(json.dumps({**out, "check": None, "next": next_action(state)}, indent=2))
        return 0

    run_id_before = latest_check_run_id(repo)
    check_result = run_check_cmd(repo, state.get("check_cmd"), state["round"])
    out["check"] = check_result
    if check_result is not None:
        state["checks"].append(check_result)
        if check_result["exit_code"] != 0:
            next_step = failed_check_step(state, check_result, unrunnable_check_result(repo, run_id_before))
            save_state(args.state, state)
            print(json.dumps({**out, "next": next_step}, indent=2))
            return 1
        state["failed_check_passes"] = 0

    if changed_since_review and not summary["files"]:
        stop(state, FIX_REMOVED_CHANGE, None)
    elif changed_since_review:
        settle_fixes(state, pending_skips)
        kept = set(out["kept_outside_scope"])
        state["scope_files"] = sorted(set(state.get("scope_files", [])) | fixed_files(state) | grown | kept)
        state["accepted_tree"] = worktree_snapshot.work_tree_tree(repo)
        state["prior_issues"] = round_prior_issues(state["findings"], state["round"])
        state["last_fingerprint"] = new_fp
        state["diff"] = summary
        resume_reason = state.pop("resume_reason", None)
        if resume_reason:
            stop(state, resume_reason, None)
        elif state["round"] < state["max_rounds"]:
            if state.get("review_tree"):
                state["fix_diff_path"] = write_fix_diff(state, args.state)
            state["round"] += 1
            state["reviewers"] = select_reviewers(summary, round_num=state["round"])
            state["phase"] = "review"
        else:
            state["reviewers"] = select_reviewers(summary, round_num=state["round"])
            stop(state, MAX_ROUNDS_REACHED, None)
    else:
        end_unchanged_pass(state, pending_skips)
    state["pending_skips"] = {}

    save_state(args.state, state)
    print(json.dumps({**out, "next": next_action(state)}, indent=2))
    return 0


def command_status(args):
    state = load_state(args.state)
    print(json.dumps({"round": state["round"], "phase": state["phase"], "next": next_action(state)}, indent=2))
    return 0


def command_schema(args):
    print(json.dumps(FINDINGS_SCHEMA, indent=2))
    return 0


def escape_spec(spec):
    """The fields of one --escape value: |-separated key=value parts, every ESCAPE_KEYS key given, plus `lane`."""
    fields = {}
    for part in spec.split("|"):
        name, separator, value = part.partition("=")
        if not separator:
            raise argparse.ArgumentTypeError(f"--escape part {part!r} is not key=value (separate parts with |)")
        fields[name.strip()] = value.strip()
    missing = [name for name in ESCAPE_KEYS if not fields.get(name)]
    if missing:
        raise argparse.ArgumentTypeError(f"--escape {spec!r} lacks {', '.join(missing)}")
    extra = sorted(set(fields) - {*ESCAPE_KEYS, "lane"})
    if extra:
        raise argparse.ArgumentTypeError(f"--escape has unknown keys: {', '.join(extra)}")
    return fields


def aikido_target(spec):
    """{path, line, comment_id} of one --aikido value `<path>:<line>=<numeric comment id>`."""
    target, separator, comment_id = spec.rpartition("=")
    path, _, line = target.rpartition(":")
    comment_id = comment_id.strip()
    if not separator or not path or not line.strip().isdigit() or not comment_id.isdigit():
        raise argparse.ArgumentTypeError(f"--aikido {spec!r} is not <path>:<line>=<numeric comment id>")
    return {"path": script_utils.normalize_path(path), "line": int(line), "comment_id": comment_id}


def log_escape(state, fields, lane):
    """One note on the escape row for a fixed file: logged, already logged, not fixed, or the log failure."""
    named_file = script_utils.normalize_path(fields["file"])
    fixed = {item["file"] for item in state["findings"] if item["status"] == FIXED}
    if named_file not in fixed:
        return f"escape for {named_file} not logged: no fixed finding names that file (not applied)."
    logged = state.setdefault("escapes_logged", [])
    if named_file in logged:
        return f"escape for {named_file} already logged: skipped."
    repo = state["repo"]
    command = [
        "bash", str(LOG_ESCAPE), f"repo={script_utils.repo_name(repo)}", "stage_found=walkthrough",
        f"gate_missed={fields['gate_missed']}", f"class={fields['class']}", f"severity={fields['severity']}",
        f"lane={fields.get('lane') or lane}", f"guard={fields['guard']}", "miss_reason=unknown",
        f"desc={script_utils.one_line(fields['desc'])}", f"file={named_file}",
    ]
    code, output = script_utils.run_command(command, cwd=repo)
    if code != 0:
        return f"escape log FAILED for {named_file}: {output}. Mention it and continue."
    logged.append(named_file)
    return f"escape logged for {named_file} (guard={fields['guard']})"


def command_escape(args):
    state = load_state(args.state)
    if state.get("blocker"):
        notes = ["escape rows skipped: the loop stopped on a blocker, so no fix was applied."]
    else:
        notes = [log_escape(state, fields, args.lane) for fields in args.escape]
    save_state(args.state, state)
    print(json.dumps({"notes": notes}, indent=2))
    return 0


def aikido_reply(state, target):
    """The reply text for one Aikido comment: fixed, ignored with the skip or ruling reason, or not fixed."""
    loop_end = state.get("done_reason") or state["phase"]
    for item in state["findings"]:
        if (item["file"], item["line"]) != (target["path"], target["line"]):
            continue
        if item["status"] == FIXED:
            return f"Fixed — {script_utils.one_line(item['title'], 160)}"
        if item["status"] == REJECTED:
            reason = item.get("ruling_reason") or "ruled reject"
            return f"@AikidoSec ignore: {script_utils.one_line(reason, 200)}"
        if item["status"] == SKIPPED:
            return f"@AikidoSec ignore: {script_utils.one_line(item['skip_reason'], 200)}"
        return f"Not fixed in this pass: {loop_end} — {script_utils.one_line(item['title'], 160)}"
    return f"Not fixed in this pass: {loop_end} — no matching finding"


def pr_number_arg(value):
    if not value.isdigit():
        raise argparse.ArgumentTypeError(f"--pr {value!r} is not a PR number")
    return value


def pr_slug_and_number(gh, repo, pr_number):
    """(repo slug, PR number, failure text or ""). With no --pr, gh asks the current branch for its PR."""
    code, slug = script_utils.run_command(
        [gh, "repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner"], cwd=repo
    )
    if code != 0:
        return "", "", f"gh could not name the repo: {script_utils.one_line(slug, 160)}"
    if pr_number:
        return slug, pr_number, ""
    code, number = script_utils.run_command([gh, "pr", "view", "--json", "number", "--jq", ".number"], cwd=repo)
    if code != 0:
        return "", "", f"gh could not name the PR: {script_utils.one_line(number, 160)}"
    return slug, number, ""


def command_reply(args):
    state = load_state(args.state)
    if next_action(state)["action"] != "done":
        print("reply: the loop has not ended; reply once review_driver.py ends on action done", file=sys.stderr)
        return 2
    posted = state.setdefault("aikido_posted", {})
    replies = [f"{posted[t['comment_id']]} (already posted)" for t in args.aikido if t["comment_id"] in posted]
    pending = [target for target in args.aikido if target["comment_id"] not in posted]
    failures = []
    if pending:
        gh = os.environ.get("REVIEW_CORE_GH", "gh")
        slug, pr_number, failure = pr_slug_and_number(gh, state["repo"], args.pr)
        if failure:
            pending = []
            failures.append(f"Aikido replies NOT posted: {failure}. Report it and continue.")
        for target in pending:
            reply = aikido_reply(state, target)
            where = f"{target['path']}:{target['line']}"
            endpoint = f"repos/{slug}/pulls/{pr_number}/comments/{target['comment_id']}/replies"
            code, output = script_utils.run_command(
                [gh, "api", "--method", "POST", endpoint, "-f", f"body={reply}"], cwd=state["repo"]
            )
            if code != 0:
                failures.append(f"{where} reply FAILED: {script_utils.one_line(output, 160)}")
                continue
            posted[target["comment_id"]] = f"{where}: {reply}"
            replies.append(posted[target["comment_id"]])
    save_state(args.state, state)
    print(json.dumps({"replies": replies, "failures": failures}, indent=2))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    p_start = sub.add_parser("start", help="initialize review state from git diff")
    p_start.add_argument("--repo", default=".")
    p_start.add_argument("--base", default="HEAD")
    p_start.add_argument("--state", required=True)
    p_start.add_argument("--check", default=None, help="optional repo test/lint check command")
    p_start.add_argument("--notes", default=None, help="optional caller run notes passed to reviewers and fixers")
    p_start.add_argument(
        "--protected-files",
        nargs="*",
        default=(),
        help="harness-supplied basenames or paths whose fix findings downgrade to ask",
    )
    p_start.add_argument("--max-rounds", type=int, default=DEFAULT_MAX_ROUNDS)
    p_start.add_argument("--plan", default=None, help="repo-relative plan path: reviewers get its brief and rulings")
    p_start.add_argument("--phase", default=None, help="the plan phase under review")
    p_start.set_defaults(func=command_start)

    p_record = sub.add_parser("record", help="validate and record reviewer findings JSON")
    p_record.add_argument("--state", required=True)
    p_record.add_argument("--in", dest="input", required=True)
    p_record.set_defaults(func=command_record)

    p_rule = sub.add_parser("rule", help="record accept/reject ruling on an ask finding")
    p_rule.add_argument("--state", required=True)
    p_rule.add_argument("--id", required=True)
    p_rule.add_argument("--decision", required=True, choices=VALID_DECISIONS)
    p_rule.add_argument("--reason", default=None)
    p_rule.set_defaults(func=command_rule)

    p_verify = sub.add_parser("verify", help="verify fix pass, run check command, advance round")
    p_verify.add_argument("--state", required=True)
    p_verify.add_argument("--skipped", default=None, help="JSON file: {\"skipped\": {finding id: coder's reason}}")
    p_verify.set_defaults(func=command_verify)

    p_final = sub.add_parser("check-final", help="run the final check a rule marked due, then clear the mark")
    p_final.add_argument("--state", required=True)
    p_final.set_defaults(func=command_check_final)

    p_status = sub.add_parser("status", help="print current state and next action")
    p_status.add_argument("--state", required=True)
    p_status.set_defaults(func=command_status)

    p_schema = sub.add_parser("schema", help="print strict findings JSON Schema")
    p_schema.set_defaults(func=command_schema)

    p_escape = sub.add_parser("escape", help="/fix: log an escape row for each fixed file the user reported")
    p_escape.add_argument("--state", required=True)
    p_escape.add_argument("--escape", action="append", required=True, type=escape_spec)
    p_escape.add_argument("--lane", default=DEFAULT_ESCAPE_LANE)
    p_escape.set_defaults(func=command_escape)

    p_reply = sub.add_parser("reply", help="/fix: reply to each Aikido PR comment on the loop's outcome")
    p_reply.add_argument("--state", required=True)
    p_reply.add_argument("--aikido", action="append", required=True, type=aikido_target)
    p_reply.add_argument("--pr", default=None, type=pr_number_arg, help="the comments' PR; default: the branch's")
    p_reply.set_defaults(func=command_reply)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
