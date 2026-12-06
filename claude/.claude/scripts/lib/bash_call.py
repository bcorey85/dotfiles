"""bash_call.py: the identity of the Bash call a script runs in: the enclosing shell's pid and start time (or this
process's own pid when the parent is not a shell). Two processes chained in one `bash -c "a; b"` call share an
identity, while parallel subagents and sequential Bash calls sharing a POSIX session leader do not collide. Owner of
the Bash call identity. Import it; never name a call another way. Standard library and `process_group`."""
import os
from typing import NamedTuple

import process_group

SHELL_NAMES = frozenset({"sh", "bash", "zsh", "dash", "-sh", "-bash", "-zsh", "-dash"})


class BashCall(NamedTuple):
    """The call owner's process id and its start time as `ps` prints it."""
    session: int
    started: str


def current_call():
    """The BashCall of this process. Raises ProcessQueryError when `ps` fails or the owner process is gone."""
    parent = os.getppid()
    parent_name = process_group.program_name(parent)
    owner = parent if parent_name in SHELL_NAMES else os.getpid()
    started = process_group.start_time(owner)
    if not started:
        raise process_group.ProcessQueryError(f"the call owner {owner} is gone; its start time is unknown")
    return BashCall(owner, started)
