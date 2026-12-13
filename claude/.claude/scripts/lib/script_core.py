"""Core git, process, and path helpers for lib/script_utils.py."""

import argparse
import difflib
import json
import os
import pathlib
import re
import select
import signal
import stat
import subprocess
import sys
import time
import uuid
from collections import namedtuple

FENCE_OPEN = re.compile(r"^\s*(`{3,}|~{3,})")
MARKDOWN_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
INLINE_CODE_OR_COMMENT_OPEN = re.compile(r"`[^`]*`|<!--")
PATH_NAME_CHARS = r"\w@\-$+"
PATH_CHARS = rf"{PATH_NAME_CHARS}."
PATH_TEXT = rf"[{PATH_CHARS}/]+\.\w+"


def line_suffix(approx="", gap=""):
    """The regex of a `:12-20, 30` line part; `approx` and `gap` let each number take a `~` and the list take spaces."""
    return rf":{approx}\d+(?:[-,]{gap}{approx}\d+)*"


# A backtick may close between the path and the line (`path`:12).
PATH_LINE = re.compile(rf"`?({PATH_TEXT}`?{line_suffix()})`?")
# The code-reviewer's blocker tag, bold or plain; callers anchor it and pick the case rule.
BLOCKER_TAG_PATTERN = r"\*{0,2}\[blocker\]\*{0,2}"
FILE_NAME = re.compile(rf"^{PATH_TEXT}(?::\d|$)")
# A quoted span of a reviewer finding. It differs from `message_text.QUOTED_SPAN`: straight double quotes only,
# single quotes bounded by non-word characters (an apostrophe inside a word opens none), and a backtick span that
# may run over lines.
FINDING_QUOTED_SPAN = re.compile(r"\"[^\"\n]*\"|(?<!\w)'[^'\n]*'(?!\w)|`[^`]*`")
BACKTICKED = re.compile(r"`([^`]+)`")
# Subagent types: the agents that change code, and the agents that review it (code-reviewer, perf-reviewer-deep, ...).
CODERS = re.compile(r"^(backend-|frontend-)?coder(-deep)?$")
REVIEWERS = re.compile(r"^([a-z]+-)*reviewer(-deep)?$")
# A markdown file's opening `---` frontmatter block, and one `- name` line of a block list in it.
FRONTMATTER = re.compile(r"\A---\n(.*?)\n---[ \t]*(?:\n|\Z)", re.DOTALL)
FRONTMATTER_LIST_ITEM = re.compile(r"^\s+-\s+(.+?)\s*$")
SKILL_BASE_MARKER = "Base directory for this skill:"
# The line that starts the stamp the coder gate appends to a hand-back message. Everything after it is the gate's text.
HAND_BACK_GATE_MARKER = "\n\nHAND-BACK GATE:"
TIMEOUT_EXIT_CODE = 124
COMMAND_NOT_FOUND_EXIT_CODE = 127
REPO_NAME_SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "tools" / "repo-name"
REPO_NAME_TIMEOUT_SECONDS = 10
CONVERSATION_RECORD_TYPES = ("user", "assistant")
TRANSCRIPT_UNREADABLE = "transcript unreadable"
ENV_NAME = r"[A-Za-z_][A-Za-z0-9_]*"
# A literal value is plain characters or a quoted string with no `$`, backtick, `;`, `&`, `|`, `<`, `>` (and no
# backslash in a double-quoted one): the shell would run or expand anything else, so it is not a setting that can be
# copied. A plain word has no `~` either: the shell expands it at the start of a value and after a `:`, which
# shlex.split does not.
ENV_VALUE = r""""[^"$`;&|<>\\]*"|'[^'$`;&|<>]*'|[^\s"'$`;&|<>()\\~]*"""
ENV_ASSIGNMENT = re.compile(rf"({ENV_NAME})=({ENV_VALUE})")
# The NAME= start of one shell word, after shlex.split.
ENV_ASSIGNMENT_NAME = re.compile(rf"{ENV_NAME}=")
# What must follow the assignments: a word that is not another assignment and does not start with a shell control
# operator, a comment, a grouping or a negation. Without it "A=1 && cargo test" would read "&&" as the command.
COMMAND_WORD_AHEAD = rf"(?!{ENV_NAME}=)(?![;&|<>()#{{}}!])(?=\S)"
# The NAME=value words a command line starts with, each followed by whitespace, which the shell passes to the command.
# A command word must follow them. Only literal values: this reading builds the settings that get copied.
ENV_ASSIGNMENTS = re.compile(rf"(?:{ENV_NAME}=(?:{ENV_VALUE})\s+)+{COMMAND_WORD_AHEAD}")
# The same words with any value, one that expands a variable or runs a command included (`PATH=/x:$PATH cargo test`):
# the shell passes those to the command as well, so a reading that only finds where the command starts accepts them.
ENV_PREFIX_VALUE = r"""(?:"[^"]*"|'[^']*'|\$\([^)]*\)|[^\s"'`;&|<>()])*"""
ENV_PREFIX = re.compile(rf"(?:{ENV_NAME}={ENV_PREFIX_VALUE}\s+)+{COMMAND_WORD_AHEAD}")


