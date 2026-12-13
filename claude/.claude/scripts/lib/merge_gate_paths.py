"""merge_gate_paths.py: which diffs go to the user instead of landing on master. Owner of the protected set (the
landing scripts including merge_gate.py and push_branch.py, settings.json itself, the PreToolUse hooks that
settings.json registers, every file under the git hook and CI workflow folders, new ones included, and the files
they name, read from a committed revision) and of the rule-prose pattern. Every other path lands."""

import json
import re

import owner_lines
import script_utils

SCRIPTS_RELATIVE = "claude/.claude/scripts"
SETTINGS_FILE = "claude/.claude/settings.json"
HOOK_SCRIPT_PATTERN = re.compile(r"~/\.claude/scripts/([\w./-]+)")
REPO_PATH_PATTERN = re.compile(r"[\w./-]+")
LANDING_SCRIPTS = (
    f"{SCRIPTS_RELATIVE}/tools/merge_gate.py",
    f"{SCRIPTS_RELATIVE}/tools/merge_gate_revert.py",
    f"{SCRIPTS_RELATIVE}/tools/land_lane.py",
    f"{SCRIPTS_RELATIVE}/tools/push_branch.py",
    f"{SCRIPTS_RELATIVE}/lib/land_lane_calls.py",
    f"{SCRIPTS_RELATIVE}/tools/rule-anchors.sh",
    f"{SCRIPTS_RELATIVE}/tools/repo-name",
)
CI_FOLDERS = (".githooks/", ".github/workflows/")
REASON_LANDING = "landing script"
REASON_GATE = "registered PreToolUse hook"
REASON_HOOK_REGISTRY = "hook registry"
REASON_CI = "git hook or CI file"
REASON_SCRIPTS_MD = "scripts CLAUDE.md edit beyond owner lines"
RULE_PROSE_PATTERN = r"(?s)^claude/\.claude/(?:(?:agents|skills|rules)/.+|[^/]+)\.md\Z"
MODIFIED = "M"


class MergeGatePathsError(Exception):
    """The protected paths could not be determined from the committed revision."""


def revision_text(repo, revision, path):
    """The text of `path` as committed at `revision`; a work-tree edit grants nothing."""
    name = f"{revision}:{path}"
    text = script_utils.git_output(repo, "show", name)
    if text is None:
        raise MergeGatePathsError(f"{name}: cannot read the file (absent at that revision, or git failed)")
    return text


def registered_hook_scripts(settings_text):
    """The repo-relative scripts that the PreToolUse commands of settings.json run."""
    try:
        settings = json.loads(settings_text)
        groups = settings["hooks"]["PreToolUse"]
        commands = [hook["command"] for group in groups for hook in group["hooks"]]
    except (ValueError, KeyError, TypeError) as error:
        raise MergeGatePathsError(f"{SETTINGS_FILE}: no readable hooks.PreToolUse command list ({error!r})") from error
    scripts = set()
    for command in commands:
        for relative in HOOK_SCRIPT_PATTERN.findall(command):
            scripts.add(f"{SCRIPTS_RELATIVE}/{relative}")
    return scripts


def tracked_path_in_token(token, tracked):
    """The tracked path that `token` is or ends with after a prefix such as `hooks_dir/../` or `../`, or None."""
    parts = token.split("/")
    for start in range(len(parts)):
        candidate = "/".join(parts[start:])
        if candidate in tracked:
            return candidate
    return None


def ci_files_and_targets(repo, revision, tracked):
    """The git hook and workflow files, and every tracked file their text names."""
    found = set()
    for path in sorted(tracked):
        if not path.startswith(CI_FOLDERS):
            continue
        found.add(path)
        text = revision_text(repo, revision, path)
        for token in REPO_PATH_PATTERN.findall(text):
            named = tracked_path_in_token(token, tracked)
            if named is not None:
                found.add(named)
    return found


def protected_paths(repo, revision, *, require_settings=True):
    """{path: reason} of the paths that go to the user, read at `revision`."""
    listed = script_utils.git_output(repo, "ls-tree", "-r", "--name-only", revision)
    if listed is None:
        raise MergeGatePathsError(f"{revision}: cannot list the committed files")
    tracked = set(listed.splitlines())
    protected = dict.fromkeys(ci_files_and_targets(repo, revision, tracked), REASON_CI)
    protected[SETTINGS_FILE] = REASON_HOOK_REGISTRY
    if require_settings or SETTINGS_FILE in tracked:
        settings_text = revision_text(repo, revision, SETTINGS_FILE)
        for path in registered_hook_scripts(settings_text):
            protected[path] = REASON_GATE
    for path in LANDING_SCRIPTS:
        protected[path] = REASON_LANDING
    return protected


def scripts_md_reason(entry, blob_text):
    """The reason a change of the scripts CLAUDE.md goes to the user, or None when it only adds or updates owner
    lines."""
    if entry.status == MODIFIED:
        before = blob_text(entry.old_sha)
        after = blob_text(entry.new_sha)
        if before is not None and after is not None and owner_lines.owner_lines_only(before, after):
            return None
    return REASON_SCRIPTS_MD


def entry_exclusions(entry, protected, blob_text):
    """(path, reason) for the first path of the raw entry that goes to the user, as a list of at most one."""
    for path in entry.paths:
        reason = protected.get(path)
        if reason is None and path.startswith(CI_FOLDERS):
            reason = REASON_CI
        if path == owner_lines.SCRIPTS_CLAUDE_MD:
            reason = scripts_md_reason(entry, blob_text)
        if reason is not None:
            return [(path, reason)]
    return []


def excluded_entries(raw_entries, protected, blob_text):
    """The sorted (path, reason) of each raw diff entry whose old or new path is protected. `blob_text(sha)` gives a
    blob's text, or None for the null sha."""
    found = set()
    for entry in raw_entries:
        found.update(entry_exclusions(entry, protected, blob_text))
    return sorted(found)


def rule_prose_paths(paths):
    """The sorted paths that are rule or prompt prose."""
    return sorted(path for path in paths if re.search(RULE_PROSE_PATTERN, path))
