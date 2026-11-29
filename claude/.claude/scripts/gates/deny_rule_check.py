"""SessionStart check: name each deny rule that the tracked settings file holds and the live settings files lack.

The tracked copy is `settings.json` of the dotfiles clone this module sits in, read from git at HEAD and at the merge
base of HEAD and `origin/master`. The live rules are the `permissions.deny` lists of `settings.json` and
`settings.local.json` in the live config folder, taken together. Read only: it prints rule strings and file paths,
never another key or value of a settings file. calibration_guard.py runs `print_report`.
"""
import json
import os
import pathlib
import sys
from typing import NamedTuple

sys.path[:0] = [os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "lib")]
import script_utils
import session_registry

GIT_TIMEOUT_SECONDS = 2
LIVE_FILE_NAMES = ("settings.json", "settings.local.json")
FORM_MESSAGE = "settings text is not a JSON object whose permissions.deny is a list of strings"


class SettingsFormError(ValueError):
    """A settings text that does not have the settings form. Its text is fixed and holds nothing from the file."""


class LiveRules(NamedTuple):
    rules: set
    unreadable: list


def denied_rules(settings_text):
    """The `permissions.deny` list of a settings text. An absent `permissions` or `deny` key gives []."""
    try:
        settings = json.loads(settings_text)
    except ValueError:
        raise SettingsFormError(FORM_MESSAGE) from None
    if not isinstance(settings, dict):
        raise SettingsFormError(FORM_MESSAGE)
    permissions = settings.get("permissions", {})
    if not isinstance(permissions, dict):
        raise SettingsFormError(FORM_MESSAGE)
    deny = permissions.get("deny", [])
    if not isinstance(deny, list) or not all(isinstance(rule, str) for rule in deny):
        raise SettingsFormError(FORM_MESSAGE)
    return deny


def tracked_rules(clone_folder):
    """The deny rules of the tracked `settings.json` at HEAD and at the merge base with `origin/master`, HEAD's
    first, with no repeats. A text that git does not give adds nothing."""
    merge_base = script_utils.git_output(clone_folder, "merge-base", "HEAD", "origin/master",
                                         timeout=GIT_TIMEOUT_SECONDS)
    revisions = ["HEAD"]
    if merge_base:
        revisions.append(merge_base)
    rules = []
    for revision in revisions:
        text = script_utils.git_output(clone_folder, "show", f"{revision}:./settings.json",
                                       timeout=GIT_TIMEOUT_SECONDS)
        if text is None:
            continue
        for rule in denied_rules(text):
            if rule not in rules:
                rules.append(rule)
    return rules


def live_rules(live_folder):
    """The deny rules of the live settings files, and the files that could not be read as settings."""
    rules = set()
    unreadable = []
    for file_name in LIVE_FILE_NAMES:
        file_path = pathlib.Path(live_folder) / file_name
        try:
            settings_text = file_path.read_text(encoding="utf-8")
            file_rules = denied_rules(settings_text)
            rules.update(file_rules)
        except FileNotFoundError:
            continue
        except (OSError, UnicodeDecodeError, SettingsFormError):
            unreadable.append(file_path)
    return LiveRules(rules, unreadable)


def missing_rules_report(live_folder, clone_folder):
    """Text for Claude that names each tracked deny rule the live files lack and each live file that cannot be
    read as settings; "" when there is nothing to say."""
    if not (pathlib.Path(live_folder) / "settings.json").exists():
        return ""
    tracked = tracked_rules(clone_folder)
    if not tracked:
        return ""
    live = live_rules(live_folder)
    missing = [rule for rule in tracked if rule not in live.rules]
    if not missing and not live.unreadable:
        return ""
    lines = []
    if missing:
        lines.append(f"Git tracks these deny rules for settings.json in {clone_folder} (HEAD, or its merge base with "
                     f"origin/master), and the live settings files in {live_folder} lack them:")
    lines.extend(f"  - {rule}" for rule in missing)
    lines.extend(f"Not read as settings, so it holds no rules: {file_path}" for file_path in live.unreadable)
    lines.append("Tell the user about this. Change no settings file.")
    return "\n".join(lines) + "\n"


def print_report():
    """Print the report for this clone and the live config folder. Fails open: a failure inside the check writes
    one stderr line and never stops the session start."""
    try:
        clone_folder = pathlib.Path(os.path.realpath(__file__)).parents[2]
        live_folder = session_registry.sessions_dir().parent
        report = missing_rules_report(live_folder, clone_folder)
        sys.stdout.buffer.write(report.encode("utf-8", "replace"))
        sys.stdout.buffer.flush()
    except Exception as error:
        print(f"deny_rule_check: the check failed ({type(error).__name__})", file=sys.stderr)
