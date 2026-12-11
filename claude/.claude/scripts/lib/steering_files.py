"""steering_files.py: the toolkit steering files a transcript loaded, named by its rows and agent types, and where each
sits in the main checkout. No folder is listed or walked. Owner of that map. Standard library, `loop_transcript`,
`run_transcripts`, `script_utils` and `steering_limit`."""
import os
import pathlib
import re
from typing import NamedTuple

import agy_transcripts
import loop_transcript
import run_transcripts
import script_utils
import steering_limit

SKILL_MARKER = re.compile(rf"{re.escape(script_utils.SKILL_BASE_MARKER)}[ \t]*([^\s`\\]+)")
AGY_SKILL_MARKER = re.compile(r"The path to the skill file is:\s*([^\s`\\]+)")
AGY_STEERING_NAMES = frozenset(("AGENTS.md", "TAO.md", "METHOD.md", "INTAKE.md", "HOUSEKEEPING.md",
                                "toolkit-script-rules.md"))
AGENT_NAME = re.compile(r"[\w.-]+")
WORKTREE_ROOTS = ("dotfiles", "agent-evals")
CLAUDE_MD_NAME = re.compile(r"CLAUDE[^/]*\.md")
MISSING = "missing"
UNTRACKED_CLAUDE_FOLDERS = (
    "projects",
    "plugins",
    "skills/synced",
    "skills/herdr",
    "skills/tuios",
    "skills/.trash",
)


def names_in_row(record):
    """The file names a parsed row loads: the files of an `instructions` attachment, the path of a `nested_memory`
    one, each skill of `invoked_skills` (its `SKILL.md`), a skill marker in a user text block, or an agy skill marker
    / steering `read_file` call. A tool result is not read."""
    if record is None:
        return []
    kind = record.get("type")
    if kind == "attachment":
        return _attachment_names(record.get("attachment"))
    if kind == "user":
        return _user_marker_names(record)
    if kind == "USER_INPUT":
        return _agy_user_input_names(record)
    if kind == "PLANNER_RESPONSE":
        return _agy_read_file_names(record)
    return []


def _attachment_names(attachment):
    if not isinstance(attachment, dict):
        return []
    kind = attachment.get("type")
    if kind == "nested_memory":
        return _text_values([attachment.get("path")])
    if kind == "instructions":
        files = attachment.get("files")
        entries = files if isinstance(files, list) else []
        return _text_values([entry.get("path") for entry in entries if isinstance(entry, dict)])
    if kind == "invoked_skills":
        skills = attachment.get("skills")
        entries = skills if isinstance(skills, list) else []
        names = []
        for skill in entries:
            if isinstance(skill, dict):
                names.extend(_skill_files(skill.get("content")))
        return names
    return []


def _user_marker_names(record):
    names = []
    for text in loop_transcript.record_texts(record):
        names.extend(_skill_files(text))
    return names


def _agy_user_input_names(record):
    content = record.get("content")
    if not isinstance(content, str):
        return []
    return _skill_files(content) + AGY_SKILL_MARKER.findall(content)


def _is_agy_steering_path(path_text):
    path = pathlib.Path(os.path.expanduser(path_text))
    if path.suffix != ".md":
        return False
    if CLAUDE_MD_NAME.fullmatch(path.name) or path.name in AGY_STEERING_NAMES:
        return True
    return ".claude" in path.parts


def _agy_read_file_names(record):
    names = []
    for call in record.get("tool_calls") or []:
        if not isinstance(call, dict) or call.get("name") != "read_file":
            continue
        args = agy_transcripts.decode_tool_args(call.get("args"))
        file_path = args.get("Path")
        if isinstance(file_path, str) and file_path and _is_agy_steering_path(file_path):
            names.append(file_path)
    return names


def _skill_files(text):
    if not isinstance(text, str):
        return []
    return [f"{found}/SKILL.md" for found in SKILL_MARKER.findall(text)]


def _text_values(values):
    return [value for value in values if isinstance(value, str) and value]


