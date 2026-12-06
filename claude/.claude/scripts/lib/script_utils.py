"""script_utils.py: helpers for toolkit scripts that read plain text, lines, paths and files and need no module rule.

Installed as ~/.claude/scripts/lib/script_utils.py. Scripts under ~/.claude/scripts/ import it from there by adding
that directory to sys.path."""

import os
import pathlib
import re
import shutil
import subprocess
import time
from collections import namedtuple

from script_core import (
    BACKTICKED,
    BLOCKER_TAG_PATTERN,
    CODERS,
    COMMAND_NOT_FOUND_EXIT_CODE,
    COMMAND_WORD_AHEAD,
    CONVERSATION_RECORD_TYPES,
    ENV_ASSIGNMENT,
    ENV_ASSIGNMENT_NAME,
    ENV_ASSIGNMENTS,
    ENV_NAME,
    ENV_PREFIX,
    ENV_PREFIX_VALUE,
    ENV_VALUE,
    FENCE_OPEN,
    FILE_NAME,
    FINDING_QUOTED_SPAN,
    FRONTMATTER,
    FRONTMATTER_LIST_ITEM,
    HAND_BACK_GATE_MARKER,
    INLINE_CODE_OR_COMMENT_OPEN,
    JSON_TYPE_NAMES,
    MARKDOWN_HEADING,
    PATH_CHARS,
    PATH_LINE,
    PATH_NAME_CHARS,
    PATH_TEXT,
    REPO_NAME_SCRIPT,
    REPO_NAME_TIMEOUT_SECONDS,
    REVIEWERS,
    SKILL_BASE_MARKER,
    STDIN_READY_TIMEOUT_SECONDS,
    SUBAGENT_NAME_PREFIX,
    TIMEOUT_EXIT_CODE,
    TRANSCRIPT_TAIL_BYTES,
    TRANSCRIPT_UNREADABLE,
    GitCallError,
    IndexEntry,
    ItemNumberError,
    MainCheckout,
    ProcessResult,
    _closes_fence,
    _fence_opener,
    _fenced_blocks,
    _has_git_entry_above,
    _is_bare_repo,
    agent_evals_dir,
    blob_at_commit,
    canonical_json,
    closed_fence_indexes,
    commit_parents,
    commits_since,
    committed_text,
    configured_value,
    content_changed_since,
    diff_paths,
    drop_numbered,
    environment_from_assignments,
    fenced_line_indexes,
    first_nonempty_line,
    git_output,
    head_commit,
    head_commit_or_unborn,
    head_commit_time,
    heading_section_indexes,
    help_requested,
    index_entries,
    index_entry,
    inside_git_work_tree,
    is_ancestor,
    is_int,
    is_nonblank_string_list,
    is_string_list,
    json_string_list,
    json_type_name,
    last_nonblank_line,
    last_per_name,
    line_suffix,
    main_checkout_dir,
    matches_head,
    nearest_existing_folder,
    numbered_items,
    one_line,
    or_list,
    piped_stdin_text,
    positive_int,
    process_stderr_text,
    repo_file_paths,
    repo_name_from_url,
    repo_relative,
    restore_blob,
    restore_index_entries,
    restore_index_entry,
    rounded_percent,
    run_git,
    run_process,
    split_new,
    subagent_transcript_name,
    subagent_transcript_path,
    text_similarity,
    top_level_sections,
    tracks_path,
    transcript_tail_lines,
    unfenced_text,
    untracked_paths,
    wait_for,
    work_tree_blob,
    write_text_atomically,
)
from script_state_io import (
    APPROXIMATE_LINE_PART,
    BARE_PATH,
    DOT_SLASH_PATH,
    FIRST_ABSOLUTE_PATH,
    LOCATION_ALONE,
    LOOSE_LINE_PART,
    PATH_GOES_ON_AFTER_SPACE,
    UNHOMED_PATH_LINE,
    URL_TOKEN,
    TextLocation,
    _block_list_items,
    _first_pointer,
    _frontmatter_key_line,
    _inside_a_span,
    _is_pointer,
    _load_json_file,
    _path_candidates,
    _quoting_spans,
    _transcript_tail,
    agent_transcript_path,
    append_jsonl,
    bash_commands,
    block_input,
    can_append,
    directory_relative_to,
    ends_on_api_error,
    first_absolute_path,
    first_location,
    first_number,
    first_unquoted_match,
    frontmatter_line_number,
    frontmatter_skills,
    frontmatter_value,
    is_api_error_record,
    is_executable_file_inside,
    is_git_ignored,
    items_missing_by_key,
    json_object_problem,
    largest_entries,
    last_api_error,
    last_transcript_record,
    locations_named,
    makes_own_calls,
    move_aside,
    names_a_file,
    nearest_file_upward,
    next_numbered_dir,
    normalize_path,
    paths_named,
    preloaded_skills_prompt,
    read_collapsed_text,
    read_json_object,
    read_jsonl,
    read_session_state,
    record_blocks,
    record_tool_calls,
    session_state_path,
    sortable_unique_id,
    split_location,
    state_file_path,
    telemetry_switch_on,
    tool_use_calls,
    transcript_record,
    without_paths,
    write_session_state,
    xdg_state_home,
)


