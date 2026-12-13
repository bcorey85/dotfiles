"""fork_review.py: whether a code-fork that dispatched a coder for a phase finished that phase's review, or stopped
before the phase ended with an explicit incomplete stop.

`missing_review_reason` returns REASON with what is missing, or None; `review_gaps` returns the list of what is
missing. A phase counts as reviewed on a finished review or an incomplete stop, read from the code-fork's own
transcript; the last phase's work tree is read too. It fails open on the transcript: one that is missing, unreadable
or another agent's is never judged. It fails closed on a call of phase_start.py, plan_edit.py or full_check.py that
cannot be read as bash: the phase is not reviewed. gates/turn_end_gate.py (SubagentStop) and code/coder_gate.py
`hook` (SubagentHandback) call it, and neither checks the event name here."""

import dataclasses
import os
import pathlib
import re
import sys
from typing import NamedTuple

import full_check_receipt
import loop_transcript
import plan_format
import reviewed_tree
import script_utils
import source_paths
import stored_result
from agent_names import FORK_AGENT_TYPE, TEST_REVIEWER_AGENT_TYPE
from bash_ast import read_command
from code_run_names import (
    AFTER_CODER_VERB,
    FULL_CHECK_SCRIPT,
    NO_REPORT,
    PHASE_CHANGE_FILE_SCRIPT,
    PHASE_SCRIPT,
    PHASE_START_SCRIPT,
    PHASE_START_VERB,
    PLAN_EDIT_SCRIPT,
    REVIEW_DRIVER_SCRIPT,
    REVIEW_RUNS_LINE,
    RUN_FOLDER_NAME,
    STILL_WORKING,
    TARGETED_FLAG,
    TICK_VERB,
    WAIT_AGENT_VERB,
    WAIT_REVIEW_VERB,
    WAIT_SCRIPT,
    review_start_flags,
)
from command_words import expand_assigned, variable_assignments, word_names_command
from launched_command import placed_statements, script_call_arguments
from stop_file_names import STOP_FILE

# The first record of a code-fork is the skill text, which opens with the skill's base directory.
SKILL_BASE = re.compile(rf"\A{re.escape(script_utils.SKILL_BASE_MARKER)} \S*/skills/code\s*\n")

CLOSE_BRANCH_SKILLS = frozenset({"close-branch", "claude:close-branch"})

# The opening line of the /code phase-complete block (skills/code/phase-end-block.md).
PHASE_COMPLETE = re.compile(r"\A\s*(Phase \S+ complete\b|All phases complete\b)")
RESUME_LINE = re.compile(r"^To go on:\s*\S", re.M)

REASON = (
    "This /code run dispatched a coder for a phase and shows neither a finished review of it nor an incomplete "
    "stop. Finish step 4 of the /code skill: the review loop in `~/.claude/skills/_shared/review-loop.md`, then "
    "step e's change-file check and tick. If the run must stop before the phase ends, write an incomplete stop "
    f"to `<run folder>/{STOP_FILE}` with the Write tool: what stopped and why, then its `To go on:` line. A "
    "phase-complete stop does not count without that review."
)


class Tick(NamedTuple):
    line: int
    plan: str
    phase: str | None


class TargetedCheck(NamedTuple):
    line: int
    base: str | None


@dataclasses.dataclass
class Segment:
    """One phase of the run. coder_line is the line of the first coder dispatch, None when the phase dispatched none.
    Every *_lines field holds transcript line numbers, oldest first. phase is the <N> of a `phase_start.py --phase`
    call, and repo the folder the phase's calls ran in."""

    coder_line: int | None = None
    review_start_lines: list = dataclasses.field(default_factory=list)
    review_wait_lines: list = dataclasses.field(default_factory=list)
    stop_lines: list = dataclasses.field(default_factory=list)
    phase: str | None = None
    repo: str | None = None
    ticks: list = dataclasses.field(default_factory=list)
    checks: list = dataclasses.field(default_factory=list)
    change_file_lines: list = dataclasses.field(default_factory=list)
    test_report_lines: list = dataclasses.field(default_factory=list)
    unread_call_lines: list = dataclasses.field(default_factory=list)


