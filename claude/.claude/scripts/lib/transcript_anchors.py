"""transcript_anchors.py: the rows of a transcript that a hillclimb reader reads. An anchor is a row a script can flag:
a mechanical waste moment of `transcript_waste`, a failed, empty or missing result, a hook that blocked, failed or
printed output (additional context a hook added is left out), a run of lookup calls, a human or inbound message, the
assistant text that ends a turn, an agent, message or skill call and its result, and a file write or commit. A reader
sees each anchor with ROWS_BEFORE rows before it and ROWS_AFTER after it.
Rows outside the run's window are no anchor. Row numbers are the line numbers `transcript_pages` prints.
Needs `agy_transcripts`, `command_file_writes`, `git_commit_calls`, `loop_transcript`, `shell_command`,
`stored_result`, `transcript_lines`, `transcript_pages` and `transcript_waste`."""
import agy_transcripts
import command_file_writes
import git_commit_calls
import loop_transcript
import shell_command
import stored_result
import transcript_lines
import transcript_pages
import transcript_waste

ROWS_BEFORE = 6
ROWS_AFTER = 3
LOOKUP_RUN_CALLS = 4
DELEGATION_TOOLS = ("Agent", "Task", "SendMessage", "Skill")
LOOKUP_TOOLS = ("Read", "Grep", "Glob", "WebFetch", "WebSearch", "ToolSearch", "LSP")
LOOKUP_PROGRAMS = ("cd", "rg", "grep", "cat", "sed", "ls", "find", "fd", "head", "tail", "jq", "wc", "file", "stat",
                   "tree", "which", "echo", "test", "[")
LOOKUP_GIT_SUBCOMMANDS = ("log", "show", "diff", "status", "grep", "ls-files", "branch", "rev-parse", "check-ignore")
EMPTY_RESULTS = ("", "(Bash completed with no output)", "No matches found", "No files found")
MISSING_WORDS = ("No such file or directory", "cannot access", "command not found", "not found in")
QUIET_HOOK_ATTACHMENTS = ("hook_success", "hook_additional_context")
AGY_DELEGATION_WORDS = ("subagent", "message")
AGY_WRITE_WORDS = ("write", "replace", "edit")

MECHANICAL = "mechanical"
FAILED = "failed result"
EMPTY = "empty result"
HOOK = "hook"
LOOKUP_RUN = "lookup run"
HUMAN = "human"
INBOUND = "inbound"
TURN_END = "turn end"
DELEGATION = "delegation"
WRITE = "write"


def shown_rows(transcript_path, raw, window):
    """The row numbers a reader sees of a transcript: each anchor and the rows near it, inside the file."""
    anchors = anchor_rows(transcript_path, raw, window)
    last_row = raw.count(b"\n") + (0 if raw.endswith(b"\n") else 1)
    shown = set()
    for row in anchors:
        first = max(1, row - ROWS_BEFORE)
        last = min(last_row, row + ROWS_AFTER)
        shown.update(range(first, last + 1))
    return frozenset(shown)


def anchor_rows(transcript_path, raw, window):
    """{row number: {reason}} of each anchor of a transcript."""
    scanner = _Scanner()
    lines = raw.split(b"\n")
    clock = transcript_pages.RowClock(transcript_pages.first_timestamp(lines))
    for number, line in enumerate(lines, 1):
        record = transcript_lines.parse_object(line) if line else None
        if record is None:
            continue
        _time_text, epoch = clock.time_of(record)
        if not window.holds(epoch):
            continue
        scanner.take(number, record)
    scanner.finish()
    for moment in transcript_waste.transcript_moments(transcript_path, window).moments:
        for row in moment.rows:
            scanner.add(row, MECHANICAL)
    return scanner.anchors


def is_lookup_call(name, tool_input):
    """Whether a call only looks something up: a lookup tool, or a Bash command whose every step is a lookup program
    or asks for `--help`."""
    if name in LOOKUP_TOOLS:
        return True
    if name != "Bash":
        return False
    command = tool_input.get("command")
    if not isinstance(command, str):
        return False
    steps = shell_command.step_words(command)
    return bool(steps) and all(_is_lookup_step(words) for words in steps)


def _is_lookup_step(words):
    if not words or "--help" in words:
        return True
    program = words[0].rsplit("/", 1)[-1]
    if program in command_file_writes.SED_PROGRAMS:
        options = shell_command.option_words(words[1:])
        return not any(command_file_writes.sed_is_in_place(word) for word in options)
    if program == "git":
        return shell_command.git_subcommand(words) in LOOKUP_GIT_SUBCOMMANDS
    return program in LOOKUP_PROGRAMS


def _commits(command):
    if not isinstance(command, str):
        return False
    return any(git_commit_calls.runs_commit_call(words) for words in shell_command.step_words(command))