def repo_file_paths_or_raise(directory):
    """The paths `repo_file_paths` lists. Raises GitCallError when git fails."""
    paths = repo_file_paths(directory)
    if paths is None:
        raise GitCallError(f"`git ls-files --cached --others --exclude-standard` failed in {directory}")
    return paths


def read_text_lines(path):
    """The file's lines as (line number, text) pairs from 1, or None when it is not UTF-8 text (it holds a NUL or
    bytes that do not decode) or cannot be read. A failed read is returned as None, not raised: the caller treats it
    like binary content."""
    try:
        raw = pathlib.Path(path).read_bytes()
    except OSError:
        return None
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if "\0" in text:
        return None
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()
    return list(enumerate(lines, start=1))


def changed_files(directory, base="HEAD", with_deleted=False):
    """Sorted paths git shows changed against base, relative to directory: tracked changes (deletions excluded unless
    `with_deleted`) plus untracked files that .gitignore does not hide."""
    diff_args = ["diff", "--name-only", "--relative"]
    if not with_deleted:
        diff_args.append("--diff-filter=d")
    tracked_files = git_output(directory, *diff_args, base) or ""
    untracked = untracked_paths(directory) or []
    names = [name for name in tracked_files.split("\n") if name]
    return sorted(set(names + untracked))


def git_path(cwd, name):
    """The absolute path git keeps `name` at for the repo of cwd (inside its git dir), or None when git cannot say."""
    found = git_output(cwd, "rev-parse", "--path-format=absolute", "--git-path", name)
    if found is None:
        return None
    return pathlib.Path(found)


def path_is_under(path, prefix):
    # True when path is prefix itself or lies below it, compared as text so "ab" is not under "a".
    return path == prefix or path.startswith(prefix.rstrip("/") + "/")


def resolved_parent_path(path):
    # The absolute path with the folders resolved and the last name kept, so a symlink target names the link.
    absolute = os.path.normpath(os.path.abspath(path))
    parent = os.path.realpath(os.path.dirname(absolute))
    return os.path.join(parent, os.path.basename(absolute))


def details_with_outcome(outcomes, outcome):
    # {key: detail} for each entry of an {key: {"outcome": ..., "detail": ...}} map that has this outcome, in map order.
    return {key: entry["detail"] for key, entry in outcomes.items() if entry["outcome"] == outcome}


CommandResult = namedtuple("CommandResult", "code output timed_out")


def run_command_result(command, cwd=None, stdin=None, timeout=None, env=None):
    """Run a command as run_process does and return a CommandResult: the exit code, stdout and stderr joined and
    stripped, and whether the run passed `timeout`. A program that is not found exits COMMAND_NOT_FOUND_EXIT_CODE; a
    run past `timeout` seconds exits TIMEOUT_EXIT_CODE with a note after what it printed. timed_out is True only for
    that run, never for a program that exits with the same code itself. `env`, when given, is the command's whole
    environment."""
    try:
        code, stdout, stderr = run_process(command, cwd, stdin=stdin, timeout=timeout, env=env)
    except FileNotFoundError:
        program = command if isinstance(command, str) else command[0]
        return CommandResult(COMMAND_NOT_FOUND_EXIT_CODE, f"{program}: command not found", False)

    output = (stdout + stderr).strip()
    if code is None:
        timed_out_output = (output + f"\ntimed out after {timeout} seconds").strip()
        return CommandResult(TIMEOUT_EXIT_CODE, timed_out_output, True)
    return CommandResult(code, output, False)


