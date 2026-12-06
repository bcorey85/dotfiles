"""Builders for a /code fork transcript in tests: records in the shape Claude Code writes, and the captured fork that
coded a phase and ended with no review."""
import json
import pathlib

FIXTURE = pathlib.Path(__file__).resolve().parent / "fixtures" / "code_fork_no_review.jsonl"
REVIEW_START_COMMAND = ("python3 ~/.claude/scripts/code/code_review_start.py lane - 1 /tmp/run/handoff.txt "
                        "--base abc123 --detach")
WAIT_REVIEW_COMMAND = "python3 ~/.claude/scripts/code/code_wait.py review"
WAIT_AGENT_COMMAND = "python3 ~/.claude/scripts/code/code_wait.py agent a1"
PHASE_START_NEW_RUN_COMMAND = "python3 ~/.claude/scripts/code/phase_start.py --new-run"
PHASE_START_COMMAND = "python3 ~/.claude/scripts/code/phase_start.py"
# What the send-back text must tell the fork: what it missed, and where to find the review step.
REASON_PHRASES = ("ran no review of it and wrote no stop", "step 5 of the /code skill", "code_review_start.py",
                  "code_wait.py review", "stop.md", "code_wait.py agent", "still running")
STOP_FILE_PATH = "/tmp/repo/.git/code-phase/stop.md"


REVIEW_FIX_COMMAND = "python3 ~/.claude/scripts/review/review_fix.py"
LAUNCH_COMMAND = (f"{REVIEW_FIX_COMMAND} launch --detach --fix /tmp/run/fix-findings.md --source conversation")
PACKET_COMMAND = f"{REVIEW_FIX_COMMAND} packet /tmp/run/packet.json --source conversation"


def skill_record(skill="code", arguments=""):
    text = f"Base directory for this skill: /home/user/.claude/skills/{skill}\n\n# Title\n"
    if arguments:
        text += f"\n## Arguments\n\n{arguments}"
    return {"type": "user", "message": {"role": "user", "content": text}}


def tool_record(name, tool_input, call_id="toolu_1"):
    block = {"type": "tool_use", "id": call_id, "name": name, "input": tool_input}
    return {"type": "assistant", "message": {"role": "assistant", "content": [block]}}


def bash_record(command, call_id="toolu_1"):
    return tool_record("Bash", {"command": command}, call_id)


def tool_result_record(call_id, is_error=False):
    block = {"type": "tool_result", "tool_use_id": call_id, "content": "refused" if is_error else "ok",
             "is_error": is_error}
    return {"type": "user", "message": {"role": "user", "content": [block]}}


def handback_record(message, call_id):
    return tool_record("SubagentHandback", {"message": message}, call_id)


def coder_record(subagent_type="coder"):
    return tool_record("Agent", {"subagent_type": subagent_type, "prompt": "do the phase"})


def stop_write_record(file_path=STOP_FILE_PATH):
    return tool_record("Write", {"file_path": file_path, "content": "stopped"})


def text_record(text="done"):
    return {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}


def jsonl_text(records, torn_tail=""):
    lines = [json.dumps(record) for record in records]
    return "\n".join(lines) + "\n" + torn_tail


def fixture_lines():
    return FIXTURE.read_text().splitlines()


def fixture_text_with(*extra_records):
    """The captured fork transcript with records appended after its last record."""
    extra_lines = [json.dumps(record) for record in extra_records]
    return "\n".join(fixture_lines() + extra_lines) + "\n"
