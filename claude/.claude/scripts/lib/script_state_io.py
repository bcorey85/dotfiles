"""State I/O, transcript tail, and markdown path helpers for lib/script_utils.py."""

import json
import os
import pathlib
import re
import sys
import time
import uuid
from collections import namedtuple

from script_core import (
    CONVERSATION_RECORD_TYPES,
    FILE_NAME,
    FINDING_QUOTED_SPAN,
    FRONTMATTER,
    FRONTMATTER_LIST_ITEM,
    PATH_CHARS,
    PATH_LINE,
    PATH_TEXT,
    SKILL_BASE_MARKER,
    TRANSCRIPT_TAIL_BYTES,
    TRANSCRIPT_UNREADABLE,
    git_output,
    last_nonblank_line,
    line_suffix,
    nearest_existing_folder,
    one_line,
    subagent_transcript_path,
    transcript_tail_lines,
    write_text_atomically,
)


def read_json_object(file, report_torn=False):
    """The JSON object in `file` (a str or a Path), or {} when it is missing, unreadable, torn (a writer part-way
    through) or holds no object. A torn file is named on stderr only when `report_torn` is set, so a hook that reads
    state files stays quiet."""
    file = pathlib.Path(file)
    found, error = _load_json_file(file)
    if isinstance(error, OSError):
        return {}
    if error is not None:
        if report_torn:
            print(f"read_json_object: {file} is not valid JSON, {type(error).__name__}: {error}", file=sys.stderr)
        return {}
    return found if isinstance(found, dict) else {}


def _load_json_file(file):
    """(parsed JSON, None) for `file`, or (None, the OSError or ValueError the read or parse raised)."""
    try:
        return json.loads(file.read_text(encoding="utf-8")), None
    except (OSError, ValueError) as error:
        return None, error


def json_object_problem(file):
    """Why `file` (a str or a Path) cannot be read as a JSON object, None when it can. The reader is the one
    `read_json_object` uses."""
    json_file = pathlib.Path(file)
    found, error = _load_json_file(json_file)
    if isinstance(error, FileNotFoundError):
        return "file is missing"
    if error is not None:
        return f"{type(error).__name__}: {error}"
    if not isinstance(found, dict):
        return "file holds no JSON object"
    return None


def _transcript_tail(transcript_path, caller, unreadable=None):
    """The tail lines of a transcript, or None when it is missing, or `unreadable` when the read failed (that case
    prints a `could not read` line naming `caller` on stderr)."""
    try:
        return transcript_tail_lines(transcript_path, TRANSCRIPT_TAIL_BYTES)
    except FileNotFoundError:
        return None
    except OSError as error:
        print(f"{caller}: could not read {transcript_path}, {type(error).__name__}: {error}", file=sys.stderr)
        return unreadable


def last_transcript_record(transcript_path):
    """The last record of a transcript as a dict. None for a transcript that is missing, unreadable, empty, whose
    last line is torn (an agent part-way through an append) or whose last record is not an object."""
    tail_lines = _transcript_tail(transcript_path, "last_transcript_record")
    # A failed read counts as alive (None): the open-work gates keep waiting, and the dead-reviewer gate passes.
    if tail_lines is None:
        return None
    try:
        record = json.loads(last_nonblank_line(tail_lines))
    except ValueError:
        return None
    return record if isinstance(record, dict) else None


def last_api_error(transcript_path, report_unreadable=False):
    """The transcript's last user or assistant record when it is an API error message, else None. Records of any
    other type (turn durations, informational notes, last-prompt, cost state) that Claude Code writes after the
    error are skipped. None also for a transcript that is missing, empty, or whose last line is torn, and for an
    unreadable one unless `report_unreadable` is set: then it returns TRANSCRIPT_UNREADABLE."""
    unreadable = TRANSCRIPT_UNREADABLE if report_unreadable else None
    tail_lines = _transcript_tail(transcript_path, "last_api_error", unreadable)
    if tail_lines is None or tail_lines == TRANSCRIPT_UNREADABLE:
        return tail_lines
    last_line = last_nonblank_line(tail_lines)
    if transcript_record(last_line) is None:
        return None
    for line in reversed(tail_lines):
        record = transcript_record(line)
        if record is None or record.get("type") not in CONVERSATION_RECORD_TYPES:
            continue
        return record if is_api_error_record(record) else None
    return None


