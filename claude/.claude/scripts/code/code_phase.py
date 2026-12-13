#!/usr/bin/env python3
"""Run /code's handoff steps of one phase, so the code-fork spends one turn on them instead of one per step.

    code_phase.py start <plan | -> <N> [--new-run | --resume] [--gate-evidence "<text>"]
    code_phase.py after-coder <agentId | -> [-- <review_driver.py flags>]

Run both from the repo root.

`start`: on --new-run clears a gate a crashed run left, runs phase_start.py, sets the coder gate from
gate_commands.py, and runs coder_packet.py (no packet with `-` as the plan). Records the phase in
`<run folder>/phase.json` and prints the phase base, the route line, then the packet between markers.

`after-coder`: waits on the coder and prints its report once, with its plan-impact line (code_wait.py), settles its
open questions (a read-only ruler call, rulings in `<run folder>/coder-asks.json`), runs `coder_gate.py finish`,
starts the review driver with the phase's base, plan and phase plus the flags after `--` (`--notes-file` added when
`<run folder>/run-notes.txt` exists), waits on it, and routes its result. On a clean `done` it runs
phase_change_file.py and ticks the phase. `-` as the agent id skips the coder wait and the gate: a resume that only
reruns the review. The coder and gate waits end at code_wait.WAIT_SECONDS; the review wait blocks until the driver
ends, up to REVIEW_WAIT_SECONDS. While work runs past those it prints `Still working` and the command to run again.
Progress is kept in `<run folder>/after-coder.json`, so a call with the same agent id and flags goes on where the last
one stopped; a new agent id starts over. New flags with the same agent id start over before its coder stage is done,
and are refused after it. With `-`, every call that names flags starts a new review, keeping the earlier call's flags.
After `TICKED`, a call that goes on with the saved progress, not one that starts over, only prints `TICKED` again.

Each call prints one route line, last except for `start`'s packet: `NEXT: <step>`, `STOP: <reason>`,
`TICKED: <phase>` or `Still working`. A refused plan impact ends on code_wait.py's `PLAN-IMPACT-REFUSED:` lines
instead."""

import json
import os
import pathlib
import shlex
import subprocess
import sys
import time

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(SCRIPTS_DIR / "lib"), str(SCRIPTS_DIR / "code"), str(SCRIPTS_DIR / "review")]
import code_wait
import coder_report
import harness_call
import review_core
import review_loop_plan
import script_utils
from code_run_names import AFTER_CODER_VERB, DRIVER_FLAGS_MARK, PHASE_START_VERB, REVIEW_RUNS_LINE
from loop_credit import CLOSE_CHECK_REQUIRED
from plan_format import SPEC_FILE_NAME
from review_driver import CREDIT_RECORDED, model_for_role
from review_scope_names import SCOPE_PHASE

CODE_DIR = pathlib.Path(__file__).resolve().parent
AGENTS_DIR = SCRIPTS_DIR.parent / "agents"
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
STAGE_QUESTIONS = "questions"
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
ASKS_FILE = "coder-asks.json"
QUESTION_SETTLED = "settled"
QUESTION_FOR_USER = "user"
RULER_TOOLS = "Read,Glob,Grep"
RULER_TIMEOUT_SECONDS = 10 * 60
RULER_MAX_TRIES = 2
RULINGS_SCHEMA = {
    "type": "object",
    "required": ["rulings"],
    "additionalProperties": False,
    "properties": {
        "rulings": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["number", "ruling", "answer", "source", "needs_edit"],
                "additionalProperties": False,
                "properties": {
                    "number": {"type": "integer", "minimum": 1},
                    "ruling": {"type": "string", "enum": [QUESTION_SETTLED, QUESTION_FOR_USER]},
                    "answer": {"type": "string"},
                    "source": {"type": "string"},
                    "needs_edit": {"type": "boolean"},
                },
            },
        },
    },
}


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
        raise UsageError(
            f"{path} is not the JSON this script writes ({error}); delete it and run "
            f"`code_phase.py {PHASE_START_VERB}` again"
        ) from error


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
        raise UsageError(
            f"expected `{PHASE_START_VERB} <plan | -> <N> [--new-run | --resume] [{GATE_EVIDENCE_FLAG} <text>]`"
        )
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
    script_utils.write_json_atomically(folder / PHASE_FILE, {"plan": plan, "phase": phase, "base": base})
    (folder / PROGRESS_FILE).unlink(missing_ok=True)
    print(f"Phase base: {base}")
    if packet is None:
        print("NEXT: dispatch the coder with the task text as its prompt.")
        return 0
    print(
        f"NEXT: dispatch the coder. Its prompt is the line `Implement Phase {phase} of {plan}. Read it "
        "phase-scoped.`, then the whole packet between the markers below."
    )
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
    if credit not in {CREDIT_RECORDED, CLOSE_CHECK_REQUIRED} and result.get("reason") != review_core.EMPTY_DIFF:
        reasons.append(f"credit: {credit}")
    return reasons