def run_command(command, cwd=None, stdin=None, timeout=None, env=None):
    """Run a command as run_command_result does and return (exit code, output)."""
    result = run_command_result(command, cwd, stdin=stdin, timeout=timeout, env=env)
    return result.code, result.output


def run_or_raise(argv, error_type, cwd=None, check=False, stdin=None, ok_codes=(0,), timeout=None, as_bytes=False,
                env=None):
    """Run argv and return the CompletedProcess, its output decoded as UTF-8 with no newline translation (with
    as_bytes, stdin is bytes and stdout stays raw bytes). env, when given, is the child's whole environment. Raise
    error_type when argv cannot start or runs past `timeout` seconds and, with check, when its exit code is not in
    ok_codes, naming the command and its stderr, or its stdout when stderr is empty."""
    stdin_bytes = stdin if as_bytes or stdin is None else stdin.encode()
    try:
        finished = subprocess.run(argv, cwd=cwd, input=stdin_bytes, capture_output=True, timeout=timeout,
                                  env=env)
    except OSError as error:
        raise error_type(f"cannot run {argv[0]}: {error}") from error
    except subprocess.TimeoutExpired as error:
        raise error_type(f"`{' '.join(argv)}` ran past {timeout} seconds") from error

    if not as_bytes:
        finished.stdout = finished.stdout.decode("utf-8", "replace")
    finished.stderr = finished.stderr.decode("utf-8", "replace")
    if check and finished.returncode not in ok_codes:
        stdout_text = finished.stdout.decode("utf-8", "replace") if as_bytes else finished.stdout
        detail = finished.stderr.strip() or stdout_text.strip()
        raise error_type(f"`{' '.join(argv)}` failed: {detail}")
    return finished


def remote_default_branch(folder, error_type):
    """The remote's default branch as `origin/<name>`, read from origin/HEAD; None when origin/HEAD is not set.
    Raises error_type when git fails for any other reason."""
    argv = ["git", "-C", str(folder), "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD"]
    finished = run_or_raise(argv, error_type, check=True, ok_codes=(0, 1))
    name = finished.stdout.strip()
    if finished.returncode != 0 or not name:
        return None
    return name


def repo_root(cwd, timeout=None):
    """The top level of the git work tree that holds cwd, or None outside one."""
    top = git_output(cwd, "rev-parse", "--show-toplevel", timeout=timeout)
    if not top:
        return None
    return pathlib.Path(top)


def work_tree_top(path, timeout=None):
    """The real path of the work tree that holds path, an existing file or a directory, as a string; None for no path
    or outside a work tree."""
    if not path:
        return None
    directory = os.path.dirname(path) if os.path.isfile(path) else path
    top = repo_root(directory, timeout=timeout)
    return os.path.realpath(top) if top else None


def current_branch(cwd, timeout=None):
    """The checked-out branch name: "" on a detached HEAD, None when git fails."""
    return git_output(cwd, "branch", "--show-current", timeout=timeout)


NO_BRANCH = "-"


def branch_or_placeholder(cwd):
    """The checked-out branch name as stored in ask rows: NO_BRANCH on a detached HEAD or when git fails."""
    return current_branch(cwd) or NO_BRANCH


def remote_ref_state(repo, remote, ref):
    """(has_ref, git_error): True when the remote has the full ref, False when it answered that it has none, None with
    the git error when the lookup fails. `ls-remote --exit-code` exits 2 for an answered "no such ref"."""
    listed = subprocess.run(["git", "-C", repo, "ls-remote", "--exit-code", remote, ref], capture_output=True,
                            stdin=subprocess.DEVNULL)
    if listed.returncode == 0:
        return True, ""
    if listed.returncode == 2:
        return False, ""
    return None, process_stderr_text(listed)


def branch_merge_ref(repo, branch):
    """The upstream ref set for the branch in git config, or None when none is set or git fails."""
    return git_output(repo, "config", "--get", f"branch.{branch}.merge")


def branch_remote(repo, branch):
    """The remote set for the branch in git config, or None when none is set or git fails."""
    return git_output(repo, "config", "--get", f"branch.{branch}.remote")