def agent_file(agent_type):
    """The path (text) of the dotfiles agent file of an agent type; None when the type has no such file."""
    name = run_transcripts.agent_name(agent_type)
    if not AGENT_NAME.fullmatch(name):
        return None
    candidate = pathlib.Path.home() / "dotfiles" / "claude" / ".claude" / "agents" / f"{name}.md"
    return str(candidate) if candidate.is_file() else None


def _unworktree(candidate, home):
    """`candidate` with a leading `~/dotfiles-<x>` or `~/agent-evals-<x>` folder renamed to the main one, as text."""
    try:
        parts = candidate.relative_to(home).parts
    except ValueError:
        return candidate
    if not parts:
        return candidate
    for root in WORKTREE_ROOTS:
        if parts[0].startswith(f"{root}-"):
            return home.joinpath(root, *parts[1:])
    return candidate


def _is_untracked_claude_folder(resolved, real_home):
    """Whether `resolved` sits in one of the UNTRACKED_CLAUDE_FOLDERS."""
    for folder in UNTRACKED_CLAUDE_FOLDERS:
        if resolved.is_relative_to(real_home / "dotfiles" / "claude" / ".claude" / folder):
            return True
    return False


class SteeringListing(NamedTuple):
    """The files `check` lists, and how many distinct loaded files it left out."""

    files: list
    left_out: int


def map_name(name):
    """The main-checkout Path of a loaded `.md` file name, in a git-ignored folder or not; None when it is no toolkit
    steering file. The one map of steering names."""
    home = pathlib.Path.home()
    expanded = pathlib.Path(os.path.expanduser(name))
    if not expanded.is_absolute():
        return None
    mapped = _unworktree(expanded, home)
    try:
        resolved = mapped.resolve()
    except (OSError, RuntimeError):
        return None
    real_home = home.resolve()
    resolved = _unworktree(resolved, real_home)
    if resolved.suffix != ".md":
        return None
    for root in WORKTREE_ROOTS:
        if resolved.is_relative_to(real_home / root):
            return resolved
    if resolved.parent == real_home / ".claude" and CLAUDE_MD_NAME.fullmatch(resolved.name):
        return resolved
    return None


class SteeringFacts:
    """The steering files one pass named, and how many transcripts it did not open."""

    def __init__(self):
        self.names = set()
        self.not_opened = 0

    def take(self, entry, rendering, opened):
        """Take what one rendering named, and the agent file of its entry; a transcript that was not opened only
        counts."""
        if not opened:
            self.not_opened += 1
            return
        self.names.update(rendering.steering_named)
        agent = agent_file(entry["agent_type"])
        if agent is not None:
            self.names.add(agent)

    def listing(self):
        """The sorted main-root paths of the files named, and the count of distinct files left out."""
        mapped = {map_name(name) for name in self.names} - {None}
        real_home = pathlib.Path.home().resolve()
        left_out = {found for found in mapped if _is_untracked_claude_folder(found, real_home)}
        files = sorted(str(found) for found in mapped - left_out)
        return SteeringListing(files, len(left_out))


def steering_lines(files, left_out, not_opened):
    """The lines `check` prints for the steering files, in the order of `files`: the count line, one line for
    each file, the count of files left out, and the count of transcripts not opened when it is more than 0."""
    details = []
    over = 0
    for file in files:
        try:
            count = steering_limit.line_count(file)
        except FileNotFoundError:
            details.append(f"  {file}: {MISSING}")
            continue
        except OSError as error:
            details.append(f"  {file}: {error}")
            continue
        if steering_limit.is_over_limit(count):
            over += 1
            details.append(f"  {file}: {count} lines, OVER {steering_limit.LINE_LIMIT}")
        else:
            details.append(f"  {file}: {count} lines")
    lines = [f"steering files loaded: {len(files)}, {over} over {steering_limit.LINE_LIMIT} lines", *details]
    lines.append(f"git-ignored files left out: {left_out}")
    if not_opened:
        lines.append(f"transcripts not opened (last written before the window): {not_opened}")
    return lines
