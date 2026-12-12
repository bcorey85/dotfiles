#!/usr/bin/env python3
"""Deterministic, harness-agnostic review-loop state machine (Core of Core-plus-Shell).

Zero LLM calls, zero Claude Code or agy dependencies. Round one's lens text, the lens kind and the plan's standing
rulings come from the live review loop's modules in this tree. Both harnesses call this plain CLI:

  start   --repo DIR --base REF --state FILE [--check CMD] [--max-rounds 2] [--notes TEXT] [--protected-files F ...]
          [--plan PATH --phase N] [--lane LANE --scope SCOPE]   a lane opts the loop in to writing its rows
          [--seeded-findings-follow]   an empty diff writes no metrics row at start; the `record --seeded` that
          follows writes it, or reopens the loop when a seeded finding is actionable
  set-notes --state FILE --notes TEXT      replace the saved run notes (a resumed run's new feedback)
  check-labels --finding SEVERITY LEVEL RULE_ID CLASS ...   one --finding per row of one reviewer report
  record  --state FILE --in FINDINGS_JSON [--seeded]   seeded findings get no finding or run rows
  rule   --state FILE --id FINDING_ID --ruling accept|reject [--reason TEXT] [--ruled-by user|session]
  verify  --state FILE [--skipped SKIPS_JSON]
  check-final --state FILE
  schema
"""

import argparse
import base64
import hashlib
import json
import os
import pathlib
import secrets
import sys
from collections import Counter

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent / folder) for folder in (".", "../lib", "../code")]
import ask_outcome_words
import change_removal
import full_check_receipt
import plan_impact
import review_loop_plan
import review_row_vocab
import review_rows
import reviewed_tree
import ruled_change_text
import script_utils
import signoff_lines
import standing_rulings
import stray_guard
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
SKIPPED = "skipped"
FIX = "fix"
FIXED = "fixed"
ASK = "ask"
REJECTED = "rejected"
ADVISORY = "advisory"
EMPTY_DIFF = "empty_diff"
FIX_REMOVED_CHANGE = "fix_removed_change"
NO_CODE_CHANGE = "no_code_change"
MAX_SNAPSHOT_BYTES = 256 * 1024
VALID_SEVERITIES = (FIX, ASK, ADVISORY)
ACCEPT = "accept"
REJECT = "reject"
VALID_RULINGS = (ACCEPT, REJECT)
SKIPPED_BY_CODER = "coder"
RULED_BY_USER = "user"
RULED_BY_SESSION = "session"
RULERS = (RULED_BY_USER, RULED_BY_SESSION)
# Two findings make the same claim when their titles are at least this much alike (`text_similarity`).
SAME_CLAIM_RATIO = 0.6
# The statuses of an earlier round's finding that a repeat of each status merges into: an advisory already shown, an
# ask still open or already ruled out. A fixed finding is never one: its repeat says the fix did not hold.
CARRIED_STATUSES = {ADVISORY: (ADVISORY,), ASK: (ASK, REJECTED)}

FINDINGS_SCHEMA = {
    "type": "object",
    "required": ["findings"],
    "additionalProperties": False,
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["file", "line", "severity", "title", "detail", "level", "rule_id", "class"],
                "additionalProperties": False,
                "properties": {
                    "file": {"type": "string", "minLength": 1},
                    "line": {"type": "integer", "minimum": 1},
                    "severity": {"type": "string", "enum": list(VALID_SEVERITIES)},
                    "level": {"type": "string", "enum": list(review_row_vocab.LEVELS)},
                    "rule_id": {"type": "string", "minLength": 1},
                    "class": {"type": "string", "enum": list(review_row_vocab.FINDING_CLASSES)},
                    "title": {"type": "string", "minLength": 1},
                    "detail": {"type": "string", "minLength": 1},
                    "reviewer": {"type": "string"},
                    "plan_impact": plan_impact.JSON_SCHEMA,
                },
            },
        }
    },
}


def resolve_commit(repo, ref):
    return stray_guard.core_git(repo, "rev-parse", ref).strip()


