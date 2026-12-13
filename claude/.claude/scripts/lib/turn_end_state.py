"""The facts about a session at the end of a turn, read once per Stop from the transcript path alone.

Fails open: nothing is read at construction. `tail_lines` raises OSError when the tail cannot be read; every other fact
catches OSError and gives its empty value (None, False, an empty tuple, 0), so each check decides what an unreadable
transcript means. A missing file is silent; any other read error prints one stderr line per state. The newest prompt
and the current turn's hand-offs come from the tail when it holds them, else from one whole-file pass that also fills
the Bash commands. Needs no environment variable and no harness global; the agent-evals idle check imports it."""

import functools
import os
import sys
from typing import NamedTuple

import script_state_io
import script_utils
import user_prompts

TAIL_BYTES = 8 << 20  # covers the largest measured distance from a notice to the next Stop (4.06 MB)


class WholePass(NamedTuple):
    latest_prompt: object
    bash_commands: tuple
    turn_handed_off: bool


EMPTY_PASS = WholePass(None, (), False)


class TurnEndState:
    def __init__(self, transcript_path):
        self.transcript_path = transcript_path
        self.read_error_reported = False

    @functools.cached_property
    def tail_lines(self):
        """The last TAIL_BYTES of the transcript as lines; [] for an empty path. Raises OSError when unreadable."""
        if not self.transcript_path:
            return []
        return script_utils.transcript_tail_lines(self.transcript_path, TAIL_BYTES)

    @functools.cached_property
    def tail_records(self):
        """The parsed records of the tail, oldest first; [] when the tail cannot be read."""
        try:
            lines = self.tail_lines
        except OSError as error:
            self.report_read_error(error)
            return []
        records = [script_utils.transcript_record(line) for line in lines]
        return [record for record in records if record is not None]

    @functools.cached_property
    def whole_pass(self):
        """One stream over the whole transcript for the facts the tail may not hold; empty when unreadable."""
        if not self.transcript_path:
            return EMPTY_PASS
        latest_prompt = None
        bash_commands = []
        hand_offs = user_prompts.TurnHandOffs()
        try:
            with open(self.transcript_path, encoding="utf-8", errors="replace") as transcript:
                for line in transcript:
                    record = script_utils.transcript_record(line)
                    if record is None:
                        continue
                    text = user_prompts.typed_prompt(record)
                    if text is not None:
                        latest_prompt = text
                    bash_commands += script_state_io.record_bash_commands(record)
                    hand_offs.read(record)
        except OSError as error:
            self.report_read_error(error)
            return EMPTY_PASS
        return WholePass(latest_prompt, tuple(bash_commands), hand_offs.handed_off)

    @functools.cached_property
    def latest_prompt(self):
        """The newest non-blank prompt the user typed, or None."""
        for record in reversed(self.tail_records):
            text = user_prompts.typed_prompt(record)
            if text is not None:
                return text
        return self.whole_pass.latest_prompt

    @functools.cached_property
    def turn_handed_off(self):
        """Whether the current turn messaged a peer session or started a herdr lane."""
        records = self.tail_records
        for index in range(len(records) - 1, -1, -1):
            if user_prompts.starts_turn(records[index]):
                return user_prompts.turn_handed_off_in(records[index:])
        return self.whole_pass.turn_handed_off

    @functools.cached_property
    def work_pending(self):
        """Whether something will start a later turn: the current turn handed work off, or background work has not
        reported back."""
        return self.turn_handed_off or self.open_work > 0

    @functools.cached_property
    def bash_commands(self):
        """Every own Bash command of the session, oldest first."""
        return self.whole_pass.bash_commands

    @functools.cached_property
    def open_work(self):
        """The count of background dispatches and forked Skill runs that have not reported back."""
        import loop_transcript

        try:
            transcript = loop_transcript.LoopTranscript(self.transcript_path)
            return transcript.open_dispatches() + len(transcript.open_skill_forks())
        except OSError as error:
            self.report_read_error(error)
            return 0
        except ValueError as error:
            print(
                f"turn-end-state: cannot read open work of {self.transcript_path}: {type(error).__name__}: {error}",
                file=sys.stderr,
            )
            return 0

    def report_read_error(self, error):
        if self.read_error_reported or not os.path.exists(self.transcript_path):
            return
        self.read_error_reported = True
        print(f"turn-end-state: cannot read {self.transcript_path}: {type(error).__name__}: {error}", file=sys.stderr)


def read_state(transcript_path):
    return TurnEndState(transcript_path)
