#!/usr/bin/env python3
"""Run /code's handoff steps of one phase, so the code-fork spends one turn on them instead of one per step.

    code_phase.py start <plan | -> <N> [--new-run | --resume] [--gate-evidence "<text>"]
    code_phase.py after-coder <agentId | -> [-- <review_driver.py flags>]

Run both from the repo root.

`start`: on --new-run clears a gate a crashed run left, runs phase_start.py, sets the coder gate from
gate_commands.py, and runs coder_packet.py (no packet with `-` as the plan). Records the phase in
`<run folder>/phase.json` and prints the phase base, the route line, then the packet between markers.

`after-coder`: waits on the coder and prints its report once, with its plan-impact line (code_wait.py), runs
`coder_gate.py finish`, starts the review driver with the phase's base, plan and phase plus the flags after `--`
(`--notes-file` added when `<run folder>/run-notes.txt` exists), waits on it, and routes its result. On a clean
`done` it runs phase_change_file.py and ticks the phase. `-` as the agent id skips the coder wait and the gate: a
resume that only reruns the review. The coder and gate waits end at code_wait.WAIT_SECONDS; the review wait
blocks until the driver ends, up to REVIEW_WAIT_SECONDS. While work runs past those it prints `Still working` and the
command to run again. Progress is kept in `<run folder>/after-coder.json`, so a call with
the same agent id and flags goes on where the last one stopped; a new agent id starts over. New flags with the same
agent id start over before its coder stage is done, and are refused after it. With `-`,
every call that names flags starts a new review, keeping the earlier call's flags. After `TICKED`, a call that goes on
with the saved progress, not one that starts over, only prints `TICKED` again.

Each call prints one route line, last except for `start`'s packet: `NEXT: <step>`, `STOP: <reason>`,
`TICKED: <phase>` or `Still working`. A refused plan impact ends on code_wait.py's `PLAN-IMPACT-REFUSED:` lines
instead."""

import json
import os
import pathlib
import shlex
import sys
import time

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(SCRIPTS_DIR / "lib"), str(SCRIPTS_DIR / "code"), str(SCRIPTS_DIR / "review")]
import code_wait
import review_core
import script_utils
from code_run_names import AFTER_CODER_VERB, DRIVER_FLAGS_MARK, PHASE_START_VERB, REVIEW_RUNS_LINE
from plan_format import SPEC_FILE_NAME
from review_driver import CREDIT_RECORDED
from review_scope_names import SCOPE_PHASE

CODE_DIR = pathlib.Path(__file__).resolve().parent
NO_PLAN = "-"
NO_AGENT = "-"
START_FLAGS = ("--new-run", "--resume")
GATE_EVIDENCE_FLAG = "--gate-evidence"
PHASE_FILE = "phase.json"
PROGRESS_FILE = "after-coder.json"
RUN_NOTES_FILE = "run-notes.txt"
REVIEW_FLAGS = ("--harness", "claude", "--full-check", "--max-rounds", "2", "--rule-asks", "--scope", SCOPE_PHASE)
# A call with fewer seconds left than this ends before the coder gate's checks, which can run long and must finish
# before the call deadline.
GATE_MIN_SECONDS = 60
STAGE_CODER = "coder"
STAGE_GATE = "gate"
STAGE_REVIEW = "review"
STAGE_RESULT = "result"
STAGE_PHASE_END = "phase-end"
STAGE_TICKED = "ticked"
STILL_WORKING = "Still working."
# The review wait blocks past the call deadline, so the fork spends one turn on a review, not one per poll. If the
# harness kills the wait first, the detached driver runs on and the same command resumes the wait.
REVIEW_WAIT_SECONDS = 3 * 3600
PACKET_BEGIN = "-----BEGIN PACKET-----"
PACKET_END = "-----END PACKET-----"
LISTED_FINDINGS = ("fixed", "skipped", "advisory", "rejected")


class UsageError(Exception):
    pass


def run_script(name, args, repo):
    """(exit code, stdout, stderr) of a sibling script in /code's folder, run from the repo root."""
    command = [sys.executable, str(CODE_DIR / name), *args]
    return script_utils.run_process(command, repo)


def print_output(result):
    for text in (result.stdout, result.stderr):
        if text.strip():
            print(text.rstrip())


def stop_on_failure(name, result):
    """Print a failed step's output and its STOP line; return whether it failed."""
    if result.code == 0:
        return False
    print_output(result)
    print(f"STOP: {name} exited {result.code}; the lines above say why.")
    return True


