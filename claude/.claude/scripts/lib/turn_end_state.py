"""The facts about a session at the end of a turn, read once per Stop from the transcript path alone.

Fails open: nothing is read at construction, and a fact that cannot be read raises OSError when a check asks for it,
so each check decides what an unreadable transcript means. Needs no environment variable and no harness global; the
agent-evals idle check imports it."""
import functools

import script_utils

TAIL_BYTES = 8 << 20  # covers the largest measured distance from a notice to the next Stop (4.06 MB)


class TurnEndState:
    def __init__(self, transcript_path):
        self.transcript_path = transcript_path

    @functools.cached_property
    def tail_lines(self):
        """The last TAIL_BYTES of the transcript as lines; [] for an empty path. Raises OSError when unreadable."""
        if not self.transcript_path:
            return []
        return script_utils.transcript_tail_lines(self.transcript_path, TAIL_BYTES)


def read_state(transcript_path):
    return TurnEndState(transcript_path)
