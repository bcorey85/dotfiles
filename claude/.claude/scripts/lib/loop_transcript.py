"""loop_transcript.py: one read of a transcript for its open background work (dispatches, resumes, shell calls and
forked Skill runs that have not reported back), its SubagentHandback calls and its last text; the subagent meta files
beside a transcript; the file paths its Write and Edit calls name; the text of a record, the tool calls a hook
refused, the background fork a Skill result started, and whether a subagent was interrupted. Not a hook itself."""
import json
import pathlib
import re

import script_utils
import transcript_time

AGENT_ID = re.compile(r"agentId:\s*([A-Za-z0-9-]+)")
ASYNC_LAUNCH = "Async agent launched"
# The text of the user record that ends a stopped subagent's transcript, in two shapes:
# `[Request interrupted by user]` and `[Request interrupted by user for tool use]`.
INTERRUPT_PREFIX = "[Request interrupted by user"
RESUMED_AGENT_ID = re.compile(r"resumedAgentId\W+([A-Za-z0-9-]+)")
RESUMING_MESSAGE = re.compile(r"Resuming agent\s+([A-Za-z0-9-]+)")
AGENT_MESSAGE = re.compile(r"<agent-message\s+from=\"([\w-]+)\">(.*?)(?=</agent-message>|<agent-message\s|\Z)", re.S)
# A task notification's tool_use_id, and its result when it carries one: a killed dispatch reports with none.
NOTIFICATION = re.compile(r"<tool-use-id>\s*([\w-]+)\s*</tool-use-id>(?:(?:(?!</task-notification>).)*?"
                          r"<result>((?:(?!</task-notification>).)*?)</result>)?", re.S)
# A task notification's task id. For an agent it is the agent id, and a notification for an agent that died (killed,
# rate-limited or errored) can carry it with no tool_use_id.
NOTIFIED_TASK = re.compile(r"<task-notification>\s*<task-id>\s*([\w-]+)\s*</task-id>")


def text_of(content):
    return " ".join(block_texts(content))


def background_fork_id(tool_use_result):
    """The agent id of the background forked run a Skill result says it started: the `agentId` of a dict whose
    `status` is "forked" and whose `background` and `agentId` are truthy. None for any other value."""
    if not isinstance(tool_use_result, dict):
        return None
    agent_id = tool_use_result.get("agentId")
    if tool_use_result.get("status") != "forked" or not tool_use_result.get("background") or not agent_id:
        return None
    return agent_id