def run_folder(repo):
    folder = code_wait.phase_dir(repo)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except ValueError as error:
        raise UsageError(f"{path} is not the JSON this script writes ({error}); delete it and run "
                         f"`code_phase.py {PHASE_START_VERB}` again") from error


def start_options(options):
    """(the phase_start flags, the coder_packet gate-evidence words) of the words after `<plan> <N>`."""
    start_flags = [word for word in options if word in START_FLAGS]
    gate_evidence = []
    if GATE_EVIDENCE_FLAG in options:
        index = options.index(GATE_EVIDENCE_FLAG)
        if index + 1 >= len(options):
            raise UsageError(f"{GATE_EVIDENCE_FLAG} needs its text")
        gate_evidence = [GATE_EVIDENCE_FLAG, options[index + 1]]
    unknown = [word for word in options if word not in (*start_flags, *gate_evidence)]
    if unknown:
        raise UsageError(f"unknown options {unknown}")
    return start_flags, gate_evidence


def set_coder_gate(repo, plan, phase):
    """Set the coder gate from the phase's gate commands; return whether both steps ran."""
    gate = run_script("gate_commands.py", [plan, phase], repo)
    if stop_on_failure("gate_commands.py", gate):
        return False
    commands = [line for line in gate.stdout.splitlines() if line.strip()]
    if not commands:
        return True
    gate_set = run_script("coder_gate.py", ["set", *commands], repo)
    if stop_on_failure("coder_gate.py set", gate_set):
        return False
    print_output(gate_set)
    return True


def clear_coder_gate(repo):
    """Clear a gate a past run left; False after printing the STOP line."""
    cleared = run_script("coder_gate.py", ["clear"], repo)
    if stop_on_failure("coder_gate.py clear", cleared):
        return False
    print_output(cleared)
    return True


def start(repo, words):
    if len(words) < 2:
        raise UsageError(f"expected `{PHASE_START_VERB} <plan | -> <N> [--new-run | --resume] "
                         f"[{GATE_EVIDENCE_FLAG} <text>]`")
    plan, phase = words[0], words[1]
    start_flags, gate_evidence = start_options(words[2:])
    if plan != NO_PLAN:
        plan = str(pathlib.Path(plan).resolve())

    if "--new-run" in start_flags and not clear_coder_gate(repo):
        return 1
    started = run_script("phase_start.py", start_flags, repo)
    if stop_on_failure("phase_start.py", started):
        return 1
    if started.stderr.strip():
        print(started.stderr.rstrip())
    lines = started.stdout.splitlines()
    base = script_utils.last_nonblank_line(lines).strip()

    if not set_coder_gate(repo, plan, phase):
        return 1
    packet = None
    if plan != NO_PLAN:
        packet = run_script("coder_packet.py", [plan, phase, *gate_evidence], repo)
        if stop_on_failure("coder_packet.py", packet):
            return 1

    folder = run_folder(repo)
    script_utils.write_json_atomically(folder / PHASE_FILE,{"plan": plan, "phase": phase, "base": base})
    (folder / PROGRESS_FILE).unlink(missing_ok=True)
    print(f"Phase base: {base}")
    if packet is None:
        print("NEXT: dispatch the coder with the task text as its prompt.")
        return 0
    print(f"NEXT: dispatch the coder. Its prompt is the line `Implement Phase {phase} of {plan}. Read it "
          "phase-scoped.`, then the whole packet between the markers below.")
    print(PACKET_BEGIN)
    print(packet.stdout.rstrip())
    print(PACKET_END)
    return 0


def review_flags(folder, phase_record, extra_flags):
    plan = phase_record["plan"]
    flags = [*REVIEW_FLAGS, "--base", phase_record["base"]]
    lane = "code"
    if plan != NO_PLAN:
        flags += ["--plan", plan, "--phase", phase_record["phase"]]
        if pathlib.Path(plan).name == SPEC_FILE_NAME:
            lane = "eng-spec"
    flags += ["--lane", lane]
    notes = folder / RUN_NOTES_FILE
    if notes.is_file() and "--notes-file" not in extra_flags:
        flags += ["--notes-file", str(notes)]
    return [*flags, *extra_flags]


def after_coder_command(agent_id):
    return shlex.join(["python3", str(pathlib.Path(__file__).resolve()), AFTER_CODER_VERB, agent_id])


def review_finding_line(finding):
    place = finding.get("file") or "?"
    if finding.get("line"):
        place = f"{place}:{finding['line']}"
    return f"- {finding.get('id')} {place} {finding.get('title')}"


def print_findings(result, keys, with_detail=False):
    for key in keys:
        findings = result.get(key) or []
        if not findings:
            continue
        print(f"{key}:")
        for finding in findings:
            print(review_finding_line(finding))
            if with_detail and finding.get("detail"):
                print(f"  {finding['detail']}")