class Pending(NamedTuple):
    """A call whose result decides evidence: its segment and its kind."""

    segment: Segment
    kind: str


class ForkReview(NamedTuple):
    is_code_run: bool
    segments: list
    ran_close_branch: bool


class HookFork(NamedTuple):
    transcript_path: str
    review: ForkReview


# Per transcript path: the ForkReview read, or the OSError the read raised.
HOOK_FORK_READS = {}


def string_content(record):
    """The message content of a record when it is one string, else an empty string."""
    message = record.get("message")
    if not isinstance(message, dict):
        return ""
    content = message.get("content")
    if not isinstance(content, str):
        return ""
    return content


def starts_review(command):
    """Whether the command itself starts the review driver: a review_driver.py call, or a code_wait.py review call
    that hands it flags after `--`."""
    if script_call_arguments(command, REVIEW_DRIVER_SCRIPT):
        return True
    wait_calls = script_call_arguments(command, WAIT_SCRIPT)
    return any(call[:1] == [WAIT_REVIEW_VERB] and review_start_flags(call[1:]) is not None for call in wait_calls)


def is_run_folder_stop(file_path):
    """Whether a path is the stop file of a /code run folder: `stop.md` in a `code-phase` folder inside a git dir."""
    path = pathlib.PurePath(file_path)
    if path.name != STOP_FILE or path.parent.name != RUN_FOLDER_NAME:
        return False
    return ".git" in path.parts[:-2]


def is_incomplete_stop_text(text):
    """Whether stop text says the phase did not end: no phase-complete opening, a reason line, and a resume line."""
    if not isinstance(text, str) or PHASE_COMPLETE.match(text):
        return False
    if not RESUME_LINE.search(text):
        return False
    reason_lines = [line for line in text.splitlines() if line.strip() and not RESUME_LINE.match(line)]
    return bool(reason_lines)


def is_incomplete_stop_write(tool_input):
    """Whether a Write call's input writes an incomplete stop to a run folder's stop file."""
    file_path = str(tool_input.get("file_path") or "")
    return is_run_folder_stop(file_path) and is_incomplete_stop_text(tool_input.get("content"))


def option_value(words, option):
    """The value of the last `option` in `words`, given as `option value` or `option=value`; None when there is
    none."""
    joined_prefix = option + "="
    for index in range(len(words) - 1, -1, -1):
        word = words[index]
        if word.startswith(joined_prefix):
            return word[len(joined_prefix) :]
        if word == option:
            return words[index + 1] if index + 1 < len(words) else None
    return None


def phase_start_number(words):
    """The <N> of a `phase_start.py --phase <plan> <N>` call, None without `--phase`."""
    if "--phase" not in words:
        return None
    index = words.index("--phase")
    return words[index + 2] if index + 2 < len(words) else None


def placed_script_calls(command, cwd, script_name):
    """(the words after the script, the folder the call runs in) for each simple command of `command` that runs
    `script_name`, with `cd` moves from `cwd` followed and the command's own `NAME=value` assignments and `$PWD`
    expanded. The folder is None where the shell's folder is unknown."""
    assigned = variable_assignments(command)
    calls = []
    parsed = read_command(command)
    placed = placed_statements(parsed, cwd or "/", on_unread=lambda _reason: None)
    for placed_command in placed:
        folder = placed_command.directory
        known = {**assigned, "HOME": os.environ.get("HOME", "")}
        if folder:
            known["PWD"] = folder
        words = [expand_assigned(word, known) for word in placed_command.words]
        for index, word in enumerate(words):
            if word_names_command(word, script_name):
                calls.append((words[index + 1 :], folder))
                break
    return calls


def names_unread_script_call(command):
    """Whether the command text cannot be read as bash and names a script whose calls place the phase (its start, its
    tick, its targeted check). Such a call gives `placed_script_calls` nothing, so the phase's end is unknown."""
    if read_command(command).readable:
        return False
    placing_scripts = (PHASE_START_SCRIPT, PLAN_EDIT_SCRIPT, FULL_CHECK_SCRIPT)
    return any(script in command for script in placing_scripts)


