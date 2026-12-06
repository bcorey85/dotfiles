#!/usr/bin/env python3
"""Deterministic, harness-agnostic /code phase state machine (Core of Core-plus-Shell).

Zero LLM calls, zero Claude Code or agy dependencies. Both harnesses call this plain CLI:

  prepare  --repo DIR --state FILE [--plan PATH [--phase N]] [--notes TEXT] [--gate-evidence TEXT]
  verify   --repo DIR --state FILE [--check CMD ...]
  advance  --repo DIR --state FILE [--review-status STATUS] [--deviation TEXT ...] [--tick]
  status   --state FILE
"""

import argparse
import json
import pathlib
import subprocess
import sys

import toolkit_path  # noqa: F401  (puts claude/.claude/scripts/{lib,review,code} on sys.path)

# isort: split
import concentration
import gate_commands
import plan_format
import script_utils

CODE_DIR = toolkit_path.TOOLKIT_SCRIPTS / "code"
VALID_REVIEW_STATUSES = ("converged", "deferred", "cap-reached", "critical-blocker", "skipped")
MAX_OUTPUT_CHARS = 4000


def run_git(repo, *args):
    proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout.strip()


def load_state(state_path):
    path = pathlib.Path(state_path)
    if not path.is_file():
        raise FileNotFoundError(f"state file not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def save_state(state_path, state):
    path = pathlib.Path(state_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    script_utils.write_text_atomically(path, json.dumps(state, indent=2) + "\n")


def first_unchecked_phase(plan_lines):
    """Return the phase id of the first open `- [ ]` entry under ## Phase Status, or None."""
    plan = plan_format.parse_plan_with_closing_phases(plan_lines)
    for entry in plan.get("entries", []):
        if entry.get("open"):
            return str(entry["number"])
    return None


def remaining_unchecked_phases(plan_lines):
    """Return list of open phase ids in ## Phase Status."""
    plan = plan_format.parse_plan_with_closing_phases(plan_lines)
    return [str(entry["number"]) for entry in plan.get("entries", []) if entry.get("open")]


def build_packet(plan_path, phase_id, gate_evidence):
    """Invoke coder_packet.py as a subprocess; returns (ok, output_or_error)."""
    cmd = [sys.executable, str(CODE_DIR / "coder_packet.py"), str(plan_path), str(phase_id)]
    if gate_evidence:
        cmd += ["--gate-evidence", gate_evidence]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        return False, (proc.stderr or proc.stdout).strip()
    return True, proc.stdout


def prepare_plan_details(repo, plan_arg, phase_arg, gate_evidence):
    """Resolve plan path, phase id, owner, acceptance-criteria check, gate commands, and coder packet."""
    plan_file = plan_format.plan_file_of(plan_arg)
    plan_lines = plan_file.read_text(encoding="utf-8").splitlines()
    phase_id = str(phase_arg) if phase_arg else first_unchecked_phase(plan_lines)
    if not phase_id:
        return {"status": "no_unchecked_phase", "plan": str(plan_file), "error": "no unchecked phase in Phase Status"}

    criteria_path = plan_file.parent / plan_format.CRITERIA_FILE_NAME
    missing_ac = not (criteria_path.is_file() and criteria_path.read_text(encoding="utf-8").strip())
    owner = plan_format.plan_criteria_owner(plan_file)
    commands = gate_commands.plan_gate_commands(repo, str(plan_file), phase_id)
    ok, packet_or_err = build_packet(plan_file, phase_id, gate_evidence)
    if not ok:
        return {
            "status": "blocked_gate",
            "plan": str(plan_file),
            "phase": phase_id,
            "owner": owner,
            "missing_ac": missing_ac,
            "gate_commands": commands,
            "error": packet_or_err,
        }
    return {
        "status": "prepared",
        "plan": str(plan_file),
        "phase": phase_id,
        "owner": owner,
        "missing_ac": missing_ac,
        "acceptance_criteria": str(criteria_path) if criteria_path.is_file() else None,
        "gate_commands": commands,
        "packet": packet_or_err,
    }


def cmd_prepare(args):
    repo = pathlib.Path(args.repo).resolve()
    base = run_git(repo, "rev-parse", "HEAD")
    state = {
        "schema": "code-core/v1",
        "repo": str(repo),
        "base": base,
        "notes": args.notes or "",
        "status": "prepared",
        "plan": None,
        "phase": None,
        "owner": None,
        "missing_ac": False,
        "gate_commands": [],
        "packet": "",
    }
    if args.plan and args.plan != "-":
        details = prepare_plan_details(repo, args.plan, args.phase, args.gate_evidence)
        state.update(details)

    save_state(args.state, state)
    summary = {k: v for k, v in state.items() if k != "packet"}
    summary["packet_chars"] = len(state.get("packet", ""))
    summary["state_file"] = str(pathlib.Path(args.state).resolve())
    print(json.dumps(summary, indent=2))
    return 0 if state["status"] == "prepared" else 1


def run_check_command(repo, command):
    proc = subprocess.run(command, cwd=str(repo), shell=True, capture_output=True, text=True)
    combined = (proc.stdout + proc.stderr).strip()
    if len(combined) > MAX_OUTPUT_CHARS:
        combined = combined[-MAX_OUTPUT_CHARS:]
    return {"command": command, "exit_code": proc.returncode, "passed": proc.returncode == 0, "output": combined}


def run_stale_prose_check(repo, base):
    proc = subprocess.run(
        [sys.executable, str(CODE_DIR / "stale_prose.py"), "--base", base],
        cwd=str(repo),
        capture_output=True,
        text=True,
    )
    return {"exit_code": proc.returncode, "output": (proc.stdout + proc.stderr).strip()[:MAX_OUTPUT_CHARS]}


def cmd_verify(args):
    state = load_state(args.state)
    repo = pathlib.Path(args.repo or state["repo"]).resolve()
    base = state["base"]
    changed = script_utils.changed_files(repo, base)
    commands = list(args.check) if args.check else list(state.get("gate_commands", []))

    check_results = [run_check_command(repo, cmd) for cmd in commands]
    checks_ok = all(item["passed"] for item in check_results)
    conc = concentration.concentration_gate(repo, base)
    stale = run_stale_prose_check(repo, base) if changed else {"exit_code": 0, "output": ""}

    state["changed_files"] = changed
    state["checks"] = check_results
    state["concentration"] = conc
    state["stale_prose"] = stale
    state["status"] = "verified" if checks_ok else "verify_failed"
    save_state(args.state, state)

    output = {
        "status": state["status"],
        "changed_files": changed,
        "checks": check_results,
        "concentration": conc,
        "stale_prose": stale,
    }
    print(json.dumps(output, indent=2))
    return 0 if checks_ok else 1


def commit_subject_for(plan_path, phase_id):
    if not plan_path or not phase_id:
        return "Phase complete"
    return f"Phase {phase_id}: complete"


def run_plan_edit(*args):
    proc = subprocess.run([sys.executable, str(CODE_DIR / "plan_edit.py"), *args], capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"plan_edit {' '.join(args)} failed: {(proc.stderr or proc.stdout).strip()}")


def cmd_advance(args):
    state = load_state(args.state)
    plan_path = state.get("plan")
    phase_id = state.get("phase")
    review_status = args.review_status

    recorded_deviations = []
    for line in args.deviation or []:
        if plan_path:
            run_plan_edit("deviation", plan_path, line)
            recorded_deviations.append(line)

    ticked = False
    if args.tick and plan_path and phase_id and review_status in ("converged", "deferred"):
        run_plan_edit("tick", plan_path, str(phase_id))
        ticked = True

    remaining = []
    if plan_path:
        remaining = remaining_unchecked_phases(pathlib.Path(plan_path).read_text(encoding="utf-8").splitlines())

    is_last = not remaining
    boundary_block = "C" if is_last else "B"
    next_status = "done" if review_status in ("converged", "deferred", "skipped") else "stopped"

    state["review_status"] = review_status
    state["deviations"] = [*state.get("deviations", []), *recorded_deviations]
    state["ticked"] = ticked
    state["remaining_phases"] = remaining
    state["boundary_block"] = boundary_block
    state["commit_subject"] = commit_subject_for(plan_path, phase_id)
    state["status"] = next_status
    save_state(args.state, state)

    output = {
        "status": next_status,
        "review_status": review_status,
        "ticked": ticked,
        "boundary_block": boundary_block,
        "remaining_phases": remaining,
        "commit_subject": state["commit_subject"],
        "deviations": recorded_deviations,
    }
    print(json.dumps(output, indent=2))
    return 0 if next_status == "done" else 1


def cmd_status(args):
    state = load_state(args.state)
    print(json.dumps(state, indent=2))
    return 0


def build_parser():
    parser = argparse.ArgumentParser(description="Harness-agnostic /code phase state machine (Core-plus-Shell).")
    sub = parser.add_subparsers(dest="command", required=True)

    p_prep = sub.add_parser("prepare", help="Resolve phase base, gates, owner, and coder packet into state JSON.")
    p_prep.add_argument("--repo", required=True)
    p_prep.add_argument("--state", required=True)
    p_prep.add_argument("--plan", default=None)
    p_prep.add_argument("--phase", default=None)
    p_prep.add_argument("--notes", default="")
    p_prep.add_argument("--gate-evidence", default=None)

    p_ver = sub.add_parser("verify", help="Run scoped checks, concentration gate, and stale-prose check.")
    p_ver.add_argument("--repo", default=None)
    p_ver.add_argument("--state", required=True)
    p_ver.add_argument("--check", action="append", default=[])

    p_adv = sub.add_parser("advance", help="Record deviations, tick Phase Status, and compute boundary decision.")
    p_adv.add_argument("--repo", default=None)
    p_adv.add_argument("--state", required=True)
    p_adv.add_argument("--review-status", choices=VALID_REVIEW_STATUSES, default="converged")
    p_adv.add_argument("--deviation", action="append", default=[])
    p_adv.add_argument("--tick", action="store_true")

    p_stat = sub.add_parser("status", help="Print current state JSON.")
    p_stat.add_argument("--state", required=True)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    dispatch = {
        "prepare": cmd_prepare,
        "verify": cmd_verify,
        "advance": cmd_advance,
        "status": cmd_status,
    }
    return dispatch[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