class LoopTranscript:
    """One read of a loop transcript: what the stop check and the run rows need from it."""

    def __init__(self, path):
        self.path = str(path)
        self.died = {}  # agent id -> whether its own transcript ends on an API error
        self.prompt, self.last_text = None, ""
        self.last_text_line = None  # the transcript line of last_text, None before any text
        self.dispatch_ids = set()  # tool_use_ids of the Agent dispatches
        self.results = {}  # dispatch tool_use_id -> the text of its tool_result
        self.notifications = {}  # tool_use_id -> the results its task notifications carried, [] for none
        self.agent_messages = {}  # agent id -> the texts of its agent messages
        self.notified_at = {}  # tool_use_id -> the transcript lines of its task notifications
        self.task_notified_at = {}  # task id (an agent id for an agent) -> the transcript lines of its notifications
        self.messaged_at = {}  # agent id -> the transcript lines of its agent messages
        self.send_lines = {}  # SendMessage tool_use_id -> (transcript line, recipient)
        self.resumes = []  # (transcript line, agent id, SendMessage tool_use_id) of each resume
        self.background_shells = []  # (transcript line, tool_use_id) of the shell calls that run on in the background
        self.skill_calls = set()  # tool_use_ids of the Skill calls
        self.skill_forks = {}  # Skill tool_use_id -> agent id of the background forked run it started
        self.handback_ids = set()  # tool_use_ids of the SubagentHandback calls
        self.handback_results = set()  # tool_use_ids of the SubagentHandback calls whose result is in the transcript
        self.handback_lines = []  # the transcript lines of the SubagentHandback calls a hook did not deny
        self.handback_messages = {}  # SubagentHandback tool_use_id -> the message of the call
        self.handback_message = None  # the message of the last SubagentHandback call a hook did not deny
        non_empty = 0
        valid_records = 0
        with open(path, encoding="utf-8", errors="replace") as fh:
            for n, line in enumerate(fh):
                if not line.strip():
                    continue
                non_empty += 1
                try:
                    record = json.loads(line)
                except ValueError:
                    continue
                if isinstance(record, dict):
                    valid_records += 1
                    self.read_record(n, record)
        if non_empty and not valid_records:
            raise ValueError(f"{path} has no valid JSONL records")

    def read_record(self, n, rec):
        content = (rec.get("message") or {}).get("content")
        if self.prompt is None and rec.get("type") == "user":
            self.prompt = text_of(content)

        carrier = text_of(content) if rec.get("type") == "user" else ""
        carrier += " " + str((rec.get("attachment") or {}).get("prompt") or "")
        self.read_reports(n, carrier)

        if not script_utils.makes_own_calls(rec):
            return

        blocks = [block for block in content if isinstance(block, dict)] if isinstance(content, list) else []
        for block in blocks:
            self.read_block(n, rec.get("type"), block)

        tool_use_result = rec.get("toolUseResult")
        self.read_skill_fork(tool_use_result, blocks)
        if isinstance(tool_use_result, dict) and tool_use_result.get("backgroundTaskId"):
            self.background_shells += [(n, block.get("tool_use_id")) for block in blocks
                                       if block.get("type") == "tool_result"]

    def read_skill_fork(self, tool_use_result, blocks):
        """Map each Skill call whose result says it started a background forked run to that run's agent id. A
        foreground Skill result has no `status: "forked"`, so it maps nothing."""
        agent_id = background_fork_id(tool_use_result)
        if agent_id is None:
            return
        for block in blocks:
            if block.get("type") == "tool_result" and block.get("tool_use_id") in self.skill_calls:
                self.skill_forks[block["tool_use_id"]] = agent_id

    def read_reports(self, n, carrier):
        for notification in NOTIFICATION.finditer(carrier):
            reports = self.notifications.setdefault(notification.group(1), [])
            self.notified_at.setdefault(notification.group(1), []).append(n)
            if notification.group(2) is not None:
                reports.append(notification.group(2))
        for task_id in NOTIFIED_TASK.findall(carrier):
            self.task_notified_at.setdefault(task_id, []).append(n)
        for agent_id, report in AGENT_MESSAGE.findall(carrier):
            self.agent_messages.setdefault(agent_id, []).append(report)
            self.messaged_at.setdefault(agent_id, []).append(n)

    def read_block(self, n, record_type, block):
        if block.get("type") == "text" and record_type == "assistant" and block.get("text", "").strip():
            self.last_text = block["text"]
            self.last_text_line = n
        elif block.get("type") == "tool_use":
            self.read_tool_use(n, block)
        elif block.get("type") == "tool_result" and block.get("tool_use_id") in self.handback_ids:
            self.handback_results.add(block["tool_use_id"])
            if not block.get("is_error"):
                self.handback_lines.append(n)
                self.handback_message = self.handback_messages[block["tool_use_id"]]
        elif block.get("type") == "tool_result" and block.get("tool_use_id") in self.dispatch_ids:
            self.results[block["tool_use_id"]] = text_of(block.get("content"))
        elif block.get("type") == "tool_result" and block.get("tool_use_id") in self.send_lines:
            self.read_send_result(block)

    @property
    def handback_pending(self):
        """True while a SubagentHandback call has no result in the transcript yet."""
        return bool(self.handback_ids - self.handback_results)

    def read_send_result(self, block):
        """Record a SendMessage that resumed an agent. The result names the agent in full as `resumedAgentId`; its
        message carries only a short prefix of that id, which stands in when the key is absent."""
        text = text_of(block.get("content"))
        full_id = RESUMED_AGENT_ID.search(text)
        short_id = RESUMING_MESSAGE.search(text)
        if full_id:
            agent_id = full_id.group(1)
        elif short_id:
            known_agents = [self.launched_agent(tool_use_id) for tool_use_id in self.results]
            agent_id = next((known for known in known_agents if known and known.startswith(short_id.group(1))),
                            short_id.group(1))
        else:
            return
        self.resumes.append((self.send_lines[block["tool_use_id"]][0], agent_id, block["tool_use_id"]))

    def read_tool_use(self, n, block):
        tool_input = block.get("input") or {}
        if block.get("name") == "Agent":
            self.dispatch_ids.add(block.get("id"))
        elif block.get("name") == "Skill":
            self.skill_calls.add(block.get("id"))
        elif block.get("name") == "SendMessage":
            self.send_lines[block.get("id")] = (n, tool_input.get("to"))
        elif block.get("name") == "SubagentHandback":
            self.handback_ids.add(block.get("id"))
            self.handback_messages[block.get("id")] = tool_input.get("message")

    def launched_agent(self, tool_use_id):
        """The agent id that the dispatch's tool_result names, or None."""
        launched = AGENT_ID.findall(self.results.get(tool_use_id, ""))
        return launched[0] if launched else None

    def open_launches(self):
        """The tool_use_ids of background launches that have not reported back, by task notification (keyed by the
        launch's tool_use_id or by the launched agent's id) or agent message, and whose agent has not ended on an API
        error. Only a result that starts with the launch text is a launch: a foreground report may quote it."""
        return [tool_use_id for tool_use_id, text in self.results.items()
                if text.lstrip().startswith(ASYNC_LAUNCH)
                and not self.has_reported_back(tool_use_id, self.launched_agent(tool_use_id))]

    def open_skill_forks(self):
        """The agent ids of the background forked runs that Skill calls started and that have not reported back, by
        task notification (keyed by the Skill call's tool_use_id or by the agent id) or agent message, and whose agent
        has not ended on an API error."""
        return [agent_id for tool_use_id, agent_id in self.skill_forks.items()
                if not self.has_reported_back(tool_use_id, agent_id)]

    def has_reported_back(self, tool_use_id, agent_id):
        """True when the launch `tool_use_id` of agent `agent_id` (None when its result names none) has a task
        notification keyed by either, or an agent message, or the agent ended on an API error."""
        return (tool_use_id in self.notifications
                or agent_id in self.agent_messages
                or agent_id in self.task_notified_at
                or self.agent_died(agent_id))

    def agent_died(self, agent_id):
        """True when the transcript of agent `agent_id`, kept beside this loop's own, ends on an API
        error: it may never report, so no notification need close its launch."""
        if not agent_id:
            return False
        if agent_id not in self.died:
            sibling = script_utils.sibling_transcript_path(self.path, agent_id)
            self.died[agent_id] = script_utils.ends_on_api_error(sibling)
        return self.died[agent_id]

    def resume_is_open(self, line, agent_id, send_id, open_launches):
        """True when a SendMessage that resumed `agent_id` has had no agent message from it and no task notification
        on a later transcript line, keyed by the SendMessage's id (the harness's key for a resumed agent), by its
        launch's, or by the agent's task id, and whose agent has not ended on an API error. A launch that is itself
        still open already counts."""
        launch_ids = [tool_use_id for tool_use_id in self.results if self.launched_agent(tool_use_id) == agent_id]
        if any(tool_use_id in open_launches for tool_use_id in launch_ids):
            return False
        later_reports = [*self.messaged_at.get(agent_id, []), *self.task_notified_at.get(agent_id, []),
                         *self.notified_at.get(send_id, []),
                         *(at for tool_use_id in launch_ids for at in self.notified_at.get(tool_use_id, []))]
        if any(at > line for at in later_reports):
            return False
        return not self.agent_died(agent_id)

    def open_dispatches(self):
        """The count of background dispatches that have not reported back and whose agent has not ended on an API
        error, including each background resume of an agent whose earlier notification already closed its launch, and
        each background shell call with no task notification yet, unless its result comes before the loop's last
        delivered SubagentHandback (the caller already holds the packet)."""
        open_launches = self.open_launches()
        open_resumes = [resume for resume in self.resumes if self.resume_is_open(*resume, open_launches)]
        last_handback = max(self.handback_lines, default=-1)
        open_shells = [tool_use_id for line, tool_use_id in self.background_shells
                       if line > last_handback and tool_use_id not in self.notifications]
        return len(open_launches) + len(open_resumes) + len(open_shells)