def full_output(record, preview):
    """The whole text of a result: the stored file's when the row names one and it can be read, else `preview`."""
    stored_path = stored_result.persisted_output_path(record)
    if stored_path is None:
        return preview
    try:
        return pathlib.Path(stored_path).read_text(encoding="utf-8", errors="replace")
    except OSError as error:
        print(f"fork-review: cannot read the stored result {stored_path}: {error}", file=sys.stderr)
        return preview


class ForkReader:
    """Reads a code-fork transcript line by line into phase segments."""

    def __init__(self):
        self.segments = [Segment()]
        self.pending = {}
        self.pending_ends = {}
        self.waited_agents = {}
        self.awaited_test_reports = {}
        self.ran_close_branch = False

    def read_line(self, line_number, line):
        record = script_utils.transcript_record(line)
        if record is None:
            return
        # Before the own-calls test: a queued notification is an attachment record.
        self.read_notifications(line_number, record)
        if not script_utils.makes_own_calls(record):
            return

        for block in script_utils.record_blocks(record, "tool_result"):
            self.read_result(line_number, record, block)
        for block in script_utils.record_blocks(record, "tool_use"):
            self.read_call(line_number, record, block)

    def read_call(self, line_number, record, block):
        name = block.get("name")
        call_id = block.get("id")
        tool_input = script_utils.block_input(block)
        if name == "Skill" and tool_input.get("skill") in CLOSE_BRANCH_SKILLS:
            self.ran_close_branch = True
        elif name == "Bash":
            self.read_bash_call(line_number, record.get("cwd"), call_id, tool_input.get("command"))
        elif name == "Agent":
            self.read_agent_call(line_number, call_id, tool_input)
        elif name == "Write" and is_incomplete_stop_write(tool_input):
            self.pending[call_id] = Pending(self.segments[-1], "stop")

    def read_bash_call(self, line_number, cwd, call_id, command):
        if not isinstance(command, str):
            return

        # A phase_start.py call opens a new phase only after a phase that needs no review or got one: a code-fork
        # also calls it mid-phase to read the run state, and a resumed code-fork's tick coder comes before its first
        # call.
        start_calls = script_call_arguments(command, PHASE_START_SCRIPT)
        phase_calls = script_call_arguments(command, PHASE_SCRIPT)
        starts_phase = start_calls or any(call[:1] == [PHASE_START_VERB] for call in phase_calls)
        if starts_phase and segment_reviewed(self.segments[-1]):
            self.segments.append(Segment())
        segment = self.segments[-1]
        if names_unread_script_call(command):
            segment.unread_call_lines.append(line_number)
        for words, folder in placed_script_calls(command, cwd, PHASE_START_SCRIPT):
            segment.phase = phase_start_number(words) or segment.phase
            segment.repo = folder or segment.repo
        if starts_review(command):
            segment.review_start_lines.append(line_number)
            segment.review_wait_lines.append(line_number)
        if any(call[:1] == [AFTER_CODER_VERB] for call in phase_calls):
            self.pending[call_id] = Pending(segment, "after_coder")
        wait_calls = script_call_arguments(command, WAIT_SCRIPT)
        if any(call[:1] == [WAIT_REVIEW_VERB] for call in wait_calls):
            segment.review_wait_lines.append(line_number)
        self.read_loop_end_calls(segment, line_number, cwd, call_id, command)

    def read_loop_end_calls(self, segment, line_number, cwd, call_id, command):
        """The prose loop's end of a phase: its targeted check, the change-file check and the tick."""
        ends = []
        for call, folder in placed_script_calls(command, cwd, PLAN_EDIT_SCRIPT):
            if call[:1] == [TICK_VERB] and len(call) >= 2:
                plan = os.path.join(folder or segment.repo or "", os.path.expanduser(call[1]))
                ends.append(Tick(line_number, plan, call[2] if len(call) >= 3 else None))
        for call, folder in placed_script_calls(command, cwd, FULL_CHECK_SCRIPT):
            if TARGETED_FLAG in call:
                ends.append(TargetedCheck(line_number, option_value(call, "--base")))
                segment.repo = segment.repo or folder
        if ends:
            self.pending_ends[call_id] = (segment, tuple(ends))
        if any("--branch" not in call for call in script_call_arguments(command, PHASE_CHANGE_FILE_SCRIPT)):
            self.pending[call_id] = Pending(segment, "change_file")
        self.read_agent_wait(call_id, command)

    def read_agent_wait(self, call_id, command):
        """A `code_wait.py agent <id>` call: its result is the agent's report."""
        for call in script_call_arguments(command, WAIT_SCRIPT):
            if call[:1] == [WAIT_AGENT_VERB] and len(call) >= 2:
                self.waited_agents[call_id] = call[1]

    def read_agent_call(self, line_number, call_id, tool_input):
        segment = self.segments[-1]
        subagent_type = tool_input.get("subagent_type")
        if not isinstance(subagent_type, str):
            return
        if subagent_type == TEST_REVIEWER_AGENT_TYPE:
            self.pending[call_id] = Pending(segment, "test_reviewer")
        if segment.coder_line is None and script_utils.CODERS.match(subagent_type):
            segment.coder_line = line_number

    def read_result(self, line_number, record, block):
        call_id = block.get("tool_use_id")
        is_error = bool(block.get("is_error"))
        self.read_end_result(call_id, is_error)
        if not is_error:
            self.read_agent_wait_result(call_id, line_number, loop_transcript.text_of(block.get("content")).strip())
        pending = self.pending.get(call_id)
        if pending is None:
            return
        segment = pending.segment
        if pending.kind == "after_coder":
            preview = loop_transcript.text_of(block.get("content"))
            self.take_after_coder_output(segment, line_number, full_output(record, preview))
        elif pending.kind == "change_file" and not is_error:
            segment.change_file_lines.append(line_number)
        elif pending.kind == "stop" and not is_error:
            segment.stop_lines.append(line_number)
        elif pending.kind == "test_reviewer" and not is_error:
            self.take_test_reviewer_result(segment, line_number, loop_transcript.text_of(block.get("content")))

    def read_end_result(self, call_id, is_error):
        """A tick or targeted check counts only when its call returned no error."""
        ended = self.pending_ends.get(call_id)
        if ended is None or is_error:
            return
        segment, ends = ended
        for end in ends:
            if isinstance(end, Tick):
                segment.ticks.append(end)
            else:
                segment.checks.append(end)

    def read_agent_wait_result(self, call_id, line_number, text):
        """A `code_wait.py agent` call exits 0 also when the agent still runs or left no report; only a printed report
        counts."""
        if text.startswith((STILL_WORKING, NO_REPORT)):
            return
        agent_id = self.waited_agents.get(call_id)
        segment = self.awaited_test_reports.get(agent_id)
        if segment is not None:
            segment.test_report_lines.append(line_number)

    @staticmethod
    def take_after_coder_output(segment, line_number, output):
        if REVIEW_RUNS_LINE in output:
            segment.review_start_lines.append(line_number)
            segment.review_wait_lines.append(line_number)

    def take_test_reviewer_result(self, segment, line_number, text):
        """A foreground dispatch's result is its report; a background dispatch's report comes later as an agent
        message from the agent id it names."""
        launched = loop_transcript.AGENT_ID.search(text) if loop_transcript.ASYNC_LAUNCH in text else None
        if launched is None:
            segment.test_report_lines.append(line_number)
            return
        self.awaited_test_reports[launched.group(1)] = segment

    def read_notifications(self, line_number, record):
        """A call the harness moved to the background prints into the output file its task notification names, and a
        background agent's report arrives as an agent message."""
        carrier = loop_transcript.notification_carrier(record)
        for call_id, output_file in loop_transcript.notified_output_files(carrier):
            pending = self.pending.get(call_id)
            if pending is None or pending.kind != "after_coder":
                continue
            try:
                output = pathlib.Path(output_file).read_text(encoding="utf-8", errors="replace")
            except OSError as error:
                print(f"fork-review: cannot read the background output {output_file}: {error}", file=sys.stderr)
                continue
            self.take_after_coder_output(pending.segment, line_number, output)
        for agent_id, _report in loop_transcript.AGENT_MESSAGE.findall(carrier):
            self.take_test_report_of(agent_id, line_number)
        for agent_id, result in loop_transcript.NOTIFIED_TASK_RESULT.findall(carrier):
            if result.strip():
                self.take_test_report_of(agent_id, line_number)
        for call_id, report in loop_transcript.NOTIFICATION.findall(carrier):
            pending = self.pending.get(call_id)
            if pending is not None and pending.kind == "test_reviewer" and report:
                pending.segment.test_report_lines.append(line_number)

    def take_test_report_of(self, agent_id, line_number):
        segment = self.awaited_test_reports.get(agent_id)
        if segment is not None:
            segment.test_report_lines.append(line_number)


