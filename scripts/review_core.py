#!/usr/bin/env python3
"""Deterministic, harness-agnostic review-loop state machine (Core of Core-plus-Shell).

Zero LLM calls, zero Claude Code or agy dependencies. Round one's lens text, the UI-path test and the plan's standing
rulings come from the live review loop's modules in this tree. Both harnesses call this plain CLI:

  start   --repo DIR --base REF --state FILE [--check CMD] [--max-rounds 2] [--notes TEXT] [--protected-files F ...]
          [--plan PATH --phase N]
  record  --state FILE --in FINDINGS_JSON
  rule    --state FILE --id FINDING_ID --decision accept|reject [--reason TEXT]
  verify  --state FILE
  status  --state FILE
  schema
"""

import argparse
import base64
import hashlib
import json
import os
import pathlib
import subprocess
import sys

import review_toolkit_path  # noqa: F401  (puts the live toolkit folders on sys.path)

# isort: split
import review_loop_plan
import source_paths
import standing_rulings

SMELL_MIN_ADDED_LINES = 40
DEFAULT_MAX_ROUNDS = 2
MAX_CHECK_FIX_PASSES = 2
CHECK_STILL_FAILING = "check_still_failing"
LENSES = {
    "code-reviewer@ui-state": review_loop_plan.LENS_A,
    "code-reviewer@ui-inputs": review_loop_plan.LENS_B,
    "code-reviewer@backend-state": review_loop_plan.BACKEND_LENS_A,
    "code-reviewer@backend-inputs": review_loop_plan.BACKEND_LENS_B,
}
MAX_SNAPSHOT_BYTES = 256 * 1024
VALID_SEVERITIES = ("fix", "ask", "advisory")
VALID_DECISIONS = ("accept", "reject")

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


def run_git(repo, *args):
    proc = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout


def resolve_commit(repo, ref):
    return run_git(repo, "rev-parse", ref).strip()


def diff_summary(repo, base_commit):
    numstat = run_git(repo, "diff", "--numstat", base_commit)
    files = []
    added_lines = 0
    for line in numstat.splitlines():
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        add_str, rel_path = parts[0], parts[2]
        files.append(rel_path)
        if add_str.isdigit():
            added_lines += int(add_str)
    untracked = untracked_files(repo)
    for rel_path in untracked:
        abs_path = os.path.join(repo, rel_path)
        if os.path.isfile(abs_path):
            with open(abs_path, encoding="utf-8", errors="replace") as handle:
                added_lines += sum(1 for _ in handle)
    added_tracked = [
        line.split("\t", 1)[1]
        for line in run_git(repo, "diff", "--name-status", "--diff-filter=A", base_commit).splitlines()
        if "\t" in line
    ]
    return {
        "files": sorted(set(files) | set(untracked)),
        "new_files": sorted(set(added_tracked) | set(untracked)),
        "untracked": untracked,
        "added_lines": added_lines,
    }


def untracked_files(repo):
    status_out = run_git(repo, "status", "--porcelain", "-uall")
    found = [line[3:].strip() for line in status_out.splitlines() if line.startswith("?? ")]
    return sorted(set(found))


def snapshot_untracked(repo, paths):
    snap = {}
    for rel_path in paths:
        abs_path = os.path.join(repo, rel_path)
        if not os.path.isfile(abs_path) or os.path.getsize(abs_path) > MAX_SNAPSHOT_BYTES:
            continue
        with open(abs_path, "rb") as handle:
            snap[rel_path] = base64.b64encode(handle.read()).decode("ascii")
    return snap


def file_digests(repo, rel_paths):
    digests = {}
    for rel_path in rel_paths:
        abs_path = os.path.join(repo, rel_path)
        if not os.path.isfile(abs_path):
            digests[rel_path] = None
            continue
        with open(abs_path, "rb") as handle:
            digests[rel_path] = hashlib.sha256(handle.read()).hexdigest()[:16]
    return digests


def diff_fingerprint(repo, base_commit):
    head = resolve_commit(repo, "HEAD")
    diff_text = run_git(repo, "diff", base_commit)
    status_text = run_git(repo, "status", "--porcelain", "-uall")
    untracked = untracked_files(repo)
    untracked_digests = file_digests(repo, untracked)
    untracked_lines = "\n".join(f"{path}:{untracked_digests.get(path)}" for path in untracked)
    payload = f"{head}\n{status_text}\n{untracked_lines}\n{diff_text}".encode("utf-8", errors="replace")
    return hashlib.sha256(payload).hexdigest()[:16]