def repo_name(cwd):
    """The repository name that tools/repo-name prints (a linked worktree reports its main checkout). When the script
    fails, the name of cwd, as repo-name prints outside a repo. REPO_NAME_SCRIPT names another script."""
    script = os.environ.get("REPO_NAME_SCRIPT") or str(REPO_NAME_SCRIPT)
    try:
        finished = subprocess.run([script], cwd=cwd, capture_output=True, text=True, timeout=REPO_NAME_TIMEOUT_SECONDS)
    except (OSError, subprocess.SubprocessError):
        finished = None

    name = finished.stdout.strip() if finished is not None and finished.returncode == 0 else ""
    return name or pathlib.Path(cwd).resolve().name


def run_retrying(argv, retry_exit_codes, attempts, backoff_seconds, timeout_seconds, sleep=time.sleep, stop_if=None,
                 **run_kwargs):
    """Run argv with captured text output, at most `attempts` times, and return the last CompletedProcess. A run is
    tried again, after sleeping backoff_seconds times the number of runs so far, when its exit code is in
    retry_exit_codes or it does not finish in timeout_seconds. Any other exit code, or a result for which `stop_if`
    returns True, is returned at once. When the last run times out, subprocess.TimeoutExpired is raised; when it exits
    with a retry code, that result is returned."""
    for attempt in range(1, attempts + 1):
        is_last = attempt == attempts
        done = _run_text_or_none_on_timeout(argv, timeout_seconds, is_last, run_kwargs)
        if done is not None and (done.returncode not in retry_exit_codes or is_last or (stop_if and stop_if(done))):
            return done
        sleep(backoff_seconds * attempt)


def _run_text_or_none_on_timeout(argv, timeout_seconds, is_last, run_kwargs):
    """One captured text run of argv: its CompletedProcess, or None on a timeout, which is raised on the last try."""
    try:
        return subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=timeout_seconds,
                              **run_kwargs)
    except subprocess.TimeoutExpired:
        if is_last:
            raise
    return None


def attempts_within(wait_seconds, backoff_seconds):
    """The most tries of a run_retrying loop whose pauses (backoff_seconds times 1, then times 2, ...) add up to no
    more than wait_seconds. Always at least 1."""
    attempts = 1
    waited = 0
    while waited + backoff_seconds * attempts <= wait_seconds:
        waited += backoff_seconds * attempts
        attempts += 1
    return attempts


# A ledger read whose cache is behind exits 75 at once and starts a worker that catches up. Every caller waits up to
# wait_seconds of pauses between tries (LEDGER_WAIT_SECONDS by default; each try may also run up to
# LEDGER_CALL_TIMEOUT_SECONDS), then reports the read as not done; the ledger never blocks the work.
LEDGER_BUSY_EXIT = 75
LEDGER_NO_CACHE_META = "no cache_meta"
LEDGER_WAIT_SECONDS = 90
LEDGER_BACKOFF_SECONDS = 3
LEDGER_CALL_TIMEOUT_SECONDS = 60
# These two exist so a test need not wait.
LEDGER_BACKOFF_ENV = "LEDGER_READ_BACKOFF_SECONDS"
LEDGER_CALL_TIMEOUT_ENV = "LEDGER_READ_CALL_TIMEOUT_SECONDS"


class LedgerUnreadError(Exception):
    """A ledger read gave no answer. Callers carry on without it and say what was not read."""


class LedgerNotInstalledError(LedgerUnreadError):
    """No `ledger` program is on PATH or in the cargo bin folder."""


class LedgerBusyError(LedgerUnreadError):
    """A ledger read found the cache still behind (exit 75) or timed out on its last try. The message names the
    command, the seconds of pauses and the ledger's own last stderr line."""


def ledger_failure_reason(done):
    """The last stderr line of a finished ledger call, or `exited <code>` when it wrote none."""
    stderr_lines = done.stderr.strip().splitlines()
    return stderr_lines[-1] if stderr_lines else f"exited {done.returncode}"


def ledger_bin():
    """The path of the `ledger` program: the first on PATH, else the one `cargo install` puts in
    ${CARGO_HOME:-~/.cargo}/bin. None when neither exists. A hook or a Bash tool call can run without the login
    shell's PATH, so the cargo folder is checked by its path. Same lookup as ledger_bin in lib/_ledger.sh."""
    on_path = shutil.which("ledger")
    if on_path:
        return on_path

    cargo_home = os.environ.get("CARGO_HOME")
    if not cargo_home:
        home = os.environ.get("HOME")
        if not home:
            return None
        cargo_home = os.path.join(home, ".cargo")
    cargo_ledger = os.path.join(cargo_home, "bin", "ledger")
    if os.path.isfile(cargo_ledger) and os.access(cargo_ledger, os.X_OK):
        return cargo_ledger
    return None


