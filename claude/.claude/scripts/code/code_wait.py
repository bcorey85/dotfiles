#!/usr/bin/env python3
"""Wait, inside the /code fork, for a background subagent or for the review driver.

    python3 ~/.claude/scripts/code/code_wait.py agent <agent id>
    code_wait.py review <repo> -- <review_driver.py flags, without --repo and --state>
    code_wait.py review <repo>

Nested Agent calls in a fork return at once, and a fork that ends its turn hands back, so the fork waits here instead.
`review` with flags starts review_driver.py outside this call's process tree, so the harness's kill of a stopped Bash
call does not reach it, with `--repo <repo>` and `--state` in the run folder (`<git dir>/code-phase`), its stdout in
`review-result.json` and its stderr in `review-driver.log` there, and a watcher that writes its exit status to
`review-driver-exit.json`, then waits. With no flags, or while a driver of this repo runs, it only waits. When the
driver has ended it names the result file, or exits 1 with how the driver ended (its exit code, the signal that
killed it, or no exit record) and the end of the log when the driver left no JSON result. For a driver this call did
not start, a result file older than the pid file counts as none.
`agent` waits for the subagent's transcript to finish and prints its hand-back report, only a report no earlier wait
printed: a resumed agent's old report is not printed again.
Each call waits at most WAIT_SECONDS, then says to run the same command again.
After a coder's report it prints one more line group: `PLAN-IMPACT-RECORDS: <json>` when the report's plan impact
reads, `PLAN-IMPACT-REFUSED:` with the fixed form and a SendMessage step when it does not and the coder was not asked
before, and `PLAN-IMPACT-STOP:` when it still does not after the coder was asked once.
"""

import datetime
import json
import os
import pathlib
import re
import shlex
import sys
from typing import NamedTuple

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(SCRIPTS_DIR / "lib")]
import code_run_names
import loop_transcript
import plan_impact
import process_group
import script_utils
import session_registry
from harness_limits import BACKGROUND_AFTER_SECONDS

# Stay under both the harness's BACKGROUND_AFTER_SECONDS (180 s) and a subagent's Bash tool timeout
# (120 s default; forks commonly pass 110-115 s) so the wait returns in the foreground instead of being
# moved to the background.
WAIT_SECONDS = min(BACKGROUND_AFTER_SECONDS - 30, 90)
POLL_SECONDS = 5
# How long a finished agent's empty report is re-read before it counts as no report.
SETTLE_SECONDS = 3
SETTLE_POLL_SECONDS = 0.25
# How long a driver that looks ended is given for its watcher to write the exit record.
EXIT_RECORD_WAIT_SECONDS = 2
EXIT_RECORD_POLL_SECONDS = 0.05
STILL_WORKING = "Still working. Run the same command again."
NO_REPORT = "The agent finished with no report."
PLAN_IMPACT_REFUSED = "PLAN-IMPACT-REFUSED:"
PLAN_IMPACT_STOP = "PLAN-IMPACT-STOP:"
PLAN_IMPACT_ASKED_KEY = "plan_impact_asked"
# What a coder's report did with its plan impact: records read, refused once (ask the coder), or stop.
IMPACT_RECORDS = "records"
IMPACT_REFUSED = "refused"
IMPACT_STOP = "stop"
IMPACT_NO_REPORT = "no-report"
AGENT_ID = re.compile(r"a[0-9a-f]{16}")
AGENT_ID_FORM = "the agentId an Agent call returned: `a` and 16 hex digits"
PHASE_DIR_NAME = "code-phase"
# One JSON file per agent id: the report line an agent wait printed last. Agent ids are global and the fork's cwd is
# not fixed, so the record sits outside any repo.
AGENT_REPORTS_DIR = pathlib.Path.home() / ".claude" / "state" / "agent-reports"
PID_FILE = "pid"
REVIEW_LOG_FILE = "review-driver.log"
REVIEW_EXIT_FILE = "review-driver-exit.json"
REVIEW_DRIVER = SCRIPTS_DIR / "review" / code_run_names.REVIEW_DRIVER_SCRIPT
# The driver flags this script sets itself: the run folder it reads follows from them.
OWN_DRIVER_FLAGS = ("--repo", "--state")
LOG_TAIL_LINES = 20
HANDOFF_FILE = "handoff.txt"
PREVIOUS_HANDOFF_FILE = "handoff.prev.txt"
REVIEW_RESULT_FILE = "review-result.json"
REVIEW_STATE_FILE = "review-core-state.json"
SCOPE_FILE = "review-scope.json"
RESULT_FOLDER_FILE = "review-result-folder"
PREVIOUS_SCOPE_FILE = "review-scope.prev.json"