def is_api_error_record(record):
    """True when a transcript record is an API error message."""
    return record.get("isApiErrorMessage") is True


def ends_on_api_error(transcript_path):
    """True when the last user or assistant record of a transcript is an API error message: the agent may never
    report. False for a transcript that is missing, unreadable, empty, or whose last such record is anything else,
    so a later record shows the agent went on."""
    return last_api_error(transcript_path) is not None


def without_paths(files, paths):
    """`files` (a {path: entry} mapping or a list of paths) with the paths in `paths` left out, in the same shape."""
    left_out = set(paths)
    if isinstance(files, dict):
        return {path: entry for path, entry in files.items() if path not in left_out}
    return [path for path in files if path not in left_out]


def transcript_record(line):
    """The JSON object of one transcript line, None for a torn line or any other shape."""
    try:
        record = json.loads(line)
    except ValueError:
        return None
    if not isinstance(record, dict):
        return None
    return record


def tool_use_calls(line):
    """The (tool name, input dict) of each tool call one transcript line makes, in order; empty when the line is
    not JSON or makes none."""
    if '"tool_use"' not in line:
        return []
    return record_tool_calls(transcript_record(line))


def makes_own_calls(record):
    """Whether a parsed transcript record's tool calls are its own. Only user and assistant records are: an
    api-request-blob record repeats earlier calls, so counting it counts each call twice."""
    return record.get("type") in CONVERSATION_RECORD_TYPES


def record_blocks(record, block_type):
    """The content blocks of `block_type` (such as "tool_use" or "tool_result") in a parsed transcript record's
    message, in order; empty when the record is None or holds none."""
    message = record.get("message") if record else None
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, list):
        return []
    return [block for block in content if isinstance(block, dict) and block.get("type") == block_type]


def block_input(block):
    """A tool_use block's input dict, or {} when it has none."""
    tool_input = block.get("input")
    return tool_input if isinstance(tool_input, dict) else {}


def record_tool_calls(record):
    """The (tool name, input dict) of each tool call a parsed transcript record makes, in order; empty when the
    record is None or makes none."""
    return [(block.get("name"), block_input(block)) for block in record_blocks(record, "tool_use")]


def bash_commands(transcript_path):
    """Every Bash command in a transcript, oldest first. A torn byte reads as a replacement character."""
    commands = []
    with open(transcript_path, encoding="utf-8", errors="replace") as transcript:
        for line in transcript:
            if '"tool_use"' not in line:
                continue
            record = transcript_record(line)
            if not record or not makes_own_calls(record):
                continue
            calls = record_tool_calls(record)
            commands += [tool_input.get("command") for name, tool_input in calls
                         if name == "Bash" and isinstance(tool_input.get("command"), str)]
    return commands


def record_bash_commands(record):
    """The Bash commands one parsed record's own tool calls make, in order."""
    if not makes_own_calls(record):
        return []
    commands = []
    for name, tool_input in record_tool_calls(record):
        command = tool_input.get("command")
        if name == "Bash" and isinstance(command, str):
            commands.append(command)
    return commands


def agent_transcript_path(hook):
    """The calling subagent's transcript: the path the hook event names, else the one under the session transcript."""
    named = hook.get("agent_transcript_path")
    if named:
        return named
    return subagent_transcript_path(hook["transcript_path"], hook["agent_id"])


def _frontmatter_key_line(text, key):
    """(1-based file line, text after `key:`) of the first `key:` line in the file's frontmatter; None when there is
    no frontmatter or no such key. CRLF line ends read as LF: FRONTMATTER matches `\n` only."""
    unix_text = text.replace("\r\n", "\n")
    frontmatter = FRONTMATTER.match(unix_text)
    if frontmatter is None:
        return None
    key_line = re.compile(rf"^{re.escape(key)}:\s*(.*)$")
    for index, line in enumerate(frontmatter.group(1).splitlines()):
        match = key_line.match(line)
        if match:
            return index + 2, match.group(1)
    return None


def frontmatter_value(text, key):
    """The text after `key:` on the first such line of the file's frontmatter; None when there is no frontmatter or no
    such key."""
    found = _frontmatter_key_line(text, key)
    if found is None:
        return None
    return found[1]


def frontmatter_line_number(text, key):
    """1-based file line of the first `key:` line in the file's frontmatter; 1 when there is no frontmatter or no such
    key."""
    found = _frontmatter_key_line(text, key)
    if found is None:
        return 1
    return found[0]