def agent_meta(transcript_path, report_torn=False):
    """The parsed meta file beside an agent's transcript, {} when there is none, it is torn (an agent part-way through
    a write) or it is not an object. `report_torn` names a torn file on stderr."""
    meta_file = pathlib.Path(transcript_path).with_suffix(script_utils.SUBAGENT_META_SUFFIX)
    return script_utils.read_json_object(meta_file, report_torn)


def subagent_entries(folder, report_torn=False):
    """(agent id, transcript path, meta) for each subagent with a meta file in the subagents `folder`, by agent id.
    The transcript may not be written yet. `report_torn` is agent_meta's."""
    folder = pathlib.Path(folder)
    for meta_file in sorted(folder.glob(script_utils.subagent_meta_name("*"))):
        agent_id = script_utils.subagent_id_from_meta_name(meta_file.name)
        transcript = folder / script_utils.subagent_transcript_name(agent_id)
        yield agent_id, transcript, agent_meta(transcript, report_torn)


def own_tool_calls(transcript_path):
    """The (tool name, input dict) of each call the transcript's own records make, oldest first. A torn byte reads as a
    replacement character."""
    calls = []
    with open(transcript_path, encoding="utf-8", errors="replace") as transcript:
        for line in transcript:
            record = script_utils.transcript_record(line)
            if record is None or not script_utils.makes_own_calls(record):
                continue
            calls += script_utils.record_tool_calls(record)
    return calls


def children_named_by_meta(fork_transcript, fork_id, report_torn=True):
    """The agent ids of the sibling transcripts whose meta names the code-fork as parent. `report_torn` is
    agent_meta's."""
    folder = pathlib.Path(fork_transcript).parent
    entries = subagent_entries(folder, report_torn=report_torn)
    return [agent_id for agent_id, _transcript, meta in entries if meta.get("parentAgentId") == fork_id]