def code_reviewers(summary, round_num):
    """Round one splits code review into two lensed code-reviewers on a multi-file diff, as live /review does."""
    files = summary["files"]
    if round_num != 1 or len(files) <= 1 or summary["added_lines"] < review_loop_plan.LENS_SPLIT_MIN_LINES:
        return ["code-reviewer"]
    kind = "ui" if any(source_paths.is_ui_path(rel_path) for rel_path in files) else "backend"
    return [f"code-reviewer@{kind}-state", f"code-reviewer@{kind}-inputs"]


def select_reviewers(summary, round_num=1):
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
    if not protected_files:
        return False
    base = os.path.basename(rel_path)
    return rel_path in protected_files or base in protected_files


def load_state(state_path):
    with open(state_path, encoding="utf-8") as handle:
        return json.load(handle)


def save_state(state_path, state):
    parent = os.path.dirname(os.path.abspath(state_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp_path = state_path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(state, handle, indent=2)
        handle.write("\n")
    os.replace(tmp_path, state_path)


def next_action(state):
    pending_asks = [f for f in state["findings"] if f["status"] == "ask"]
    if pending_asks:
        return {"action": "ask", "round": state["round"], "asks": pending_asks, "notes": state.get("notes")}
    pending_fixes = [f for f in state["findings"] if f["status"] == "fix"]
    if pending_fixes and state["phase"] != "done":
        return {"action": "fix", "round": state["round"], "fixes": pending_fixes, "notes": state.get("notes")}
    if state["phase"] == "review" and state["round"] <= state["max_rounds"]:
        return {
            "action": "review",
            "round": state["round"],
            "reviewers": state["reviewers"],
            "lenses": {role: LENSES[role] for role in state["reviewers"] if role in LENSES},
            "prior_issues": state.get("prior_issues", []),
            "plan": state.get("plan"),
            "phase": state.get("phase_name"),
            "files": state["diff"]["files"],
            "base_commit": state["base_commit"],
            "notes": state.get("notes"),
        }
    reason = state.get("done_reason", "clean")
    return {
        "action": "done",
        "round": state["round"],
        "reason": reason,
        "failed_check": state["checks"][-1] if reason == CHECK_STILL_FAILING else None,
        "fixed": [f for f in state["findings"] if f["status"] == "fixed"],
        "open": [f for f in state["findings"] if f["status"] == "fix"],
        "advisory": [f for f in state["findings"] if f["status"] == "advisory"],
        "rejected": [f for f in state["findings"] if f["status"] == "rejected"],
    }


def cmd_start(args):
    repo = os.path.abspath(args.repo)
    base_commit = resolve_commit(repo, args.base)
    summary = diff_summary(repo, base_commit)
    state = {
        "repo": repo,
        "base": args.base,
        "base_commit": base_commit,
        "start_head": resolve_commit(repo, "HEAD"),
        "last_fingerprint": diff_fingerprint(repo, base_commit),
        "last_digests": file_digests(repo, summary["files"]),
        "last_fix_files": [],
        "scope_files": list(summary["files"]),
        "untracked_snapshot": snapshot_untracked(repo, summary["untracked"]),
        "check_cmd": args.check,
        "notes": args.notes,
        "plan": args.plan,
        "phase_name": args.phase,
        "prior_issues": [],
        "protected_files": sorted(set(args.protected_files or ())),
        "max_rounds": args.max_rounds,
        "round": 1,
        "phase": "review" if summary["files"] else "done",
        "done_reason": None if summary["files"] else "empty_diff",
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
    if ruling == "reject":
        return "rejected"
    if ruling == "accept":
        return "fix"
    if item["severity"] == "fix" and is_protected_file(item["file"], protected_files):
        return "ask"
    return item["severity"]


def standing_reword_ruling(state):
    """The plan's first standing ruling that covers rewords, or None with no plan."""
    if not state.get("plan"):
        return None
    plan_path = pathlib.Path(state["repo"]) / state["plan"]
    return standing_rulings.reword_ruling(plan_path)


def apply_standing_ruling(entry, ruling):
    """Settles an ask that only rewords a criterion as a fix when a standing ruling covers rewords."""
    if entry["status"] != "ask" or ruling is None:
        return
    if not standing_rulings.impact_rewords_criterion(f"{entry['title']}\n{entry['detail']}"):
        return
    entry["status"] = "fix"
    label = standing_rulings.ruling_label(ruling)
    entry["ruling_reason"] = f"covered by the standing ruling by {label}: {ruling['summary']}"


def cmd_record(args):
    state = load_state(args.state)
    with open(args.input, encoding="utf-8") as handle:
        incoming = validate_finding_payload(json.load(handle))
    standing = standing_reword_ruling(state)
    existing_ids = {item["id"] for item in state["findings"]}
    last_fix_files = set(state.get("last_fix_files", []))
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
        if state["round"] > 1 and item["file"] in last_fix_files:
            entry["fix_induced"] = True
        apply_standing_ruling(entry, standing)
        state["findings"].append(entry)
        existing_ids.add(fid)
        added += 1

    has_actionable = any(f["status"] in ("fix", "ask") for f in state["findings"])
    state["phase"] = "fix" if has_actionable else "done"
    if not has_actionable:
        state["done_reason"] = "no_actionable_findings"
    save_state(args.state, state)
    out = {"added": added, "dropped_missing_files": dropped_missing, "next": next_action(state)}
    print(json.dumps(out, indent=2))
    return 0


def cmd_rule(args):
    state = load_state(args.state)
    matched = next((item for item in state["findings"] if item["id"] == args.id), None)
    if matched is None:
        print(f"unknown finding id: {args.id}", file=sys.stderr)
        return 1
    state["rulings"][args.id] = args.decision
    matched["status"] = "fix" if args.decision == "accept" else "rejected"
    if args.reason:
        matched["ruling_reason"] = args.reason
    has_actionable = any(f["status"] in ("fix", "ask") for f in state["findings"])
    state["phase"] = "fix" if has_actionable else "done"
    state["done_reason"] = None if has_actionable else "all_asks_rejected"
    save_state(args.state, state)
    print(json.dumps({"ruled": args.id, "decision": args.decision, "next": next_action(state)}, indent=2))
    return 0


def guard_outside_writes(repo, base_commit, allowed_files):
    modified = [
        line.strip() for line in run_git(repo, "diff", "--name-only", base_commit).splitlines() if line.strip()
    ]
    reverted = []
    for rel_path in modified:
        if rel_path in allowed_files:
            continue
        subprocess.run(["git", "-C", repo, "checkout", base_commit, "--", rel_path], check=True, capture_output=True)
        reverted.append(rel_path)
    for rel_path in untracked_files(repo):
        if rel_path in allowed_files:
            continue
        abs_path = os.path.join(repo, rel_path)
        if os.path.isfile(abs_path):
            os.remove(abs_path)
            reverted.append(rel_path)
    return sorted(reverted)


def restore_deleted_untracked(repo, snapshot, fix_targets):
    restored = []
    for rel_path, encoded in snapshot.items():
        if rel_path in fix_targets:
            continue
        abs_path = os.path.join(repo, rel_path)
        if os.path.exists(abs_path):
            continue
        parent = os.path.dirname(abs_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(abs_path, "wb") as handle:
            handle.write(base64.b64decode(encoded))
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


def changed_files_since(repo, summary_files, prev_digests):
    now = file_digests(repo, summary_files)
    changed = [path for path in summary_files if now.get(path) != prev_digests.get(path)]
    return sorted(changed), now


def record_check_failure(state, check_result):
    """A fix pass for the failing check, or past MAX_CHECK_FIX_PASSES in a row, done with the check named."""
    state["failed_check_passes"] = state.get("failed_check_passes", 0) + 1
    if state["failed_check_passes"] <= MAX_CHECK_FIX_PASSES:
        return {"action": "fix_checks", "round": state["round"], "check": check_result}
    state["phase"] = "done"
    state["done_reason"] = CHECK_STILL_FAILING
    return next_action(state)


def prior_issue_entries(findings, round_num):
    """The round's findings as the next reviewers' prior issues, in live /review's form: fixed, or skipped with the
    ruling's reason."""
    entries = []
    for item in findings:
        if item["round"] != round_num or item["status"] not in ("fixed", "rejected"):
            continue
        entry = {"issue": f"{item['title']}: {item['detail']}", "status": "fixed", "file": item["file"]}
        if item["status"] == "rejected":
            entry["status"] = "skipped"
            entry["reason"] = item.get("ruling_reason") or "ruled reject"
        entries.append(entry)
    return entries


def cmd_verify(args):
    state = load_state(args.state)
    repo = state["repo"]
    base_commit = state["base_commit"]
    fix_targets = {f["file"] for f in state["findings"] if f["status"] == "fix"}
    allowed_files = set(state.get("scope_files", [])) | fix_targets

    reverted = guard_outside_writes(repo, base_commit, allowed_files)
    restored = restore_deleted_untracked(repo, state.get("untracked_snapshot", {}), fix_targets)

    new_fp = diff_fingerprint(repo, base_commit)
    changed_since_review = new_fp != state["last_fingerprint"]
    summary = diff_summary(repo, base_commit)

    check_result = run_check_cmd(repo, state.get("check_cmd"), state["round"])
    if check_result is not None:
        state["checks"].append(check_result)
        if check_result["exit_code"] != 0:
            next_step = record_check_failure(state, check_result)
            save_state(args.state, state)
            out = {
                "changed_since_review": changed_since_review,
                "reverted_outside_scope": reverted,
                "restored_untracked": restored,
                "check": check_result,
                "next": next_step,
            }
            print(json.dumps(out, indent=2))
            return 1
        state["failed_check_passes"] = 0

    if changed_since_review and not summary["files"]:
        state["phase"] = "done"
        state["done_reason"] = "fix_removed_change"
    elif changed_since_review:
        changed_files, now_digests = changed_files_since(repo, summary["files"], state.get("last_digests", {}))
        for item in state["findings"]:
            if item["status"] == "fix":
                item["status"] = "fixed"
        state["prior_issues"] = prior_issue_entries(state["findings"], state["round"])
        state["last_fingerprint"] = new_fp
        state["last_digests"] = now_digests
        state["last_fix_files"] = changed_files
        state["diff"] = summary
        if state["round"] < state["max_rounds"]:
            state["round"] += 1
            state["reviewers"] = select_reviewers(summary, round_num=state["round"])
            state["phase"] = "review"
        else:
            state["reviewers"] = select_reviewers(summary, round_num=state["round"])
            state["phase"] = "done"
            state["done_reason"] = "max_rounds_reached"
    else:
        state["phase"] = "done"
        state["done_reason"] = "no_code_change"

    save_state(args.state, state)
    out = {
        "changed_since_review": changed_since_review,
        "reverted_outside_scope": reverted,
        "restored_untracked": restored,
        "check": check_result,
        "next": next_action(state),
    }
    print(json.dumps(out, indent=2))
    return 0


def cmd_status(args):
    state = load_state(args.state)
    print(json.dumps({"round": state["round"], "phase": state["phase"], "next": next_action(state)}, indent=2))
    return 0


def cmd_schema(args):
    print(json.dumps(FINDINGS_SCHEMA, indent=2))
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
    p_start.set_defaults(func=cmd_start)

    p_record = sub.add_parser("record", help="validate and record reviewer findings JSON")
    p_record.add_argument("--state", required=True)
    p_record.add_argument("--in", dest="input", required=True)
    p_record.set_defaults(func=cmd_record)

    p_rule = sub.add_parser("rule", help="record accept/reject ruling on an ask finding")
    p_rule.add_argument("--state", required=True)
    p_rule.add_argument("--id", required=True)
    p_rule.add_argument("--decision", required=True, choices=VALID_DECISIONS)
    p_rule.add_argument("--reason", default=None)
    p_rule.set_defaults(func=cmd_rule)

    p_verify = sub.add_parser("verify", help="verify fix pass, run check command, advance round")
    p_verify.add_argument("--state", required=True)
    p_verify.set_defaults(func=cmd_verify)

    p_status = sub.add_parser("status", help="print current state and next action")
    p_status.add_argument("--state", required=True)
    p_status.set_defaults(func=cmd_status)

    p_schema = sub.add_parser("schema", help="print strict findings JSON Schema")
    p_schema.set_defaults(func=cmd_schema)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
