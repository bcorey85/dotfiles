"""Checks for the unread-overwrite check in fork_write_scope.py: a Write of an existing file the session has not read
since it last changed is refused, and the last writer is named."""
import datetime
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import unread_overwrite

HOOK = pathlib.Path(os.environ.get("FORK_WRITE_SCOPE") or toolkit_paths.GATES_DIR / "fork_write_scope.py")
FILE_MTIME = 1_800_000_000


def stamp(offset_seconds):
    moment = datetime.datetime.fromtimestamp(FILE_MTIME + offset_seconds, datetime.timezone.utc)
    return moment.isoformat().replace("+00:00", "Z")


def result_line(file_path, offset_seconds, kind):
    """One user transcript line holding the tool result of `kind` ("read", "write" or "edit") for the path."""
    if kind == "read":
        tool_result = {"type": "text", "file": {"filePath": file_path, "content": "x"}}
    elif kind == "edit":
        tool_result = {"filePath": file_path, "oldString": "a", "newString": "b", "structuredPatch": [],
                       "userModified": False, "replaceAll": False}
    else:
        tool_result = {"type": "update", "filePath": file_path, "content": "x"}
    return json.dumps({"type": "user", "timestamp": stamp(offset_seconds), "toolUseResult": tool_result},
                      separators=(",", ":"))


def call_line(call_id, name, file_path, offset_seconds):
    """One assistant transcript line holding a tool_use call of `name` on the path. The path is in the content block
    and in `wireToolInputs`, as Claude Code writes it."""
    tool_input = {"file_path": file_path}
    block = {"type": "tool_use", "id": call_id, "name": name, "input": tool_input}
    return json.dumps({"type": "assistant", "timestamp": stamp(offset_seconds),
                       "message": {"role": "assistant", "content": [block]},
                       "wireToolInputs": {call_id: tool_input}}, separators=(",", ":"), ensure_ascii=False)


def bare_result_line(call_id, offset_seconds, **extra):
    """One user transcript line holding a tool_result of the call, with no `toolUseResult` unless `extra` adds it.
    `is_error` goes in the block; any other keyword goes on the line."""
    block = {"tool_use_id": call_id, "type": "tool_result", "content": "ok"}
    if "is_error" in extra:
        block["is_error"] = extra.pop("is_error")
    line = {"type": "user", "timestamp": stamp(offset_seconds), "message": {"role": "user", "content": [block]}}
    line.update(extra)
    return json.dumps(line, separators=(",", ":"), ensure_ascii=False)


def bare_call(name, file_path, offset_seconds, call_id):
    """The call line and the successful bare result line of one call, both stamped `offset_seconds`."""
    return [call_line(call_id, name, file_path, offset_seconds), bare_result_line(call_id, offset_seconds)]


def two_call_line(first_call, second_call):
    """One assistant line holding the call block of `first_call` then that of `second_call`."""
    both = json.loads(first_call)
    second = json.loads(second_call)
    both["message"]["content"].append(second["message"]["content"][0])
    return json.dumps(both, separators=(",", ":"))


def with_changes(line, **changes):
    """`line` (JSON text) with the top-level keys of `changes` set; a value of None deletes the key."""
    line_object = json.loads(line)
    for key, value in changes.items():
        if value is None:
            del line_object[key]
        else:
            line_object[key] = value
    return json.dumps(line_object, separators=(",", ":"), ensure_ascii=False)