def finished_by_meta(transcript_path):
    """Whether the transcript's meta file says the subagent finished."""
    return bool(agent_meta(transcript_path).get("finished"))


def agent_finished(transcript_path):
    """Whether the subagent whose transcript this is has ended: its meta file says finished, or its transcript holds
    a SubagentHandback whose result is not an error (a denied hand-back returns an error result and the agent goes
    on working). False for a transcript that is not written yet. The transcript is parsed only when the meta file
    does not say finished."""
    transcript_path = pathlib.Path(transcript_path)
    if not transcript_path.exists():
        return False
    if finished_by_meta(transcript_path):
        return True
    return bool(LoopTranscript(transcript_path).handback_lines)


WRITE_TOOL_NAMES = ("Write", "Edit", "MultiEdit", "NotebookEdit")


def written_paths(transcript_path, since=None, succeeded_only=False):
    """The file paths a transcript's Write, Edit, MultiEdit and NotebookEdit calls name, as written in the calls.
    With `since` (epoch seconds), only calls whose record `timestamp` is later count; a record with no parsable
    timestamp counts for none. With `succeeded_only`, a call whose tool_result has `is_error` true is left out; a
    call with no result counts, since one cut off mid-write may have written."""
    paths_by_call = {}
    refused_ids = set()
    with open(transcript_path, encoding="utf-8", errors="replace") as transcript:
        for line in transcript:
            refused_ids.update(refused_call_ids(line))
            if since is not None and not recorded_after(line, since):
                continue
            for call_id, found in call_paths_by_id(line):
                paths_by_call.setdefault(call_id, set()).update(found)
    paths = set()
    for call_id, found in paths_by_call.items():
        if succeeded_only and call_id in refused_ids:
            continue
        paths.update(found)
    return paths


def refused_call_ids(line):
    """The tool_use ids whose tool_result blocks on this transcript line have `is_error` true."""
    record = script_utils.transcript_record(line) if '"tool_result"' in line else None
    if not record or not script_utils.makes_own_calls(record):
        return []
    results = script_utils.record_blocks(record, "tool_result")
    return [block.get("tool_use_id") for block in results if block.get("is_error")]


def call_paths_by_id(line):
    """The (tool_use id, file paths) of each Write, Edit, MultiEdit and NotebookEdit call on one transcript line
    that names a path. A call with no id gets a key of its own."""
    record = script_utils.transcript_record(line) if '"tool_use"' in line else None
    if not record or not script_utils.makes_own_calls(record):
        return []
    calls = []
    for block in script_utils.record_blocks(record, "tool_use"):
        if block.get("name") not in WRITE_TOOL_NAMES:
            continue
        found = input_paths(script_utils.block_input(block))
        if found:
            calls.append((block.get("id") or object(), found))
    return calls


def recorded_after(line, since):
    """Whether the transcript record on this line has an ISO 8601 `timestamp` later than `since` (epoch seconds)."""
    record = script_utils.transcript_record(line)
    timestamp = record.get("timestamp") if record else None
    if not isinstance(timestamp, str):
        return False
    try:
        epoch = transcript_time.epoch_of_timestamp(timestamp)
    except ValueError:
        return False
    return epoch > since


def input_paths(tool_input):
    """The non-empty file_path and notebook_path strings of one tool call's input."""
    paths = []
    for key in ("file_path", "notebook_path"):
        value = tool_input.get(key)
        if isinstance(value, str) and value:
            paths.append(value)
    return paths


def block_texts(content):
    """The text of each text block of a message's content; a plain string is one text."""
    if isinstance(content, str):
        return [content]
    text_blocks = [block for block in content or [] if isinstance(block, dict) and block.get("type") == "text"]
    return [str(block.get("text") or "") for block in text_blocks]


def record_content(record):
    """The message content of a record when it is a str or a list, else None."""
    message = record.get("message")
    if not isinstance(message, dict):
        return None
    content = message.get("content")
    if not isinstance(content, (str, list)):
        return None
    return content


def record_texts(record):
    """The text of each text block of a record's message; [] when the content is not a str or a list."""
    content = record_content(record)
    return block_texts(content)


def is_interrupt(record):
    """A user record whose text starts with INTERRUPT_PREFIX."""
    if record.get("type") != "user":
        return False
    return any(text.startswith(INTERRUPT_PREFIX) for text in record_texts(record))


def agent_interrupted(transcript_path):
    """Whether the subagent whose transcript this is was stopped: its last record is a user record whose text starts
    with INTERRUPT_PREFIX. A stopped agent writes nothing after that record. False for a transcript that is not
    written yet."""
    last_record = script_utils.last_transcript_record(transcript_path)
    if last_record is None:
        return False
    return is_interrupt(last_record)