def frontmatter_skills(agent_text):
    """The skill names in an agent file's `skills:` frontmatter key: a block list of `- name` lines. An inline
    value after `skills:` raises ValueError."""
    frontmatter = FRONTMATTER.match(agent_text)
    if not frontmatter:
        return []

    lines = frontmatter.group(1).splitlines()
    for index, line in enumerate(lines):
        if not line.startswith("skills:"):
            continue
        inline_value = line[len("skills:"):].strip()
        if inline_value:
            raise ValueError(f"`skills:` frontmatter has the inline value {inline_value!r}; expected a block list "
                             "of `  - name` lines")
        return _block_list_items(lines[index + 1:])
    return []


def _block_list_items(lines):
    """The names of the leading `- name` lines, up to the first line that is not one."""
    names = []
    for item_line in lines:
        item = FRONTMATTER_LIST_ITEM.match(item_line)
        if not item:
            break
        names.append(item.group(1).strip("'\""))
    return names


def preloaded_skills_prompt(agent, claude_home=None):
    """The skills `agent`'s `skills:` frontmatter preloads, as the Agent tool hands them to the agent: each SKILL.md
    body without its frontmatter, under a `Base directory for this skill:` line. `claude -p --agent` loads none of
    them, so a script that starts an agent that way appends this to its system prompt. Empty when the agent preloads
    nothing or has no agent file. `claude_home` defaults to the toolkit folder this file sits in. A named skill with
    no SKILL.md raises FileNotFoundError."""
    claude_home = claude_home or pathlib.Path(__file__).resolve().parents[2]
    agent_file = claude_home / "agents" / f"{agent}.md"
    if not agent_file.is_file():
        return ""

    agent_text = agent_file.read_text()
    try:
        skill_names = frontmatter_skills(agent_text)
    except ValueError as error:
        raise ValueError(f"{agent_file}: {error}") from error

    skill_texts = []
    for name in skill_names:
        skill_dir = claude_home / "skills" / name
        skill_file = skill_dir / "SKILL.md"
        if not skill_file.is_file():
            raise FileNotFoundError(f"{agent_file} preloads skill {name!r}, but {skill_file} does not exist")
        skill_text = skill_file.read_text()
        skill_body = FRONTMATTER.sub("", skill_text, count=1).strip()
        skill_texts.append(f"{SKILL_BASE_MARKER} {skill_dir}\n\n{skill_body}")
    return "\n\n".join(skill_texts)


def telemetry_switch_on():
    """The toolkit metrics switch from telemetry/telemetry_enabled.py. A missing helper counts as off."""
    try:
        from telemetry_enabled import telemetry_enabled
    except ImportError:
        return False
    return telemetry_enabled()


def sortable_unique_id(now=None):
    """An id that sorts by creation time and does not repeat: local time to the second, a dash, six random hex
    digits. `now` is epoch seconds (default: the current time)."""
    epoch_seconds = now if now is not None else time.time()
    local_time = time.localtime(epoch_seconds)
    stamp = time.strftime("%Y%m%dT%H%M%S", local_time)
    return stamp + "-" + uuid.uuid4().hex[:6]


def first_number(text):
    """The first run of digits in the text as an int, or None."""
    found = re.search(r"\d+", text or "")
    return int(found.group()) if found else None


def normalize_path(text):
    """The first path in a free-text location: backticks, quotes and a leading ./ gone, the line suffix cut."""
    cleaned = str(text).strip().strip("`'\"").strip()
    cleaned = re.split(r"[\s,;|]", cleaned, maxsplit=1)[0]
    cleaned = cleaned.partition(":")[0]
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.strip("`'\"")


def split_location(text):
    """(path, line) of the first path in a free-text location such as `a.ts:12-20, b.ts:3`; line is 0 when none."""
    cleaned = str(text).strip().strip("`'\"").strip()
    path = normalize_path(cleaned)
    first = re.split(r"[\s,;|]", cleaned, maxsplit=1)[0]
    _, separator, rest = first.partition(":")
    found = re.match(r"\d+", rest) if separator else None
    return path, int(found.group()) if found else 0


def locations_named(text):
    """Every (path, line) of the `path:line` tokens inside the text, in order."""
    return [split_location(hit) for hit in PATH_LINE.findall(text)]


