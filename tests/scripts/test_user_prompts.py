"""Checks for user_prompts.starts_turn: where a turn of the main session begins."""

import sys
import unittest

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import user_prompts


def user_record(content, **flags):
    return {"type": "user", "message": {"role": "user", "content": content}, **flags}


def launch_record(name, **tool_input):
    return {
        "type": "assistant",
        "message": {"role": "assistant", "content": [{"type": "tool_use", "name": name, "input": tool_input}]},
    }


class StartsTurnTest(unittest.TestCase):
    def test_typed_prompt_shell_echo_and_task_notification_start_a_turn(self):
        for content in (
            "fix the gate",
            "<bash-input>ls</bash-input>",
            "<task-notification>done</task-notification>",
            "<bash-stdout>ok</bash-stdout>",
            "<cross-session-message>hi</cross-session-message>",
            "Another Claude session sent a message: hi",
            [{"type": "text", "text": "fix the gate"}],
        ):
            with self.subTest(content=content):
                self.assertTrue(user_prompts.starts_turn(user_record(content)))

    def test_tool_result_meta_and_subagent_records_start_no_turn(self):
        records = {
            "tool_result": user_record([{"type": "tool_result", "content": "ok"}]),
            "meta": user_record("expansion", isMeta=True),
            "sidechain": user_record("subagent prompt", isSidechain=True),
            "compact summary": user_record("summary", isCompactSummary=True),
            "assistant": launch_record("Bash", command="ls"),
        }
        for label, record in records.items():
            with self.subTest(label=label):
                self.assertFalse(user_prompts.starts_turn(record))


if __name__ == "__main__":
    unittest.main()