def stop_reasons(result):
    """Why a `done` result does not let the phase end; empty when it does."""
    reasons = [f"{key}: {result[key]}" for key in ("blocker", "failed_check") if result.get(key)]
    if result.get("open"):
        reasons.append(f"{len(result['open'])} open finding(s)")
    credit = result.get("credit")
    if credit != CREDIT_RECORDED and result.get("reason") != review_core.EMPTY_DIFF:
        reasons.append(f"credit: {credit}")
    return reasons


def route_result(result, result_file):
    """Print the review result's digest; return whether the phase may end. A STOP line ends a digest that stops."""
    print(f"Review result: {result_file} (action {result.get('action')}, reason {result.get('reason')}, "
          f"round {result.get('round')}, credit {result.get('credit')})")
    if result.get("action") == review_core.ASK:
        print_findings(result, ("asks",), with_detail=True)
        print("STOP: the review asks the user to rule; put each ask in stop.md.")
        return False
    print_findings(result, LISTED_FINDINGS)
    reasons = stop_reasons(result)
    if reasons:
        print_findings(result, ("open",), with_detail=True)
        print(f"STOP: the phase does not end: {'; '.join(reasons)}.")
        return False
    return True


def save_progress(folder, progress):
    script_utils.write_json_atomically(folder / PROGRESS_FILE, progress)


def print_ticked(phase_record):
    if phase_record["plan"] == NO_PLAN:
        print("TICKED: no plan file; the phase ends.")
        return
    print(f"TICKED: Phase {phase_record['phase']}")


def end_phase(repo, phase_record, agent_id, progress):
    change_file = run_script("phase_change_file.py", [], repo)
    if change_file.code == 1:
        print_output(change_file)
        print(f"NEXT: dispatch a coder to file the change file, then run `{after_coder_command(agent_id)}` again.")
        return 0
    if stop_on_failure("phase_change_file.py", change_file):
        return 1
    print_output(change_file)
    plan = phase_record["plan"]
    if plan != NO_PLAN:
        tick = run_script("plan_edit.py", ["tick", plan, phase_record["phase"]], repo)
        if stop_on_failure("plan_edit.py tick", tick):
            return 1
        print_output(tick)
    progress["stage"] = STAGE_TICKED
    folder = run_folder(repo)
    save_progress(folder, progress)
    print_ticked(phase_record)
    return 0


def wait_coder(agent_id, progress, deadline):
    """Whether the coder's stage is done. Prints its report, or the still-working line."""
    seconds = max(deadline - time.monotonic(), 0)
    outcome = code_wait.agent_report(agent_id, seconds, wait_command=after_coder_command(agent_id))
    if outcome is None:
        print(f"{STILL_WORKING} Run `{after_coder_command(agent_id)}` again.")
        return False
    for line in outcome.lines:
        print(line)
    if outcome.impact == code_wait.IMPACT_NO_REPORT:
        print(f"NEXT: read the transcript, SendMessage agent {agent_id} for its report, then run "
              f"`{after_coder_command(agent_id)}` again.")
        return False
    if outcome.impact == code_wait.IMPACT_REFUSED:
        return False
    if outcome.impact == code_wait.IMPACT_STOP:
        print("STOP: the coder's plan impact is not in the fixed form after one ask.")
        return False
    progress["stage"] = STAGE_GATE
    return True


def finish_coder_gate(repo, agent_id, progress):
    finish = run_script("coder_gate.py", ["finish"], repo)
    print_output(finish)
    if finish.code != 0:
        progress["stage"] = STAGE_CODER
        print(f"NEXT: SendMessage agent {agent_id} the gate output above, then run "
              f"`{after_coder_command(agent_id)}` again.")
        return False
    progress["stage"] = STAGE_REVIEW
    return True


def wait_on_review(repo, progress, phase_record, folder):
    """Whether the review driver has ended. Starts it on the first call of this stage."""
    started = None
    if not progress.get("review_started"):
        flags = review_flags(folder, phase_record, progress["flags"])
        started = code_wait.start_or_join_review(repo, flags)
        progress["review_started"] = True
        save_progress(folder, progress)
        print(REVIEW_RUNS_LINE, flush=True)
    code_wait.record_result_folder(repo)

    if not code_wait.wait_for_driver(repo, started, REVIEW_WAIT_SECONDS):
        return False
    progress["stage"] = STAGE_RESULT
    return True