def read_collapsed_text(file_path):
    """The text of the file with every run of whitespace collapsed to one space."""
    text = pathlib.Path(file_path).read_text()
    return one_line(text, None)


# A backtick span that holds only a path or a location is a pointer, not a quotation.
# The pointer's line part also takes an approximate line (`~497`) and a list with spaces (`12-14, 16`).
LOOSE_LINE_PART = line_suffix("~?", r"\s*")
LOCATION_ALONE = re.compile(rf"{PATH_TEXT}(?:{LOOSE_LINE_PART})?")
# A `~/x.py:3` is home-relative; matching from its `/` would name a wrong absolute path.
UNHOMED_PATH_LINE = re.compile(rf"(?<![~{PATH_CHARS}/])" + PATH_LINE.pattern)
# A path with a directory part and an extension, not followed by an exact line number, more path, or a call paren: a
# dotted symbol that is called (`lib/file_lock.acquire()`) is no path.
BARE_PATH = re.compile(
    rf"(?<![{PATH_CHARS}/:\[\]~])(/?(?:[{PATH_CHARS}]+/)+[{PATH_CHARS}]+\.\w+)"
    r"(?!\w|\.\w|:\d|/|\()"
)
# A path written with a leading `./`, with or without an extension (`./Makefile`, `./install/deps`): the one way to
# name a root or extensionless file. A `../x` is no match.
DOT_SLASH_PATH = re.compile(rf"(?<![{PATH_CHARS}/~])\./[{PATH_CHARS}]+(?:/[{PATH_CHARS}]+)*")
# BARE_PATH's `:\d` lookahead leaves only the `:~` form of an approximate line to reach this pattern.
APPROXIMATE_LINE_PART = re.compile(LOOSE_LINE_PART)
TextLocation = namedtuple("TextLocation", "path line end bare")


def _is_pointer(span_text):
    """Whether a quoted span is a backtick span that holds only a path or a location."""
    return span_text.startswith("`") and bool(LOCATION_ALONE.fullmatch(span_text[1:-1]))


def _quoting_spans(text):
    """(start, end) of each span of the text that quotes other text."""
    spans = []
    for span in FINDING_QUOTED_SPAN.finditer(text):
        if not _is_pointer(span.group()):
            spans.append((span.start(), span.end()))
    return spans


def _inside_a_span(position, spans):
    return any(span_start <= position < span_end for span_start, span_end in spans)


def first_unquoted_match(pattern, text, start=0):
    """The first match of the compiled pattern in the text, from index `start`, that does not begin inside a quoted
    span, or None."""
    quoting = _quoting_spans(text)
    for hit in pattern.finditer(text, start):
        if not _inside_a_span(hit.start(), quoting):
            return hit
    return None


def _first_pointer(text):
    """The first backtick pointer with a line part (`a.py:~40`) outside any quoted span, or None."""
    # The spans do not overlap, so a pointer never sits inside another span.
    for span in FINDING_QUOTED_SPAN.finditer(text):
        if _is_pointer(span.group()) and ":" in span.group():
            return span
    return None


def first_location(text):
    """The first location a free-text finding names, as a TextLocation (end is where its text stops; bare is True
    for a path with no line part), or None.
    A `path:line` or path inside a quoted span is not a location, except a backtick span that holds only a path
    or a location. A backticked approximate line (`a.py:~40`), or an unbackticked one on a path with a directory
    part, gives its path with line 0 and bare False.
    A home-relative `~/…:N` is never a location. A bare path with a directory part and an extension that comes
    before any `path:line` is the location with line 0, unless the first `path:line` after it names the same
    file."""
    with_line = first_unquoted_match(UNHOMED_PATH_LINE, text)
    pointer = _first_pointer(text)
    if pointer and (not with_line or pointer.start() < with_line.start()):
        with_line = pointer
    bare = first_unquoted_match(BARE_PATH, text)
    with_line_location = None
    if with_line:
        path, line = split_location(with_line.group())
        with_line_location = TextLocation(path, line, with_line.end(), False)
    if not bare:
        return with_line_location

    bare_path = normalize_path(bare.group(1))
    if with_line_location and (with_line.start() < bare.start() or with_line_location.path == bare_path):
        return with_line_location
    # An unquoted approximate line (`a.py:~7`) is a line part, so the path is not bare.
    approximate = APPROXIMATE_LINE_PART.match(text, bare.end())
    if approximate:
        return TextLocation(bare_path, 0, approximate.end(), False)
    return TextLocation(bare_path, 0, bare.end(), True)