def environment_from_assignments(assignments):
    """{name: value} for NAME=value shell words such as `A=1` or `B="two words"`. Raises ValueError on a word that is
    not one."""
    import bash_ast

    environment = {}
    for assignment in assignments:
        parsed = bash_ast.read_command(assignment)
        one_assignment = _single_assignment(parsed)
        if one_assignment is None:
            raise ValueError(f"needs NAME=value, got {assignment!r}")

        environment[one_assignment.name] = one_assignment.value
    return environment


def _single_assignment(parsed):
    """The one Assignment a readable command holds as its only statement, or None when it is anything else or its name
    is no environment name."""
    if not parsed.readable or len(parsed.statements) != 1:
        return None
    statement = parsed.statements[0]
    if statement.kind != "assignment" or len(statement.assignments) != 1:
        return None
    assignment = statement.assignments[0]
    plain_start = assignment.name + "="
    if not ENV_ASSIGNMENT_NAME.fullmatch(plain_start) or not assignment.raw.startswith(plain_start):
        return None
    if assignment.value_node is not None and assignment.value_node.kind == "array":
        return None
    return assignment


def last_per_name(assignments):
    """The `NAME=value` words with one word per name: the last one given for a name wins."""
    chosen = {}
    for assignment in assignments:
        chosen[assignment.split("=", 1)[0]] = assignment
    return list(chosen.values())


def repo_name_from_url(url):
    """The last part of a git remote URL without `.git`: `git@host:org/app.git` and `https://host/org/app/` give app."""
    return re.split(r"[/:]", url.rstrip("/"))[-1].removesuffix(".git")


def fenced_line_indexes(lines):
    """Indexes of the lines inside a fenced code block, the fence lines themselves included. A fence is closed by
    the same character, at least as long as the opener. A fence that is never closed runs to the last line."""
    fenced = set()
    for block, _is_closed in _fenced_blocks(lines):
        fenced.update(block)
    return fenced


def closed_fence_indexes(lines):
    """Same as `fenced_line_indexes`, but a fence that is never closed is left out: only blocks with a closing fence
    count."""
    fenced = set()
    for block, is_closed in _fenced_blocks(lines):
        if is_closed:
            fenced.update(block)
    return fenced


def _fenced_blocks(lines):
    """Each fenced block as (its line indexes, whether a closing fence ended it), in order."""
    blocks = []
    block = []
    opener = None
    for index, line in enumerate(lines):
        is_opening = opener is None
        if is_opening:
            opener = _fence_opener(line)
        if opener is None:
            continue
        block.append(index)
        if not is_opening and _closes_fence(line, opener):
            blocks.append((block, True))
            block = []
            opener = None
    if block:
        blocks.append((block, False))
    return blocks


def _fence_opener(line):
    """The fence text that opens a fenced block on this line, or None."""
    match = FENCE_OPEN.match(line)
    if not match:
        return None
    return match.group(1)


def _closes_fence(line, opener):
    """Whether the line closes a fence opened with `opener`: the same character, at least as long."""
    stripped = line.strip()
    if not stripped:
        return False
    return stripped[0] == opener[0] and set(stripped) == {opener[0]} and len(stripped) >= len(opener)


JSON_TYPE_NAMES = (
    (str, "a string"),
    (bool, "a boolean"),
    (int, "a number"),
    (float, "a number"),
    (list, "a list"),
    (dict, "an object"),
    (type(None), "null"),
)