def missing_ledger_warning():
    """The line a report shows the user when telemetry is on and no ledger is found: the run's rows went to the
    fallback jsonl files, which the ledger's readers never see. None otherwise."""
    if not telemetry_switch_on() or ledger_bin():
        return None
    return ("No ledger found on PATH or in the cargo bin folder ($CARGO_HOME/bin, default ~/.cargo/bin): this run's "
            "review rows went to the jsonl files under ~/.claude, where the ledger's readers do not see them. "
            "Install the ledger or put its folder on PATH.")


def read_ledger(args, wait_seconds=LEDGER_WAIT_SECONDS):
    """Run `ledger <args>` and return its CompletedProcess for any exit but 75. Exit 75 and a call that does not
    finish in time are tried again, with pauses totalling wait_seconds (each try may also run up to
    LEDGER_CALL_TIMEOUT_SECONDS); 0 means one try. Then LedgerBusyError is raised. Raises
    LedgerNotInstalledError when ledger_bin finds no ledger."""
    ledger = ledger_bin()
    if ledger is None:
        raise LedgerNotInstalledError("ledger not installed")

    backoff = float(os.environ.get(LEDGER_BACKOFF_ENV, LEDGER_BACKOFF_SECONDS))
    timeout = float(os.environ.get(LEDGER_CALL_TIMEOUT_ENV, LEDGER_CALL_TIMEOUT_SECONDS))
    attempts = attempts_within(wait_seconds, LEDGER_BACKOFF_SECONDS)
    waited = round(backoff * attempts * (attempts - 1) / 2)
    command = " ".join(["ledger", *args])
    try:
        done = run_retrying([ledger, *args], (LEDGER_BUSY_EXIT,), attempts, backoff, timeout,
                            stop_if=lambda result: LEDGER_NO_CACHE_META in (result.stderr or ""))
    except subprocess.TimeoutExpired:
        raise LedgerBusyError(f"{command}: no answer within {timeout:g} s per try ({waited} s of pauses)") from None
    if done.returncode != LEDGER_BUSY_EXIT:
        return done

    if LEDGER_NO_CACHE_META in (done.stderr or ""):
        waited = 0
    raise LedgerBusyError(f"{command}: {ledger_failure_reason(done)} ({waited} s of pauses)")


def last_change_ns(path):
    """Later of mtime and ctime in nanoseconds: a file moved in after another file was written keeps its old
    mtime but gets a new ctime. path is a pathlib.Path."""
    file_stat = path.stat()
    return max(file_stat.st_mtime_ns, file_stat.st_ctime_ns)


def joined_distinct(values, separator=" - "):
    """The non-empty values joined by separator, each distinct value once, in order."""
    kept = []
    for value in values:
        if value and value not in kept:
            kept.append(value)
    return separator.join(kept)


def ask_text(item):
    # The shared reader copies a finding into the question (and the reverse) when only one is given: show it once.
    return joined_distinct([str(item.get("finding") or ""), str(item.get("question") or "")])


def hanging_indent_lines(lead, text, indent="   "):
    """The lines of text (any value, printed as text), the first behind lead and each later one behind indent. No
    lines for empty text."""
    text_lines = str(text).splitlines()
    if not text_lines:
        return []
    return [lead + text_lines[0], *(indent + line for line in text_lines[1:])]


def visible_text(line, in_comment):
    """Return (line without HTML comment text, still inside an unclosed comment). A `<!--` inside an
    inline code span opens nothing."""
    text = ""
    rest = line
    while rest:
        if in_comment and "-->" not in rest:
            return text, True
        if in_comment:
            rest = rest[rest.find("-->") + 3:]
            in_comment = False
            continue
        match = INLINE_CODE_OR_COMMENT_OPEN.search(rest)
        if match is None:
            text += rest
            break
        if match.group(0) == "<!--":
            text += rest[:match.start()]
            in_comment = True
        else:
            text += rest[:match.end()]
        rest = rest[match.end():]
    return text, in_comment