def paths_named(*texts):
    """Every normalized path that the texts name, each once, in order: a text that starts with a file name, then
    every `path:line` token inside it."""
    candidates = []
    for text in texts:
        text_as_string = str(text or "")
        candidates.extend(_path_candidates(text_as_string))
    paths = []
    for path in candidates:
        if path and path not in paths:
            paths.append(path)
    return paths


def names_a_file(text):
    """True when the text holds a `path:line`, a path with a folder part and an extension, or a path written with a
    leading `./` (`./name.ext`, or `./Makefile` for a root or extensionless file), quoted or not. A bare `~/`
    path with no line number is no match."""
    # Raw text, not first_location: a path in quotes still names the file to edit.
    raw = str(text or "")
    patterns = (PATH_LINE, BARE_PATH, DOT_SLASH_PATH)
    return any(pattern.search(raw) is not None for pattern in patterns)


def _path_candidates(text):
    """The normalized paths one text names, a leading file name first, repeats kept."""
    candidates = [normalize_path(hit) for hit in PATH_LINE.findall(text)]
    first_token = re.split(r"[\s,;|]", text.strip().strip("`'\""), maxsplit=1)[0]
    if FILE_NAME.match(first_token):
        candidates.insert(0, normalize_path(first_token))
    return candidates


URL_TOKEN = re.compile(r"[A-Za-z][\w+.-]*://\S*")
FIRST_ABSOLUTE_PATH = re.compile(r"(?<![\w.~:/-])/[^\s`'\"<>|;:,()]+")
PATH_GOES_ON_AFTER_SPACE = re.compile(r" [\w.-]+/")


def first_absolute_path(text):
    """The first absolute path the text names, or None when it names none.

    A path that does not exist and goes on after a space as another path segment was cut at the space, so it names
    none: its head could lie in a different repo.
    """
    url_free_text = URL_TOKEN.sub(" ", text)
    found = FIRST_ABSOLUTE_PATH.search(url_free_text)
    if not found:
        return None

    path = found.group(0)
    cut_at_space = PATH_GOES_ON_AFTER_SPACE.match(url_free_text, found.end())
    if cut_at_space and not os.path.exists(path):
        return None
    return path






def is_git_ignored(path, timeout_seconds=2):
    """True only when git reports path (a file that may not exist yet) as ignored. A tracked file is never ignored,
    whatever a .gitignore pattern says. A path outside a repo, a git that cannot run, times out or errors all give
    False."""
    real_path = os.path.realpath(path)
    folder = nearest_existing_folder(real_path)
    answer = git_output(folder, "check-ignore", "-q", "--", real_path, timeout=timeout_seconds)
    return answer is not None






def move_aside(folder, name, previous_name, caller):
    """Rename <folder>/<name> to <previous_name>, replacing an older one, so the fork's next file of that name is new:
    the Write tool refuses an existing file the fork has not read. The rename keeps the file's mtime. A failed rename
    is reported on stderr under `caller` and the script goes on."""
    current_file = pathlib.Path(folder) / name
    if not current_file.is_file():
        return

    previous_file = pathlib.Path(folder) / previous_name
    try:
        os.replace(current_file, previous_file)
    except OSError as error:
        print(f"{caller}: could not move {current_file} to {previous_file}: {error}", file=sys.stderr)