class UsageError(Exception):
    pass


def agent_transcript(agent_id):
    # The newest transcript of this agent id under any session's subagents folder, or None before it is written.
    transcript_name = script_utils.subagent_transcript_name(agent_id)
    transcripts = list(session_registry.projects_dir().glob(f"*/*/subagents/{transcript_name}"))
    if not transcripts:
        return None
    return max(transcripts, key=lambda transcript: transcript.stat().st_mtime)


def finished_transcript(agent_id):
    """The agent's transcript once it has finished, else None."""
    transcript = agent_transcript(agent_id)
    if transcript is None or not loop_transcript.agent_finished(transcript):
        return None
    return transcript


def settled_agent_read(transcript):
    """The LoopTranscript of a finished agent's transcript.
    The harness marks the agent finished before its last transcript line (the hand-back's result) is on disk, so a
    read with a hand-back call and no result yet, or with no report, is retried for SETTLE_SECONDS."""
    reads = []

    def settled_read():
        read = loop_transcript.LoopTranscript(transcript)
        reads.append(read)
        return not read.handback_pending and bool(report_of(read).strip())

    script_utils.wait_for(settled_read, SETTLE_SECONDS, SETTLE_POLL_SECONDS)
    return reads[-1]


def is_coder_transcript(transcript):
    agent_type = loop_transcript.agent_meta(transcript).get("agentType")
    return isinstance(agent_type, str) and bool(script_utils.CODERS.match(agent_type))


def plan_impact_lines(agent_id, transcript, report, asked, wait_command=None):
    """(the lines to print after a coder's report, whether the coder has now been asked for its plan impact, the
    IMPACT_* outcome). `wait_command` is the command the refusal says to run after the SendMessage; default, this
    script's agent wait."""
    try:
        records = plan_impact.read(report)
    except plan_impact.PlanImpactFormatError as error:
        if asked:
            stop = (f"{PLAN_IMPACT_STOP} coder {agent_id} was asked once and its report still holds no plan impact "
                    f"in the fixed form ({error}). Report: {transcript}. No plan impact was recorded. STOP with "
                    f"this line and dispatch no coder on it.")
            return [stop], True, IMPACT_STOP
        refusal = f"{PLAN_IMPACT_REFUSED} {error}"
        if wait_command is None:
            wait_command = f"python3 {pathlib.Path(__file__).resolve()} agent {agent_id}"
        send = (f"SendMessage agent {agent_id} the lines above, from `{PLAN_IMPACT_REFUSED}` on, and ask for its "
                f"plan impact in that form; then run `{wait_command}` again.")
        return [refusal, *plan_impact.FIXED_FORM.splitlines(), plan_impact.FIXED_FORM_RULE, send], True, IMPACT_REFUSED
    return [plan_impact.records_line(records)], False, IMPACT_RECORDS


def report_of(read):
    """The message of the last hand-back call a hook did not deny, else the last text, else ''."""
    return read.handback_message or read.last_text or ""


def report_line(read):
    """The transcript line of the report `report_of` returns, -1 when the transcript holds none."""
    if read.handback_message:
        return read.handback_lines[-1]
    if read.last_text_line is None:
        return -1
    return read.last_text_line


def printed_report_file(agent_id):
    return script_utils.state_file_path(AGENT_REPORTS_DIR, agent_id, ".json")