def is_blocker(item):
    """True for a mapping whose `blocker` field reads true or yes."""
    return isinstance(item, dict) and str(item.get("blocker", "")).strip().lower() in ("true", "yes")




CAP_MARK = "..."


def capped_text(text, cap):
    """The text, or its first `cap` characters followed by CAP_MARK when it is longer."""
    if len(text) <= cap:
        return text
    return text[:cap] + CAP_MARK


def first_lines_holding(text, needles):
    """`{needle: first 1-based line of text that holds it}`; a needle the text does not hold is left out."""
    first_lines = {}
    for needle in needles:
        position = text.find(needle)
        if position < 0:
            continue
        first_lines[needle] = text.count("\n", 0, position) + 1
    return first_lines


def write_command_outputs(output_file, command_outputs):
    """Write each (command, outcome, output) to the file as `$ <command>`, the outcome line and the whole output, one
    section per command, making the file's folder."""
    sections = [f"$ {command}\n{outcome}\n{output}" for command, outcome, output in command_outputs]
    output_file.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomically(output_file, "\n\n".join(sections))


# What stands before and after a repo-relative path that a finding or note holds as a whole token: no longer path
# around it (`pkg/app.py`, `app.py/x`, `app.pyc`), but a sentence's closing dot may follow (`edit app.py.`).
# Path characters include `$`, `+` and `@` on both sides.
PATH_TOKEN_START = rf"(?<![{PATH_CHARS}/])"
PATH_TOKEN_END = rf"(?![{PATH_NAME_CHARS}/]|\.\w)"


def names_path(path, text, as_token=False):
    """True when `text` holds `path` as a whole path: not the start or the middle of a longer name (`/x/app-v2`).
    With `as_token`, the boundaries are PATH_TOKEN_START and PATH_TOKEN_END, for a repo-relative path in prose."""
    if as_token:
        return re.search(f"{PATH_TOKEN_START}{re.escape(path)}{PATH_TOKEN_END}", text) is not None
    return re.search(rf"(?<![{PATH_CHARS}]){re.escape(path)}(?![{PATH_CHARS}])", text) is not None


CURRENT_FOLDER_PREFIX = re.compile(rf"{PATH_TOKEN_START}\./")


def texts_relative_to(finding_texts, root):
    """The finding texts with each `root/` prefix and each leading `./` cut out, so a path under `root` or written
    `./lib/x.py` reads as its repo-relative path."""
    root_prefix = f"{root}/"
    return [CURRENT_FOLDER_PREFIX.sub("", text.replace(root_prefix, "")) for text in finding_texts]


def texts_name_path(finding_texts, path, root):
    """Whether one of the finding texts holds `path` as a whole token. A path under `root` counts as `path`."""
    relative_texts = texts_relative_to(finding_texts, root)
    return any(names_path(path, text, as_token=True) for text in relative_texts)


def path_has_tail(path, tail):
    """True when `path` is `tail` or ends with `/` and `tail`."""
    return bool(tail) and (path == tail or path.endswith(f"/{tail}"))


def path_in_repo(path, repo):
    """`path` relative to `repo` when it is absolute and sits under it, else unchanged."""
    if not path or not pathlib.PurePath(path).is_absolute():
        return path
    try:
        return pathlib.PurePath(path).relative_to(repo).as_posix()
    except ValueError:
        return path


def matching_repo_path(path, targets, repo):
    """The path in `targets` that `path` names (exact when `path` is a file in `repo`, else the sole tail match),
    None when none matches."""
    rel = path_in_repo(path, repo)
    if bool(rel) and (pathlib.Path(repo) / rel).is_file():
        return rel if rel in targets else None
    matches = [target for target in sorted(targets) if path_has_tail(target, rel)]
    return matches[0] if len(matches) == 1 else None


def texts_name_path_by_suffix(finding_texts, path, root, known_paths):
    """Whether one of the finding texts holds a proper trailing part of `path` (`x.py` for `lib/x.py`) that has a `/` or
    a `.` in it, as a whole token, and `path` is the only one of `known_paths` that ends with that part. A part that
    two known paths end with names neither."""
    parts = path.split("/")
    for start in range(1, len(parts)):
        suffix = "/".join(parts[start:])
        if "/" not in suffix and "." not in suffix:
            continue
        if not texts_name_path(finding_texts, suffix, root):
            continue
        owners = [known for known in known_paths if path_has_tail(known, suffix)]
        if owners == [path]:
            return True
    return False