class UnreadOverwriteTest(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.root = pathlib.Path(temp_dir.name)
        self.config_dir = self.root / "config"
        self.project = self.config_dir / "projects" / "proj"
        self.project.mkdir(parents=True)
        self.shared_log = self.root / "decisions.md"
        self.shared_log.write_text("first session's entries\n")
        os.utime(self.shared_log, (FILE_MTIME, FILE_MTIME))

    def transcript(self, session_id, lines, modified=FILE_MTIME + 100, live=True):
        """A session transcript. The last-writer lookup reads live sessions only, so it gets a live registry row
        unless `live` is False."""
        transcript = self.project / f"{session_id}.jsonl"
        transcript.write_text("\n".join(lines) + "\n")
        os.utime(transcript, (modified, modified))
        if live:
            self.name_session(session_id, None)
        return transcript

    def name_session(self, session_id, name):
        sessions = self.config_dir / "sessions"
        sessions.mkdir(exist_ok=True)
        row = {"pid": os.getpid(), "sessionId": session_id, "name": name}
        row_name = session_id.replace("\0", "_")
        (sessions / f"{row_name}.json").write_text(json.dumps(row))

    def run_raw(self, payload):
        env = {key: value for key, value in os.environ.items() if key != "CLAUDE_SKIP_HOOKS"}
        env["CLAUDE_CONFIG_DIR"] = str(self.config_dir)
        return subprocess.run([sys.executable, str(HOOK)], input=json.dumps(payload), text=True,
                              capture_output=True, env=env, check=False)

    def run_hook(self, file_path, transcript, agent_id=None):
        payload = {"tool_name": "Write", "tool_input": {"file_path": str(file_path), "content": "second"},
                   "transcript_path": str(transcript)}
        if agent_id:
            payload["agent_id"] = agent_id
        result = self.run_raw(payload)
        self.assertEqual(result.returncode, 0, result.stderr)
        if not result.stdout.strip():
            return None
        return json.loads(result.stdout)["hookSpecificOutput"]["permissionDecisionReason"]

    def test_a_second_session_write_to_an_unread_file_is_refused_with_the_last_writer_named(self):
        self.transcript("first-id", [result_line(str(self.shared_log), 10, "write")])
        self.name_session("first-id", "lane-one")
        second = self.transcript("second-id", [result_line(str(self.root / "other.md"), 5, "read")])
        reason = self.run_hook(self.shared_log, second)
        self.assertIsNotNone(reason)
        self.assertIn("lane-one", reason)
        self.assertIn(str(self.shared_log), reason)

    def test_an_unnamed_last_writer_is_named_by_session_id(self):
        self.transcript("first-id", [result_line(str(self.shared_log), 10, "edit")])
        second = self.transcript("second-id", [])
        reason = self.run_hook(self.shared_log, second)
        self.assertIn("first-id", reason)

    def test_a_file_no_live_session_wrote_says_so(self):
        second = self.transcript("second-id", [])
        reason = self.run_hook(self.shared_log, second)
        self.assertIn("no live Claude session's Write, Edit or Bash edit record of it was found", reason)
        self.assertIn(
            "a Bash command (this session's included), an editor, a script or an ended session changed it",
            reason,
        )

    def test_a_write_with_no_transcript_path_passes_silently(self):
        payload = {"tool_name": "Write", "tool_input": {"file_path": str(self.shared_log), "content": "x"}}
        result = self.run_raw(payload)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr, "")

    def test_an_at_mentioned_file_counts_as_a_read(self):
        content = {"file": {"filePath": str(self.shared_log)}}
        attachment = json.dumps({"type": "attachment", "timestamp": stamp(10),
                                 "attachment": {"type": "file", "content": content}},
                                separators=(",", ":"))
        second = self.transcript("second-id", [attachment])
        self.assertIsNone(self.run_hook(self.shared_log, second))

    def attachment_line(self, offset_seconds, attachment_type="file", content=None):
        if content is None:
            content = {"file": {"filePath": str(self.shared_log)}}
        attachment = {"type": attachment_type, "content": content, "filePath": str(self.shared_log)}
        return json.dumps({"type": "attachment", "timestamp": stamp(offset_seconds), "attachment": attachment},
                          separators=(",", ":"))

    def test_an_attachment_is_not_named_as_the_writer(self):
        self.transcript("first-id", [self.attachment_line(10)])
        second = self.transcript("second-id", [])
        reason = self.run_hook(self.shared_log, second)
        self.assertIn("no live Claude session's Write, Edit or Bash edit record of it was found", reason)
        self.assertNotIn("first-id", reason)

    def test_an_attachment_that_is_not_a_file_read_counts_as_nothing(self):
        cases = {"other attachment type": self.attachment_line(30, attachment_type="hook_success"),
                 "content without a file key": self.attachment_line(30, content={"text": "x"})}
        for label, attachment in cases.items():
            with self.subTest(label):
                lines = [result_line(str(self.shared_log), -30, "read"), attachment]
                second = self.transcript("second-id", lines)
                self.assertIsNotNone(self.run_hook(self.shared_log, second), label)

    def test_the_event_named_agent_transcript_path_is_read(self):
        session = self.transcript("second-id", [])
        self.subagent_transcript(session, "abc", [])
        elsewhere = self.root / "elsewhere" / "agent-abc.jsonl"
        elsewhere.parent.mkdir()
        elsewhere.write_text(result_line(str(self.shared_log), 30, "read") + "\n")
        payload = {"tool_name": "Write", "tool_input": {"file_path": str(self.shared_log), "content": "x"},
                   "transcript_path": str(session), "agent_id": "abc", "agent_transcript_path": str(elsewhere)}
        result = self.run_raw(payload)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "")
        self.assertEqual(result.stderr, "")

    def run_code_fork(self, transcript):
        payload = {"tool_name": "Write", "agent_type": "code-fork",
                   "tool_input": {"file_path": str(self.shared_log), "content": "x"},
                   "transcript_path": str(transcript)}
        result = self.run_raw(payload)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)["hookSpecificOutput"]["permissionDecisionReason"]

    def test_a_code_fork_unread_write_gets_the_unread_overwrite_deny(self):
        second = self.transcript("second-id", [])
        reason = self.run_code_fork(second)
        self.assertTrue(reason.startswith("[unread-overwrite] "), reason)
        self.assertIn(str(self.shared_log), reason)

    def test_a_code_fork_write_that_passes_the_read_check_still_gets_the_fork_deny(self):
        second = self.transcript("second-id", [result_line(str(self.shared_log), 30, "read")])
        reason = self.run_code_fork(second)
        self.assertTrue(reason.startswith("[fork-write-scope] code-fork writes only"), reason)

    def test_a_code_fork_write_to_an_existing_run_folder_file_it_read_is_allowed(self):
        run_folder = self.root / "repo" / "code-phase"
        run_folder.mkdir(parents=True)
        (run_folder.parent / "HEAD").write_text("ref: refs/heads/main\n")
        handoff = run_folder / "handoff.txt"
        handoff.write_text("old\n")
        os.utime(handoff, (FILE_MTIME, FILE_MTIME))
        second = self.transcript("second-id", [result_line(str(handoff), 30, "read")])
        payload = {"tool_name": "Write", "agent_type": "code-fork",
                   "tool_input": {"file_path": str(handoff), "content": "x"}, "transcript_path": str(second)}
        result = self.run_raw(payload)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "")

    def bash_edit_line(self, file_path, offset_seconds, other_files=()):
        """A user line as Claude Code records a Bash command that changed `file_path` and any `other_files`, which
        come first in the list."""
        edited = [{"filePath": other, "hunks": []} for other in other_files] + [{"filePath": file_path, "hunks": []}]
        tool_result = {"stdout": "", "bashEditDiff": {"files": edited}}
        return json.dumps({"type": "user", "timestamp": stamp(offset_seconds), "toolUseResult": tool_result},
                          separators=(",", ":"))

    def test_the_sessions_own_bash_edit_lets_the_write_through(self):
        second = self.transcript("second-id", [self.bash_edit_line(str(self.shared_log), 30)])
        self.assertIsNone(self.run_hook(self.shared_log, second))

    def test_another_sessions_bash_edit_is_refused_and_names_that_session(self):
        self.transcript("first-id", [self.bash_edit_line(str(self.shared_log), 10)])
        second = self.transcript("second-id", [])
        reason = self.run_hook(self.shared_log, second)
        self.assertIn("first-id", reason)

    def test_a_bash_edit_of_several_files_counts_for_a_file_that_is_not_the_first(self):
        line = self.bash_edit_line(str(self.shared_log), 30, other_files=["/some/other.md"])
        second = self.transcript("second-id", [line])
        self.assertIsNone(self.run_hook(self.shared_log, second))

    def test_another_sessions_bash_edit_of_several_files_names_that_session(self):
        line = self.bash_edit_line(str(self.shared_log), 10, other_files=["/some/other.md"])
        self.transcript("first-id", [line])
        second = self.transcript("second-id", [])
        self.assertIn("first-id", self.run_hook(self.shared_log, second))

    def test_a_result_with_an_unreadable_timestamp_is_reported_not_skipped(self):
        path = str(self.shared_log)
        for label, line_object in {
            "missing": {"type": "user", "toolUseResult": {"filePath": path}},
            "not a string": {"type": "user", "timestamp": 5, "toolUseResult": {"filePath": path}},
            "unparseable": {"type": "user", "timestamp": "soon", "toolUseResult": {"filePath": path}},
        }.items():
            with self.subTest(label):
                second = self.transcript("second-id", [result_line(path, 30, "read"),
                                                    json.dumps(line_object, separators=(",", ":"))])
                result = self.run_raw({"tool_name": "Write", "tool_input": {"file_path": path, "content": "x"},
                                       "transcript_path": str(second)})
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.strip(), "", label)
                self.assertIn("the unread-overwrite check crashed", result.stderr)
                self.assertIn(str(second), result.stderr)
                self.assertIn(path, result.stderr)

    def test_a_writer_line_with_an_unreadable_timestamp_keeps_the_deny_and_names_the_error(self):
        path = str(self.shared_log)
        bad_line = {"type": "user", "timestamp": "soon", "toolUseResult": {"filePath": path}}
        first = self.transcript("first-id", [json.dumps(bad_line, separators=(",", ":"))])
        second = self.transcript("second-id", [])
        result = self.run_raw({"tool_name": "Write", "tool_input": {"file_path": path, "content": "x"},
                               "transcript_path": str(second)})
        self.assertEqual(result.returncode, 0, result.stderr)
        reason = json.loads(result.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("writer could not be looked up (TranscriptStampError", reason)
        self.assertIn(str(first), reason)

    def test_a_read_through_a_symlink_does_not_count_for_the_real_path(self):
        link = self.root / "link.md"
        link.symlink_to(self.shared_log)
        second = self.transcript("second-id", [result_line(str(link), 30, "read")])
        self.assertIsNotNone(self.run_hook(self.shared_log, second))

    def test_a_writer_whose_transcript_is_older_than_the_mtime_is_not_named(self):
        self.transcript("first-id", [result_line(str(self.shared_log), 10, "write")], modified=FILE_MTIME - 100)
        second = self.transcript("second-id", [])
        reason = self.run_hook(self.shared_log, second)
        self.assertNotIn("first-id", reason)

    def test_a_directory_as_transcript_lets_the_write_through_and_names_the_error(self):
        payload = {"tool_name": "Write", "tool_input": {"file_path": str(self.shared_log), "content": "x"},
                   "transcript_path": str(self.root)}
        result = self.run_raw(payload)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "")
        self.assertIn("fork-write-scope: the unread-overwrite check crashed", result.stderr)
        self.assertIn("IsADirectoryError", result.stderr)

    def test_a_read_of_a_relative_path_spelling_does_not_count(self):
        relative = os.path.relpath(self.shared_log)
        second = self.transcript("second-id", [result_line(relative, 30, "read")])
        self.assertIsNotNone(self.run_hook(self.shared_log, second))

    def test_a_read_at_or_after_the_mtime_lets_the_write_through(self):
        for offset in (0, 30):
            with self.subTest(offset=offset):
                second = self.transcript("second-id", [result_line(str(self.shared_log), offset, "read")])
                self.assertIsNone(self.run_hook(self.shared_log, second))

    def test_the_sessions_own_write_result_counts_as_having_seen_the_content(self):
        second = self.transcript("second-id", [result_line(str(self.shared_log), 30, "write")])
        self.assertIsNone(self.run_hook(self.shared_log, second))

    def test_a_read_before_the_mtime_is_refused(self):
        second = self.transcript("second-id", [result_line(str(self.shared_log), -30, "read")])
        self.assertIsNotNone(self.run_hook(self.shared_log, second))

    def test_the_latest_result_decides_when_an_old_read_is_followed_by_a_stale_one(self):
        lines = [result_line(str(self.shared_log), 30, "read"), result_line(str(self.shared_log), -30, "read")]
        second = self.transcript("second-id", lines)
        self.assertIsNotNone(self.run_hook(self.shared_log, second))

    def test_a_new_file_an_empty_file_and_a_directory_are_not_refused(self):
        second = self.transcript("second-id", [])
        empty = self.root / "empty.md"
        empty.write_text("")
        for target in (self.root / "missing.md", empty, self.root):
            with self.subTest(target=target.name):
                self.assertIsNone(self.run_hook(target, second))

    def subagent_transcript(self, session, agent_id, lines):
        subagents = session.with_suffix("") / "subagents"
        subagents.mkdir(parents=True, exist_ok=True)
        transcript = subagents / f"agent-{agent_id}.jsonl"
        transcript.write_text("\n".join(lines) + ("\n" if lines else ""))
        return transcript

    def test_an_empty_subagent_transcript_is_refused_even_when_the_session_read_the_file(self):
        session = self.transcript("second-id", [result_line(str(self.shared_log), 30, "read")])
        self.subagent_transcript(session, "abc", [])
        self.assertIsNotNone(self.run_hook(self.shared_log, session, agent_id="abc"))

    def test_a_subagent_read_lets_the_write_through(self):
        session = self.transcript("second-id", [])
        self.subagent_transcript(session, "abc", [result_line(str(self.shared_log), 30, "read")])
        self.assertIsNone(self.run_hook(self.shared_log, session, agent_id="abc"))

    def test_a_subagent_that_wrote_last_is_named_by_agent_and_parent_session(self):
        first = self.transcript("first-id", [], modified=FILE_MTIME - 100)
        agent = self.subagent_transcript(first, "abc", [result_line(str(self.shared_log), 10, "write")])
        os.utime(agent, (FILE_MTIME + 100, FILE_MTIME + 100))
        self.name_session("first-id", "lane-one")
        second = self.transcript("second-id", [])
        reason = self.run_hook(self.shared_log, second)
        self.assertIn("subagent abc of lane-one", reason)

    def test_a_transcript_of_a_session_that_is_not_live_is_not_read(self):
        self.transcript("gone-id", [result_line(str(self.shared_log), 10, "write")], live=False)
        second = self.transcript("second-id", [])
        reason = self.run_hook(self.shared_log, second)
        self.assertIn("no live Claude session's Write, Edit or Bash edit record of it was found", reason)
        self.assertNotIn("gone-id", reason)

    def test_a_crash_in_the_writer_lookup_keeps_the_deny(self):
        second = self.transcript("second-id", [])
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.config_dir)}), \
                mock.patch.object(unread_overwrite, "last_writer", side_effect=RuntimeError("lookup broke")):
            reason = unread_overwrite.unread_overwrite_reason(str(self.shared_log),
                                                              {"transcript_path": str(second)})
        self.assertIn("writer could not be looked up (RuntimeError: lookup broke)", reason)

    def test_a_write_stamped_before_the_mtime_is_not_named_as_the_writer(self):
        self.transcript("first-id", [result_line(str(self.shared_log), -10, "write")])
        second = self.transcript("second-id", [])
        reason = self.run_hook(self.shared_log, second)
        self.assertIn("no live Claude session's Write, Edit or Bash edit record of it was found", reason)
        self.assertNotIn("first-id", reason)

    def test_a_write_stamped_at_the_mtime_is_named_as_the_writer(self):
        self.transcript("first-id", [result_line(str(self.shared_log), 0, "write")])
        second = self.transcript("second-id", [])
        reason = self.run_hook(self.shared_log, second)
        self.assertIn("first-id", reason)

    def test_the_last_of_two_writers_is_named(self):
        # Registry rows list in id order, so the older writer's id sorts first: only the mtime sort puts the newer
        # writer ahead of it.
        self.transcript("a-older-id", [result_line(str(self.shared_log), 10, "write")], modified=FILE_MTIME + 100)
        self.transcript("z-newer-id", [result_line(str(self.shared_log), 20, "write")], modified=FILE_MTIME + 200)
        second = self.transcript("zz-second-id", [])
        reason = self.run_hook(self.shared_log, second)
        self.assertIn("z-newer-id", reason)
        self.assertNotIn("a-older-id", reason)

    def test_lines_that_hold_the_path_but_are_not_results_do_not_hide_an_earlier_read(self):
        path = str(self.shared_log)
        not_a_result = json.dumps({"type": "assistant", "x": {"filePath": path}}, separators=(",", ":"))
        truncated = '{"type":"user","toolUseResult":{"filePath":' + json.dumps(path)
        lines = [result_line(path, 30, "read"), not_a_result, truncated]
        second = self.transcript("second-id", lines)
        self.assertIsNone(self.run_hook(self.shared_log, second))

    def test_another_sessions_read_after_the_mtime_is_not_a_writer(self):
        self.transcript("first-id", [result_line(str(self.shared_log), 10, "read")])
        second = self.transcript("second-id", [])
        reason = self.run_hook(self.shared_log, second)
        self.assertIn("no live Claude session's Write, Edit or Bash edit record of it was found", reason)

    def test_a_non_ascii_path_read_at_the_mtime_lets_the_write_through(self):
        target = self.root / "é.md"
        target.write_text("entries\n")
        os.utime(target, (FILE_MTIME, FILE_MTIME))
        escaped_line = json.loads(result_line(str(target), 0, "read"))
        second = self.transcript("second-id", [json.dumps(escaped_line, ensure_ascii=False, separators=(",", ":"))])
        self.assertIsNone(self.run_hook(target, second))

    def test_a_result_in_the_same_millisecond_as_the_mtime_counts_as_seen(self):
        os.utime(self.shared_log, (FILE_MTIME + 0.1236, FILE_MTIME + 0.1236))
        line = result_line(str(self.shared_log), 0.123, "write")
        second = self.transcript("second-id", [line])
        self.assertIsNone(self.run_hook(self.shared_log, second))

    def test_a_fractional_mtime_is_floored_to_the_stamp_millisecond(self):
        os.utime(self.shared_log, (FILE_MTIME + 0.0006, FILE_MTIME + 0.0006))
        for offset, refused in ((0, False), (-0.001, True)):
            with self.subTest(offset=offset):
                line = result_line(str(self.shared_log), offset, "write")
                transcript = self.transcript(f"floor-{refused}-id", [line])
                reason = self.run_hook(self.shared_log, transcript)
                if refused:
                    self.assertIsNotNone(reason, "a result a millisecond before the mtime must be refused")
                else:
                    self.assertIsNone(reason, "a result in the mtime's millisecond must count as seen")

    def test_a_crash_in_the_check_lets_the_write_through_and_names_the_gate(self):
        payload = {"tool_name": "Write", "tool_input": {"file_path": str(self.shared_log), "content": "x"},
                   "transcript_path": "bad\0path"}
        result = self.run_raw(payload)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "")
        self.assertIn("fork-write-scope", result.stderr)

    def test_a_malformed_tool_input_produces_no_output(self):
        for tool_input in ("text", {"file_path": 5}, {}):
            with self.subTest(tool_input=tool_input):
                result = self.run_raw({"tool_name": "Write", "tool_input": tool_input, "transcript_path": "x"})
                self.assertEqual(result.returncode, 0)
                self.assertEqual(result.stdout.strip(), "")

    def test_a_missing_transcript_lets_the_write_through(self):
        payload = {"tool_name": "Write", "tool_input": {"file_path": str(self.shared_log), "content": "x"},
                   "transcript_path": str(self.root / "no-such.jsonl")}
        result = self.run_raw(payload)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "")
        self.assertIn("fork-write-scope: the unread-overwrite check crashed", result.stderr)
        self.assertIn("FileNotFoundError", result.stderr)

    # Results that Claude Code records without `toolUseResult`, paired with their call by tool_use id.

    def run_in_run_folder(self, lines, agent_id=None):
        """Run a code-fork Write of a run-folder file. Returns the hook's completed process."""
        run_folder = self.root / "repo" / "code-phase"
        run_folder.mkdir(parents=True)
        (run_folder.parent / "HEAD").write_text("ref: refs/heads/main\n")
        handoff = run_folder / "handoff.txt"
        handoff.write_text("old\n")
        os.utime(handoff, (FILE_MTIME, FILE_MTIME))
        escaped_path = json.dumps(str(handoff))[1:-1]
        lines = [line.replace("@FILE@", escaped_path) for line in lines]
        session = self.transcript("second-id", [] if agent_id else lines)
        payload = {"tool_name": "Write", "agent_type": "code-fork",
                   "tool_input": {"file_path": str(handoff), "content": "x"}, "transcript_path": str(session)}
        if agent_id:
            self.subagent_transcript(session, agent_id, lines)
            payload["agent_id"] = agent_id
        return self.run_raw(payload)

    def test_a_code_fork_write_to_a_run_folder_file_it_read_after_its_own_write_is_allowed(self):
        lines = bare_call("Write", "@FILE@", -1, "w1") + bare_call("Read", "@FILE@", 30, "r1")
        for label, agent_id in {"subagent transcript": "abc", "transcript path only": None}.items():
            with self.subTest(label):
                self.setUp()
                result = self.run_in_run_folder(lines, agent_id)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, "", label)
                self.assertEqual(result.stderr, "", label)

    def seen_by(self, lines):
        """The deny text of a Write of the shared log by a session whose transcript holds `lines`, else None."""
        return self.run_hook(self.shared_log, self.transcript("second-id", lines))

    def test_a_bare_read_result_alone_lets_the_write_through(self):
        path = str(self.shared_log)
        lines = bare_call("Write", path, -30, "w1") + bare_call("Read", path, 30, "r1")
        self.assertIsNone(self.seen_by(lines))

    def test_a_bare_write_or_edit_result_lets_the_write_through(self):
        for name in ("Write", "Edit"):
            with self.subTest(name):
                lines = bare_call(name, str(self.shared_log), 0, "c1")
                self.assertIsNone(self.seen_by(lines))

    def test_the_bare_result_stamp_decides_not_the_call_stamp(self):
        path = str(self.shared_log)
        allowed = [call_line("c1", "Read", path, -30), bare_result_line("c1", 0)]
        refused = [call_line("c1", "Read", path, 30), bare_result_line("c1", -30)]
        self.assertIsNone(self.seen_by(allowed))
        self.assertIsNotNone(self.seen_by(refused))

    def test_a_pending_call_does_not_hide_an_earlier_bare_read(self):
        path = str(self.shared_log)
        lines = [*bare_call("Read", path, 30, "r1"), call_line("w1", "Write", path, 40)]
        self.assertIsNone(self.seen_by(lines))

    def test_a_bare_read_after_a_stale_recorded_read_lets_the_write_through(self):
        path = str(self.shared_log)
        lines = [result_line(path, -30, "read"), *bare_call("Read", path, 30, "r1")]
        self.assertIsNone(self.seen_by(lines))

    def test_a_refused_write_does_not_hide_an_earlier_bare_read(self):
        path = str(self.shared_log)
        refused = bare_result_line("w1", 40, toolUseResult="Error: refused", is_error=True)
        lines = [*bare_call("Read", path, 30, "r1"), call_line("w1", "Write", path, 40), refused]
        self.assertIsNone(self.seen_by(lines))

    def test_a_repeat_line_between_call_and_result_does_not_hide_the_result(self):
        path = str(self.shared_log)
        repeat = with_changes(bare_result_line("r1", 30), type="api-request-blob")
        lines = [call_line("r1", "Read", path, 30), repeat, bare_result_line("r1", 30)]
        self.assertIsNone(self.seen_by(lines))

    def test_a_second_call_on_one_line_is_paired_by_its_own_id(self):
        path = str(self.shared_log)
        other_path = str(self.root / "other.md")
        other_call = call_line("other", "Read", other_path, 30)
        mine_call = call_line("mine", "Read", path, 30)
        call = two_call_line(other_call, mine_call)
        other_lines = [call, bare_result_line("other", 30)]
        mine_lines = [call, bare_result_line("mine", 30)]
        self.assertIsNotNone(self.seen_by(other_lines))
        self.assertIsNone(self.seen_by(mine_lines))

    def test_a_bare_read_of_a_non_ascii_path_lets_the_write_through(self):
        target = self.root / "é.md"
        target.write_text("entries\n")
        os.utime(target, (FILE_MTIME, FILE_MTIME))
        target_path = str(target)
        lines = bare_call("Read", target_path, 30, "r1")
        second = self.transcript("second-id", lines)
        self.assertIsNone(self.run_hook(target, second))

    def test_a_file_changed_after_the_bare_read_is_refused_and_names_its_writer(self):
        path = str(self.shared_log)
        self.transcript("first-id", [result_line(path, 10, "write")])
        reason = self.seen_by(bare_call("Read", path, -30, "r1"))
        self.assertIn("first-id", reason)

    def test_a_file_changed_by_a_bare_write_or_edit_result_names_its_writer(self):
        for name in ("Write", "Edit"):
            with self.subTest(name):
                self.setUp()
                path = str(self.shared_log)
                self.transcript("first-id", bare_call(name, path, 10, "w1"))
                reason = self.seen_by(bare_call("Read", path, -30, "r1"))
                self.assertIsNotNone(reason)
                self.assertIn("first-id", reason)

    def test_a_stale_recorded_read_after_a_bare_read_is_refused(self):
        path = str(self.shared_log)
        lines = [*bare_call("Read", path, 30, "r1"), result_line(path, -30, "read")]
        self.assertIsNotNone(self.seen_by(lines))

    def test_a_bare_call_with_no_successful_result_is_refused(self):
        path = str(self.shared_log)
        call = call_line("r1", "Read", path, 30)
        results = {
            "no result": None,
            "is_error": bare_result_line("r1", 30, is_error=True),
            "string toolUseResult": bare_result_line("r1", 30, toolUseResult="Error: no"),
            "null toolUseResult": bare_result_line("r1", 30, toolUseResult=None),
            "is_error with a bad timestamp": with_changes(bare_result_line("r1", 30, is_error=True), timestamp="soon"),
        }
        for label, result in results.items():
            with self.subTest(label):
                second = self.transcript("second-id", [call] + ([result] if result else []))
                process = self.run_raw({"tool_name": "Write", "tool_input": {"file_path": path, "content": "x"},
                                        "transcript_path": str(second)})
                self.assertEqual(process.returncode, 0, process.stderr)
                self.assertIn("[unread-overwrite]", process.stdout, label)
                self.assertEqual(process.stderr, "", label)

    def test_repeat_lines_are_not_results(self):
        path = str(self.shared_log)
        for repeat_type in ("api-request-blob", "data-flow-records"):
            with self.subTest(f"{repeat_type} as the result"):
                lines = [call_line("r1", "Read", path, 30),
                         with_changes(bare_result_line("r1", 30), type=repeat_type)]
                self.assertIsNotNone(self.seen_by(lines))
            with self.subTest(f"{repeat_type} as the call"):
                lines = [with_changes(call_line("r1", "Read", path, 30), type=repeat_type),
                         bare_result_line("r1", 30)]
                self.assertIsNotNone(self.seen_by(lines))

    def test_a_bare_result_of_another_tool_or_path_is_refused(self):
        path = str(self.shared_log)
        cases = {"Bash": ("Bash", path), "NotebookEdit": ("NotebookEdit", path),
                 "another path": ("Read", str(self.root / "other.md"))}
        for label, (name, call_path) in cases.items():
            with self.subTest(label):
                lines = bare_call(name, call_path, 30, "c1")
                self.assertIsNotNone(self.seen_by(lines))

    def test_a_bare_read_is_not_named_as_the_writer(self):
        log_path = str(self.shared_log)
        lines = bare_call("Read", log_path, 10, "r1")
        self.transcript("first-id", lines)
        reason = self.run_hook(self.shared_log, self.transcript("second-id", []))
        self.assertIn("no live Claude session's Write, Edit or Bash edit record of it was found", reason)
        self.assertNotIn("first-id", reason)

    def test_a_main_session_with_a_recorded_read_does_not_load_script_utils(self):
        path = str(self.shared_log)
        pending_write = with_changes(call_line("w", "Write", path, 40), type="api-request-blob")
        second = self.transcript("second-id", [call_line("r0", "Read", path, 20), result_line(path, 30, "read"),
                                               pending_write])
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import unread_overwrite; "
                "reason = unread_overwrite.unread_overwrite_reason(sys.argv[2], {'transcript_path': sys.argv[3]}); "
                "print(reason is None, 'script_utils' in sys.modules, 'session_registry' in sys.modules)")
        env = dict(os.environ, CLAUDE_CONFIG_DIR=str(self.config_dir))
        process = subprocess.run([sys.executable, "-c", code, str(toolkit_paths.LIB_DIR), str(self.shared_log),
                                  str(second)], capture_output=True, text=True, env=env, check=False)
        self.assertEqual(process.stdout.strip(), "True False False", process.stderr)

    def test_a_recorded_read_then_a_pending_call_lets_the_write_through(self):
        path = str(self.shared_log)
        refused = bare_result_line("w1", 40, toolUseResult="Error: refused", is_error=True)
        cases = {"pending": [result_line(path, 30, "read"), call_line("w1", "Write", path, 40)],
                 "refused": [result_line(path, 30, "read"), call_line("w1", "Write", path, 40), refused]}
        for label, lines in cases.items():
            with self.subTest(label):
                self.assertIsNone(self.seen_by(lines), label)

    def test_the_latest_call_decides_when_an_earlier_one_has_a_fresh_result(self):
        path = str(self.shared_log)
        cases = {
            "two complete calls": [*bare_call("Read", path, 30, "r1"), *bare_call("Read", path, -30, "r2")],
            "results out of order": [call_line("r1", "Read", path, 30), call_line("r2", "Read", path, -30),
                                     bare_result_line("r2", -30), bare_result_line("r1", 30)],
            "recorded read then a stale call": [result_line(path, 30, "read"), *bare_call("Read", path, -30, "r1")],
        }
        for label, lines in cases.items():
            with self.subTest(label):
                self.assertIsNotNone(self.seen_by(lines), label)

    def test_a_call_made_before_the_recorded_result_is_not_paired_with_a_later_bare_result(self):
        path = str(self.shared_log)
        lines = [call_line("r1", "Read", path, -40), result_line(path, -30, "read"), bare_result_line("r1", 30)]
        self.assertIsNotNone(self.seen_by(lines))

    def test_two_reads_of_one_path_on_one_line_are_paired_by_their_own_ids(self):
        path = str(self.shared_log)
        first_call = call_line("a", "Read", path, 30)
        second_call = call_line("b", "Read", path, 30)
        call = two_call_line(first_call, second_call)
        only_a = [call, bare_result_line("a", 30)]
        a_fresh_b_stale = [call, bare_result_line("a", 30), bare_result_line("b", -30)]
        self.assertIsNone(self.seen_by(only_a))
        self.assertIsNotNone(self.seen_by(a_fresh_b_stale))

    def test_an_integer_call_id_is_not_paired(self):
        path = str(self.shared_log)
        lines = [call_line(5, "Read", path, 30), bare_result_line(5, 30)]
        self.assertIsNotNone(self.seen_by(lines))

    def result_with_content(self, call_id, content):
        result = json.loads(bare_result_line(call_id, 30))
        result["message"]["content"][0]["content"] = content
        return json.dumps(result, separators=(",", ":"))

    def test_a_result_that_is_not_an_error_counts_whatever_its_content(self):
        path = str(self.shared_log)
        image = [{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "AAAA"}}]
        unchanged = "File unchanged since last read. The content from the earlier Read is still current."
        results = {"is_error false": bare_result_line("r1", 30, is_error=False),
                   "image blocks": self.result_with_content("r1", image),
                   "unchanged file text": self.result_with_content("r1", unchanged)}
        for label, result in results.items():
            with self.subTest(label):
                lines = [call_line("r1", "Read", path, 30), result]
                self.assertIsNone(self.seen_by(lines), label)

    def test_a_read_through_a_symlink_or_a_relative_spelling_does_not_count_when_bare(self):
        link = self.root / "link.md"
        link.symlink_to(self.shared_log)
        spellings = {"symlink": str(link), "relative": os.path.relpath(self.shared_log)}
        for label, spelling in spellings.items():
            with self.subTest(label):
                lines = bare_call("Read", spelling, 30, "r1")
                self.assertIsNotNone(self.seen_by(lines), label)

    def test_a_transcript_that_vanishes_in_the_writer_lookup_is_skipped(self):
        path = str(self.shared_log)
        first = self.transcript("first-id", [result_line(path, 10, "write")])
        second = self.transcript("second-id", [])
        real_stamp = unread_overwrite.last_result_stamp

        def vanishing(transcript, file_path, kinds):
            if pathlib.Path(transcript) == first:
                raise FileNotFoundError(str(transcript))
            return real_stamp(transcript, file_path, kinds)

        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.config_dir)}), \
                mock.patch.object(unread_overwrite, "last_result_stamp", side_effect=vanishing):
            reason = unread_overwrite.unread_overwrite_reason(path,
                                                              {"transcript_path": str(second)})
        self.assertIn("no live Claude session's Write", reason)
        self.assertNotIn("could not be looked up", reason)

    def test_a_bare_write_or_edit_names_its_writer(self):
        for name in ("Write", "Edit"):
            with self.subTest(name):
                self.setUp()
                first = self.transcript("first-id", [], modified=FILE_MTIME - 100)
                lines = bare_call(name, str(self.shared_log), 10, "w1")
                agent = self.subagent_transcript(first, "abc", lines)
                os.utime(agent, (FILE_MTIME + 100, FILE_MTIME + 100))
                reason = self.run_hook(self.shared_log, self.transcript("second-id", []))
                self.assertIn("subagent abc of first-id", reason)

    def test_a_bare_result_with_an_unreadable_timestamp_is_reported(self):
        path = str(self.shared_log)
        for label, change in {"missing": None, "number": 5, "unparseable": "soon"}.items():
            with self.subTest(label):
                result = with_changes(bare_result_line("r1", 30), timestamp=change)
                second = self.transcript("second-id", [call_line("r1", "Read", path, 30), result])
                process = self.run_raw({"tool_name": "Write", "tool_input": {"file_path": path, "content": "x"},
                                        "transcript_path": str(second)})
                self.assertEqual(process.returncode, 0, process.stderr)
                self.assertEqual(process.stdout.strip(), "", label)
                self.assertIn("the unread-overwrite check crashed", process.stderr)
                self.assertIn(str(second), process.stderr)

    def test_a_bare_writer_line_with_an_unreadable_timestamp_keeps_the_deny(self):
        path = str(self.shared_log)
        result = with_changes(bare_result_line("w1", 10), timestamp="soon")
        first = self.transcript("first-id", [call_line("w1", "Write", path, 10), result])
        reason = self.run_hook(self.shared_log, self.transcript("second-id", []))
        self.assertIn("writer could not be looked up (TranscriptStampError", reason)
        self.assertIn(str(first), reason)


if __name__ == "__main__":
    unittest.main()
