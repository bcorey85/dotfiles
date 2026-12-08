"""fork_review.py: whether a /code fork that dispatched a coder for a phase also ran its review of that phase.

The fork's own transcript decides. The reader never reads the run folder: a review packet or a stop.md left there by an
earlier run says nothing about this run. The transcript is split into phase segments at each phase_start.py or
code_phase.py start call that follows a segment needing no review or already reviewed (a transcript with no such call
is one segment). A segment that holds a coder dispatch needs, after its first coder dispatch, a review start
(`starts_review`, or a code_phase.py after-coder call whose output says the driver started), or a stop.md write. A tick
coder dispatched after the converged review comes after the first coder dispatch, so it needs no second review.

Fails open: a transcript that is missing, cannot be read, or belongs to another agent type is never judged, and a torn
line is skipped. `missing_review_reason` has two callers; this module never checks the event name:
- gates/turn_end_gate.py checks for SubagentStop (the final text reply of a fork) before it calls;
- code/coder_gate.py `hook` checks no event name: its settings.json registration on the SubagentHandback matcher
  limits it to PreToolUse SubagentHandback (a fork that ends through the hand-back).
Both checks read the fork through `read_hook_fork`, which reads a transcript once per process, so the two calls of a
SubagentStop or of a SubagentHandback share one `read_fork_review` parse.
lib/fork_close_pass.py also uses `transcript_path_of`.

Fields each event supplies: PreToolUse SubagentHandback `agent_type` and `agent_transcript_path` are `exercised`
(test_open_child_gate.py, test_coder_gate.py). The SubagentStop field names come from no captured event; when the event
lacks `agent_type` the agent's meta file (`agentType`) names it, and when it lacks `agent_transcript_path` the path is
read from the session transcript and the agent id."""
import os
import pathlib
import re
import sys
from typing import NamedTuple

import loop_transcript
import script_utils
import stored_result
from agent_names import FORK_AGENT_TYPE
from code_run_names import (
    AFTER_CODER_VERB,
    PHASE_SCRIPT,
    PHASE_START_SCRIPT,
    PHASE_START_VERB,
    REVIEW_DRIVER_SCRIPT,
    REVIEW_RUNS_LINE,
    WAIT_REVIEW_VERB,
    WAIT_SCRIPT,
    review_start_flags,
)
from shell_command import LAUNCHER_PROGRAMS, launched_arguments, tee_file_operands
from shell_command_words import command_call_arguments, script_call_arguments, unquoted_word, variable_assignments
from shell_expansion import redirect_target_words
from shell_statements import shell_code
from stop_file_names import STOP_FILE

# The first record of a /code fork is the skill text, which opens with the skill's base directory.
SKILL_BASE = re.compile(rf"\A{re.escape(script_utils.SKILL_BASE_MARKER)} \S*/skills/code\s*\n")

CLOSE_BRANCH_SKILLS = frozenset({"close-branch", "claude:close-branch"})

# A write target that is one variable: `$f` or `${f}`.
WHOLE_VARIABLE = re.compile(r"\$\{?(?P<name>\w+)\}?")

NOTIFIED_OUTPUT = re.compile(r"<tool-use-id>\s*([\w-]+)\s*</tool-use-id>\s*<output-file>\s*([^<]+?)\s*</output-file>")

CODE_SCRIPTS_DIR =pathlib.Path(__file__).resolve().parents[1] / "code"

REASON = ("This /code run dispatched a coder for a phase but ran no review of it and wrote no stop. Run "
          f"`python3 {CODE_SCRIPTS_DIR / PHASE_SCRIPT} {AFTER_CODER_VERB} <coder agentId>` now, again while it "
          "prints Still working: it waits on the coder, then starts and waits on the review, as step 4 of the /code "
          f"skill says. If the run must stop before its review, write the stop to `<run folder>/{STOP_FILE}` first.")


class Segment(NamedTuple):
    """One phase of the run. Each field except coder_line holds transcript line numbers, oldest first. coder_line is
    the line of the first coder dispatch, None when the phase dispatched none. after_coder_ids holds the tool_use ids
    of the after-coder calls, whose results say whether a review started."""
    coder_line: int | None
    review_start_lines: list
    review_wait_lines: list
    stop_lines: list
    after_coder_ids: set


