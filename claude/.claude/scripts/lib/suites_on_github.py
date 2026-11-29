"""suites_on_github.py: owns the user-level setting that moves the full suite to CI, and whether a command is a whole
suite. The setting is a root-owned file; this module only reads it. Fails closed: any doubt about the file reads as
off. Standard library, `check_scope` and `memory_cap_scope`."""
import os
import re
import stat
import sys
from typing import NamedTuple

import check_scope
import memory_cap_scope

# Any non-empty value forces the setting off before the file is read. No value turns it on.
SUITES_ON_GITHUB_OFF = "SUITES_ON_GITHUB_OFF"
ON_WORD = "on"
GROUP_OR_WORLD_WRITE = stat.S_IWGRP | stat.S_IWOTH
BRANCH_LINE = re.compile(r"\S+")


class Source(NamedTuple):
    path: str
    uid: int
    top: str


class Setting(NamedTuple):
    on: bool
    never_exempt: tuple


DEFAULT_SOURCE = Source("/etc/claude-toolkit/suites-on-github", 0, "/")
OFF = Setting(False, ())


def refusal(source, why):
    """Name the refused file on stderr and answer off."""
    sys.stderr.write(f"[suites-on-github] {source.path} read as off: {why}\n")
    return OFF


def unsafe_reason(source):
    """Why the file or one of its parent folders up to the top cannot be trusted, '' when none, None when the file is
    absent."""
    path = os.path.abspath(source.path)
    top = os.path.abspath(source.top)
    if path != top and not path.startswith(top.rstrip(os.sep) + os.sep):
        return f"the top folder {top} does not hold it"
    current = path
    while True:
        try:
            info = os.lstat(current)
        except FileNotFoundError:
            return None if current == path else f"{current} is missing"
        except OSError as error:
            return f"{current} cannot be read ({error})"
        if stat.S_ISLNK(info.st_mode):
            return f"{current} is a symbolic link"
        if info.st_uid != source.uid:
            return f"{current} is not owned by uid {source.uid}"
        if info.st_mode & GROUP_OR_WORLD_WRITE:
            return f"{current} is writable by group or world"
        if current == top:
            break
        current = os.path.dirname(current)
    return ""


def parse_lines(text):
    """The Setting a file's text gives; OFF for any other shape."""
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()
    if not lines or lines[0] != ON_WORD:
        return OFF
    branches = lines[1:]
    if not all(BRANCH_LINE.fullmatch(line) for line in branches):
        return OFF
    return Setting(True, tuple(line.lower() for line in branches))


def read_setting(source=DEFAULT_SOURCE):
    """The setting the file names. OFF when SUITES_ON_GITHUB_OFF is non-empty, the file is absent, is no plain file
    owned by the source's uid, or holds anything but `on` and branch names."""
    if os.environ.get(SUITES_ON_GITHUB_OFF):
        return OFF
    reason = unsafe_reason(source)
    if reason is None:
        return OFF
    if reason:
        return refusal(source, reason)
    try:
        with open(source.path, "rb") as setting_file:
            raw = setting_file.read()
        return parse_lines(raw.decode("utf-8"))
    except (OSError, UnicodeDecodeError) as error:
        return refusal(source, f"unreadable ({error})")


def runs_whole_suite(command, cwd):
    """True when the command runs a full suite: a test command that is not targeted, or `bash tests/run.sh`."""
    if not command:
        return False
    if memory_cap_scope.foreground_full_suite(command):
        return True
    if not check_scope.runs_tests(command):
        return False
    return check_scope.command_check_scope(command, cwd) != "targeted"


def skips_check(setting, in_ci, command, cwd):
    """True when the setting leaves the check out. A repo whose suite runs in CI (`in_ci`) keeps its local check,
    unless that command is itself a full suite."""
    if not setting.on:
        return False
    if not in_ci:
        return True
    return runs_whole_suite(command, cwd)