def after_coder_arguments(words):
    """(agent id, the extra review flags or None when the call names none) of the words after the verb."""
    if not words:
        raise UsageError(f"expected `{AFTER_CODER_VERB} <agentId | -> [{DRIVER_FLAGS_MARK} <review_driver.py flags>]`")
    agent_id = words[0]
    if agent_id != NO_AGENT:
        code_wait.checked_agent_id(agent_id)
    if len(words) == 1:
        return agent_id, None
    if words[1] != DRIVER_FLAGS_MARK:
        raise UsageError(f"expected `{DRIVER_FLAGS_MARK}` before the review flags, got {words[1]!r}")
    extra_flags = code_wait.checked_driver_flags(words[2:])
    return agent_id, extra_flags


def current_progress(saved, agent_id, extra_flags):
    """The saved progress when this call goes on with it, else the record of a new run."""
    if saved is not None and saved.get("agent_id") == agent_id:
        if extra_flags is None:
            return saved
        if agent_id != NO_AGENT and extra_flags == saved.get("flags"):
            return saved
        # This coder's report is already printed, so a wait for it would never end.
        if agent_id != NO_AGENT and saved.get("stage") != STAGE_CODER:
            rerun = shlex.join([AFTER_CODER_VERB, NO_AGENT, DRIVER_FLAGS_MARK, *extra_flags])
            raise UsageError(f"agent {agent_id} is past its coder wait; to rerun the review with new flags, run "
                             f"`code_phase.py {rerun}`")
    if agent_id != NO_AGENT:
        return {"agent_id": agent_id, "flags": extra_flags or [], "stage": STAGE_CODER}
    earlier_flags = saved.get("flags", []) if saved else []
    kept_flags = [flag for flag in earlier_flags if flag != "--resume"]
    return {"agent_id": agent_id, "flags": [*kept_flags, *(extra_flags or [])], "stage": STAGE_REVIEW}


def after_coder(repo, words):
    agent_id, extra_flags = after_coder_arguments(words)
    folder = run_folder(repo)
    phase_record = read_json(folder / PHASE_FILE)
    if phase_record is None:
        raise UsageError(f"no {folder / PHASE_FILE}: run `code_phase.py {PHASE_START_VERB}` first")
    saved = read_json(folder / PROGRESS_FILE)
    progress = current_progress(saved, agent_id, extra_flags)
    # Printed first as well: the transcript keeps only the head of a large result.
    if progress.get("review_started"):
        print(REVIEW_RUNS_LINE, flush=True)
    if progress["stage"] == STAGE_TICKED:
        print_ticked(phase_record)
        return 0

    deadline = time.monotonic() + code_wait.WAIT_SECONDS
    try:
        return advance(repo, agent_id, progress, phase_record, folder, deadline)
    finally:
        save_progress(folder, progress)


def advance(repo, agent_id, progress, phase_record, folder, deadline):
    if progress["stage"] == STAGE_CODER:
        if not wait_coder(agent_id, progress, deadline):
            return 0
        save_progress(folder, progress)
    if progress["stage"] == STAGE_GATE:
        if deadline - time.monotonic() < GATE_MIN_SECONDS:
            print(f"NEXT: run `{after_coder_command(agent_id)}` again: it runs the coder gate and the review.")
            return 0
        if not finish_coder_gate(repo, agent_id, progress):
            return 0
        save_progress(folder, progress)
    if progress["stage"] == STAGE_REVIEW and not wait_on_review(repo, progress, phase_record, folder):
        print(f"{STILL_WORKING} The review runs. Run `{after_coder_command(agent_id)}` again.")
        return 0
    if progress["stage"] == STAGE_RESULT:
        # A joined driver may have sent its output elsewhere, leaving an earlier phase's result in the file.
        is_fresh = code_wait.result_is_from_last_driver(folder)
        result = code_wait.review_result(folder) if is_fresh else None
        if result is None:
            code_wait.print_review_end(repo, started_here=is_fresh)
            print("STOP: the review driver left no result; the log lines above say why.")
            return 1
        if not route_result(result, folder / code_wait.REVIEW_RESULT_FILE):
            return 0
        progress["stage"] = STAGE_PHASE_END
    return end_phase(repo, phase_record, agent_id, progress)


def run(argv):
    repo = os.getcwd()
    if len(argv) >= 2 and argv[1] == PHASE_START_VERB:
        return start(repo, argv[2:])
    if len(argv) >= 2 and argv[1] == AFTER_CODER_VERB:
        return after_coder(repo, argv[2:])
    raise UsageError(f"unknown arguments {argv[1:]}")


def main(argv):
    try:
        return run(argv)
    except (UsageError, code_wait.UsageError) as error:
        print(f"code_phase: {error}\n{__doc__}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