def texts_name_repo_file(finding_texts, path, root, known_paths):
    """Whether the finding texts name `path`: in full, with a `./` prefix, or by a trailing part of it that no other of
    `known_paths` ends with."""
    if texts_name_path(finding_texts, path, root):
        return True
    return texts_name_path_by_suffix(finding_texts, path, root, known_paths)


def pop_option(arguments, flag):
    """(the arguments without the first `flag` and its value, that value). The value is None when `flag` is not
    given and "" when `flag` is the last word."""
    arguments = list(arguments)
    if flag not in arguments:
        return arguments, None
    position = arguments.index(flag)
    value = arguments[position + 1] if position + 1 < len(arguments) else ""
    return arguments[:position] + arguments[position + 2:], value


def leading_env_assignments(command_lines):
    """The `NAME=value` words that the command lines start with, as written (quotes kept), one per variable name: the
    first line to set a name decides its value. Order is first seen. A line that is only an assignment, with no command
    after it, sets nothing."""
    assignments = {}
    for line in command_lines:
        leading = ENV_ASSIGNMENTS.match(str(line).lstrip())
        if leading is None:
            continue
        for assignment_match in ENV_ASSIGNMENT.finditer(leading.group(0)):
            assignments.setdefault(assignment_match.group(1), assignment_match.group(0))
    return list(assignments.values())


def without_leading_env_assignments(command):
    """The command with the NAME=value words it starts with taken off, whatever their values; the command itself when
    it starts with none."""
    stripped = command.strip()
    leading = ENV_PREFIX.match(stripped)
    return stripped[leading.end():] if leading else stripped


def first_command_word(command):
    """The first word of a command after any leading NAME=value assignments, or "" for an empty command."""
    words = without_leading_env_assignments(command).split()
    return words[0] if words else ""


def backticked_spans(line):
    """The text of each `backticked` span of a line, in order."""
    return BACKTICKED.findall(line)


def without_backticked_spans(line):
    """The line with every backticked span taken out."""
    return BACKTICKED.sub("", line)




SUBAGENT_META_SUFFIX = ".meta.json"




def subagent_meta_name(agent_id):
    """The file name Claude Code gives the meta file of the subagent `agent_id`. Pass "*" for a glob pattern."""
    return f"{SUBAGENT_NAME_PREFIX}{agent_id}{SUBAGENT_META_SUFFIX}"


def subagent_id_from_meta_name(file_name):
    """The agent id in the meta file name `subagent_meta_name` makes."""
    return file_name.removeprefix(SUBAGENT_NAME_PREFIX).removesuffix(SUBAGENT_META_SUFFIX)


def subagent_id_from_transcript_name(file_name):
    """The agent id in the transcript file name `subagent_transcript_name` makes."""
    return file_name.removeprefix(SUBAGENT_NAME_PREFIX).removesuffix(".jsonl")


def sibling_transcript_path(agent_transcript, agent_id):
    """Where the transcript of the subagent `agent_id` sits beside `agent_transcript`, in the same folder."""
    return os.path.join(os.path.dirname(agent_transcript), subagent_transcript_name(agent_id))









