"""Tests for lib/run_transcripts.py: transcripts, workers and bench children of a session."""
import json
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

from toolkit_paths import LIB_DIR, REVIEW_DIR

sys.path.insert(0, str(REVIEW_DIR))
sys.path.insert(0, str(LIB_DIR))
import review_loop_calls
import run_transcripts

PARENT = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
WORKER = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
BENCH = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"


def head(parent, title=None, setting=None):
    session = {"id": parent, "type": "claude_code_session", "started": "2026-11-29T10:00:00.000Z",
               "via": "subprocess"}
    rows = [{"type": "derived-from", "sessions": [session]}]
    if title:
        rows.append({"type": "custom-title", "customTitle": title})
    if setting:
        rows.append({"type": "agent-setting", "agentSetting": setting})
    rows.append({"type": "user", "message": {"role": "user", "content": "hi"}})
    return "".join(json.dumps(row) + "\n" for row in rows)


class RunTranscriptsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patch = mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": self.tmp.name})
        patch.start()
        self.addCleanup(patch.stop)
        self.project = pathlib.Path(self.tmp.name) / "projects" / "-p"
        self.project.mkdir(parents=True)

    def put(self, relative, text):
        file = self.project / relative
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)
        return file

    def test_subagents_meta_and_missing_meta(self):
        self.put(f"{PARENT}.jsonl", '{"type": "user"}\n')
        self.put(f"{PARENT}/subagents/agent-1.jsonl", "{}\n")
        self.put(f"{PARENT}/subagents/agent-1.meta.json", '{"agentType": "coder"}')
        self.put(f"{PARENT}/subagents/agent-2.jsonl", "{}\n")
        found = run_transcripts.every_transcript_of(PARENT)
        by_name = {item.path.name: item.agent_type for item in found}
        self.assertEqual(by_name, {f"{PARENT}.jsonl": run_transcripts.TOP_LEVEL, "agent-1.jsonl": "coder",
                                   "agent-2.jsonl": run_transcripts.UNKNOWN_AGENT_TYPE})

    def test_no_subagents(self):
        self.put(f"{PARENT}.jsonl", '{"type": "user"}\n')
        found = run_transcripts.every_transcript_of(PARENT)
        self.assertEqual(len(found), 1)

    def test_worker_and_bench(self):
        self.put(f"{PARENT}.jsonl", '{"type": "user"}\n')
        self.put(f"{WORKER}.jsonl", head(PARENT, "child of fixer (coder pass)", "fix-agent"))
        self.put(f"{BENCH}.jsonl", head(PARENT))
        files = run_transcripts.collect_run_files([PARENT], run_transcripts.HeadCache())
        agent_types = sorted(item.agent_type for item in files.transcripts)
        self.assertIn("worker: coder pass fix-agent", agent_types)
        self.assertEqual(files.bench_count, 1)
        self.assertGreater(files.bench_bytes, 0)

    def test_the_review_loop_names_its_child_session_with_the_worker_title_start(self):
        commands = []

        def replying_process(command, *_args, **_kwargs):
            commands.append(command)
            return 0, json.dumps({"result": "done"}), ""

        out = pathlib.Path(self.tmp.name)
        self.addCleanup(review_loop_calls.CALLS.clear)
        with mock.patch.multiple(review_loop_calls.script_utils, run_process=replying_process,
                                 preloaded_skills_prompt=lambda _agent: ""):
            review_loop_calls.claude_call_reply("coder1", "prompt", self.project, out, guarded=False)

        title = commands[0][commands[0].index("--name") + 1]
        self.assertTrue(title.startswith(run_transcripts.WORKER_TITLE_START), title)

    def test_worker_of_worker_found(self):
        self.put(f"{PARENT}.jsonl", '{"type": "user"}\n')
        self.put(f"{WORKER}.jsonl", head(PARENT, "child of a (x)"))
        self.put(f"{BENCH}.jsonl", head(WORKER, "child of b (y)"))
        files = run_transcripts.collect_run_files([PARENT], run_transcripts.HeadCache())
        self.assertEqual(len(files.transcripts), 3)

    def test_stored_and_other_files(self):
        self.put(f"{PARENT}.jsonl", '{"type": "user"}\n')
        self.put(f"{PARENT}/tool-results/abc.txt", "stored")
        self.put(f"{PARENT}/notes.bin", "zz")
        files = run_transcripts.collect_run_files([PARENT], run_transcripts.HeadCache())
        self.assertEqual([p.name for p in files.stored], ["abc.txt"])
        self.assertEqual([(p.session_id, p.project) for p in files.stored], [(PARENT, "-p")])
        self.assertEqual([p.name for p, _size in files.other_files], ["notes.bin"])

    def test_stored_name_is_the_path_below_tool_results_and_each_project_is_kept(self):
        self.put(f"{PARENT}/tool-results/sub/deep.txt", "one")
        other = self.project.parent / "-q" / PARENT / "tool-results" / "deep.txt"
        other.parent.mkdir(parents=True)
        other.write_text("two")
        stored = run_transcripts.stored_results(PARENT)
        self.assertEqual([(item.project, item.name) for item in stored], [("-p", "sub/deep.txt"), ("-q", "deep.txt")])
        self.assertEqual(run_transcripts.stored_file_paths(PARENT, "deep.txt"), [other])

    def test_a_workers_own_subagent_is_read_with_the_worker(self):
        self.put(f"{PARENT}.jsonl", '{"type": "user"}\n')
        self.put(f"{WORKER}.jsonl", head(PARENT, "child of a (x)"))
        self.put(f"{WORKER}/subagents/agent-w1.jsonl", "{}\n")
        files = run_transcripts.collect_run_files([PARENT], run_transcripts.HeadCache())
        self.assertEqual(sorted(item.path.name for item in files.transcripts),
                         sorted([f"{PARENT}.jsonl", f"{WORKER}.jsonl", "agent-w1.jsonl"]))

    def test_stored_file_paths_skips_a_name_that_leaves_the_tool_results_folder(self):
        self.put(f"{PARENT}/tool-results/inside.txt", "in")
        outside = self.put(f"{PARENT}/secret.txt", "out")
        self.assertEqual(run_transcripts.stored_file_paths(PARENT, "../secret.txt"), [])
        outside_name = str(outside)
        self.assertEqual(run_transcripts.stored_file_paths(PARENT, outside_name), [])
        link = self.project / PARENT / "tool-results" / "link.txt"
        link.symlink_to(outside)
        self.assertEqual(run_transcripts.stored_file_paths(PARENT, "link.txt"), [])
        self.assertEqual([p.name for p in run_transcripts.stored_file_paths(PARENT, "inside.txt")], ["inside.txt"])

    def test_head_rows_never_reads_a_line_past_the_limit(self):
        long_line = json.dumps({"type": "custom-title", "customTitle": "x" * (run_transcripts.HEAD_BYTES + 10)})
        file = self.put("long.jsonl", '{"type": "agent-setting", "agentSetting": "a"}\n' + long_line + "\n")
        rows = run_transcripts.head_rows(file)
        self.assertEqual([row["type"] for row in rows], ["agent-setting"])

    def test_head_cache_reads_a_file_once(self):
        file = self.put(f"{WORKER}.jsonl", head(PARENT, "child of a (x)"))
        heads = run_transcripts.HeadCache()
        with mock.patch.object(run_transcripts, "head_rows", wraps=run_transcripts.head_rows) as reader:
            heads.rows(file)
            heads.rows(file)
        self.assertEqual(reader.call_count, 1)
        self.assertIsNone(heads.rows(self.project / "missing.jsonl"))

    def test_child_file_older_than_the_parent_start_is_not_read(self):
        self.put(f"{PARENT}.jsonl", '{"type": "user", "timestamp": "2026-11-29T10:00:00.000Z"}\n')
        old_child = self.put(f"{WORKER}.jsonl", head(PARENT, "child of a (x)"))
        os.utime(old_child, (1000.0, 1000.0))
        files = run_transcripts.collect_run_files([PARENT], run_transcripts.HeadCache())
        self.assertEqual([item.session_id for item in files.transcripts], [PARENT])

    def test_since_epoch_leaves_out_a_worker_not_written_since_then_and_keeps_a_newer_one(self):
        self.put(f"{PARENT}.jsonl", '{"type": "user"}\n')
        old_child = self.put(f"{WORKER}.jsonl", head(PARENT, "child of a (x)"))
        os.utime(old_child, (1000.0, 1000.0))
        new_child = self.put(f"{BENCH}.jsonl", head(PARENT, "child of b (y)"))
        os.utime(new_child, (5000.0, 5000.0))
        files = run_transcripts.collect_run_files([PARENT], run_transcripts.HeadCache(), 2000.0)
        found = {item.session_id for item in files.transcripts}
        self.assertNotIn(WORKER, found, "a worker last written before the window")
        self.assertIn(BENCH, found, "a worker written inside the window")

    def test_stored_file_paths_with_a_name_too_long_for_the_disk_finds_nothing(self):
        self.put(f"{PARENT}/tool-results/inside.txt", "in")
        self.assertEqual(run_transcripts.stored_file_paths(PARENT, "n" * 300), [])

    def test_a_review_loop_title_is_read_as_a_worker(self):
        self.put(f"{PARENT}.jsonl", '{"type": "user"}\n')
        self.put(f"{WORKER}.jsonl", head(PARENT, "child of lane-a (coder pass)"))
        files = run_transcripts.collect_run_files([PARENT], run_transcripts.HeadCache())
        agent_types = sorted(item.agent_type for item in files.transcripts)
        self.assertIn("worker: coder pass unknown", agent_types)

    def test_title_bracket_and_file_facts_of_a_missing_file(self):
        self.assertEqual(run_transcripts.title_bracket("child of a (coder pass)"), "coder pass")
        self.assertIsNone(run_transcripts.title_bracket("no bracket"))
        missing = self.project / "missing.jsonl"
        self.assertEqual(run_transcripts.file_size_or_zero(missing), 0)
        self.assertEqual(run_transcripts.file_mtime_or_zero(missing), 0.0)
        present = self.put("present.jsonl", "abc")
        self.assertEqual(run_transcripts.file_size_or_zero(present), 3)

    def test_unknown_parent_start_cuts_nothing(self):
        self.put(f"{PARENT}.jsonl", '{"type": "user"}\n')
        old_child = self.put(f"{WORKER}.jsonl", head(PARENT, "child of a (x)"))
        os.utime(old_child, (1000.0, 1000.0))
        files = run_transcripts.collect_run_files([PARENT], run_transcripts.HeadCache())
        self.assertEqual(len(files.transcripts), 2)


if __name__ == "__main__":
    unittest.main()