def printed_report(agent_id):
    """{"agent_id", "line", "time", "plan_impact_asked"} of the report an earlier wait printed for this agent,
    {} when none.

    A record with no `plan_impact_asked` reads as False."""
    record_file = printed_report_file(agent_id)
    if not record_file.is_file():
        return {}
    try:
        record = json.loads(record_file.read_text())
        record["line"] = int(record["line"])
        record["time"] = str(record["time"])
        record[PLAN_IMPACT_ASKED_KEY] = bool(record.get(PLAN_IMPACT_ASKED_KEY, False))
    except (ValueError, KeyError, TypeError) as error:
        sys.exit(f"code_wait: {record_file} is not the {{\"agent_id\", \"line\", \"time\", "
                 f"\"plan_impact_asked\"}} JSON object this wait writes ({error!r}); delete it and run this wait again")
    return record


def record_printed_report(agent_id, line, plan_impact_asked=False):
    record_file = printed_report_file(agent_id)
    record_file.parent.mkdir(parents=True, exist_ok=True)
    record = {"agent_id": agent_id, "line": line, "time": datetime.datetime.now().isoformat(timespec="seconds"),
              PLAN_IMPACT_ASKED_KEY: plan_impact_asked}
    script_utils.write_text_atomically(record_file, json.dumps(record) + "\n")


def checked_agent_id(word):
    if not AGENT_ID.fullmatch(word):
        raise UsageError(f"{word!r} is not an agent id; expected {AGENT_ID_FORM}, as its own argument")
    return word


def phase_dir_or_none(repo):
    """<git dir>/code-phase, which stays right in a linked worktree, where .git is a file; None when git cannot say."""
    return script_utils.git_path(repo, PHASE_DIR_NAME)


def phase_dir(repo):
    folder = phase_dir_or_none(repo)
    if folder is None:
        sys.exit(f"code_wait: {repo} is not inside a git checkout")
    return folder


def running_review_pid(repo):
    """The pid in <git dir>/code-phase/pid when that process is alive, else None."""
    pid_file = phase_dir(repo) / PID_FILE
    try:
        pid = int(pid_file.read_text().strip())
    except (OSError, ValueError):
        return None
    return pid if process_group.pid_is_alive(pid) else None


def live_driver_pid(repo):
    """The pid in the run folder's pid file when that process is alive and runs review_driver.py, else None."""
    pid = running_review_pid(repo)
    if pid is None:
        return None
    try:
        command = process_group.command_line(pid)
    except process_group.ProcessQueryError as error:
        sys.exit(f"code_wait: {error}")
    return pid if code_run_names.REVIEW_DRIVER_SCRIPT in command else None


class DetachedDriver(NamedTuple):
    """A review driver this call started: the pid of its watcher and the file the watcher writes its exit status to."""
    watcher_pid: int
    exit_file: pathlib.Path

    def has_ended(self):
        if self.exit_file.exists():
            return True
        return not process_group.pid_is_alive(self.watcher_pid)


