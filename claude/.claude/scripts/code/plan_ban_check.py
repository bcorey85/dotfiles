"""The ban check of a plan: each `! rg ...` item of Automated Verification in an open, non-closing phase that is not
marked N/A or none runs on a copy of the plan's base tree, and a hit in a file no phase's File entries name fails
the plan.

Only a literal `! rg` item is run, by argument list with no shell, and only when it is one simple command whose
options are on an allowlist and whose paths stay inside the tree. Any other `! rg` command is printed as not run and
never fails the plan. Fail-open: a tree or copy that cannot be read gives one not-read line and keeps the failures
already found; an item `rg` cannot run gives one not-run line and no failure."""
import contextlib
import os
import pathlib
import posixpath
import re
import sys
import tempfile
from typing import NamedTuple

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(SCRIPTS_DIR / "lib"), str(SCRIPTS_DIR / "code")]
import git_raw_diff
import git_tree_files
import path_summary
import plan_file_entries
import plan_format
import rg_arguments
import script_utils
import shell_statements
from git_tree_files import GitTreeError
from plan_base import CheckRows, base_not_read
from shell_command import split_command_steps
from shell_command_words import plain_simple_command
from shell_quoting import escapes_expansion_in_double_quotes, unquoted_matches

BAN_ITEM = re.compile(r"^!\s+rg\s")
# An unquoted parenthesis, which no shell accepts in one plain command, or an unquoted `}` that ends a word: zsh rejects
# an unmatched one, and a matched one (`x{2}`) is left out with it, the safe side.
UNQUOTED_GROUPING = re.compile(r"[()]|\}(?!\S)")
RG_TIMEOUT_SECONDS = 10
MAX_NAMED_FILES = 5
# Options a ban may carry: none of them runs a program, reads a file outside the tree or changes what a result line
# means.
ALLOWED_OPTIONS = frozenset([
    "-q", "--quiet", "-n", "--line-number", "-N", "--no-line-number",
    "-i", "--ignore-case", "-s", "--case-sensitive", "-S", "--smart-case",
    "-w", "--word-regexp", "-x", "--line-regexp", "-F", "--fixed-strings",
    "-U", "--multiline", "--multiline-dotall", "-P", "--pcre2",
    "-l", "--files-with-matches", "-c", "--count", "-o", "--only-matching",
    "-H", "--with-filename", "-I", "--no-filename", "--no-heading",
    "--hidden", "-.", "-e", "--regexp", "-g", "--glob", "--iglob",
    "-t", "--type", "-T", "--type-not",
])
QUIET_OPTIONS = ("-q", "--quiet")
NOT_ONE_COMMAND = "a shell operator, redirection or expansion"
NO_PATTERN = "no pattern"
NUL_IN_WORD = "a word holds a NUL character"
EMPTY_PATH = "a path is empty"
COPY_NOT_MADE = "copy of the base tree"
OUTSIDE_TREE = "path `{path}` is absolute, leaves the tree or names a symlink"


class NotRunError(Exception):
    """A ban item that is printed as not run, with the reason."""


class CopyNotMadeError(Exception):
    """The copy of the base tree could not be made or filled; the cause is the message."""


class BanItem(NamedTuple):
    line: int       # 1-based line of the item in the plan
    command: str    # the command without the `!`, comments cut


class RgCall(NamedTuple):
    options: list   # (name, value or None), without -q
    pattern: object  # the positional pattern, or None when -e gives it
    paths: list


def ban_items(plan_lines, plan, plan_path):
    """The BanItem of each literal `! rg` Automated Verification item of an open, non-closing phase that is not
    marked N/A or none, in file order."""
    items = []
    for entry in plan["entries"]:
        section = plan["sections"].get(entry["number"])
        if not entry["open"] or entry["closing"] or section is None:
            continue
        section_lines = plan_lines[section["start"]:section["end"]]
        for index, line in plan_format.automated_verification_rows(section_lines, plan_path, section["start"] + 1):
            if plan_format.NO_AUTOMATED_CHECK.match(line):
                continue
            command = ban_command(line)
            if command is not None:
                items.append(BanItem(section["start"] + index + 1, command))
    return items


def ban_command(line):
    """The command of the first backticked span of the item that starts `! rg `, or None."""
    for span in script_utils.backticked_spans(line):
        if BAN_ITEM.match(span):
            return shell_statements.shell_code(span[1:]).strip()
    return None


def simple_rg_words(command):
    """The resolved words of the one simple command the text is, with no redirection and no expansion.
    Raises NotRunError."""
    try:
        steps = split_command_steps(command)
        plain = plain_simple_command(command)
    except ValueError as error:
        raise NotRunError(NOT_ONE_COMMAND) from error
    if len(steps) != 1 or plain is None:
        raise NotRunError(NOT_ONE_COMMAND)
    if unquoted_matches(UNQUOTED_GROUPING, command):
        raise NotRunError(NOT_ONE_COMMAND)
    if plain.redirections or plain.words[0] != "rg":
        raise NotRunError(NOT_ONE_COMMAND)
    if any(escapes_expansion_in_double_quotes(word) for word in plain.raw_words):
        raise NotRunError(NOT_ONE_COMMAND)
    if any("\0" in word for word in plain.words):
        raise NotRunError(NUL_IN_WORD)
    return plain.words


def is_allowed(name, value):
    """Whether the option is on the allowlist, and carries a value only when it takes one."""
    if name not in ALLOWED_OPTIONS:
        return False
    if value is None:
        return True
    return rg_arguments.takes_value(name)