class ForkReview(NamedTuple):
    is_code_run: bool
    segments: list
    ran_close_branch: bool


class HookFork(NamedTuple):
    transcript_path: str
    review: ForkReview


# Per transcript path: the ForkReview read, or the OSError the read raised.
HOOK_FORK_READS = {}


def new_segment():
    return Segment(None, [], [], [], set())


def string_content(record):
    """The message content of a record when it is one string, else an empty string."""
    message = record.get("message")
    if not isinstance(message, dict):
        return ""
    content = message.get("content")
    if not isinstance(content, str):
        return ""
    return content


def is_stop_target(target, assigned):
    """Whether a write target names the stop file: its basename is the stop file, or it is one variable (`$f`,
    `${f}`) that the command assigned a value with that basename."""
    if os.path.basename(target) == STOP_FILE:
        return True
    variable = WHOLE_VARIABLE.fullmatch(target)
    if not variable:
        return False
    return os.path.basename(assigned.get(variable["name"], "")) == STOP_FILE


def writes_stop_file(command):
    """Whether the command writes the stop file: a redirect or a `tee` operand whose basename is the stop file, or one
    that is a variable the command assigned a stop-file path."""
    assigned = variable_assignments(command)
    code = shell_code(command)
    targets = [unquoted_word(word) for word in redirect_target_words(code)]
    for operands in command_call_arguments(command, "tee"):
        targets += tee_file_operands(operands)
    for launcher in LAUNCHER_PROGRAMS:
        for launcher_words in command_call_arguments(command, launcher):
            operands = launched_arguments(launcher_words, "tee")
            targets += tee_file_operands(operands)
    return any(is_stop_target(target, assigned) for target in targets)


def starts_review(command):
    """Whether the command itself starts the review driver: a review_driver.py call, or a code_wait.py review call
    that hands it flags after `--`."""
    if script_call_arguments(command, REVIEW_DRIVER_SCRIPT):
        return True
    wait_calls = script_call_arguments(command, WAIT_SCRIPT)
    return any(call[:1] == [WAIT_REVIEW_VERB] and review_start_flags(call[1:]) is not None for call in wait_calls)


def read_bash_call(segments, line_number, call_id, command):
    if not isinstance(command, str):
        return

    # A phase_start.py call opens a new phase only after a phase that needs no review or got one: a fork also calls it
    # mid-phase to read the run state, and a resumed fork's tick coder comes before its first call.
    starts_phase = script_call_arguments(command, PHASE_START_SCRIPT) or any(
        call[:1] == [PHASE_START_VERB] for call in script_call_arguments(command, PHASE_SCRIPT))
    if starts_phase and segment_reviewed(segments[-1]):
        segments.append(new_segment())
    segment = segments[-1]
    if writes_stop_file(command):
        segment.stop_lines.append(line_number)
    if starts_review(command):
        segment.review_start_lines.append(line_number)
        segment.review_wait_lines.append(line_number)
    if any(call[:1] == [AFTER_CODER_VERB] for call in script_call_arguments(command, PHASE_SCRIPT)):
        segment.after_coder_ids.add(call_id)

    wait_calls = script_call_arguments(command, WAIT_SCRIPT)
    if any(call[:1] == [WAIT_REVIEW_VERB] for call in wait_calls):
        segment.review_wait_lines.append(line_number)


def read_agent_call(segments, line_number, tool_input):
    segment = segments[-1]
    if segment.coder_line is not None:
        return

    subagent_type = tool_input.get("subagent_type")
    if not isinstance(subagent_type, str) or not script_utils.CODERS.match(subagent_type):
        return
    segments[-1] = segment._replace(coder_line=line_number)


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


def read_after_coder_results(segment, line_number, record):
    for block in script_utils.record_blocks(record, "tool_result"):
        if block.get("tool_use_id") not in segment.after_coder_ids:
            continue
        preview = loop_transcript.text_of(block.get("content"))
        output = full_output(record, preview)
        if REVIEW_RUNS_LINE in output:
            segment.review_start_lines.append(line_number)
            segment.review_wait_lines.append(line_number)