def route_result(result, result_file):
    """Print the review result's digest; return whether the phase may end. A STOP line ends a digest that stops."""
    print(
        f"Review result: {result_file} (action {result.get('action')}, reason {result.get('reason')}, "
        f"round {result.get('round')}, credit {result.get('credit')})"
    )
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
        print(
            f"NEXT: read the transcript, SendMessage agent {agent_id} for its report, then run "
            f"`{after_coder_command(agent_id)}` again."
        )
        return False
    if outcome.impact == code_wait.IMPACT_REFUSED:
        return False
    if outcome.impact == code_wait.IMPACT_STOP:
        print("STOP: the coder's plan impact is not in the fixed form after one ask.")
        return False
    progress["questions"] = coder_report.open_questions(outcome.report)
    progress["stage"] = STAGE_QUESTIONS
    return True


def question_for_user(question, why):
    return {"question": question, "ruling": QUESTION_FOR_USER, "answer": why, "source": "", "needs_edit": False}


def question_ruling(question, raw):
    """The saved ruling of one question from the ruler's raw item; a malformed item leaves the question to the user."""
    if not isinstance(raw, dict) or raw.get("ruling") not in (QUESTION_SETTLED, QUESTION_FOR_USER):
        return question_for_user(question, "the ruler gave no ruling for this question")
    return {
        "question": question,
        "ruling": raw["ruling"],
        "answer": str(raw.get("answer") or ""),
        "source": str(raw.get("source") or ""),
        "needs_edit": raw["ruling"] == QUESTION_SETTLED and raw.get("needs_edit") is True,
    }


def questions_for_user(questions, why):
    return [question_for_user(question, why) for question in questions]


class RulerError(Exception):
    """The ruler call timed out or failed; the message says why."""


