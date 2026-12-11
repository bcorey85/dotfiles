"""Questions about a running process and its process group, for any caller: a process's command line, program name,
start time and resident memory, a SIGTERM for its group, and a start outside the caller's process tree with its exit
status kept. It reads no toolkit state."""
import json
import os
import shlex
import signal
import subprocess
import sys
import time
import traceback
from typing import NamedTuple

from script_core import write_text_atomically

PS_TIMEOUT_SECONDS = 10
# How long a caller waits for a stopped group to exit: long enough for a review loop to remove its worktrees.
STOP_WAIT_SECONDS = 5
# The results of stop_group.
GROUP_GONE = "gone"
GROUP_STOPPED = "stopped"
GROUP_STILL_RUNNING = "still_running"
# The key of the JSON object start_detached's watcher writes when its command ends.
RETURNCODE_KEY = "returncode"


class ProcessQueryError(OSError):
    """`ps` could not answer: it is missing, timed out, or failed for a reason other than an unknown pid."""


class DetachedStartError(OSError):
    """start_detached's watcher died before it reported its pid."""


def pid_is_alive(owner_pid):
    """True when a process with this pid (an int or its digits) exists, even one this user may not signal."""
    try:
        pid = int(owner_pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except (ProcessLookupError, OverflowError):
        # A pid past the C int range cannot name a process.
        return False
    except PermissionError:
        return True
    return True


def group_id(pid):
    """The process group id of process pid, or None when no such process exists. Read it before signalling: a leader
    that has exited no longer names its group."""
    try:
        return os.getpgid(pid)
    except ProcessLookupError:
        return None


def group_is_alive(group):
    """True when any process of process group `group` exists, even one this user may not signal."""
    try:
        os.killpg(group, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _wait_until_not(is_alive, subject, seconds, poll_seconds):
    deadline = time.monotonic() + seconds
    while is_alive(subject):
        if time.monotonic() >= deadline:
            return False
        time.sleep(poll_seconds)
    return True


def wait_until_group_gone(group, seconds, poll_seconds=0.05):
    """True once no process of group `group` exists, polling for at most `seconds`; False while one is still alive."""
    return _wait_until_not(group_is_alive, group, seconds, poll_seconds)


def _ps_field(pid, field, wide=False):
    """The stripped `ps` output for `field` of process pid, or "" when no such process runs. Raises
    ProcessQueryError when `ps` fails."""
    ps_command = ["ps", *(["-ww"] if wide else []), "-o", f"{field}=", "-p", str(pid)]
    try:
        finished = subprocess.run(ps_command, capture_output=True, text=True, timeout=PS_TIMEOUT_SECONDS,
                                  check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ProcessQueryError(f"{shlex.join(ps_command)}: {error}") from error
    # `ps` exits 1 with no output for a pid that is gone: an answer, not a failure.
    if finished.returncode == 1 and not finished.stderr.strip():
        return ""
    if finished.returncode != 0:
        raise ProcessQueryError(
            f"{shlex.join(ps_command)} exited {finished.returncode}: {finished.stderr.strip()}")
    return finished.stdout.strip()


def command_line(pid):
    """The command line of process pid, or "" when no such process runs. Raises ProcessQueryError when `ps` fails."""
    return _ps_field(pid, "command", wide=True)


def resident_bytes(pid):
    """The resident memory of process pid in bytes, or None when no such process runs. Raises ProcessQueryError
    when `ps` fails or prints something other than a number of KB."""
    kilobytes = _ps_field(pid, "rss")
    if kilobytes == "":
        return None
    if not kilobytes.isdigit():
        raise ProcessQueryError(f"ps -o rss= -p {pid}: expected a number of KB, got {kilobytes!r}")
    return int(kilobytes) * 1024


def start_time(pid):
    """The start time of process pid as `ps` prints it, or "" when no such process runs. Raises ProcessQueryError
    when `ps` fails."""
    return _ps_field(pid, "lstart")


def program_name(pid):
    """The base name of the program process pid runs, or "" when no such process runs. Raises ProcessQueryError
    when `ps` fails."""
    return os.path.basename(_ps_field(pid, "comm"))


def terminate_group(pid):
    """Sends SIGTERM to the process group of process pid. Returns False when the process is already gone and True when
    the signal was sent. Raises OSError on any other failure, such as a missing permission."""
    try:
        group = os.getpgid(pid)
        os.killpg(group, signal.SIGTERM)
    except ProcessLookupError:
        return False
    return True


def stop_group(pid):
    """SIGTERMs the process group of process pid and waits up to STOP_WAIT_SECONDS (read at call time) for every
    process of the group to exit. Returns GROUP_GONE when no group was signalled, GROUP_STOPPED when
    the group exited, GROUP_STILL_RUNNING when one process outlived the wait. Raises OSError as terminate_group does."""
    # The leader's group id is read before the signal: a leader that exits no longer names its group.
    group = group_id(pid)
    signalled = terminate_group(pid)
    if group is None or not signalled:
        return GROUP_GONE
    if not wait_until_group_gone(group, STOP_WAIT_SECONDS):
        return GROUP_STILL_RUNNING
    return GROUP_STOPPED


class DetachedProcess(NamedTuple):
    """A command start_detached started: the pid of its watcher and the file the watcher writes its exit status to."""
    watcher_pid: int
    exit_file: str

    def has_ended(self):
        if os.path.exists(self.exit_file):
            return True
        return not pid_is_alive(self.watcher_pid)


def start_detached(argv, cwd, stdout_fd, stderr_fd, exit_file):
    """Start argv where no kill of the caller's process tree or group reaches it: a watcher, reparented to init by a
    double fork, runs it in a session of its own and writes {"returncode": <code>} to exit_file when it ends, a
    negative code naming the signal that killed it. Returns its DetachedProcess."""
    exit_file = os.fspath(exit_file)
    if os.path.exists(exit_file):
        os.unlink(exit_file)
    sys.stdout.flush()
    sys.stderr.flush()
    read_end, write_end = os.pipe()
    middle = os.fork()
    if middle == 0:
        os.close(read_end)
        _run_watcher(argv, cwd, stdout_fd, stderr_fd, exit_file, write_end)
    os.close(write_end)
    os.waitpid(middle, 0)
    with os.fdopen(read_end) as reader:
        watcher_pid = reader.read().strip()
    if not watcher_pid.isdigit():
        raise DetachedStartError(f"the watcher of {shlex.join(argv)} did not start")
    return DetachedProcess(int(watcher_pid), exit_file)


def _run_watcher(argv, cwd, stdout_fd, stderr_fd, exit_file, pid_fd):
    """The forked child of start_detached. It never returns."""
    try:
        os.setsid()
        if os.fork() > 0:
            os._exit(0)
        # The caller's stdout may be the pipe of a Bash call, which would stay open until the watcher ends.
        devnull = os.open(os.devnull, os.O_RDONLY)
        os.dup2(devnull, 0)
        os.dup2(stderr_fd, 1)
        os.dup2(stderr_fd, 2)
        os.write(pid_fd, str(os.getpid()).encode())
        os.close(pid_fd)
        child = subprocess.Popen(argv, cwd=cwd, stdin=devnull, stdout=stdout_fd, stderr=stderr_fd,
                                 start_new_session=True)
        returncode = child.wait()
        write_text_atomically(exit_file, json.dumps({RETURNCODE_KEY: returncode}) + "\n")
        os._exit(0)
    except BaseException:
        os.write(stderr_fd, traceback.format_exc().encode(errors="replace"))
        os._exit(1)


def detached_returncode(exit_file):
    """The return code start_detached's watcher wrote to exit_file, None when it wrote none."""
    try:
        with open(exit_file, encoding="utf-8") as record:
            returncode = json.load(record)[RETURNCODE_KEY]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return returncode if isinstance(returncode, int) else None


def returncode_text(returncode):
    """`exited N`, or `was killed by SIGNAME` for a negative return code."""
    if returncode >= 0:
        return f"exited {returncode}"
    try:
        name = signal.Signals(-returncode).name
    except ValueError:
        name = f"signal {-returncode}"
    return f"was killed by {name}"