def read_rg_call(words):
    """The RgCall of the words of an `rg` command. Raises NotRunError for an option off the allowlist, a missing value
    or no pattern."""
    walked = rg_arguments.walk(words[1:])
    for name, value in walked.options:
        if not is_allowed(name, value):
            raise NotRunError(f"option `{name}` is not on the allowlist")
    if walked.dangling:
        raise NotRunError("an option lacks its value")

    options = [(name, value) for name, value in walked.options if name not in QUIET_OPTIONS]
    if any(rg_arguments.gives_pattern(name) for name, _value in options):
        return RgCall(options, None, walked.positionals)
    if not walked.positionals:
        raise NotRunError(NO_PATTERN)
    return RgCall(options, walked.positionals[0], walked.positionals[1:])


def argument_list(call, paths):
    """The argv of the search: no config, the options, names only with NUL ends, the pattern, `--`, the paths."""
    argv = ["rg", "--no-config", *rg_arguments.option_arguments(call.options)]
    argv += ["--files-with-matches", "--null", "--color", "never"]
    if call.pattern is not None:
        argv += ["-e", call.pattern]
    return [*argv, "--", *paths]


def search(argv, folder):
    """The paths `rg` lists in the folder, in normal form. Raises NotRunError when `rg` cannot run, runs past its
    limit or exits with an error."""
    try:
        finished = script_utils.run_or_raise(argv, NotRunError, cwd=folder, check=True, stdin=b"", ok_codes=(0, 1),
                                             timeout=RG_TIMEOUT_SECONDS, as_bytes=True)
    except NotRunError as error:
        raise NotRunError(script_utils.first_line(error)) from error
    hits = [posixpath.normpath(os.fsdecode(name)) for name in finished.stdout.split(b"\0") if name]
    return sorted(set(hits))


class BanRun:
    """The state of one check call: the rows so far, and the base tree facts and the copy, each made on first use."""

    def __init__(self, plan_lines, plan, plan_path, base, stack):
        self.plan_lines = plan_lines
        self.plan = plan
        self.plan_path = plan_path
        self.base = base
        self.stack = stack
        self.failures = []
        self.not_read = []
        self._folder = None
        self._listed = None
        self._tree = None

    def tree(self):
        """(set of base paths and their folders, set of symlink paths), read once."""
        if self._tree is None:
            paths = set(self.base.paths())
            folders = plan_file_entries.folders_of(paths)
            symlinks = {item.path for item in self.base.files() if item.mode == git_raw_diff.SYMLINK_MODE}
            self._tree = (paths | folders | {"."}, symlinks)
        return self._tree

    def folder(self):
        if self._folder is None:
            files = self.base.files()
            try:
                temporary = self.stack.enter_context(tempfile.TemporaryDirectory())
                git_tree_files.write_copy(self.base.repo_dir, files, temporary)
            except (GitTreeError, OSError) as error:
                raise CopyNotMadeError(error) from error
            self._folder = temporary
        return self._folder

    def listed(self):
        if self._listed is None:
            sections = list(self.plan["sections"].values())
            listing = plan_file_entries.listing_of(self.plan_lines, sections)
            self._listed = plan_file_entries.listed_tree_paths(listing, self.base.paths())
        return self._listed

    def searched_paths(self, call):
        """The paths of the call that the base tree holds, in normal form. Raises NotRunError for one that leaves the
        tree."""
        words = call.paths or ["."]
        known, symlinks = self.tree()
        kept = []
        for word in words:
            if not word:
                raise NotRunError(EMPTY_PATH)
            normal = posixpath.normpath(word)
            if word.startswith(("/", "~")) or ".." in word.split("/"):
                raise NotRunError(OUTSIDE_TREE.format(path=word))
            if any(parent in symlinks for parent in [*plan_file_entries.parent_folders(normal), normal]):
                raise NotRunError(OUTSIDE_TREE.format(path=word))
            if normal in known:
                kept.append(normal)
        return kept

    def row(self, item, text):
        """`<plan>:<line>: ` and the text, with the plan's words escaped to one printable line."""
        return f"{self.plan_path}:{item.line}: {path_summary.printable_name(text)}"

    def check_item(self, item):
        try:
            call = read_rg_call(simple_rg_words(item.command))
            paths = self.searched_paths(call)
            if not paths:
                return
            hits = search(argument_list(call, paths), self.folder())
        except NotRunError as not_run:
            reason = str(not_run)
            self.not_read.append(self.row(item, f"ban not run on the base tree: `{item.command}`: {reason}"))
            return
        unlisted = [hit for hit in hits if hit not in self.listed()]
        if unlisted:
            self.failures.append(self.failure_row(item, unlisted))

    def failure_row(self, item, files):
        names = [f"`{name}`" for name in files]
        named = path_summary.named_files_text(names, MAX_NAMED_FILES)
        return self.row(item, f"`{item.command}` matches {named} in the base tree "
                              f"({self.base.short()}), and no phase's File entries name them. List each file in the "
                              "phase that removes the match, or narrow the command.")


def ban_rows(plan_lines, plan, plan_path, base):
    """The CheckRows of the plan's literal `! rg` items run on the base tree. No item means no base access. A tree or
    copy that cannot be read keeps the rows found so far and adds one not-read line."""
    items = ban_items(plan_lines, plan, plan_path)
    stack = contextlib.ExitStack()
    run = BanRun(plan_lines, plan, plan_path, base, stack)
    try:
        with stack:
            for item in items:
                run.check_item(item)
    except (CopyNotMadeError, OSError) as error:
        run.not_read.extend(base_not_read(plan_path, error, what=COPY_NOT_MADE).not_read)
    except GitTreeError as error:
        run.not_read.extend(base_not_read(plan_path, error).not_read)
    return CheckRows(run.failures, run.not_read)
