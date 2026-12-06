"""fix_fork_review.py: whether a /fix code-fork that dispatched a coder also ran the review loop and its packet step.

The fork's own transcript decides. A resume (the first record's `## Arguments` section starts with `resume`) is never
judged. Otherwise the fork must call `review_fix.py launch` (accepted, not an is_error tool result) before its first
coder, and `review_fix.py packet` after its last accepted launch. A fork whose launches were all refused may hand back
only with the no-review line naming the refusal and, when its refused launches carried Aikido comment_ids, a no-reply
line listing each one. The two marker lines have one reader each, `names_refusal` and `listed_unreplied_ids`.

Fails open like fork_review: the caller catches OSError. The hand-back text is `tool_input.message` at PreToolUse
SubagentHandback and the transcript's last hand-back call that was not denied at SubagentStop. This module never
imports fork_review (it imports this one)."""
import re
from typing import NamedTuple

import aikido_targets
import loop_transcript
import script_utils
import shell_command
from shell_command_words import script_call_arguments

RESUME_ARGUMENTS = re.compile(r"^## Arguments[ \t]*\n\s*resume\b", re.MULTILINE)

NO_REVIEW_PREFIX = "No review ran on these edits. review_fix.py launch refused:"
NO_REPLY_PREFIX = "Aikido comments with no reply:"

REVIEW_FIX_SCRIPT = "review_fix.py"
LAUNCH_VERB = "launch"
PACKET_VERB = "packet"
AIKIDO_FLAG = "--aikido"
CODER = "coder"

STEPS = ("step 1 (`review_fix.py launch --detach --fix <run folder>/fix-findings.md "
         "--source <conversation|cc|handoff>`) and step 2 (the printed packet command)")
NO_LAUNCH_REASON = ("This /fix code-fork dispatched a coder with no accepted review loop launch before it. Run "
                    f"{STEPS} before you hand back.")
NO_PACKET_REASON = ("This /fix code-fork launched the review loop but never ran its packet command after the last "
                    f"accepted launch. Run {STEPS} before you hand back.")


class ForkCall(NamedTuple):
    kind: str
    call_id: str | None
    aikido_ids: list


class FixFork(NamedTuple):
    calls: list
    refused_ids: set


def unwrapped_line(line):
    """The line without surrounding whitespace, backticks and leading markdown list or quote marks."""
    return line.strip().strip("`").lstrip("-*> ").strip()


def names_refusal(handback_text):
    """Whether an unwrapped line of the text starts with NO_REVIEW_PREFIX and has text after it."""
    for line in handback_text.splitlines():
        stripped = unwrapped_line(line)
        if not stripped.startswith(NO_REVIEW_PREFIX):
            continue
        if stripped[len(NO_REVIEW_PREFIX):].strip():
            return True
    return False


def listed_unreplied_ids(handback_text):
    """The comment_ids on the first unwrapped line that starts with NO_REPLY_PREFIX: the comma-separated parts that are
    all digits. Empty when no line starts with it."""
    for line in handback_text.splitlines():
        stripped = unwrapped_line(line)
        if not stripped.startswith(NO_REPLY_PREFIX):
            continue
        parts = [part.strip() for part in stripped[len(NO_REPLY_PREFIX):].split(",")]
        return {part for part in parts if part.isascii() and part.isdigit()}
    return set()


def handback_text(hook, transcript_path):
    """The hand-back message: `tool_input.message` at PreToolUse SubagentHandback, the transcript's last hand-back
    call that was not denied at SubagentStop. "" when it is missing or not a string."""
    tool_input = hook.get("tool_input")
    if isinstance(tool_input, dict):
        message = tool_input.get("message")
    else:
        message = loop_transcript.LoopTranscript(transcript_path).handback_message
    return message if isinstance(message, str) else ""


def all_launches_refused_reason(missing_ids):
    """The send-back text for a fork whose launches were all refused and whose hand-back lacks the marker lines."""
    reason = ("This /fix code-fork ran no review loop: every `review_fix.py launch` call it made was refused, so no "
              "review ran on its edits. Fix the launch call and run it again (step 1), then run the printed packet "
              "command (step 2). If the launch cannot run, hand back with this line, followed by the refusal's own "
              f"words: `{NO_REVIEW_PREFIX} <the refusal>`")
    if not missing_ids:
        return reason
    ordered = sorted(missing_ids, key=lambda comment_id: (len(comment_id), comment_id))
    return (f"{reason} and the line `{NO_REPLY_PREFIX} <id>, <id>` naming every Aikido comment that got no reply; "
            f"missing: {', '.join(ordered)}")