def start_review(repo, flags):
    """Start review_driver.py where a kill of this Bash call's process tree does not reach it, so it outlives the
    call. The driver writes its own pid."""
    folder = phase_dir(repo)
    folder.mkdir(parents=True, exist_ok=True)
    state_file = folder / REVIEW_STATE_FILE
    driver_argv = [sys.executable, str(REVIEW_DRIVER), "--repo", repo, "--state", str(state_file), *flags]
    # The driver's output streams, not state writes: each file starts empty and fills while the driver runs.
    streams = [os.open(folder / name, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
               for name in (REVIEW_RESULT_FILE, REVIEW_LOG_FILE)]
    exit_file = folder / REVIEW_EXIT_FILE
    try:
        watcher_pid = process_group.start_detached(driver_argv, repo, streams[0], streams[1], exit_file)
    except process_group.DetachedStartError as error:
        raise UsageError(f"{error}; its traceback is in {folder / REVIEW_LOG_FILE}") from error
    finally:
        for stream in streams:
            os.close(stream)
    return DetachedDriver(watcher_pid, exit_file)


def review_result(folder):
    """The driver's JSON result object, None when it left none."""
    try:
        result = json.loads((folder / REVIEW_RESULT_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return result if isinstance(result, dict) else None


def written_since_last_driver(folder, name, when_no_pid):
    """Whether the named file is at least as new as the pid file the last driver wrote. False when the file is
    missing, `when_no_pid` when the pid file is missing."""
    try:
        file_written = (folder / name).stat().st_mtime_ns
    except FileNotFoundError:
        return False
    try:
        driver_recorded = (folder / PID_FILE).stat().st_mtime_ns
    except FileNotFoundError:
        return when_no_pid
    return file_written >= driver_recorded


def result_is_from_last_driver(folder):
    """Whether the result file is at least as new as the pid file the last driver wrote."""
    return written_since_last_driver(folder, REVIEW_RESULT_FILE, when_no_pid=False)


def exit_record_is_from_last_driver(folder):
    """Whether the exit record is at least as new as the pid file the last driver wrote. A driver killed before it
    wrote its pid file still leaves a record that counts. A driver this script did not start leaves an older record
    in place."""
    return written_since_last_driver(folder, REVIEW_EXIT_FILE, when_no_pid=True)


def driver_end_text(folder):
    """How the last driver ended, from the exit record its watcher wrote. A record older than the last driver's pid
    file counts as no record."""
    exit_file = folder / REVIEW_EXIT_FILE
    script_utils.wait_for(exit_file.exists, EXIT_RECORD_WAIT_SECONDS, EXIT_RECORD_POLL_SECONDS)
    returncode = None
    if exit_record_is_from_last_driver(folder):
        returncode = process_group.detached_returncode(exit_file)
    if returncode is None:
        return f"ended with no exit record in {exit_file}"
    return process_group.returncode_text(returncode)


def print_review_end(repo, started_here):
    folder = phase_dir(repo)
    result_file = folder / REVIEW_RESULT_FILE
    # A driver this call did not start may have sent its output elsewhere, leaving an earlier run's result.
    has_own_result = started_here or result_is_from_last_driver(folder)
    if has_own_result and review_result(folder) is not None:
        print(f"The review driver exited 0. Read {result_file}.")
        return 0
    log_file = folder / REVIEW_LOG_FILE
    try:
        log_lines = log_file.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as error:
        raise UsageError(f"no review of {repo} runs and {folder} holds no result or log ({error}); start one with "
                         f"`{code_run_names.REVIEW_START_ARGS}`") from error
    print(f"The review driver {driver_end_text(folder)}, and left no result in {result_file}.")
    if not log_lines:
        print(f"{log_file} is empty.")
        return 1
    print(f"Last lines of {log_file}:")
    for line in log_lines[-LOG_TAIL_LINES:]:
        print(line)
    return 1


def record_result_folder(repo):
    """Name the run folder of `repo` in the starting directory's run folder, where code_relay looks for the result."""
    starting_folder = phase_dir_or_none(os.getcwd())
    if starting_folder is None:
        return
    result_folder = phase_dir(repo)
    starting_folder.mkdir(parents=True, exist_ok=True)
    script_utils.write_text_atomically(starting_folder / RESULT_FOLDER_FILE, f"{result_folder}\n")


def recorded_result_folder(starting_folder):
    """The run folder of the last reviewed repo, `starting_folder` itself when no review recorded one."""
    try:
        recorded = (starting_folder / RESULT_FOLDER_FILE).read_text(encoding="utf-8")
    except FileNotFoundError:
        return starting_folder
    return pathlib.Path(recorded.strip())


def start_or_join_review(repo, flags):
    """The driver this call started, None when a driver of `repo` already runs."""
    live_pid = live_driver_pid(repo)
    if live_pid is None:
        return start_review(repo, flags)
    print(f"A review driver (pid {live_pid}) of {repo} already runs: these flags started nothing, and this "
          "call waits for that driver.")
    return None


def wait_for_driver(repo, started, seconds):
    """Whether the driver of `repo` ended within `seconds`. `started` is the driver this process started, or None."""

    def driver_ended():
        if started is not None:
            return started.has_ended()
        return live_driver_pid(repo) is None

    return script_utils.wait_for(driver_ended, seconds, POLL_SECONDS)


def wait_review(repo, flags):
    repo = str(pathlib.Path(repo).resolve())
    record_result_folder(repo)
    started = None
    if flags is not None:
        started = start_or_join_review(repo, flags)

    if not wait_for_driver(repo, started, WAIT_SECONDS):
        wait_command = shlex.join(["python3", str(pathlib.Path(__file__).resolve()),
                                   code_run_names.WAIT_REVIEW_VERB, repo])
        print(f"Still working. Run `{wait_command}` again.")
        return 0
    return print_review_end(repo, started_here=started is not None)


def checked_driver_flags(flags):
    own = [flag for flag in flags if flag.split("=", 1)[0] in OWN_DRIVER_FLAGS]
    if own:
        raise UsageError(f"{' and '.join(own)}: this script sets --repo and --state itself; leave them out")
    return flags


def review_arguments(words):
    """(repo, the driver flags or None for a wait alone) of the words after the review verb."""
    if len(words) == 1:
        return words[0], None
    flags = code_run_names.review_start_flags(words)
    if flags is not None:
        return words[0], checked_driver_flags(flags)
    raise UsageError(f"expected `{code_run_names.WAIT_REVIEW_VERB} <repo>` or "
                     f"`{code_run_names.REVIEW_START_ARGS}`, got {words}")


def new_finished_transcript(agent_id, printed):
    # Each poll parses the transcript once; that parse decides both "finished" and "newer than the printed report".
    transcript = agent_transcript(agent_id)
    if transcript is None:
        return None
    read = loop_transcript.LoopTranscript(transcript)
    if not (loop_transcript.finished_by_meta(transcript) or read.handback_lines):
        return None
    if printed and report_line(read) <= printed["line"]:
        return None
    return transcript


def print_still_working(agent_id, printed):
    print(STILL_WORKING)
    transcript = agent_transcript(agent_id)
    if transcript is None or not printed:
        return
    # The stored line is 0-based; editors and Read offsets count from 1.
    print(f"The agent's last report (line {printed['line'] + 1}) was printed by an earlier wait at {printed['time']}. "
          f"This wait prints only a newer report. When the agent was not resumed, read {transcript}.")


class AgentReport(NamedTuple):
    """A finished agent's new report: the lines to print, the plan-impact outcome (an IMPACT_* constant, None for
    an agent that is not a coder; IMPACT_NO_REPORT for any agent that left no report), and the report's text."""
    lines: list
    impact: str | None
    report: str = ""


def agent_report(agent_id, seconds=WAIT_SECONDS, wait_command=None):
    """The AgentReport of the agent's newest unprinted report, recorded as printed; None while the agent still works
    after `seconds`. `wait_command` goes to plan_impact_lines."""
    printed = printed_report(agent_id)
    transcript = script_utils.wait_for(lambda: new_finished_transcript(agent_id, printed), seconds, POLL_SECONDS)
    if not transcript:
        return None

    read = settled_agent_read(transcript)
    report = report_of(read)
    if not report.strip():
        return AgentReport([f"{NO_REPORT} Transcript: {transcript}"], IMPACT_NO_REPORT)
    lines = [report]
    impact = None
    asked = printed.get(PLAN_IMPACT_ASKED_KEY, False)
    if is_coder_transcript(transcript):
        impact_lines, asked, impact = plan_impact_lines(agent_id, transcript, report, asked, wait_command)
        lines += impact_lines
    record_printed_report(agent_id, report_line(read), asked)
    return AgentReport(lines, impact, report)


def wait_agent(agent_id):
    printed = printed_report(agent_id)
    outcome = agent_report(agent_id)
    if outcome is None:
        print_still_working(agent_id, printed)
        return 0
    for line in outcome.lines:
        print(line)
    return 0


def run(argv):
    if len(argv) == 3 and argv[1] == code_run_names.WAIT_AGENT_VERB:
        return wait_agent(checked_agent_id(argv[2]))
    if len(argv) >= 2 and argv[1] == code_run_names.WAIT_REVIEW_VERB:
        repo, flags = review_arguments(argv[2:])
        return wait_review(repo, flags)
    raise UsageError(f"unknown arguments {argv[1:]}")


def main(argv):
    try:
        return run(argv)
    except UsageError as error:
        print(f"code_wait: {error}\n{__doc__}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
