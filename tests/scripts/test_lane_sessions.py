"""Tests for lib/lane_sessions.py: the lane sessions a session started."""

import json
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

from toolkit_paths import LIB_DIR

sys.path.insert(0, str(LIB_DIR))
import lane_entries
import lane_sessions
import run_transcripts
import transcript_time

MAIN = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
LANE = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
NESTED = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"
FORKED = "dddddddd-dddd-4ddd-8ddd-dddddddddddd"
PARENT = "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee"
CALL_TIME = "2026-11-29T10:00:00.000Z"
CALL_EPOCH = transcript_time.epoch_of_timestamp(CALL_TIME)
SINCE_EPOCH = CALL_EPOCH + 7200
FILLER = {"type": "user", "message": {"role": "user", "content": "x" * 1000}}


def call_row(command):
    return {
        "type": "assistant",
        "timestamp": CALL_TIME,
        "message": {
            "role": "assistant",
            "content": [{"type": "tool_use", "name": "Bash", "input": {"command": command}}],
        },
    }


def with_message_id(row, message_id):
    row["message"]["id"] = message_id
    return row


def user_row(branch):
    return {"type": "user", "gitBranch": branch, "message": {"role": "user", "content": "x"}}


def derived_row(parent, via):
    return {
        "type": "derived-from",
        "sessions": [{"id": parent, "type": "claude_code_session", "started": CALL_TIME, "via": via}],
    }


def lines(*rows):
    return "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in rows)


def scan_of(session):
    return lane_sessions.lane_sessions(session, run_transcripts.HeadCache())


class LaneSessionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patch = mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": self.tmp.name})
        patch.start()
        self.addCleanup(patch.stop)
        entries = mock.patch.object(lane_entries, "all_entries", return_value=[])
        self.entries = entries.start()
        self.addCleanup(entries.stop)
        self.project = pathlib.Path(self.tmp.name) / "projects" / "-p"
        self.project.mkdir(parents=True)

    def put(self, session, *rows, project=None, mtime=CALL_EPOCH + 3600):
        folder = project or self.project
        folder.mkdir(parents=True, exist_ok=True)
        file = folder / f"{session}.jsonl"
        text = lines(*rows)
        file.write_text(text)
        os.utime(file, (mtime, mtime))
        return file

    def test_no_lane(self):
        self.put(MAIN, call_row("ls"))
        scan = scan_of(MAIN)
        self.assertEqual((scan.sessions, scan.branches_without_session), ([], []))

    def test_lane_found_from_call(self):
        self.put(MAIN, call_row("herdr-worktree fix/one --prompt 'go there'"))
        self.put(LANE, user_row("fix/one"))
        scan = scan_of(MAIN)
        self.assertEqual(scan.sessions, [LANE])

    def test_call_with_no_session_is_named(self):
        self.put(MAIN, call_row("herdr-worktree fix/gone"))
        scan = scan_of(MAIN)
        self.assertEqual(scan.branches_without_session, ["fix/gone"])

    def test_call_after_until_is_skipped_before_its_branch_is_read(self):
        self.put(MAIN, call_row('herdr-worktree "$b"'))
        with self.assertRaises(lane_sessions.LaneBranchError):
            scan_of(MAIN)
        scan = lane_sessions.lane_sessions(MAIN, run_transcripts.HeadCache(), CALL_EPOCH - 1)
        self.assertEqual((scan.sessions, scan.branches_without_session), ([], []))

    def test_entry_started_after_until_is_skipped(self):
        self.entries.return_value = [
            {"orchestrator": MAIN, "branch": "fix/a", "session_id": LANE, "started_at": "2026-11-29T09:00:00Z"}
        ]
        self.put(MAIN, call_row("ls"))
        self.put(LANE, user_row("fix/a"))
        started = transcript_time.epoch_of_timestamp("2026-11-29T09:00:00Z")
        before = lane_sessions.lane_sessions(MAIN, run_transcripts.HeadCache(), started - 1)
        self.assertEqual((before.sessions, before.branches_without_session), ([], []))
        at = lane_sessions.lane_sessions(MAIN, run_transcripts.HeadCache(), started)
        self.assertEqual(at.sessions, [LANE])

    def test_entry_with_session_and_entry_without_session_id(self):
        self.entries.return_value = [
            {"orchestrator": MAIN, "branch": "fix/a", "session_id": LANE, "started_at": "2026-11-29T09:00:00Z"},
            {"orchestrator": MAIN, "branch": "fix/c", "started_at": "2026-11-29T09:30:00Z"},
            {"orchestrator": "other", "branch": "fix/b", "session_id": FORKED},
        ]
        self.put(MAIN, call_row("ls"))
        self.put(LANE, user_row("fix/a"))
        scan = scan_of(MAIN)
        self.assertEqual(scan.sessions, [LANE], "another orchestrator's lane is not this session's")
        self.assertEqual(scan.branches_without_session, ["fix/c"])

    def test_entry_whose_session_id_has_no_transcript_is_named(self):
        self.entries.return_value = [
            {"orchestrator": MAIN, "branch": "fix/a", "session_id": LANE, "started_at": "2026-11-29T09:00:00Z"}
        ]
        self.put(MAIN, call_row("ls"))
        scan = scan_of(MAIN)
        self.assertEqual(scan.branches_without_session, ["fix/a"])

    def test_forked_lane_matched_by_any_row(self):
        self.put(MAIN, call_row("herdr-worktree --fork fix/two"))
        self.put(FORKED, derived_row(MAIN, "fork"), user_row("master"), user_row("fix/two"))
        scan = scan_of(MAIN)
        self.assertEqual(scan.sessions, [FORKED])

    def test_fork_skips_the_calls_it_inherited_and_keeps_its_own(self):
        inherited = with_message_id(call_row("herdr-worktree fix/parent"), "msg_parent")
        inherited_dollar = with_message_id(call_row("herdr-worktree $BRANCH"), "msg_dollar")
        own = with_message_id(call_row("herdr-worktree fix/own"), "msg_own")
        self.put(MAIN, inherited, inherited_dollar)
        self.put(LANE, user_row("fix/parent"))
        self.put(NESTED, user_row("fix/own"))
        self.put(FORKED, derived_row(MAIN, "fork"), inherited, inherited_dollar, own)
        self.assertEqual(
            scan_of(FORKED).sessions,
            [NESTED],
            "the parent's lane is not the fork's, and its `$` call does not stop the fork",
        )

    def test_fork_with_only_inherited_calls_has_no_lane(self):
        inherited = with_message_id(call_row("herdr-worktree fix/parent"), "msg_parent")
        self.put(MAIN, inherited)
        self.put(LANE, user_row("fix/parent"))
        self.put(FORKED, derived_row(MAIN, "fork"), inherited)
        scan = scan_of(FORKED)
        self.assertEqual((scan.sessions, scan.branches_without_session), ([], []))

    def test_fork_link_after_the_inherited_rows_still_skips_them(self):
        inherited = with_message_id(call_row("herdr-worktree fix/parent"), "msg_parent")
        self.put(MAIN, inherited)
        self.put(LANE, user_row("fix/parent"))
        self.put(FORKED, user_row("master"), inherited, derived_row(MAIN, "fork"))
        scan = scan_of(FORKED)
        self.assertEqual(
            (scan.sessions, scan.branches_without_session),
            ([], []),
            "a fork link that follows the inherited rows still marks them as the parent's",
        )

    def test_fork_link_after_the_first_rows_makes_a_fork_whose_any_row_holds_the_branch(self):
        self.put(MAIN, call_row("herdr-worktree fix/two"))
        self.put(FORKED, user_row("master"), user_row("fix/two"), derived_row(MAIN, "fork"))
        self.assertEqual(
            scan_of(MAIN).sessions, [FORKED], "a fork link that follows the inherited rows is read from the whole file"
        )

    def test_a_fork_link_in_a_subprocess_child_does_not_make_it_a_lane(self):
        self.put(MAIN, call_row("herdr-worktree fix/one"))
        self.put(LANE, derived_row(MAIN, "subprocess"), user_row("fix/one"), derived_row(MAIN, "fork"))
        scan = scan_of(MAIN)
        self.assertEqual(scan.sessions, [], "a child stays left out when it also holds a fork link")

    def test_dollar_branch_stops(self):
        self.put(MAIN, call_row("herdr-worktree $BRANCH"))
        with self.assertRaises(lane_sessions.LaneBranchError):
            scan_of(MAIN)

    def test_backtick_branch_stops_and_the_message_holds_the_row_number_not_the_command(self):
        self.put(MAIN, call_row("ls"), call_row("herdr-worktree `cat secret-branch-file`"))
        with self.assertRaises(lane_sessions.LaneBranchError) as raised:
            scan_of(MAIN)
        self.assertIn("row 2", str(raised.exception))
        self.assertNotIn("secret-branch-file", str(raised.exception))

    def test_branch_word_the_shell_expands_stops(self):
        for word in ("~/x", "fix/*", "fix/?", "fix/[a]", "fix/{a,b}", "=ls", "fix/(a)"):
            with self.subTest(word), self.assertRaises(lane_sessions.LaneBranchError, msg=word):
                lane_sessions.call_branch([word], 3)

    def test_file_not_newer_than_the_call_is_not_the_lane(self):
        self.put(MAIN, call_row("herdr-worktree fix/one"))
        self.put(LANE, user_row("fix/one"), mtime=CALL_EPOCH)
        scan = scan_of(MAIN)
        self.assertEqual((scan.sessions, scan.branches_without_session), ([], ["fix/one"]))

    def test_subprocess_child_is_not_the_lane(self):
        self.put(MAIN, call_row("herdr-worktree fix/one"))
        self.put(LANE, derived_row(MAIN, "subprocess"), user_row("fix/one"))
        scan = scan_of(MAIN)
        self.assertEqual(scan.sessions, [])

    def test_lanes_of_a_lane_are_not_followed(self):
        self.put(MAIN, call_row("herdr-worktree fix/one"))
        self.put(LANE, user_row("fix/one"), call_row("herdr-worktree fix/nested"))
        self.put(NESTED, user_row("fix/nested"))
        scan = scan_of(MAIN)
        self.assertEqual((scan.sessions, scan.branches_without_session), ([LANE], []))

    def test_entry_and_call_for_one_branch_give_one_branch_with_the_earliest_start(self):
        self.entries.return_value = [{"orchestrator": MAIN, "branch": "fix/one", "started_at": "2026-11-29T09:00:00Z"}]
        self.put(MAIN, call_row("herdr-worktree fix/one"))
        self.put(LANE, user_row("fix/one"), mtime=CALL_EPOCH - 1800)
        scan = scan_of(MAIN)
        self.assertEqual((scan.sessions, scan.branches_without_session), ([LANE], []))

    def test_call_in_a_second_project_folder_of_the_session_is_found(self):
        second = pathlib.Path(self.tmp.name) / "projects" / "-q"
        self.put(MAIN, call_row("herdr-worktree fix/one"), project=second)
        self.put(LANE, user_row("fix/one"))
        scan = scan_of(MAIN)
        self.assertEqual(scan.sessions, [LANE])

    def test_unreadable_lane_entries_give_a_note(self):
        self.entries.side_effect = lane_entries.LaneFileError("lane.json", "branch", "a string")
        self.put(MAIN, call_row("ls"))
        scan = scan_of(MAIN)
        self.assertEqual(scan.sessions, [])
        self.assertEqual(len(scan.notes), 1)
        self.assertIn("lane.json", scan.notes[0])

    def scan_since(self, session):
        return lane_sessions.lane_sessions(session, run_transcripts.HeadCache(), None, SINCE_EPOCH)

    def test_a_subagent_file_written_in_the_window_under_an_old_lane_is_found(self):
        self.put(MAIN, call_row("herdr-worktree fix/one"), mtime=SINCE_EPOCH + 60)
        self.put(LANE, user_row("fix/one"))
        self.put("agent-1", user_row("fix/one"), project=self.project / LANE / "subagents", mtime=SINCE_EPOCH + 60)
        scan = self.scan_since(MAIN)
        self.assertEqual(scan.sessions, [LANE])
        found = [transcript.path.name for transcript in run_transcripts.every_transcript_of(LANE)]
        self.assertIn("agent-1.jsonl", found)

    def test_a_branch_first_seen_past_256_kib_links_its_lane(self):
        self.put(MAIN, call_row("herdr-worktree fix/one"))
        self.put(LANE, *[FILLER] * 300, user_row("fix/one"))
        self.assertEqual(scan_of(MAIN).sessions, [LANE])

    def test_an_old_fork_parent_is_not_opened_and_its_lanes_join_with_a_note(self):
        inherited = with_message_id(call_row("herdr-worktree fix/parent"), "msg_parent")
        self.put(PARENT, inherited, mtime=SINCE_EPOCH - 60)
        self.put(LANE, user_row("fix/parent"), mtime=SINCE_EPOCH + 60)
        self.put(FORKED, derived_row(PARENT, "fork"), inherited, mtime=SINCE_EPOCH + 120)
        scan = self.scan_since(FORKED)
        self.assertEqual(scan.sessions, [LANE])
        notes = [note for note in scan.notes if "fork parent" in note]
        self.assertEqual(len(notes), 1)
        self.assertIn("not read", notes[0])

    def test_an_old_copy_of_the_sessions_own_transcript_is_skipped_with_a_note(self):
        other_project = self.project.parent / "-other"
        self.put(MAIN, call_row("herdr-worktree fix/one"), mtime=SINCE_EPOCH - 60)
        self.put(MAIN, call_row("ls"), project=other_project, mtime=SINCE_EPOCH + 60)
        self.put(LANE, user_row("fix/one"), mtime=SINCE_EPOCH + 60)
        scan = self.scan_since(MAIN)
        self.assertEqual(scan.sessions, [])
        notes = [note for note in scan.notes if MAIN in note and "not read" in note]
        self.assertEqual(len(notes), 1)

    def test_a_fork_parent_with_one_old_and_one_live_copy_gets_one_note_and_keeps_its_live_rows_inherited(self):
        other_project = self.project.parent / "-other"
        old_row = with_message_id(call_row("herdr-worktree fix/old"), "msg_old")
        live_row = with_message_id(call_row("herdr-worktree fix/live"), "msg_live")
        self.put(PARENT, old_row, mtime=SINCE_EPOCH - 60)
        self.put(PARENT, live_row, project=other_project, mtime=SINCE_EPOCH + 60)
        self.put(LANE, user_row("fix/old"), mtime=SINCE_EPOCH + 60)
        self.put(NESTED, user_row("fix/live"), mtime=SINCE_EPOCH + 60)
        self.put(FORKED, derived_row(PARENT, "fork"), old_row, live_row, mtime=SINCE_EPOCH + 120)
        scan = self.scan_since(FORKED)
        self.assertEqual(scan.sessions, [LANE])
        notes = [note for note in scan.notes if "fork parent" in note]
        self.assertEqual(len(notes), 1)
        self.assertIn(PARENT, notes[0])

    def test_a_search_that_stops_at_the_cap_hands_back_one_note_per_session(self):
        self.put(MAIN, call_row("herdr-worktree fix/one"), call_row("herdr-worktree fix/two"))
        self.put(LANE, *[FILLER] * 5, user_row("fix/one"))
        with mock.patch.object(lane_sessions, "BRANCH_SEARCH_BYTES", 2000):
            scan = scan_of(MAIN)
        stopped = [note for note in scan.notes if "lane search stopped" in note]
        self.assertEqual(len(stopped), 1)
        self.assertIn("2000 bytes", stopped[0])

    def test_an_old_lane_file_with_the_branch_past_the_cap_is_not_linked_and_hands_back_one_note(self):
        self.put(MAIN, call_row("herdr-worktree fix/one"), mtime=SINCE_EPOCH + 60)
        self.put(LANE, *[FILLER] * 5, user_row("fix/one"), mtime=SINCE_EPOCH - 60)
        self.put(FORKED, derived_row(MAIN, "fork"), *[FILLER] * 5, user_row("fix/one"), mtime=SINCE_EPOCH - 60)
        with mock.patch.object(lane_sessions, "BRANCH_SEARCH_BYTES", 2000):
            scan = self.scan_since(MAIN)
        self.assertEqual(scan.sessions, [])
        stopped = [note for note in scan.notes if FORKED in note]
        self.assertEqual(len(stopped), 1)

    def test_call_branch_skips_option_values_and_help(self):
        self.assertEqual(lane_sessions.call_branch(["--prompt", "words here", "fix/x", "--base", "dev"], 1), "fix/x")
        self.assertIsNone(lane_sessions.call_branch(["--help"], 1))
        self.assertIsNone(lane_sessions.call_branch([], 1))

    def test_call_branch_prompt_file_help_and_bare_flag(self):
        self.assertEqual(lane_sessions.call_branch(["--prompt-file", "f.txt", "fix/x"], 1), "fix/x")
        self.assertIsNone(lane_sessions.call_branch(["-h"], 1))
        self.assertEqual(lane_sessions.call_branch(["--fork", "fix/x"], 1), "fix/x")


if __name__ == "__main__":
    unittest.main()
