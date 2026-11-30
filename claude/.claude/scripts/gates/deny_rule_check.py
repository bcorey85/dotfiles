"""SessionStart check: name each deny rule that the tracked settings file holds and the live settings file lacks.

The tracked copy is `settings.json` of the dotfiles clone this module sits in, read from git at HEAD and at the merge
base of HEAD and `origin/master`. The live rules are the `permissions.deny` list of `settings.json` in the live
config folder, the one user settings file that applies in every project. `settings.local.json` there belongs to one
project and is not read. Read only: it prints rule strings and file paths, never another key or value of a settings
file. calibration_guard.py runs `print_report`.
"""
import json
import os
import pathlib
import sys

sys.path[:0] = [os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "lib")]
import script_utils
import session_registry

GIT_TIMEOUT_SECONDS = 2
LIVE_FILE_NAME = "settings.json"
FORM_MESSAGE = "settings text is not a JSON object whose permissions.deny is a list of strings"


class SettingsFormError(ValueError):
    """A settings text that does not have the settings form. Its text is fixed and holds nothing from the file."""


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
    if not script_utils.is_string_list(deny):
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


def live_rules(settings_file):
    """The deny rules of the live settings file, or None when it cannot be read as settings."""
    try:
        settings_text = settings_file.read_text(encoding="utf-8")
        return denied_rules(settings_text)
    except (OSError, UnicodeDecodeError, SettingsFormError):
        return None


def missing_rules_report(live_folder, clone_folder):
    """Text for Claude that names each tracked deny rule the live settings file lacks; "" when there is nothing to
    say. When the file cannot be read as settings, the check counts none of its rules: the text then says so, names
    the file, and still lists every tracked rule, without claiming the file lacks them."""
    settings_file = pathlib.Path(live_folder) / LIVE_FILE_NAME
    if not settings_file.exists():
        return ""
    tracked = tracked_rules(clone_folder)
    if not tracked:
        return ""
    live = live_rules(settings_file)
    rules_in_force = live or []
    missing = [rule for rule in tracked if rule not in rules_in_force]
    if not missing:
        return ""
    tracked_from = f"for settings.json in {clone_folder} (HEAD, or its merge base with origin/master)"
    if live is None:
        heading = (f"This check could not read {settings_file} as settings, so it counted none of its rules and "
                   f"cannot confirm that these deny rules, which git tracks {tracked_from}, are in force:")
    else:
        heading = f"Git tracks these deny rules {tracked_from}, and the live {settings_file} lacks them:"
    lines = [heading]
    lines.extend(f"  - {rule}" for rule in missing)
    lines.append("Tell the user about this. Change no settings file.")
    return "\n".join(lines) + "\n"


def print_report():
    """Print the report for this clone and the live config folder. Fails open: a failure inside the check writes
    one stderr line and never stops the session start."""
    try:
        clone_folder = pathlib.Path(os.path.realpath(__file__)).parents[2]
        live_folder = session_registry.config_dir()
        report = missing_rules_report(live_folder, clone_folder)
        sys.stdout.buffer.write(report.encode("utf-8", "replace"))
        sys.stdout.buffer.flush()
    except Exception as error:
        print(f"deny_rule_check: the check failed ({type(error).__name__})", file=sys.stderr)