def append_jsonl(path, row):
    """Append one JSON row, looping on short writes so a row is never truncated."""
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    line = (json.dumps(row) + "\n").encode("utf-8")
    descriptor = os.open(str(path), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    view = memoryview(line)
    try:
        while view:
            written = os.write(descriptor, view)
            if written <= 0:
                raise OSError(f"short write to {path}")
            view = view[written:]
    finally:
        os.close(descriptor)


def largest_entries(totals, limit, size):
    """The `limit` (key, total) pairs of the dict `totals` whose `size(total)` is largest; ties sort by key."""
    return sorted(totals.items(), key=lambda pair: (-size(pair[1]), pair[0]))[:limit]


def can_append(path):
    """True when a row can be appended to the file `path` (a file not made yet needs a writable folder)."""
    path = pathlib.Path(path)
    if path.exists():
        return os.access(path, os.W_OK)
    return os.access(path.parent, os.W_OK)


def xdg_state_home():
    """`$XDG_STATE_HOME` as a path, or `~/.local/state` when it is unset, empty or relative."""
    state_home = os.environ.get("XDG_STATE_HOME")
    if not state_home or not os.path.isabs(state_home):
        return pathlib.Path.home() / ".local" / "state"
    return pathlib.Path(state_home)


def state_file_path(state_dir, name, suffix):
    """`name` plus `suffix` in `state_dir`, with every character outside letters, digits, dot, dash and underscore in
    `name` replaced by an underscore, so an id from a hook event or a branch name is one safe file name."""
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", str(name))
    return pathlib.Path(state_dir) / (safe + suffix)


def session_state_path(state_dir, session):
    """The JSON file of `session` in `state_dir`."""
    return state_file_path(state_dir, session, ".json")


def write_session_state(state_dir, session, data):
    """Write `data` as JSON to the file of `session` in `state_dir`, replacing it. No session id, no write."""
    if not session:
        return

    state_file = session_state_path(state_dir, session)
    state_file.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomically(state_file, json.dumps(data, indent=1))


def read_session_state(state_dir, session, error_prefix):
    """The JSON object of the session's file in `state_dir`. None for no session id or no file.
    Fail-open: a file that cannot be read as an object is reported on stderr as `<error_prefix> <file>: <error>`
    and reads as no file."""
    if not session:
        return None

    state_file = session_state_path(state_dir, session)
    try:
        data = json.loads(state_file.read_text())
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as error:
        print(f"{error_prefix} {state_file}: {error}", file=sys.stderr)
        return None

    if not isinstance(data, dict):
        print(f"{error_prefix} {state_file}: not a JSON object", file=sys.stderr)
        return None
    return data


def read_jsonl(path):
    """The rows of a JSON-lines file; a missing file is no rows and a torn or non-object line is skipped."""
    path = pathlib.Path(path)
    if not path.exists():
        return []
    object_rows = []
    for line in path.read_text(encoding="utf-8", errors="replace").split("\n"):
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            object_rows.append(row)
    return object_rows


def nearest_file_upward(start_directory, file_name, stop_directory):
    """The nearest file called file_name in start_directory or a parent of it, looking no higher than stop_directory,
    or None. A start_directory that is not inside stop_directory finds nothing, `..` segments included. Both are
    pathlib.Path."""
    resolved_start = start_directory.resolve()
    if stop_directory.resolve() not in (resolved_start, *resolved_start.parents):
        return None

    directory = start_directory
    while True:
        candidate = directory / file_name
        if candidate.is_file():
            return candidate
        if directory == stop_directory or stop_directory not in directory.parents:
            return None
        directory = directory.parent


def directory_relative_to(root_directory, directory):
    """The directory's path under root_directory as text, or "" when it is root_directory itself. Both are
    pathlib.Path."""
    return str(directory.relative_to(root_directory)) if directory != root_directory else ""


def next_numbered_dir(parent):
    """The path of the next free numbered subfolder of parent (a pathlib.Path): one above the highest folder
    name there made only of ASCII decimal digits, or 1 when there is none. Creates nothing."""
    taken = [int(folder.name) for folder in parent.glob("*")
             if folder.is_dir() and folder.name.isascii() and folder.name.isdecimal()]
    return parent / str(max(taken, default=0) + 1)


def is_executable_file_inside(root_directory, relative_path):
    """True when relative_path, taken from root_directory, names an executable file inside root_directory. Inside is
    read from the path's own text, so any link inside root_directory to a target elsewhere (such as
    `.venv/bin/python` or `node_modules/.bin/<tool>`) counts. A path with any `..` segment does not, nor an absolute
    path whose text falls outside the root. root_directory is a pathlib.Path or text."""
    if ".." in pathlib.PurePath(relative_path).parts:
        return False

    given_root = pathlib.Path(os.path.abspath(root_directory))
    resolved_root = given_root.resolve()
    given = given_root / relative_path
    inside = given.is_relative_to(given_root) or given.is_relative_to(resolved_root)
    if not inside:
        return False

    return given.is_file() and os.access(given, os.X_OK)


def items_missing_by_key(items, others, key):
    """The items whose `key` no item of `others` has."""
    other_keys = {key(other) for other in others}
    return {item for item in items if key(item) not in other_keys}
