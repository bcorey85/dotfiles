"""Core git, process, and path helpers for lib/script_utils.py."""

import os
import pathlib
import re
import signal
import stat
import subprocess
import uuid
from collections import namedtuple

from script_text import (  # noqa: F401  (re-exported: callers import these from script_core)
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
    TIMEOUT_EXIT_CODE,
    TRANSCRIPT_UNREADABLE,
    ItemNumberError,
    agent_evals_dir,
    canonical_json,
    closed_fence_indexes,
    drop_numbered,
    environment_from_assignments,
    fenced_line_indexes,
    heading_section_indexes,
    help_requested,
    is_int,
    is_nonblank_string_list,
    is_string_list,
    json_string_list,
    json_type_name,
    last_per_name,
    line_suffix,
    numbered_items,
    or_list,
    piped_stdin_text,
    positive_int,
    repo_name_from_url,
    rounded_percent,
    split_new,
    text_similarity,
    top_level_sections,
    unfenced_text,
    wait_for,
)


class GitCallError(RuntimeError):
    """A git call that failed where the caller cannot go on without its answer."""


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