def diff_summary(scope, repo):
    """The files of a `base_scope` result, the untracked ones, the new ones (untracked or added), the lines added, and
    whether `repo` tracks a glossary."""
    return {
        "files": sorted(scope),
        "glossary": bool(review_loop_plan.domain_sources(repo, None)),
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
    other round, or a smaller diff, sends one plain code-reviewer. A mixed UI+backend diff gets the mixed pair."""
    files = summary["files"]
    if round_num != 1 or len(files) <= 1 or summary["added_lines"] < review_loop_plan.LENS_SPLIT_MIN_LINES:
        return ["code-reviewer"]
    kind = review_loop_plan.lens_kind(files)
    return [f"code-reviewer@{kind}-state", f"code-reviewer@{kind}-inputs"]


def select_reviewers(summary, round_num=1, scope=None):
    """The reviewers for a `diff_summary` result: the code-reviewers, the docs-reviewer, the test-reviewer when a test
    file changed, and in round one the smell-reviewer on a diff of SMELL_MIN_ADDED_LINES added lines or a new file. A
    phase-scope loop runs the test-reviewer alone; every other scope adds code and docs review."""
    has_test = any("test" in os.path.basename(p).lower() or "/tests/" in f"/{p}" for p in summary["files"])
    if scope == review_row_vocab.SCOPE_PHASE:
        return ["test-reviewer"] if has_test else []
    reviewers = [*code_reviewers(summary, round_num), "docs-reviewer"]
    if has_test:
        reviewers.append("test-reviewer")
    if summary.get("glossary"):
        reviewers.append("domain-language-reviewer")
    if round_num == 1 and (summary["added_lines"] >= SMELL_MIN_ADDED_LINES or summary["new_files"]):
        reviewers.append("smell-reviewer")
    return reviewers


def finding_id(item):
    key = f"{item['file']}:{item['line']}:{item['title'].strip().lower()}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:10]


def earlier_copy(entry, findings):
    """The saved finding `entry` repeats, or None: one of the same round on the same file and line with the same
    claim, or for an advisory or an ask, a CARRIED_STATUSES finding of an earlier round on the same file with the
    same claim, whatever line it sits on now."""
    for saved in findings:
        if saved["file"] != entry["file"]:
            continue
        alike = script_utils.text_similarity(saved["title"].lower(), entry["title"].lower())
        if alike < SAME_CLAIM_RATIO:
            continue
        if saved["round"] == entry["round"] and saved["line"] == entry["line"]:
            return saved
        if saved["round"] < entry["round"] and saved["status"] in CARRIED_STATUSES.get(entry["status"], ()):
            return saved
    return None


def merge_finding(findings, entry):
    """Adds `entry` to `findings` and returns True, or merges it into the saved finding it repeats and returns False.
    A repeat that needs a fix or a ruling takes the place of a saved advisory; any other repeat is dropped.
    The finding that stays lists the other's id in `merged_ids`, so a later round does not raise it again."""
    saved = earlier_copy(entry, findings)
    if saved is None:
        findings.append(entry)
        return True
    if saved["status"] == ADVISORY and entry["status"] != ADVISORY:
        entry["merged_ids"] = [*saved.get("merged_ids", []), saved["id"]]
        if "row_id" in saved:
            entry["row_id"] = saved["row_id"]
        findings[findings.index(saved)] = entry
        return False
    saved.setdefault("merged_ids", []).append(entry["id"])
    return False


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


def save_and_log(state_path, state, reviewed_round=None):
    """Writes the rows the state owes, then saves it. `reviewed_round` is the round whose reviewers were just
    recorded, for the run rows."""
    done = next_action(state)["action"] == "done"
    review_rows.write_rows(state, done, reviewed_round)
    save_state(state_path, state)


def accepted_targets(state):
    accepted = [f for f in state["findings"] if f["status"] in (FIX, FIXED)]
    return stray_guard.finding_targets(state["repo"], accepted)


def round_scope(state, targets):
    """The files a fix pass may change: the review scope and `targets`, the files the accepted findings name."""
    return set(state.get("scope_files", [])) | targets


def next_action(state):
    """Fixes, then the next review round, then the asks: an ask waits for the end of the loop, as in live /review."""
    pending_fixes = [f for f in state["findings"] if f["status"] == FIX]
    if pending_fixes and state["phase"] != "done":
        scope = round_scope(state, accepted_targets(state))
        return {
            "action": "fix",
            "round": state["round"],
            "fixes": pending_fixes,
            "files": sorted(scope),
            "notes": state.get("notes"), "plan": state.get("plan"), "phase": state.get("phase_name"),
        }
    if state["phase"] == "review" and state["round"] <= state["max_rounds"]:
        state_lens, inputs_lens = review_loop_plan.lenses_for_paths(state["diff"]["files"])
        lensed = [role for role in state["reviewers"] if "@" in role]
        return {
            "action": "review",
            "round": state["round"],
            "reviewers": state["reviewers"],
            "lenses": {role: inputs_lens if role.endswith("-inputs") else state_lens for role in lensed},
            "prior_findings": state.get("prior_findings", []),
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
    reason = state["done_reason"]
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


def initial_rows(args):
    """The state's `rows` entry: None for a loop with no lane, else what write_rows needs to log the loop."""
    if args.lane is None:
        return None
    phase = args.phase if args.scope == review_row_vocab.SCOPE_PHASE else None
    return {
        "lane": args.lane,
        "scope": args.scope,
        "phase": phase,
        "run_key": secrets.token_hex(8),
        "run_rounds_logged": [],
        "metrics_logged": False,
    }


def command_start(args):
    if args.max_rounds < MIN_ROUNDS:
        print(f"--max-rounds must be at least {MIN_ROUNDS}", file=sys.stderr)
        return 2
    if (args.lane is None) != (args.scope is None):
        print("--lane and --scope go together: give both or neither", file=sys.stderr)
        return 2
    repo = os.path.abspath(args.repo)
    base_commit = resolve_commit(repo, args.base)
    scope = review_loop_plan.base_scope(repo, base_commit)
    summary = diff_summary(scope, repo)
    state = {
        "repo": repo,
        "base_commit": base_commit,
        "last_fingerprint": reviewed_tree.work_tree_fingerprint(repo, base=base_commit),
        "accepted_tree": worktree_snapshot.work_tree_tree(repo),
        "start_head": resolve_commit(repo, "HEAD"),
        "scope_files": list(summary["files"]),
        "untracked_snapshot": snapshot_untracked(repo, summary["untracked"]),
        "change_at_start": change_at_start(repo) if summary["files"] else None,
        "check_cmd": args.check,
        "notes": args.notes,
        "plan": args.plan,
        "phase_name": args.phase,
        "prior_findings": [],
        "protected_files": sorted(set(args.protected_files or ())),
        "max_rounds": args.max_rounds,
        "round": 1,
        "phase": "review" if summary["files"] else "done",
        "done_reason": None if summary["files"] else EMPTY_DIFF,
        "diff": summary,
        "review_scope": args.scope,
        "reviewers": select_reviewers(summary, round_num=1, scope=args.scope),
        "findings": [],
        "rulings": {},
        "checks": [],
        "failed_check_passes": 0,
        "rows": initial_rows(args),
    }
    if args.seeded_findings_follow:
        save_state(args.state, state)
    else:
        save_and_log(args.state, state)
    out = {"state": os.path.abspath(args.state), "diff": summary, "next": next_action(state)}
    print(json.dumps(out, indent=2))
    return 0


def graded_fields(idx, raw):
    """Return level, rule_id and class; raise ValueError for invalid fields or a level that disagrees with the
    rule ID."""
    if raw["severity"] not in VALID_SEVERITIES:
        raise ValueError(f"findings[{idx}].severity {raw['severity']!r} not in {VALID_SEVERITIES}")
    for key in (review_row_vocab.LEVEL_KEY, review_row_vocab.CLASS_KEY):
        problem = review_row_vocab.field_problem(key, raw[key])
        if problem:
            raise ValueError(f"findings[{idx}].{problem}")
    rule_id = raw[review_row_vocab.RULE_ID_KEY]
    rule_level = review_row_vocab.defined_rule_level(rule_id)
    if rule_level is None:
        raise ValueError(f"findings[{idx}].rule_id {rule_id!r} is not a defined rule ID")
    if raw[review_row_vocab.LEVEL_KEY] != rule_level:
        raise ValueError(f"findings[{idx}].level must be {rule_level!r} for rule_id {rule_id!r}")
    if raw["class"] in ("test-gap", "weak-assertion") and not (rule_id.startswith("test:") or rule_id == "core:M2"):
        raise ValueError(f"findings[{idx}]: use the test pack for {raw['class']} or core:M2 for a mandatory check; "
                         "classify a live source bug as the bug instead")

    return {
        "level": raw[review_row_vocab.LEVEL_KEY],
        "rule_id": rule_id,
        "class": raw[review_row_vocab.CLASS_KEY],
    }


def validate_one_finding(idx, raw):
    if not isinstance(raw, dict):
        raise ValueError(f"findings[{idx}] is not an object")
    for key in ("file", "line", "severity", "title", "detail", "level", "rule_id", "class"):
        if key not in raw:
            raise ValueError(f"findings[{idx}] missing required key {key!r}")
    if not isinstance(raw["file"], str) or not raw["file"].strip():
        raise ValueError(f"findings[{idx}].file must be a non-empty string")
    if type(raw["line"]) is not int or raw["line"] < 1:
        raise ValueError(f"findings[{idx}].line must be an integer >= 1")
    finding = {
        "file": raw["file"].strip(),
        "line": raw["line"],
        "severity": raw["severity"],
        "title": str(raw["title"]).strip(),
        "detail": str(raw["detail"]).strip(),
        "reviewer": raw["reviewer"].strip() if isinstance(raw.get("reviewer"), str) else "",
        **graded_fields(idx, raw),
    }
    if "plan_impact" in raw:
        record = plan_impact.record_from_fields(raw["plan_impact"])
        finding["plan_impact"] = plan_impact.record_fields(record)
    return finding


def validate_finding_payload(payload, reviewer=None):
    if not isinstance(payload, dict) or not isinstance(payload.get("findings"), list):
        raise ValueError("input must be a JSON object with a 'findings' list")
    findings = [validate_one_finding(idx, raw) for idx, raw in enumerate(payload["findings"])]
    if reviewer is not None:
        for finding in findings:
            finding["reviewer"] = reviewer
    validate_routes(findings)
    return findings


def validate_routes(findings):
    fixes_by = {finding["reviewer"] for finding in findings if finding["severity"] == FIX}
    nit_counts = {}
    for finding in findings:
        author = finding["reviewer"]
        finding["reviewer"] = author or "reviewer"
        severity = finding["severity"]
        is_nit = finding["level"] == review_row_vocab.NIT
        if severity != ASK and is_nit != (severity == ADVISORY):
            raise ValueError(f"{finding['reviewer']}: Keep asks as ask; for other findings, "
                             "use advisory for nits and fix for must-fix or should-fix.")
        if severity != ADVISORY or not author:
            continue
        nit_counts[author] = nit_counts.get(author, 0) + 1
        if author in fixes_by or nit_counts[author] > 2:
            raise ValueError(f"{author}: return at most two nits, and none alongside a fix")


def command_check_labels(args):
    """Check a single dispatch before the live loop merges, filters or reroutes its findings."""
    findings = []
    try:
        for index, (severity, level, rule_id, category) in enumerate(args.finding):
            raw = {"severity": severity, "level": level, "rule_id": rule_id, "class": category}
            findings.append({"reviewer": "reviewer", "severity": severity, **graded_fields(index, raw)})
        validate_routes(findings)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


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
    """Settles an ask whose plan_impact record only rewords an AC as a fix when a standing ruling covers
    rewords. An ask with no plan_impact record stays an ask."""
    if entry["status"] != ASK or ruling is None or not entry.get("plan_impact"):
        return
    record = plan_impact.record_from_fields(entry["plan_impact"])
    if not standing_rulings.impact_rewords_criterion([record]):
        return
    entry["status"] = FIX
    entry["ask_outcome"] = ask_outcome_words.ACCEPTED
    ruled_by = f"Standing ruling by {ruling['who']}"
    entry["ruled_by"] = RULED_BY_SESSION if signoff_lines.is_session_ruled(ruled_by) else RULED_BY_USER
    label = standing_rulings.ruling_label(ruling)
    entry["ruling_reason"] = f"covered by the standing ruling by {label}: {ruling['summary']}"


def command_record(args):
    state = load_state(args.state)
    with open(args.input, encoding="utf-8") as handle:
        incoming = validate_finding_payload(json.load(handle))
    standing = standing_reword_ruling(state)
    existing_ids = {fid for item in state["findings"] for fid in (item["id"], *item.get("merged_ids", []))}
    dropped_missing = []
    added = 0
    merged = 0

    for item in incoming:
        if not os.path.isfile(os.path.join(state["repo"], item["file"])):
            dropped_missing.append(item["file"])
            continue
        fid = finding_id(item)
        if fid in existing_ids:
            continue
        status = resolve_finding_status(item, state["rulings"].get(fid), state.get("protected_files", ()))
        entry = {"id": fid, "round": state["round"], "status": status, **item}
        if args.seeded:
            entry["seeded"] = True
        apply_standing_ruling(entry, standing)
        existing_ids.add(fid)
        if merge_finding(state["findings"], entry):
            added += 1
        else:
            merged += 1

    has_actionable = any(f["status"] in (FIX, ASK) for f in state["findings"])
    if has_actionable:
        state["phase"] = "fix"
        state["done_reason"] = None
    else:
        stop(state, NO_ACTIONABLE_FINDINGS, None)
        check_final_tree(state)
    state["review_tree"] = worktree_snapshot.work_tree_tree(state["repo"])
    reviewed_round = None if args.seeded else state["round"]
    if not args.seeded:
        ran = {review_loop_plan.base_role(role) for role in state["reviewers"]}
        state["reviewers_run"] = sorted(ran.union(state.get("reviewers_run", [])))
    save_and_log(args.state, state, reviewed_round)
    out = {"added": added, "merged": merged, "dropped_missing_files": dropped_missing, "next": next_action(state)}
    print(json.dumps(out, indent=2))
    return 0


def command_rule(args):
    state = load_state(args.state)
    matched = next((item for item in state["findings"] if item["id"] == args.id), None)
    if matched is None:
        print(f"unknown finding id: {args.id}", file=sys.stderr)
        return 1
    state["rulings"][args.id] = args.ruling
    matched["status"] = FIX if args.ruling == ACCEPT else REJECTED
    matched["ask_outcome"] = ask_outcome_words.ACCEPTED if args.ruling == ACCEPT else ask_outcome_words.REJECTED
    matched["ruled_by"] = args.ruled_by
    if args.reason:
        matched["ruling_reason"] = args.reason
    if matched["status"] == FIX and ruled_change_text.is_no_code_ruling(args.reason or ""):
        matched.update(status=SKIPPED, skip_reason=args.reason)
    loop_stopped = state["phase"] == "done" and state.get("done_reason") != ALL_ASKS_REJECTED
    has_actionable = any(f["status"] in (FIX, ASK) for f in state["findings"])
    if loop_stopped and matched["status"] == FIX and state["done_reason"] == MAX_ROUNDS_REACHED:
        state["resume_reason"] = MAX_ROUNDS_REACHED
        state["phase"] = "fix"
        state["accepted_tree"] = worktree_snapshot.work_tree_tree(state["repo"])
    elif not loop_stopped and has_actionable:
        state["phase"] = "fix"
        state["accepted_tree"] = worktree_snapshot.work_tree_tree(state["repo"])
        state["done_reason"] = None
    elif not loop_stopped:
        stop(state, ALL_ASKS_REJECTED, None)
        state["final_check_due"] = final_check_needed(state)
        state["rejected_pending_resume"] = True
    save_and_log(args.state, state)
    print(json.dumps({"ruled": args.id, "ruling": args.ruling, "next": next_action(state)}, indent=2))
    return 0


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


def final_check_needed(state):
    """True when the ending has a check command and no receipt valid for the tree."""
    if not state.get("check_cmd"):
        return False
    return full_check_receipt.receipt_problem(state["repo"], accepts_skipped=True) is not None


def command_check_final(args):
    """Runs the final check `rule` marked due, then clears the mark. The driver calls it on --resume: a ruling call
    is a short foreground command and must not run a suite."""
    state = load_state(args.state)
    if state.get("final_check_due") or state.get("rejected_pending_resume"):
        if state.get("final_check_due"):
            check_final_tree(state)
        state["final_check_due"] = False
        state["rejected_pending_resume"] = False
        save_and_log(args.state, state)
    print(json.dumps({"next": next_action(state)}, indent=2))
    return 0


def check_final_tree(state):
    """Runs the check command once at an ending no verify pass checked (zero findings, every ask rejected), so a
    full_check.py check leaves the receipt the credit needs. A receipt already valid for the tree, or no check
    command, runs nothing. The result never changes the ending: credit is refused when no valid receipt results."""
    if not final_check_needed(state):
        return
    check_result = stray_guard.run_check_cmd(state["repo"], state.get("check_cmd"), state["round"])
    if check_result is not None:
        state["checks"].append(check_result)


def unrunnable_check_result(repo, run_id_before):
    """The result line of a full_check.py run this verify started when it hit a setup-fault, else None. A failure the
    fixer can act on, a check that is not full_check.py and a receipt left by an earlier run give None."""
    import full_check

    rows = full_check_receipt.rows_of_run_since(repo, run_id_before)
    if rows is None:
        return None
    finished = full_check_receipt.finished_row(rows)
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
        scope = round_scope(state, accepted_targets(state))
        files = sorted(scope)
        return {"action": "fix_checks", "round": state["round"], "check": check_result, "files": files,
                "notes": state.get("notes"), "plan": state.get("plan"), "phase": state.get("phase_name")}
    if reviewed_tree.work_tree_fingerprint(state["repo"], base=state["base_commit"]) != state["last_fingerprint"]:
        settle_fixes(state, state["pending_skips"])
    stop(state, CHECK_STILL_FAILING, None)
    return next_action(state)


def round_prior_findings(findings, round_num):
    """The round's findings as the next reviewers' prior findings, in live /review's form: fixed, or skipped with the
    ruling's reason."""
    entries = []
    for item in findings:
        if item["round"] != round_num or item["status"] not in (FIXED, REJECTED, SKIPPED):
            continue
        entry = {"finding": f"{item['title']}: {item['detail']}", "status": FIXED, "file": item["file"]}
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
    return stray_guard.save_tree_diff(state, state_path, state["review_tree"], now_tree, "fix")


def apply_skips(state, skips):
    """Marks each open fix finding the coder skipped as SKIPPED with its reason."""
    for item in state["findings"]:
        if item["status"] == FIX and item["id"] in skips:
            item["status"] = SKIPPED
            item["skip_reason"] = skips[item["id"]]
            item["skipped_by"] = SKIPPED_BY_CODER


def settle_fixes(state, skips):
    apply_skips(state, skips)
    for item in state["findings"]:
        if item["status"] == FIX:
            item["status"] = FIXED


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


def accept_changed_pass(state, state_path, summary, grown, new_fp):
    """Settles the fix findings of a pass that changed the tree, then starts the next review round or stops."""
    settle_fixes(state, state["pending_skips"])
    state["scope_files"] = sorted(set(state.get("scope_files", [])) | grown)
    state["accepted_tree"] = worktree_snapshot.work_tree_tree(state["repo"])
    state["prior_findings"] = round_prior_findings(state["findings"], state["round"])
    state["last_fingerprint"] = new_fp
    state["diff"] = summary
    resume_reason = state.pop("resume_reason", None)
    if resume_reason:
        stop(state, resume_reason, None)
        return
    if state["round"] >= state["max_rounds"]:
        state["reviewers"] = select_reviewers(summary, round_num=state["round"], scope=state.get("review_scope"))
        stop(state, MAX_ROUNDS_REACHED, None)
        return
    state["fix_diff_path"] = write_fix_diff(state, state_path)
    state["round"] += 1
    state["reviewers"] = select_reviewers(summary, round_num=state["round"], scope=state.get("review_scope"))
    state["phase"] = "review"


def command_verify(args):
    state = load_state(args.state)
    pending_skips = state.setdefault("pending_skips", {})
    pending_skips.update(read_skips(args.skipped))
    repo = state["repo"]
    base_commit = state["base_commit"]
    targets = accepted_targets(state)
    scope = round_scope(state, targets)
    grown = stray_guard.grown_paths(repo, base_commit)
    pending_fix_files = {f["file"] for f in state["findings"] if f["status"] == FIX}
    head_moved = stray_guard.foreign_head(repo, state.get("start_head")) is not None
    restored = []
    if not head_moved:
        restored = restore_deleted_untracked(repo, state.get("untracked_snapshot", {}), pending_fix_files)
    log_path = f"{os.path.abspath(args.state)}.check.log"
    run_id_before = full_check_receipt.latest_run_id(repo)
    out, reason, blocker = stray_guard.guard_pass(state, args.state, scope | grown, log_path)
    out["restored_untracked"] = restored
    out["kept_grown_files"] = sorted(grown - scope)

    new_fp = reviewed_tree.work_tree_fingerprint(repo, base=base_commit)
    changed_since_review = new_fp != state["last_fingerprint"]
    out["changed_since_review"] = changed_since_review
    summary = diff_summary(review_loop_plan.base_scope(repo, base_commit), repo)

    if blocker is None:
        blocker = gutted_blocker(state)
        reason = CHANGE_GUTTED
    if blocker is not None:
        stop(state, reason, blocker)
        save_and_log(args.state, state)
        print(json.dumps({**out, "next": next_action(state)}, indent=2))
        return 0

    check_result = out["check"]
    if check_result is None:
        check_result = stray_guard.run_check_cmd(repo, state.get("check_cmd"), state["round"], log_path)
        out["check"] = check_result
    if check_result is not None:
        state["checks"].append(check_result)
        if check_result["exit_code"] != 0:
            next_step = failed_check_step(state, check_result, unrunnable_check_result(repo, run_id_before))
            save_and_log(args.state, state)
            print(json.dumps({**out, "next": next_step}, indent=2))
            return 1
        state["failed_check_passes"] = 0

    if changed_since_review and not summary["files"]:
        stop(state, FIX_REMOVED_CHANGE, None)
    elif changed_since_review:
        accept_changed_pass(state, args.state, summary, grown, new_fp)
    else:
        end_unchanged_pass(state, pending_skips)
    state["pending_skips"] = {}

    save_and_log(args.state, state)
    print(json.dumps({**out, "next": next_action(state)}, indent=2))
    return 0


def command_schema(args):
    print(json.dumps(FINDINGS_SCHEMA, indent=2))
    return 0


def command_set_notes(args):
    state = load_state(args.state)
    state["notes"] = args.notes
    save_state(args.state, state)
    print(json.dumps({"notes": args.notes}, indent=2))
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
    p_start.add_argument("--protected-files", nargs="*", default=(),
                         help="harness-supplied basenames or paths whose fix findings downgrade to ask")
    p_start.add_argument("--max-rounds", type=int, default=DEFAULT_MAX_ROUNDS)
    p_start.add_argument("--plan", default=None, help="repo-relative plan path: reviewers get its brief and rulings")
    p_start.add_argument("--phase", default=None, help="the plan phase under review")
    p_start.add_argument("--lane", default=None, choices=review_row_vocab.LANES,
                         help="the lane this loop's rows are written for; with --scope, opts the loop in to rows")
    p_start.add_argument("--scope", default=None, choices=review_row_vocab.SCOPES, help="the scope of the rows")
    p_start.add_argument("--seeded-findings-follow", action="store_true",
                         help="a `record --seeded` follows: write no metrics row at an empty-diff start")
    p_start.set_defaults(func=command_start)

    p_notes = sub.add_parser("set-notes", help="replace the run notes the reviewers and fixers read")
    p_notes.add_argument("--state", required=True)
    p_notes.add_argument("--notes", required=True)
    p_notes.set_defaults(func=command_set_notes)

    labels = sub.add_parser("check-labels", help="validate one reviewer's labels without changing state")
    labels.add_argument("--finding", nargs=4, action="append", required=True,
                        metavar=("SEVERITY", "LEVEL", "RULE_ID", "CLASS"),
                        help="one per finding; CLASS: " + ", ".join(review_row_vocab.FINDING_CLASSES))
    labels.set_defaults(func=command_check_labels)

    p_record = sub.add_parser("record", help="validate and record reviewer findings JSON")
    p_record.add_argument("--state", required=True)
    p_record.add_argument("--in", dest="input", required=True)
    p_record.add_argument("--seeded", action="store_true", help="the findings came from outside the loop")
    p_record.set_defaults(func=command_record)

    p_rule = sub.add_parser("rule", help="record accept/reject ruling on an ask finding")
    p_rule.add_argument("--state", required=True)
    p_rule.add_argument("--id", required=True)
    p_rule.add_argument("--ruling", required=True, choices=VALID_RULINGS)
    p_rule.add_argument("--reason", default=None)
    p_rule.add_argument("--ruled-by", default=RULED_BY_USER, choices=RULERS)
    p_rule.set_defaults(func=command_rule)

    p_verify = sub.add_parser("verify", help="verify fix pass, run check command, advance round")
    p_verify.add_argument("--state", required=True)
    p_verify.add_argument("--skipped", default=None, help="JSON file: {\"skipped\": {finding id: coder's reason}}")
    p_verify.set_defaults(func=command_verify)

    p_final = sub.add_parser("check-final", help="run the final check a rule marked due, then clear the mark")
    p_final.add_argument("--state", required=True)
    p_final.set_defaults(func=command_check_final)

    p_schema = sub.add_parser("schema", help="print strict findings JSON Schema")
    p_schema.set_defaults(func=command_schema)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