def _is_quiet_hook(attachment):
    kind = attachment.get("type", "")
    if kind not in QUIET_HOOK_ATTACHMENTS:
        return False
    return kind == "hook_additional_context" or transcript_pages.is_silent_hook(attachment)


class _Scanner:
    """Reads the rows of one transcript in order and keeps its anchors."""

    def __init__(self):
        self.anchors = {}
        self.delegation_ids = set()
        self.lookup_rows = []
        self.last_text_row = None

    def add(self, row, reason):
        self.anchors.setdefault(row, set()).add(reason)

    def take(self, number, record):
        kind = record.get("type")
        if agy_transcripts.is_agy_record(record):
            self._agy(number, kind, record)
            return
        if kind == "assistant":
            self._assistant(number, record)
        elif kind == "user":
            self._user(number, record)
        elif kind == "attachment":
            self._attachment(number, record)
        elif kind == "queue-operation" and record.get("operation") == "enqueue":
            self._turn_ended()
            self.add(number, INBOUND)
        elif kind == "system" and record.get("subtype") in ("turn_duration", "stop_hook_summary"):
            self._turn_ended()
            if record.get("preventedContinuation") or record.get("hookErrors"):
                self.add(number, HOOK)

    def finish(self):
        self._turn_ended()
        self._end_lookup_run()

    def _turn_ended(self):
        if self.last_text_row is not None:
            self.add(self.last_text_row, TURN_END)
            self.last_text_row = None

    def _end_lookup_run(self):
        if len(self.lookup_rows) >= LOOKUP_RUN_CALLS:
            for row in self.lookup_rows:
                self.add(row, LOOKUP_RUN)
        self.lookup_rows = []

    def _assistant(self, number, record):
        content = (record.get("message") or {}).get("content")
        for part in content if isinstance(content, list) else ():
            if not isinstance(part, dict):
                continue
            if part.get("type") == "text" and part.get("text", "").strip():
                self.last_text_row = number
            if part.get("type") == "tool_use":
                self._call(number, part.get("name"), part.get("input") or {}, part.get("id"))

    def _call(self, number, name, tool_input, call_id):
        if is_lookup_call(name, tool_input):
            self.lookup_rows.append(number)
        else:
            self._end_lookup_run()
        if name in DELEGATION_TOOLS:
            self.add(number, DELEGATION)
            self.delegation_ids.add(call_id)
        command = tool_input.get("command") if name == "Bash" else None
        if name in loop_transcript.WRITE_TOOL_NAMES or _commits(command):
            self.add(number, WRITE)

    def _user(self, number, record):
        content = (record.get("message") or {}).get("content")
        if isinstance(content, str):
            if content.strip() and not record.get("isMeta"):
                self._human(number)
            return
        for part in content if isinstance(content, list) else ():
            if not isinstance(part, dict):
                continue
            if part.get("type") != "tool_result":
                if not record.get("isMeta"):
                    self._human(number)
                continue
            self._result(number, part)

    def _human(self, number):
        self._turn_ended()
        self._end_lookup_run()
        self.add(number, HUMAN)

    def _result(self, number, part):
        texts = stored_result.block_result_texts(part.get("content"))
        text = "\n".join(texts).strip()
        if part.get("is_error"):
            self.add(number, FAILED)
        if text in EMPTY_RESULTS:
            self.add(number, EMPTY)
        if any(words in text for words in MISSING_WORDS):
            self.add(number, FAILED)
        if part.get("tool_use_id") in self.delegation_ids:
            self.add(number, DELEGATION)

    def _attachment(self, number, record):
        attachment = record.get("attachment")
        if not isinstance(attachment, dict):
            return
        kind = attachment.get("type", "")
        if kind == "queued_command":
            self._turn_ended()
            self.add(number, INBOUND)
        elif kind.startswith("hook_") and not _is_quiet_hook(attachment):
            self.add(number, HOOK)

    def _agy(self, number, kind, record):
        if kind == "USER_INPUT":
            self._human(number)
        elif kind == "GENERIC" and agy_transcripts.generic_error_text(record):
            self.add(number, FAILED)
        elif kind == "PLANNER_RESPONSE":
            self._agy_planner(number, record)

    def _agy_planner(self, number, record):
        content = record.get("content")
        if isinstance(content, str) and content.strip():
            self.last_text_row = number
        for call in record.get("tool_calls") or []:
            if not isinstance(call, dict):
                continue
            name = str(call.get("name", "")).lower()
            if any(word in name for word in AGY_DELEGATION_WORDS):
                self.add(number, DELEGATION)
            if any(word in name for word in AGY_WRITE_WORDS):
                self.add(number, WRITE)