def json_type_name(value):
    """The name of a decoded JSON value's type, as a phrase for an error message."""
    return next(name for kind, name in JSON_TYPE_NAMES if isinstance(value, kind))


def canonical_json(value):
    """The JSON text of a value with sorted keys, no spaces and no ASCII escapes, so equal values give equal text."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def is_int(value):
    """Whether a decoded JSON value is an integer; a boolean is not."""
    return isinstance(value, int) and not isinstance(value, bool)


def positive_int(text):
    """An argparse type: the integer in text, which must be above zero."""
    try:
        number = int(text)
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"{text!r} is not an integer") from error
    if number <= 0:
        raise argparse.ArgumentTypeError(f"{text!r} is not a positive integer")
    return number


def is_string_list(value):
    """Whether a decoded JSON value is a list whose every entry is a string."""
    return isinstance(value, list) and all(isinstance(entry, str) for entry in value)


def is_nonblank_string_list(value):
    """Whether a decoded JSON value is a list whose every entry is a string with text in it."""
    return is_string_list(value) and all(entry.strip() for entry in value)


def agent_evals_dir():
    """The agent-evals checkout: $AGENT_EVALS_DIR, or ~/agent-evals when that is unset or empty."""
    return pathlib.Path(os.environ.get("AGENT_EVALS_DIR") or "~/agent-evals").expanduser()


def help_requested(arguments):
    # A stored check command is one argument holding a whole shell command, so it never equals either flag.
    return any(argument in ("--help", "-h") for argument in arguments)


def json_string_list(text):
    """The list of strings that the JSON text holds, or None when the text is not JSON or not a list of strings."""
    try:
        loaded = json.loads(text)
    except ValueError:
        return None
    return loaded if is_string_list(loaded) else None


def unfenced_text(text):
    """The text without whitespace around it and without one wrapping code fence."""
    text = text.strip()
    opener = FENCE_OPEN.match(text)
    if not opener:
        return text
    fence = opener.group(1)
    fenced_lines = text.splitlines()[1:]
    closer = fenced_lines[-1].strip() if fenced_lines else ""
    if closer and set(closer) == {fence[0]} and len(closer) >= len(fence):
        fenced_lines = fenced_lines[:-1]
    return "\n".join(fenced_lines).strip()


def heading_section_indexes(lines, heading_text):
    """0-based indexes of the lines under every markdown heading whose text is exactly heading_text, the heading line
    itself left out. A section runs to the next heading of its own level or a higher one; a deeper heading stays inside
    it. A `#` line inside a fenced block is not a heading, and the fenced lines belong to the section that holds them.
    Returns [] when no heading matches."""
    fenced = fenced_line_indexes(lines)
    indexes = []
    open_level = None
    for index, line in enumerate(lines):
        heading = None if index in fenced else MARKDOWN_HEADING.match(line)
        if heading is None and open_level is not None:
            indexes.append(index)
            continue
        if heading is None:
            continue

        level = len(heading.group(1))
        if open_level is not None and level <= open_level:
            open_level = None
        if open_level is None and heading.group(2).strip() == heading_text:
            open_level = level
        elif open_level is not None:
            indexes.append(index)
    return indexes


def top_level_sections(lines):
    """0-based indexes of the lines that start a `## ` section, in order. A `## ` line inside a fenced code block is
    not a heading."""
    fenced = fenced_line_indexes(lines)
    return [index for index, line in enumerate(lines) if line.startswith("## ") and index not in fenced]


def text_similarity(first, second):
    """How alike two strings are, from 0 to 1. Long strings are compared in full, with no junk heuristic.

    For two token lists or other sequences, use `sequence_similarity` (bounded edit distance, n-gram overlap)."""
    return difflib.SequenceMatcher(None, first, second, autojunk=False).ratio()


STDIN_READY_TIMEOUT_SECONDS = 0.1


def piped_stdin_text():
    """The text on stdin; empty when stdin is a terminal, closed, or an open pipe/socket with no data ready."""
    stream = sys.stdin
    if stream is None or stream.isatty():
        return ""
    try:
        descriptor = stream.fileno()
    except (AttributeError, OSError, ValueError):
        return stream.read()
    try:
        ready, _, _ = select.select([descriptor], [], [], STDIN_READY_TIMEOUT_SECONDS)
    except (OSError, ValueError):
        return stream.read()
    if not ready:
        return ""
    return stream.read()


def split_new(entries, known):
    """(entries equal to no known entry and no earlier entry of `entries`, how many entries were left out)."""
    new_entries = []
    for entry in entries:
        if entry in known or entry in new_entries:
            continue
        new_entries.append(entry)
    return new_entries, len(entries) - len(new_entries)


def rounded_percent(part, total):
    """`part` as a whole percent of `total`, rounded half up; 0 when `total` is 0."""
    if total == 0:
        return 0
    return (100 * part + total // 2) // total


def or_list(words):
    """An English list of plain strings: "a", "a or b", "a, b or c". An empty list gives an empty string."""
    if len(words) < 2:
        return "".join(words)
    return ", ".join(words[:-1]) + f" or {words[-1]}"


class GitCallError(RuntimeError):
    """A git call that failed where the caller cannot go on without its answer."""


class ItemNumberError(ValueError):
    """A 1-based item number that names no item."""

    def __init__(self, number, item_count):
        super().__init__(f"{number} names no item: there are {item_count}")
        self.number = number
        self.item_count = item_count


def numbered_items(numbers, items):
    """The items the 1-based `numbers` name, in the order of `numbers`. A number that names none raises
    ItemNumberError."""
    for number in numbers:
        if not 1 <= number <= len(items):
            raise ItemNumberError(number, len(items))
    return [items[number - 1] for number in numbers]


def drop_numbered(items, dropped_numbers, kept_numbers):
    """(`items` without the ones at the 1-based `dropped_numbers`, `kept_numbers` renumbered to follow the drop).
    A kept number that names a dropped item is removed from the result."""
    dropped = set(dropped_numbers)
    kept_items = [item for number, item in enumerate(items, 1) if number not in dropped]
    new_number = {}
    for number in range(1, len(items) + 1):
        if number not in dropped:
            new_number[number] = len(new_number) + 1
    return kept_items, [new_number[number] for number in kept_numbers if number in new_number]


def wait_for(check, timeout_seconds, interval_seconds):
    """Call check() until it returns a truthy value, then return that value. Check once, then every
    interval_seconds, for at most timeout_seconds. Return None when nothing was found in that time."""
    deadline = time.monotonic() + timeout_seconds
    while True:
        found = check()
        if found:
            return found
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return None
        time.sleep(min(interval_seconds, remaining))


# What run_process returns; it unpacks as (exit code, stdout, stderr). collections.namedtuple, not typing.NamedTuple:
# hooks import this module, and typing adds to every hook's start-up.
ProcessResult = namedtuple("ProcessResult", ["code", "stdout", "stderr"])


def run_process(command, cwd, stdin=None, timeout=None, env=None, on_start=None):
    """Run a command (a list, or a string for the shell) in cwd and return (exit code, stdout, stderr), both as text.
    A byte that is not UTF-8 decodes as U+FFFD. `env`, when given, is the command's whole environment. When the
    command does not finish in `timeout` seconds, kill its process group, drain its pipes for at most one more
    second, and return (None, stdout, stderr) with the output captured so far. `on_start`, when
    given, is called with the process pid once it runs, so a caller can track the process group it leads."""
    stdin_pipe = subprocess.PIPE if stdin is not None else None
    process = subprocess.Popen(
        command,
        cwd=cwd,
        env=env,
        stdin=stdin_pipe,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        errors="replace",
        shell=isinstance(command, str),
        start_new_session=True,
    )
    if on_start:
        on_start(process.pid)
    try:
        stdout, stderr = process.communicate(stdin, timeout=timeout)
    except subprocess.TimeoutExpired as error:
        os.killpg(process.pid, signal.SIGKILL)
        try:
            stdout, stderr = process.communicate(timeout=min(error.timeout, 1))
        except subprocess.TimeoutExpired as drain:
            stdout = (drain.stdout or b"").decode(process.stdout.encoding, errors="replace")
            stderr = (drain.stderr or b"").decode(process.stderr.encoding, errors="replace")
            for stream in (process.stdout, process.stderr, process.stdin):
                if stream is not None:
                    stream.close()
            process.wait()
        return ProcessResult(None, stdout, stderr)
    return ProcessResult(process.returncode, stdout, stderr)


def run_git(cwd, *args, timeout=None, check=False):
    """Run `git <args>` in `cwd`, capturing text stdout and stderr."""
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=timeout, check=check)


def git_output(cwd, *args, timeout=None):
    """Standard output of `git <args>` run in cwd, without its trailing newlines, or None when git fails, is missing or
    takes longer than `timeout` seconds. A warning on stderr never becomes part of the answer. Paths come back as
    they are: quoting is off, and bytes that are not UTF-8 decode as os.fsdecode does, so os.fsencode gives them
    back."""
    try:
        finished = subprocess.run(
            ["git", "-c", "core.quotepath=false", *args],
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if finished.returncode != 0:
        return None
    return os.fsdecode(finished.stdout).rstrip("\n")


def configured_value(directory, name, timeout=None):
    """The value of the git config key `name` in `directory`: "" when it is unset, None when the read itself failed or
    timed out. `--default ""` makes an unset key exit 0, so None never means unset."""
    return git_output(directory, "config", "--default", "", "--get", name, timeout=timeout)


def committed_text(file_path, timeout=None):
    """The text of the file at HEAD, without trailing newlines, or "" when HEAD does not hold it: the file is
    outside a git work tree, is untracked, or the repo has no commit yet. None when git failed, so the file may be
    committed and its old text is unknown."""
    if not inside_git_work_tree(file_path, timeout):
        return ""
    real_path = os.path.realpath(file_path)
    folder = os.path.dirname(real_path)
    name = os.path.basename(real_path)
    text = git_output(folder, "show", f"HEAD:./{name}", timeout=timeout)
    if text is not None:
        return text
    listed = git_output(folder, "ls-tree", "--name-only", "HEAD", "--", name, timeout=timeout)
    if listed == "":
        return ""
    has_git_dir = git_output(folder, "rev-parse", "--git-dir", timeout=timeout) is not None
    has_head = git_output(folder, "rev-parse", "--verify", "--quiet", "HEAD", timeout=timeout) is not None
    if has_git_dir and not has_head:
        return ""
    return None


def diff_paths(directory, *diff_arguments, timeout=None):
    """The set of paths `git diff --name-only <diff_arguments>` names in `directory`, or None after a git failure.
    Renames stay off so a rename shows both its old and new path."""
    output = git_output(directory, "diff", "--no-renames", "--name-only", "-z", *diff_arguments, timeout=timeout)
    if output is None:
        return None
    return {path for path in output.split("\0") if path}


# What main_checkout_dir returns: the folder, and whether it is a bare common dir rather than a checkout folder.
MainCheckout = namedtuple("MainCheckout", ["folder", "is_bare"])


def main_checkout_dir(repo):
    """The MainCheckout of the repo that holds `repo` (that of a linked worktree too): the parent of the git common
    dir when it is named `.git`, else the common dir itself with is_bare set (a bare repo; a submodule's common dir
    under `.git/modules/` reads the same way, so its folder is not a checkout). None when git cannot answer."""
    common_dir = git_output(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if not common_dir:
        return None

    common_path = pathlib.Path(common_dir)
    if common_path.name == ".git":
        return MainCheckout(common_path.parent, False)
    return MainCheckout(common_path, True)


def branch_worktree(repo, branch):
    """The non-bare worktree checked out to `branch` in the repository holding `repo`, or None when none is."""
    output = git_output(repo, "worktree", "list", "--porcelain")
    if not output:
        return None
    target_ref = f"refs/heads/{branch}"
    current_path = None
    is_bare = False
    for line in [*output.splitlines(), ""]:
        if line.startswith("worktree "):
            current_path = line[len("worktree ") :]
            is_bare = False
        elif line == "bare":
            is_bare = True
        elif line == f"branch {target_ref}" and current_path and not is_bare:
            return pathlib.Path(current_path)
    return None


def first_nonempty_line(text_file):
    """The first line of the file that holds text, stripped, or "" when it holds none."""
    for line in text_file.read_text(errors="replace").splitlines():
        if line.strip():
            return line.strip()
    return ""


def work_tree_blob(repo, path, keep_object=False):
    """The blob id of the work-tree content of `path` in `repo`, or None when the file is absent or git cannot hash
    it. With `keep_object`, git also stores the content, so `restore_blob` can write it back later."""
    if not (pathlib.Path(repo) / path).is_file():
        return None
    write_flag = ["-w"] if keep_object else []
    return git_output(repo, "hash-object", *write_flag, "--", path)


def restore_blob(repo, path, blob):
    """Puts the work-tree file `path` back to the content of `blob` (a blob id git holds), or deletes it when `blob`
    is None. Returns True when the file now matches; False when git cannot read the blob or the file cannot be
    written, with the file left as it was."""
    target = pathlib.Path(repo) / path
    if blob is None:
        try:
            target.unlink(missing_ok=True)
        except OSError:
            return False
        return True
    try:
        # --filters applies the smudge and eol conversion of `path`, so a CRLF file comes back CRLF.
        finished = subprocess.run(
            ["git", "cat-file", "--filters", f"--path={path}", blob],
            cwd=repo,
            stdin=subprocess.DEVNULL,
            capture_output=True,
        )
    except OSError:
        return False
    if finished.returncode != 0:
        return False
    try:
        write_text_atomically(target, finished.stdout)
    except OSError:
        return False
    return True


# What the index of a repo holds for one path: the file mode and the blob id. A namedtuple for the reason above.
IndexEntry = namedtuple("IndexEntry", ["mode", "blob"])


def index_entries(repo, paths):
    """The index entry of each of `paths` in `repo`, read with one git call: a dict of path to the IndexEntry, or to
    None when the path is not in the index (an untracked file). Raises GitCallError when git fails, so a failed
    listing never reads as "not in the index"."""
    entries = dict.fromkeys(paths)
    if not entries:
        return entries
    listing = git_output(repo, "--literal-pathspecs", "ls-files", "--stage", "-z", "--", *entries)
    if listing is None:
        raise GitCallError(f"`git ls-files --stage` failed in {repo}")
    if not listing:
        return entries
    # One entry reads `<mode> <blob> <stage>\t<path>`; a path with a merge conflict lists several stages, and the
    # first is enough to tell the entry changed.
    for record in listing.split("\0"):
        description, _tab, listed_path = record.partition("\t")
        if listed_path not in entries or entries[listed_path] is not None:
            continue
        mode, blob, _stage = description.split(" ")
        entries[listed_path] = IndexEntry(mode, blob)
    return entries


def index_entry(repo, path):
    """The IndexEntry the index of `repo` holds for `path`, or None when the path is not in the index (an untracked
    file). Raises GitCallError when git fails."""
    return index_entries(repo, [path])[path]


def restore_index_entry(repo, path, entry):
    """Puts the index entry of `path` back to `entry` (an IndexEntry from `index_entry`), or takes the path out of the
    index when `entry` is None. Leaves the work tree alone. Returns True when the index now holds `entry`."""
    if entry is None:
        return (
            git_output(repo, "--literal-pathspecs", "rm", "--cached", "-q", "--ignore-unmatch", "--", path) is not None
        )
    cache_info = f"{entry.mode},{entry.blob},{path}"
    return git_output(repo, "update-index", "--add", "--cacheinfo", cache_info) is not None


def restore_index_entries(repo, entries_before):
    """Puts the index entry of each path of `entries_before` (a dict of path to IndexEntry, or None for a path that was
    not in the index) back to what it was, when it differs now. Returns the set of paths whose entry could not be read
    or restored; a failed index read names every path."""
    try:
        entries_now = index_entries(repo, list(entries_before))
    except GitCallError:
        return set(entries_before)
    failed = set()
    for path, entry in entries_before.items():
        if entries_now[path] == entry:
            continue
        if not restore_index_entry(repo, path, entry):
            failed.add(path)
    return failed


def blob_at_commit(repo, commit, path):
    """The blob id of `path` in `commit` of `repo`, or None when the commit has no such file or git cannot say."""
    return git_output(repo, "rev-parse", "--verify", "-q", f"{commit}:{path}")


def matches_head(repo, path):
    """Whether `path` has no diff against HEAD in `repo`: a file HEAD tracks with the same content, or a file that is
    absent and that HEAD does not track. A deleted tracked file and a new file are diffs, so is a present file in a
    repo with no commit; an absent file there is no diff."""
    head_blob = blob_at_commit(repo, "HEAD", path)
    return not content_changed_since(repo, path, head_blob)


def content_changed_since(repo, path, blob):
    """Whether the work-tree content of `path` differs from `blob` (a blob id; None means the file was absent), so a
    committed edit still counts and a revert to `blob`'s content does not. Fails closed: when git cannot hash an
    existing file, it counts as changed."""
    if not (pathlib.Path(repo) / path).is_file():
        return blob is not None
    current = work_tree_blob(repo, path)
    return current is None or current != blob


def process_stderr_text(finished):
    """What a finished subprocess wrote to stderr, as text for a failure message."""
    return os.fsdecode(finished.stderr).strip()


def repo_relative(repo, given):
    """`given` (absolute, or relative to the repo root) as a path relative to the repo root, or None when it lies
    outside the repo. `repo` must be a resolved path."""
    try:
        return (pathlib.Path(repo) / given).resolve().relative_to(repo).as_posix()
    except ValueError:
        return None


def is_ancestor(repo, older, newer, timeout=None):
    """Whether commit `older` is `newer` or one of its ancestors; False when git fails."""
    return git_output(repo, "merge-base", "--is-ancestor", older, newer, timeout=timeout) is not None


def head_commit(cwd, timeout=None):
    """The commit HEAD names in cwd, or None in a repo with no commit or when git fails."""
    return git_output(cwd, "rev-parse", "--verify", "-q", "HEAD", timeout=timeout)


def head_commit_or_unborn(repo):
    """The commit HEAD names in `repo`, or None for an unborn HEAD (a repo with no commit). Raises GitCallError when
    HEAD cannot be named in a repo that has a commit."""
    head = head_commit(repo)
    if head is not None:
        return head
    branch_ref = git_output(repo, "symbolic-ref", "-q", "HEAD")
    if branch_ref is None:
        raise GitCallError(f"git could not name HEAD in {repo}")
    branch_commit = git_output(repo, "for-each-ref", "--format=%(objectname)", branch_ref)
    if branch_commit != "":
        raise GitCallError(f"git could not name HEAD in {repo}")
    return None


def head_commit_time(top, commit="HEAD"):
    """The committer time of `commit`, HEAD by default, in seconds, or None when git cannot tell (no commit yet)."""
    stamp = git_output(top, "log", "-1", "--format=%ct", commit)
    if not stamp:
        return None
    return float(stamp)


def commits_since(repo, commit):
    """The "<short hash> <subject>" of each commit HEAD gained since `commit`, oldest first. `commit` None means the
    repo had no commit: every commit of HEAD counts. Returns None when git cannot say, so a caller tells that apart
    from no commits ([])."""
    rev_range = f"{commit}..HEAD"
    if commit is None:
        try:
            head = head_commit_or_unborn(repo)
        except GitCallError:
            return None
        if head is None:
            return []
        rev_range = "HEAD"
    listing = git_output(repo, "log", "--reverse", "--format=%h %s", rev_range)
    if listing is None:
        return None
    return listing.splitlines()


def tracks_path(folder, word):
    """True when `git ls-files` lists a tracked path for `word` in `folder`, a deleted file too. `word` is read as
    `git checkout` reads it: a magic pathspec (`:/f`) or a glob (`docs/*.md`) counts. A git failure reads as no."""
    listed = git_output(folder, "ls-files", "--", word)
    return bool(listed)


def untracked_paths(directory):
    """Sorted untracked paths that .gitignore does not hide, relative to directory, or None when git fails."""
    listing = git_output(directory, "ls-files", "--others", "--exclude-standard", "-z")
    if listing is None:
        return None
    return sorted(name for name in listing.split("\0") if name)


def repo_file_paths(directory):
    """Sorted paths of the tracked files and the untracked files .gitignore does not hide, relative to directory, or
    None when git fails. A tracked file deleted in the work tree is still listed."""
    listing = git_output(directory, "ls-files", "--cached", "--others", "--exclude-standard", "-z")
    if listing is None:
        return None
    return sorted({name for name in listing.split("\0") if name})


def one_line(text, limit=200):
    """The text on one line: runs of whitespace collapse to a space, cut at `limit` characters."""
    return re.sub(r"\s+", " ", str(text)).strip()[:limit]


def subagent_transcript_path(session_transcript, agent_id):
    """Where Claude Code keeps the transcript of a subagent of the session: `<session transcript without
    .jsonl>/subagents/agent-<id>.jsonl`."""
    return os.path.join(os.path.splitext(session_transcript)[0], "subagents", subagent_transcript_name(agent_id))


TRANSCRIPT_TAIL_BYTES = 65536


def transcript_tail_lines(transcript_path, tail_bytes):
    """The lines in the last `tail_bytes` bytes of a transcript. A first line cut by the seek is dropped. Raises
    OSError when the file cannot be read."""
    with open(transcript_path, "rb") as transcript:
        size = transcript.seek(0, os.SEEK_END)
        transcript.seek(max(0, size - tail_bytes))
        tail_lines = transcript.read().decode("utf-8", errors="replace").split("\n")
    if size > tail_bytes:
        tail_lines = tail_lines[1:]  # the first line is cut
    return tail_lines


def last_nonblank_line(lines):
    """The last line with text in it, or "" when there is none."""
    last_line = ""
    for line in lines:
        if line.strip():
            last_line = line
    return last_line


def inside_git_work_tree(path, timeout_seconds=2):
    """True when path (a file or folder, which may not exist yet) lies inside a git work tree, False when it does
    not. A symlink is followed to its target. The inside of a .git folder and a bare repo are not a work tree.
    Asks `git rev-parse --is-inside-work-tree` from the nearest existing folder. When git cannot run, does not
    answer in time or exits with an error, looks for a .git entry in that folder or a parent instead."""
    folder = nearest_existing_folder(path)
    answer = git_output(folder, "rev-parse", "--is-inside-work-tree", timeout=timeout_seconds)
    if answer is None:
        return _has_git_entry_above(folder)
    return answer.strip() == "true"


def write_text_atomically(path, content):
    """Write `content` (text, or bytes for a binary-exact write) to `path` so a reader sees the old file or the new
    one, never a half-written file."""
    path = pathlib.Path(path)
    is_bytes = isinstance(content, bytes)
    mode = "wb" if is_bytes else "w"
    encoding = None if is_bytes else "utf-8"
    temp_path = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")

    # A new file gets 0o666 less the umask, as write_text gives. The kernel applies the umask here, so it is never read.
    descriptor = os.open(temp_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
    try:
        with os.fdopen(descriptor, mode, encoding=encoding) as temp_file:
            temp_file.write(content)
        try:
            existing_mode = stat.S_IMODE(path.stat().st_mode)
        except FileNotFoundError:
            existing_mode = None
        if existing_mode is not None:
            os.chmod(temp_path, existing_mode)
        os.replace(temp_path, path)
    except BaseException:
        temp_path.unlink(missing_ok=True)
        raise


def subagent_transcript_name(agent_id):
    """The file name Claude Code gives the transcript of the subagent `agent_id`."""
    return f"{SUBAGENT_NAME_PREFIX}{agent_id}.jsonl"


def nearest_existing_folder(path):
    """The path itself when it is a folder, else the nearest parent that exists, so a file not yet written still
    has a folder to look from. Symlinks are resolved first, so a link points the search at its target."""
    folder = os.path.realpath(path)
    if os.path.isdir(folder):
        return folder
    folder = os.path.dirname(folder)
    while not os.path.isdir(folder):
        parent = os.path.dirname(folder)
        if parent == folder:
            break
        folder = parent
    return folder


def _has_git_entry_above(folder):
    if ".git" in pathlib.PurePath(folder).parts:
        return False
    while True:
        if os.path.exists(os.path.join(folder, ".git")):
            return True
        if _is_bare_repo(folder):
            return False
        parent = os.path.dirname(folder)
        if parent == folder:
            return False
        folder = parent


SUBAGENT_NAME_PREFIX = "agent-"


def _is_bare_repo(folder):
    return (
        os.path.isfile(os.path.join(folder, "HEAD"))
        and os.path.isdir(os.path.join(folder, "objects"))
        and os.path.isdir(os.path.join(folder, "refs"))
    )
