"""Read the pre-commit excludes and Ruff hook options used by the formatter."""

import pathlib
import re
import sys

import hook_input
import yaml_block_scalar

RUFF_HOOK_ID = "ruff"
RUFF_CHECK_HOOK_ID = "ruff-check"
RUFF_FORMAT_HOOK_ID = "ruff-format"
RUFF_CHECK_HOOK_IDS = (RUFF_HOOK_ID, RUFF_CHECK_HOOK_ID)
RUFF_HOOK_IDS = (*RUFF_CHECK_HOOK_IDS, RUFF_FORMAT_HOOK_ID)
PRE_COMMIT_CONFIG = ".pre-commit-config.yaml"
PRE_COMMIT_REPO_LINE = re.compile(r"^[ \t]*-[ \t]+repo:[ \t]*(.*)$")
_RUFF_HOOK_ID_ALTERNATION = "|".join(re.escape(hook_id) for hook_id in RUFF_HOOK_IDS)
PRE_COMMIT_RUFF_HOOK = re.compile(
    rf"""^[ \t]*-?[ \t]*id:[ \t]*['"]?({_RUFF_HOOK_ID_ALTERNATION})['"]?(?:[ \t]+#.*)?[ \t\r]*$"""
)
# A line that ends the entry of the ruff hook above it: a list item that starts with a key (`- name:`, `- repo:`),
# any `id:` line, or a key at column 0.
PRE_COMMIT_ENTRY_START = re.compile(r"^(?:[ \t]*-[ \t]+[\w-]+:|[ \t]*id:|[^\s#])")
PRE_COMMIT_FILES_LINE = re.compile(r"^[ \t]*(?:-[ \t]+)?files:[ \t]*(.*?)[ \t\r]*$")
# An `exclude:` line: `indent` ends at the column of the key, which the lines of a block scalar value stand right of.
PRE_COMMIT_EXCLUDE_LINE = re.compile(r"^(?P<indent>[ \t]*(?:-[ \t]+)?)exclude:[ \t]*(?P<value>.*?)[ \t\r]*$")
PRE_COMMIT_ARGS_LINE = re.compile(r"^(?P<indent>[ \t]*(?:-[ \t]+)?)args:[ \t]*(?P<value>.*?)[ \t\r]*$")
PRE_COMMIT_ARGS_ITEM = re.compile(r"^(?P<indent>[ \t]+)-[ \t]+(?P<value>.*?)[ \t\r]*$")
PRE_COMMIT_TRAILING_COMMENT = re.compile(r"[ \t]+#.*$")
QUOTE_CHARACTERS = ('"', "'")
# A `files:` value that starts with one of these (after one quote pair is stripped) is a block scalar, anchor, tag,
# flow collection or alias, or an unmatched quote, which no line match reads.
PRE_COMMIT_NON_PLAIN_FILES_STARTS = ('"', "'", "|", ">", "&", "!", "[", "{", "*", "#")


class RuffHook:
    """A ruff hook entry of a .pre-commit-config.yaml: its id, its `files:` regex (None: every file) and its
    `exclude:` regex (None: no file)."""

    def __init__(self, hook_id):
        self.hook_id = hook_id
        self.files = None
        self.exclude = None
        self.args = []

    def excludes(self, path):
        """True when this hook's `exclude:` regex matches `path`."""
        return regex_matches(self.exclude, path)

    def takes(self, path):
        """True when pre-commit hands the hook this file: `files:` matches it and `exclude:` does not."""
        if self.files is not None and not re.search(self.files, path):
            return False
        return not self.excludes(path)


class PreCommitConfig:
    """What the repo's .pre-commit-config.yaml says about ruff and about files no hook reads: its full text, its
    ruff hooks, and its top-level `exclude:` regex (None: no file)."""

    def __init__(self, text, ruff_hooks, exclude):
        self.text = text
        self.ruff_hooks = ruff_hooks
        self.exclude = exclude

    def hook_ids(self):
        return {hook.hook_id for hook in self.ruff_hooks}

    def ruff_revisions(self):
        """The revs of ruff-pre-commit entries, without a release tag's `v`. Keep opaque revs: a commit hash
        cannot be matched by version, but it is not permission to use an arbitrary release."""
        revisions = set()
        in_ruff = False
        for line in self.text.splitlines():
            repo = PRE_COMMIT_REPO_LINE.match(line)
            if repo:
                name = strip_yaml_scalar(repo[1]).rstrip("/").removesuffix(".git")
                in_ruff = name.endswith("/ruff-pre-commit")
            elif in_ruff and line.lstrip().startswith("rev:"):
                revisions.add(strip_yaml_scalar(line.partition(":")[2]).removeprefix("v"))
        return revisions

    def excludes(self, path):
        """True when the config's top-level `exclude:` regex matches `path`."""
        return regex_matches(self.exclude, path)


def regex_matches(regex, path):
    """True when `regex` (None: matches no file) finds a match in `path`."""
    return regex is not None and bool(re.search(regex, path))


def files_value(line):
    """The regex of a `files:` line (see `plain_regex`); None when the line is no `files:` line or its value is one
    the line match cannot read, which means every file."""
    match = PRE_COMMIT_FILES_LINE.match(line)
    if not match:
        return None
    return plain_regex(match.group(1))