def read_fork_review(transcript_path):
    """The ForkReview of a code-fork transcript, read in one pass, with whether the code-fork's own calls include a
    Skill call of /close-branch. A transcript whose first record is not the /code skill
    text is not a code run and is not read further."""
    reader = ForkReader()
    seen_first_record = False
    with open(transcript_path, encoding="utf-8", errors="replace") as transcript:
        for line_number, line in enumerate(transcript):
            if seen_first_record:
                reader.read_line(line_number, line)
                continue

            record = script_utils.transcript_record(line)
            if record is None:
                continue
            seen_first_record = True
            if not SKILL_BASE.match(string_content(record)):
                return ForkReview(False, reader.segments, False)
    return ForkReview(seen_first_record, reader.segments, reader.ran_close_branch)


def after(lines, line_number):
    return any(line > line_number for line in lines)


def driver_reviewed(segment):
    """Whether the scripted loop's driver started after the first coder dispatch and was waited on."""
    for start_line in segment.review_start_lines:
        if start_line <= segment.coder_line:
            continue
        if any(wait_line >= start_line for wait_line in segment.review_wait_lines):
            return True
    return False


def phase_ticks(segment):
    """The tick calls of the segment's phase after its first coder dispatch."""
    return [
        tick
        for tick in segment.ticks
        if tick.line > segment.coder_line and tick.phase is not None and tick.phase == segment.phase
    ]


