"""Live processes by working directory, for herdr-worktree-prune: who is inside a worktree, and a bounded wait."""
from __future__ import annotations

import dataclasses
import os
import pathlib
import time

from worktree_git import inside, real, run

PROC_ROOT = "/proc"
LSOF_TIMEOUT_SECONDS = 60
POLL_SECONDS = 0.5


@dataclasses.dataclass
class Process:
    pid: int
    name: str
    cwd: str


def proc_is_usable():
    try:
        os.readlink(f"{PROC_ROOT}/{os.getpid()}/cwd")
    except OSError:
        return False
    return True


def process_name(pid):
    try:
        return pathlib.Path(f"{PROC_ROOT}/{pid}/comm").read_text().strip() or "?"
    except OSError:
        return "?"


def processes_from_proc():
    processes = []
    for entry in os.listdir(PROC_ROOT):
        if not entry.isdigit() or int(entry) == os.getpid():
            continue
        try:
            target = os.readlink(f"{PROC_ROOT}/{entry}/cwd")
        except OSError:
            continue  # another user's process, or one that just ended
        name = process_name(entry)
        cwd = real(target)
        processes.append(Process(int(entry), name, cwd))
    return processes


def processes_from_lsof():
    """Process working directories from `lsof -a -d cwd -F pcn`, or None when lsof does not answer."""
    asked = run(["lsof", "-a", "-d", "cwd", "-F", "pcn"], timeout=LSOF_TIMEOUT_SECONDS)
    if asked.returncode != 0 and not asked.stdout:
        return None
    processes = []
    pid = 0
    name = "?"
    for line in asked.stdout.splitlines():
        field, value = line[:1], line[1:]
        if field == "p" and value.isdigit():
            pid, name = int(value), "?"
        elif field == "c":
            name = value
        elif field == "n" and pid != os.getpid():
            cwd = real(value)
            processes.append(Process(pid, name, cwd))
    return processes


def read_processes():
    """Every live process's real working directory, or None when neither /proc nor lsof can say."""
    if proc_is_usable():
        return processes_from_proc()
    return processes_from_lsof()


def wait_for_processes_to_leave(tree_path, seconds):
    """Poll until no process has its working directory inside `tree_path`, the read gives None, or `seconds` pass.

    Kills nothing and gives no verdict: the caller judges the tree afterwards. Zero seconds reads nothing."""
    if seconds <= 0:
        return
    tree_real = real(tree_path)
    deadline = time.monotonic() + seconds
    while True:
        processes = read_processes()
        if processes is None:
            return
        if not any(inside(process.cwd, tree_real) for process in processes):
            return
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return
        time.sleep(min(POLL_SECONDS, remaining))