__all__ = [
    "APPROXIMATE_LINE_PART",
    "BACKTICKED",
    "BARE_PATH",
    "BLOCKER_TAG_PATTERN",
    "CODERS",
    "COMMAND_NOT_FOUND_EXIT_CODE",
    "COMMAND_WORD_AHEAD",
    "CONVERSATION_RECORD_TYPES",
    "DOT_SLASH_PATH",
    "ENV_ASSIGNMENT",
    "ENV_ASSIGNMENTS",
    "ENV_ASSIGNMENT_NAME",
    "ENV_NAME",
    "ENV_PREFIX",
    "ENV_PREFIX_VALUE",
    "ENV_VALUE",
    "FENCE_OPEN",
    "FILE_NAME",
    "FINDING_QUOTED_SPAN",
    "FIRST_ABSOLUTE_PATH",
    "FRONTMATTER",
    "FRONTMATTER_LIST_ITEM",
    "HAND_BACK_GATE_MARKER",
    "INLINE_CODE_OR_COMMENT_OPEN",
    "JSON_TYPE_NAMES",
    "LOCATION_ALONE",
    "LOOSE_LINE_PART",
    "MARKDOWN_HEADING",
    "PATH_CHARS",
    "PATH_GOES_ON_AFTER_SPACE",
    "PATH_LINE",
    "PATH_NAME_CHARS",
    "PATH_TEXT",
    "REPO_NAME_SCRIPT",
    "REPO_NAME_TIMEOUT_SECONDS",
    "REVIEWERS",
    "SKILL_BASE_MARKER",
    "STDIN_READY_TIMEOUT_SECONDS",
    "SUBAGENT_NAME_PREFIX",
    "TIMEOUT_EXIT_CODE",
    "TRANSCRIPT_TAIL_BYTES",
    "TRANSCRIPT_UNREADABLE",
    "UNHOMED_PATH_LINE",
    "URL_TOKEN",
    "GitCallError",
    "IndexEntry",
    "ItemNumberError",
    "MainCheckout",
    "ProcessResult",
    "TextLocation",
    "_block_list_items",
    "_closes_fence",
    "_fence_opener",
    "_fenced_blocks",
    "_first_pointer",
    "_frontmatter_key_line",
    "_has_git_entry_above",
    "_inside_a_span",
    "_is_bare_repo",
    "_is_pointer",
    "_load_json_file",
    "_path_candidates",
    "_quoting_spans",
    "_transcript_tail",
    "agent_evals_dir",
    "agent_transcript_path",
    "append_jsonl",
    "bash_commands",
    "blob_at_commit",
    "block_input",
    "can_append",
    "canonical_json",
    "closed_fence_indexes",
    "commit_parents",
    "commits_since",
    "committed_text",
    "configured_value",
    "content_changed_since",
    "diff_paths",
    "directory_relative_to",
    "drop_numbered",
    "ends_on_api_error",
    "environment_from_assignments",
    "fenced_line_indexes",
    "first_absolute_path",
    "first_location",
    "first_nonempty_line",
    "first_number",
    "first_unquoted_match",
    "frontmatter_line_number",
    "frontmatter_skills",
    "frontmatter_value",
    "git_output",
    "head_commit",
    "head_commit_or_unborn",
    "head_commit_time",
    "heading_section_indexes",
    "help_requested",
    "index_entries",
    "index_entry",
    "inside_git_work_tree",
    "is_ancestor",
    "is_api_error_record",
    "is_executable_file_inside",
    "is_git_ignored",
    "is_int",
    "is_nonblank_string_list",
    "is_string_list",
    "items_missing_by_key",
    "json_object_problem",
    "json_string_list",
    "json_type_name",
    "largest_entries",
    "last_api_error",
    "last_nonblank_line",
    "last_per_name",
    "last_transcript_record",
    "line_suffix",
    "locations_named",
    "main_checkout_dir",
    "makes_own_calls",
    "matches_head",
    "move_aside",
    "names_a_file",
    "nearest_existing_folder",
    "nearest_file_upward",
    "next_numbered_dir",
    "normalize_path",
    "numbered_items",
    "one_line",
    "or_list",
    "paths_named",
    "piped_stdin_text",
    "positive_int",
    "preloaded_skills_prompt",
    "process_stderr_text",
    "read_collapsed_text",
    "read_json_object",
    "read_jsonl",
    "read_session_state",
    "record_blocks",
    "record_tool_calls",
    "repo_file_paths",
    "repo_name_from_url",
    "repo_relative",
    "restore_blob",
    "restore_index_entries",
    "restore_index_entry",
    "rounded_percent",
    "run_git",
    "run_process",
    "session_state_path",
    "sortable_unique_id",
    "split_location",
    "split_new",
    "state_file_path",
    "subagent_transcript_name",
    "subagent_transcript_path",
    "telemetry_switch_on",
    "text_similarity",
    "tool_use_calls",
    "top_level_sections",
    "tracks_path",
    "transcript_record",
    "transcript_tail_lines",
    "unfenced_text",
    "untracked_paths",
    "wait_for",
    "without_paths",
    "work_tree_blob",
    "write_session_state",
    "write_text_atomically",
    "xdg_state_home",
]

import facade_module
import script_core
import script_state_io

facade_module.install_facade(globals(), (script_core, script_state_io))