def phase_checks(segment):
    """The targeted checks after the first coder dispatch."""
    return [check for check in segment.checks if check.line > segment.coder_line]


def loop_finished(segment):
    """Whether the transcript shows the prose loop's end after the first coder dispatch: the phase's tick, or for a
    planless phase a targeted check followed by a change-file check with no error result."""
    if segment.phase is not None:
        return bool(phase_ticks(segment))
    checks = phase_checks(segment)
    return bool(checks) and after(segment.change_file_lines, checks[0].line)


def segment_reviewed(segment):
    """Whether a phase needs no review or got one, read from the transcript alone."""
    if segment.coder_line is None:
        return True
    if after(segment.unread_call_lines, segment.coder_line):
        return False
    if after(segment.stop_lines, segment.coder_line) or driver_reviewed(segment):
        return True
    return loop_finished(segment)


def phase_base(segment):
    """The phase base the tree is read against: the `--base` of the phase's last targeted check, else HEAD, which
    phase_start.py printed for every phase of a run that has not committed."""
    bases = [check.base for check in phase_checks(segment) if check.base]
    return bases[-1] if bases else "HEAD"


def empty_diff(repo, base):
    """Whether the work tree of `repo` holds no change against `base`; None when it cannot be read."""
    try:
        fingerprint = reviewed_tree.tree_fingerprint(repo, base=base)
    except (reviewed_tree.TreeFingerprintError, OSError):
        return None
    return fingerprint == reviewed_tree.NO_CHANGE_FINGERPRINT


def transcript_gaps(segment, repo):
    """What the transcript leaves out of the phase's end: the tick of a planned phase, or for a planless phase with a
    diff, the targeted check and change-file check."""
    if segment.phase is not None:
        if phase_ticks(segment):
            return []
        return [f"no `plan_edit.py tick` of Phase {segment.phase} came after the coder"]
    if loop_finished(segment) or (repo and empty_diff(repo, phase_base(segment))):
        return []
    return ["no targeted check followed by a passing phase_change_file.py came after the coder"]