def rule_questions(repo, plan, questions, model=None, timeout=RULER_TIMEOUT_SECONDS):
    """One ruling per question, in order. Raises RulerError when the ruler call times out or fails."""
    sources = review_loop_plan.domain_sources(repo, plan)
    prompt = review_loop_plan.coder_questions_prompt(questions, sources)
    schema_json = json.dumps(RULINGS_SCHEMA, separators=(",", ":"))
    try:
        reply = harness_call.invoke_harness(
            "claude",
            repo,
            prompt,
            schema_json=schema_json,
            model=model,
            tools=RULER_TOOLS,
            read_only=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as error:
        # The error's own text holds the whole command, prompt included.
        raise RulerError(f"the ruler call timed out after {error.timeout:.0f} s") from error
    except (RuntimeError, OSError, ValueError) as error:
        raise RulerError(f"the ruler call failed: {error}") from error
    items = reply.get("rulings") if isinstance(reply, dict) else None
    by_number = {}
    for item in items if isinstance(items, list) else []:
        if isinstance(item, dict) and isinstance(item.get("number"), int):
            by_number[item["number"]] = item
    return [question_ruling(question, by_number.get(number)) for number, question in enumerate(questions, 1)]


def saved_question_rulings(folder):
    saved = read_json(pathlib.Path(folder) / ASKS_FILE)
    return saved if isinstance(saved, list) else []


def unruled_questions(folder, agent_id, questions):
    """The questions no saved ruling of this coder answers yet, so its repeat report is not ruled twice."""
    saved = saved_question_rulings(folder)
    ruled = {item.get("question") for item in saved if item.get("agent_id") == agent_id}
    return [question for question in questions if question not in ruled]


def save_question_rulings(folder, agent_id, rulings):
    saved = saved_question_rulings(folder)
    saved += [{"agent_id": agent_id, **ruling} for ruling in rulings]
    script_utils.write_json_atomically(pathlib.Path(folder) / ASKS_FILE, saved)


def question_ruling_lines(rulings):
    """The settled and for-the-user lines the code-fork routes on; empty groups print nothing."""
    settled = [r for r in rulings if r["ruling"] == QUESTION_SETTLED]
    for_user = [r for r in rulings if r["ruling"] == QUESTION_FOR_USER]
    lines = []
    if settled:
        lines.append(f"CODER ASKS SETTLED ({ASKS_FILE}):")
        lines += [f"- {r['question']} — {r['answer']} ({r['source']})" for r in settled]
    if for_user:
        lines.append("CODER ASKS FOR THE USER:")
        lines += [question_for_user_line(r) for r in for_user]
    return lines


def question_for_user_line(ruling):
    if not ruling["answer"]:
        return f"- {ruling['question']}"
    return f"- {ruling['question']} ({ruling['answer']})"


def settle_coder_questions(repo, agent_id, progress, phase_record, folder, deadline):
    """Whether the coder's open questions are settled and the gate may run. Rules each question no earlier report
    of this coder asked, saves the rulings and prints them; sends the coder back when a settled answer calls for
    an edit."""
    questions = unruled_questions(folder, agent_id, progress.get("questions", []))
    if not questions:
        progress.pop("questions", None)
        progress["stage"] = STAGE_GATE
        return True
    seconds_left = deadline - time.monotonic()
    if seconds_left < GATE_MIN_SECONDS:
        print(
            f"NEXT: run `{after_coder_command(agent_id)}` again: it settles the coder's open questions, then runs "
            "the coder gate and the review."
        )
        return False
    plan = None if phase_record["plan"] == NO_PLAN else phase_record["plan"]
    model = model_for_role("coder", {"agents_dir": AGENTS_DIR})
    try:
        rulings = rule_questions(repo, plan, questions, model=model)
    except RulerError as error:
        error_text = script_utils.one_line(error, None)
        tries = progress.get("ruler_tries", 0) + 1
        if tries < RULER_MAX_TRIES:
            progress["ruler_tries"] = tries
            print(f"The ruler failed ({error_text}).")
            print(f"NEXT: run `{after_coder_command(agent_id)}` again to retry it.")
            return False
        rulings = questions_for_user(questions, error_text)
    progress.pop("questions")
    progress.pop("ruler_tries", None)
    save_question_rulings(folder, agent_id, rulings)
    for line in question_ruling_lines(rulings):
        print(line)
    if any(ruling["needs_edit"] for ruling in rulings):
        progress["stage"] = STAGE_CODER
        print(
            f"NEXT: SendMessage agent {agent_id} each settled answer above that calls for an edit, and ask it to "
            f"make the edit and report again, then run `{after_coder_command(agent_id)}` again."
        )
        return False
    progress["stage"] = STAGE_GATE
    return True


def finish_coder_gate(repo, agent_id, progress):
    finish = run_script("coder_gate.py", ["finish"], repo)
    print_output(finish)
    if finish.code != 0:
        progress["stage"] = STAGE_CODER
        print(
            f"NEXT: SendMessage agent {agent_id} the gate output above, then run "
            f"`{after_coder_command(agent_id)}` again."
        )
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
            raise UsageError(
                f"agent {agent_id} is past its coder wait; to rerun the review with new flags, run "
                f"`code_phase.py {rerun}`"
            )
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


def coder_stages(repo, agent_id, progress, phase_record, folder, deadline):
    """Whether the coder, question and gate stages are done, so the review may run."""
    if progress["stage"] == STAGE_CODER:
        if not wait_coder(agent_id, progress, deadline):
            return False
        save_progress(folder, progress)
    if progress["stage"] == STAGE_QUESTIONS:
        if not settle_coder_questions(repo, agent_id, progress, phase_record, folder, deadline):
            return False
        save_progress(folder, progress)
    if progress["stage"] == STAGE_GATE:
        if deadline - time.monotonic() < GATE_MIN_SECONDS:
            print(f"NEXT: run `{after_coder_command(agent_id)}` again: it runs the coder gate and the review.")
            return False
        if not finish_coder_gate(repo, agent_id, progress):
            return False
        save_progress(folder, progress)
    return True


def advance(repo, agent_id, progress, phase_record, folder, deadline):
    if not coder_stages(repo, agent_id, progress, phase_record, folder, deadline):
        return 0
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