def plain_regex(raw_value):
    """The regex of a one-line `files:` or `exclude:` value, with its trailing comment and one matching pair of
    quotes stripped; None when the value is one the line match cannot read (empty, block-scalar, anchored, tagged or
    flow) or a regex that does not compile."""
    value = PRE_COMMIT_TRAILING_COMMENT.sub("", raw_value)
    if len(value) >= 2 and value[0] == value[-1] and value[0] in QUOTE_CHARACTERS:
        quote = value[0]
        value = value[1:-1]
        # A double-quoted YAML value decodes escapes, which this line match does not do.
        if quote == '"' and "\\" in value:
            return None
        if quote == "'":
            value = value.replace("''", "'")
    if not value or value.startswith(PRE_COMMIT_NON_PLAIN_FILES_STARTS):
        return None

    return compiled_or_none(value)


def compiled_or_none(regex):
    """The regex when it compiles, else None."""
    try:
        re.compile(regex)
    except re.error:
        return None
    return regex


def exclude_value(lines, index):
    """(column of the key, regex) for the `exclude:` line at `lines[index]`: a one-line value (see `plain_regex`) or
    a block scalar (`|` or `>`), whose text is the lines after it that stand right of the key. None when the line is
    no `exclude:` line; a regex of None when the value cannot be read, which excludes no file."""
    match = PRE_COMMIT_EXCLUDE_LINE.match(lines[index])
    if not match:
        return None

    key_column = len(match.group("indent"))
    header_text = PRE_COMMIT_TRAILING_COMMENT.sub("", match.group("value"))
    header = yaml_block_scalar.BLOCK_HEADER.match(header_text)
    if not header:
        return key_column, plain_regex(match.group("value"))

    text = yaml_block_scalar.block_scalar_text(lines, index, key_column, header)
    if not text:
        return key_column, None

    # YAML keeps the last line break unless the header ends in `-`, and pre-commit matches with it in the regex.
    return key_column, compiled_or_none(text)


def note_unread_exclude(index):
    """Says on stderr that the `exclude:` value on line `index` (from 0) of the pre-commit config was not read, so
    it excludes no file."""
    print(
        f"format_files: {PRE_COMMIT_CONFIG}:{index + 1}: exclude value not read "
        "(expected a one-line regex or a | or > block)",
        file=sys.stderr,
    )


def top_level_exclude(config_text):
    """The regex of the config's top-level `exclude:` key, which no hook reads a matching file past; None when the
    config has none or it cannot be read (`note_unread_exclude` then says so)."""
    lines = config_text.splitlines()
    for index in range(len(lines)):
        found = exclude_value(lines, index)
        if found is None or found[0] != 0:
            continue
        if found[1] is None:
            note_unread_exclude(index)
        return found[1]
    return None


def strip_yaml_scalar(raw_value):
    """Strip trailing comments and one matching quote pair from a single YAML arg scalar."""
    value = PRE_COMMIT_TRAILING_COMMENT.sub("", raw_value).strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in QUOTE_CHARACTERS:
        quote = value[0]
        value = value[1:-1]
        if quote == "'":
            value = value.replace("''", "'")
    return value


def args_values(lines, index):
    """(args list, next_index) for a pre-commit `args:` line at `lines[index]` (flow `[a, b]`, multi-line flow,
    or block `- a`), or None."""
    match = PRE_COMMIT_ARGS_LINE.match(lines[index])
    if not match:
        return None
    raw_value = PRE_COMMIT_TRAILING_COMMENT.sub("", match.group("value")).strip()
    if raw_value.startswith("["):
        buf = raw_value
        next_index = index + 1
        while not buf.endswith("]") and next_index < len(lines):
            buf += " " + PRE_COMMIT_TRAILING_COMMENT.sub("", lines[next_index]).strip()
            next_index += 1
        inner = buf[1:-1].strip() if buf.endswith("]") else ""
        items = [strip_yaml_scalar(part) for part in inner.split(",")] if inner else []
        return [item for item in items if item], next_index
    if raw_value:
        return [], index + 1
    key_column = len(match.group("indent"))
    items = []
    next_index = index + 1
    while next_index < len(lines):
        item_match = PRE_COMMIT_ARGS_ITEM.match(lines[next_index])
        if not item_match or len(item_match.group("indent")) < key_column:
            break
        item = strip_yaml_scalar(item_match.group("value"))
        if item:
            items.append(item)
        next_index += 1
    return items, next_index


def parse_ruff_hooks(config_text):
    """The ruff hooks of a .pre-commit-config.yaml text. The toolkit has no YAML parser, so each line is matched on
    its own: a hook entry runs from its `id:` line to the next list item that starts with a key, the next `id:`
    line or the next key at column 0 (`PRE_COMMIT_ENTRY_START`), a `files:` line after the `id:` line is the hook's
    regex, an `exclude:` value after it (`exclude_value`) is the regex of the files the hook skips, and `args:`
    collects forwarded CLI flags."""
    hooks = []
    current = None
    lines = config_text.splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        if PRE_COMMIT_ENTRY_START.match(line):
            current = None
        id_match = PRE_COMMIT_RUFF_HOOK.match(line)
        if id_match:
            current = RuffHook(id_match.group(1))
            hooks.append(current)
            index += 1
            continue

        if current is None:
            index += 1
            continue

        parsed_args = args_values(lines, index)
        if parsed_args is not None:
            current.args.extend(parsed_args[0])
            index = parsed_args[1]
            continue

        files = files_value(line)
        if files is not None:
            current.files = files
        exclude = exclude_value(lines, index)
        if exclude is not None:
            if exclude[1] is None:
                note_unread_exclude(index)
            else:
                current.exclude = exclude[1]
        index += 1
    return hooks


def read_pre_commit_config(repo):
    """The repo's pre-commit config as a PreCommitConfig; empty when the file is missing."""
    text = hook_input.read_file_text(pathlib.Path(repo) / PRE_COMMIT_CONFIG, "replace") or ""
    return PreCommitConfig(text, parse_ruff_hooks(text), top_level_exclude(text))