def tree_gaps(segment, repo, base):
    """What the work tree and the plan leave unproven of a phase end the transcript shows."""
    if segment.phase is not None:
        plan = phase_ticks(segment)[-1].plan
        try:
            ticked = plan_format.phase_is_done(plan, segment.phase)
        except (OSError, plan_format.PlanFormatError) as error:
            return [f"the plan {plan} cannot be read: {error}"]
        return [] if ticked else [f"the plan {plan} does not mark Phase {segment.phase} done"]
    if empty_diff(repo, base) or full_check_receipt.targeted_check_covers_tree(repo, base):
        return []
    return ["no finished targeted check covers the work tree as it stands"]


def last_segment_gaps(segment):
    """What keeps the last phase from counting as reviewed; empty when it is reviewed."""
    if segment.coder_line is None:
        return []
    if after(segment.unread_call_lines, segment.coder_line):
        return [
            "a call of phase_start.py, plan_edit.py or full_check.py after the coder cannot be read as bash, so "
            "the phase's end is unknown"
        ]
    if after(segment.stop_lines, segment.coder_line) or driver_reviewed(segment):
        return []
    repo = script_utils.repo_root(segment.repo) if segment.repo else None
    gaps = transcript_gaps(segment, repo)
    if gaps:
        return gaps
    if repo is None:
        return ["the folder the phase ran in is no git work tree, so the phase's end cannot be read"]

    named_base = phase_base(segment)
    base = script_utils.git_output(repo, "rev-parse", "--verify", "--end-of-options", f"{named_base}^{{commit}}")
    if not base:
        return [f"the phase base {named_base} names no commit"]
    gaps = tree_gaps(segment, repo, base)
    if gaps:
        return gaps
    tests = source_paths.changed_test_paths(repo, base)
    if tests is None:
        return [f"the changed tests against {base} cannot be listed"]
    if tests and not after(segment.test_report_lines, segment.coder_line):
        return [f"tests changed ({', '.join(tests[:3])}) and no test-reviewer report came back after the coder"]
    return []


def review_gaps(fork_review):
    """What keeps the code-fork's phases from counting as reviewed; empty when every phase is."""
    *earlier, last = fork_review.segments
    if not all(segment_reviewed(segment) for segment in earlier):
        return ["an earlier phase of this run has no review after its coder"]
    return last_segment_gaps(last)


def transcript_path_of(hook):
    """The code-fork's transcript path from the event, None when the event names no way to find it."""
    names_agent_path = hook.get("agent_transcript_path")
    names_session_path = hook.get("transcript_path") and hook.get("agent_id")
    if not names_agent_path and not names_session_path:
        return None
    return script_utils.agent_transcript_path(hook)


def code_fork_transcript(hook):
    """The transcript path of the hook's agent when it is a code-fork and the file exists, else None."""
    transcript_path = transcript_path_of(hook)
    if transcript_path is None or not os.path.isfile(transcript_path):
        return None

    agent_type = hook.get("agent_type") or loop_transcript.agent_meta(transcript_path).get("agentType")
    if agent_type != FORK_AGENT_TYPE:
        return None
    return transcript_path


def read_hook_fork(hook):
    """The HookFork of the hook's agent when it is a code-fork whose transcript exists, else None. The transcript is
    read once per process: a read that raised OSError raises the same error on each later call."""
    transcript_path = code_fork_transcript(hook)
    if transcript_path is None:
        return None

    if transcript_path not in HOOK_FORK_READS:
        try:
            HOOK_FORK_READS[transcript_path] = read_fork_review(transcript_path)
        except OSError as error:
            HOOK_FORK_READS[transcript_path] = error
    result = HOOK_FORK_READS[transcript_path]
    if isinstance(result, OSError):
        raise result
    return HookFork(transcript_path, result)


def missing_review_reason(hook):
    """REASON and what is missing when the hook's agent is a code-fork that dispatched a coder for a phase and shows
    neither a finished review of it nor an incomplete stop, else None. It does not check the event name."""
    try:
        fork = read_hook_fork(hook)
    except OSError as error:
        print(f"fork-review: cannot read {transcript_path_of(hook)}: {error}", file=sys.stderr)
        return None
    if fork is None or not fork.review.is_code_run:
        return None
    gaps = review_gaps(fork.review)
    if not gaps:
        return None
    return f"{REASON} Missing: {'; '.join(gaps)}."
