"""bash_call.py: the identity of the Bash call a script runs in: the session leader's id and its start time. Two
processes with the same identity ran in one Bash call. Owner of the Bash call identity. Import it; never name a call
another way. Standard library and `process_group`."""
import os
from typing import NamedTuple

import process_group


class BashCall(NamedTuple):
    """The session leader's process id and its start time as `ps` prints it."""
    session: int
    started: str


def current_call():
    """The BashCall of this process. Raises ProcessQueryError when `ps` fails or the session leader is gone."""
    session = os.getsid(0)
    started = process_group.start_time(session)
    if not started:
        raise process_group.ProcessQueryError(f"the session leader {session} is gone; its start time is unknown")
    return BashCall(session, started)