def notification_text(record):
    """The text a record delivers as a task notification: a user record's, or a queued attachment's prompt."""
    attachment = record.get("attachment")
    if isinstance(attachment, dict):
        return str(attachment.get("prompt") or "")
    if record.get("type") != "user":
        return ""
    texts = loop_transcript.record_texts(record)
    return " ".join(texts)


def read_after_coder_notifications(segment, line_number, record):
    """A call the harness moved to the background prints into the output file its task notification names."""
    text = notification_text(record)
    for notification in NOTIFIED_OUTPUT.finditer(text):
        call_id, output_file = notification.groups()
        if call_id not in segment.after_coder_ids:
            continue
        try:
            output = pathlib.Path(output_file).read_text(encoding="utf-8", errors="replace")
        except OSError as error:
            print(f"fork-review: cannot read the background output {output_file}: {error}", file=sys.stderr)
            continue
        if REVIEW_RUNS_LINE in output:
            segment.review_start_lines.append(line_number)
            segment.review_wait_lines.append(line_number)


def read_line(segments, line_number, line):
    """Reads one transcript line into the segments. Returns whether the line's own calls include a Skill call of
    /close-branch."""
    record = script_utils.transcript_record(line)
    if record is None:
        return False
    # Before the own-calls test: a queued notification is an attachment record.
    read_after_coder_notifications(segments[-1], line_number, record)
    if not script_utils.makes_own_calls(record):
        return False

    read_after_coder_results(segments[-1], line_number, record)
    ran_close_branch = False
    for block in script_utils.record_blocks(record, "tool_use"):
        name = block.get("name")
        tool_input = script_utils.block_input(block)
        if name == "Skill" and tool_input.get("skill") in CLOSE_BRANCH_SKILLS:
            ran_close_branch = True
        elif name == "Bash":
            read_bash_call(segments, line_number, block.get("id"), tool_input.get("command"))
        elif name == "Agent":
            read_agent_call(segments, line_number, tool_input)
        elif name in loop_transcript.WRITE_TOOL_NAMES:
            for written_path in loop_transcript.input_paths(tool_input):
                if os.path.basename(written_path) == STOP_FILE:
                    segments[-1].stop_lines.append(line_number)
    return ran_close_branch


def read_fork_review(transcript_path):
    """The ForkReview of a fork transcript, read in one pass, with whether the fork's own calls include a Skill call
    of /close-branch. A transcript whose first record is not the /code skill
    text is not a code run and is not read further."""
    segments = [new_segment()]
    ran_close_branch = False
    seen_first_record = False
    with open(transcript_path, encoding="utf-8", errors="replace") as transcript:
        for line_number, line in enumerate(transcript):
            if seen_first_record:
                if read_line(segments, line_number, line):
                    ran_close_branch = True
                continue

            record = script_utils.transcript_record(line)
            if record is None:
                continue
            seen_first_record = True
            if not SKILL_BASE.match(string_content(record)):
                return ForkReview(False, segments, False)
    return ForkReview(seen_first_record, segments, ran_close_branch)


def segment_reviewed(segment):
    """Whether a phase needs no review or got one: it dispatched no coder, or a stop.md write comes after the first
    coder dispatch, or a review start comes after it."""
    coder_line = segment.coder_line
    if coder_line is None:
        return True
    if any(stop_line > coder_line for stop_line in segment.stop_lines):
        return True

    for start_line in segment.review_start_lines:
        if start_line <= coder_line:
            continue
        if any(wait_line >= start_line for wait_line in segment.review_wait_lines):
            return True
    return False


def reviewed(fork_review):
    """Whether every phase of the fork is reviewed."""
    return all(segment_reviewed(segment) for segment in fork_review.segments)


def transcript_path_of(hook):
    """The fork's transcript path from the event, None when the event names no way to find it."""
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
    """REASON when the hook's agent is a /code fork that dispatched a coder for a phase and ran no review of it and
    wrote no stop, else None. It does not check the event name."""
    try:
        fork = read_hook_fork(hook)
    except OSError as error:
        print(f"fork-review: cannot read {transcript_path_of(hook)}: {error}", file=sys.stderr)
        return None
    if fork is None:
        return None
    if not fork.review.is_code_run or reviewed(fork.review):
        return None
    return REASON