def aikido_ids_of(arguments):
    """The comment_ids of the `--aikido` values among a call's arguments; a value that is no spec adds none."""
    ids = []
    next_words = [*arguments[1:], None]
    word_pairs = zip(arguments, next_words, strict=True)
    for value in shell_command.option_values(word_pairs, AIKIDO_FLAG):
        try:
            target = aikido_targets.parse_aikido(value)
        except aikido_targets.AikidoSpecError:
            continue
        ids.append(target["comment_id"])
    return ids


def bash_calls(block):
    command = script_utils.block_input(block).get("command")
    if not isinstance(command, str):
        return []

    calls = []
    for arguments in script_call_arguments(command, REVIEW_FIX_SCRIPT):
        if arguments[:1] == [LAUNCH_VERB]:
            calls.append(ForkCall(LAUNCH_VERB, block.get("id"), aikido_ids_of(arguments)))
        elif arguments[:1] == [PACKET_VERB]:
            calls.append(ForkCall(PACKET_VERB, block.get("id"), []))
    return calls


def is_coder_dispatch(tool_input):
    subagent_type = tool_input.get("subagent_type")
    return isinstance(subagent_type, str) and bool(script_utils.CODERS.match(subagent_type))


def record_calls(record):
    calls = []
    for block in script_utils.record_blocks(record, "tool_use"):
        name = block.get("name")
        if name == "Bash":
            calls += bash_calls(block)
        elif name == "Agent" and is_coder_dispatch(script_utils.block_input(block)):
            calls.append(ForkCall(CODER, block.get("id"), []))
    return calls


def is_judged_start(record):
    """Whether the first record is the /fix skill text and not a resume."""
    if not script_utils.opens_skill_text(record, "fix"):
        return False
    text = script_utils.string_content(record)
    return not RESUME_ARGUMENTS.search(text)


def read_fix_fork(transcript_path):
    """The FixFork of a transcript, None when its first record is not /fix or is a resume."""
    calls = []
    refused_ids = set()
    seen_first_record = False
    with open(transcript_path, encoding="utf-8", errors="replace") as transcript:
        for line in transcript:
            refused_ids.update(loop_transcript.refused_call_ids(line))
            record = script_utils.transcript_record(line)
            if record is None:
                continue
            if not seen_first_record:
                seen_first_record = True
                if not is_judged_start(record):
                    return None
                continue
            if script_utils.makes_own_calls(record):
                calls += record_calls(record)
    if not seen_first_record:
        return None
    return FixFork(calls, refused_ids)


def positions_of(fork, kind, accepted=None):
    """The call positions of `kind`. With `accepted` set, only launches whose acceptance equals it."""
    positions = []
    for position, call in enumerate(fork.calls):
        if call.kind != kind:
            continue
        if accepted is not None and (call.call_id not in fork.refused_ids) != accepted:
            continue
        positions.append(position)
    return positions


def refusal_verdict(fork, hook, transcript_path):
    """None when the hand-back carries the no-review line and lists every refused launch's comment_id, else the
    all-refused reason."""
    refused_ids = set()
    for position in positions_of(fork, LAUNCH_VERB, accepted=False):
        refused_ids.update(fork.calls[position].aikido_ids)
    text = handback_text(hook, transcript_path)
    missing_ids = refused_ids - listed_unreplied_ids(text)
    if names_refusal(text) and not missing_ids:
        return None
    return all_launches_refused_reason(missing_ids)


def missing_packet_reason(hook, transcript_path):
    """The send-back text when the hook's agent is a /fix fork that dispatched a coder with no accepted launch before
    it, or launched with no packet call after the last accepted launch, or only had launches refused and handed back
    unmarked."""
    fork = read_fix_fork(transcript_path)
    if fork is None:
        return None

    accepted = positions_of(fork, LAUNCH_VERB, accepted=True)
    refused = positions_of(fork, LAUNCH_VERB, accepted=False)
    if not accepted and refused:
        return refusal_verdict(fork, hook, transcript_path)

    coders = positions_of(fork, CODER)
    if coders and (not accepted or min(coders) < min(accepted)):
        return NO_LAUNCH_REASON

    packets = positions_of(fork, PACKET_VERB)
    if accepted and not any(position > max(accepted) for position in packets):
        return NO_PACKET_REASON
    return None
