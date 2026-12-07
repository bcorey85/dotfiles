"""user_prompts.py: the prompts the user typed in a session's main transcript. A tool result, a meta record (command
expansions, reminders), a subagent record, a record with an origin other than the human (a peer message, a task
notification), a compaction summary and a shell or command echo are not the user's words. `starts_turn` is wider: it
marks every main-session record that begins a turn, typed or not (a shell echo, a task notification, a peer
message). `turn_handed_off_in` reads whether the current turn messaged a peer session or started a herdr lane. Not a
hook itself."""
import re

import script_utils
from shell_command_words import command_call_arguments

# Text inside a typed prompt that the user did not write: a paste, and a reminder the harness appends.
NOT_USER_WORDS = re.compile(r"<(pasted_content|system-reminder)\b.*?</\1[^>]*>", re.S | re.I)
# Claude Code's own shell and command echoes.
ECHO_PREFIXES = ("<bash-input>", "<bash-stdout>", "<bash-stderr>", "<local-command-")
# Records a user prompt never is: the echoes, a peer session's message and a task notification (old forms).
NOT_TYPED_PREFIXES = (*ECHO_PREFIXES, "<cross-session-message", "Another Claude session sent a message",
                        "<task-notification>")
LANE_START_SCRIPTS = ("herdr-worktree", "herdr-phase-change", "herdr-lane-resume")
# A call with one of these starts no lane: it prints help, closes one or records a new owner.
NO_START_OPTIONS = {"--help", "-h", "--close", "--reown"}


def prompt_text(record):
    """The text of a transcript record when it is a prompt the user typed in the main session, else None."""
    if record.get("type") != "user" or record.get("isMeta") or record.get("isSidechain"):
        return None
    origin = record.get("origin")
    if record.get("isCompactSummary") or (isinstance(origin, dict) and origin.get("kind") != "human"):
        return None
    content = (record.get("message") or {}).get("content")
    if isinstance(content, list) and all(isinstance(block, dict) and block.get("type") == "text"
                                         for block in content):
        content = "".join(str(block.get("text", "")) for block in content)
    if not isinstance(content, str) or content.lstrip().startswith(NOT_TYPED_PREFIXES):
        return None
    return content


def starts_turn(record):
    """Whether a transcript record begins a turn of the main session: a user record that is no subagent, meta or
    compaction record and carries no tool result. A typed prompt, a shell echo, a task notification and a peer message
    all start one."""
    if record.get("type") != "user":
        return False
    if record.get("isSidechain") or record.get("isMeta") or record.get("isCompactSummary"):
        return False
    message = record.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, str):
        return True
    if not isinstance(content, list):
        return False
    return not any(isinstance(block, dict) and block.get("type") == "tool_result" for block in content)


def _record_blocks(record):
    content = (record.get("message") or {}).get("content")
    if not isinstance(content, list):
        return []
    return [block for block in content if isinstance(block, dict)]


def starts_herdr_lane(command):
    """Whether a Bash command runs a call that starts or prompts a herdr lane."""
    # Every Bash command of a session comes through here, so most skip the shell parse.
    if "herdr" not in command:
        return False
    lane_calls = []
    for script in LANE_START_SCRIPTS:
        lane_calls += command_call_arguments(command, script)
    for arguments in command_call_arguments(command, "herdr"):
        if arguments[:2] == ["agent", "prompt"]:
            lane_calls.append(arguments)
    return any(NO_START_OPTIONS.isdisjoint(arguments) for arguments in lane_calls)


def hands_off(block):
    """Whether a tool_use block messages a peer session or starts a herdr lane: its reply starts a later turn."""
    if block.get("name") == "SendMessage":
        return True
    command = (block.get("input") or {}).get("command")
    return block.get("name") == "Bash" and isinstance(command, str) and starts_herdr_lane(command)


class TurnHandOffs:
    """Folds transcript records, oldest first, into whether the current turn handed work off (`hands_off`). A turn
    start clears it."""

    def __init__(self):
        self.handed_off = False

    def read(self, record):
        if starts_turn(record):
            self.handed_off = False
        if not script_utils.makes_own_calls(record):
            return
        if any(block.get("type") == "tool_use" and hands_off(block) for block in _record_blocks(record)):
            self.handed_off = True


def turn_handed_off_in(records):
    """Whether the current turn handed work off, read over parsed records oldest first."""
    hand_offs = TurnHandOffs()
    for record in records:
        hand_offs.read(record)
    return hand_offs.handed_off


def user_words(prompt):
    """The prompt without the pasted blocks and appended reminders the user did not write."""
    return NOT_USER_WORDS.sub(" ", prompt)


def typed_prompt(record):
    """The text of a record that is a non-blank prompt the user typed, else None."""
    text = prompt_text(record)
    if text is not None and text.strip():
        return text
    return None


def latest_prompt(transcript_path):
    """The newest non-blank prompt the user typed in the transcript, or None when there is none or it cannot be read.
    Records that are not the user's prompt are skipped, so a message that arrives later does not replace it."""
    latest = None
    try:
        with open(transcript_path, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                record = script_utils.transcript_record(line)
                if record is None:
                    continue
                text = typed_prompt(record)
                if text is not None:
                    latest = text
    except OSError:
        return None
    return latest
