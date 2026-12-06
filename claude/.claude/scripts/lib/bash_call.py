"""bash_call.py: the identity of the Bash call a script runs in: the enclosing `-c` shell's pid and start time (or this
process's own pid when the parent is not a `-c` shell). Two processes chained in one shell `-c` call share an
identity, while parallel subagents, sequential Bash calls sharing a POSIX session leader, and interactive shells do
not collide. Owner of the Bash call identity. Import it; never name a call another way. Standard library and
`process_group`."""
import os
import shlex
from typing import NamedTuple

import process_group

SHELL_NAMES = frozenset({"sh", "bash", "zsh", "dash"})


class BashCall(NamedTuple):
    """The call owner's process id and its start time as `ps` prints it."""
    session: int
    started: str


def _is_dash_c_shell(pid):
    """True when `pid` is a non-login shell invoked with `-c`."""
    if process_group.program_name(pid) not in SHELL_NAMES:
        return False
    cmdline = process_group.command_line(pid)
    try:
        argv = shlex.split(cmdline)
    except ValueError:
        argv = cmdline.split()
    return "-c" in argv[1:]


def current_call():
    """The BashCall of this process. Raises ProcessQueryError when `ps` fails or the owner process is gone."""
    parent = os.getppid()
    owner = parent if _is_dash_c_shell(parent) else os.getpid()
    started = process_group.start_time(owner)
    if not started:
        raise process_group.ProcessQueryError(f"the call owner {owner} is gone; its start time is unknown")
    return BashCall(owner, started)
