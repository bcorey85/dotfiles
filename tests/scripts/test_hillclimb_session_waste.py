"""Tests for tools/hillclimb_session_waste.py: per-source startup, hook, load, repeat and refused token totals."""

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

from toolkit_paths import TOOLS_DIR

SCRIPT = pathlib.Path(os.environ.get("HILLCLIMB_SESSION_WASTE_PATH") or TOOLS_DIR / "hillclimb_session_waste.py")


class HillclimbSessionWasteTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name)
        self.projects = self.root / "projects"
        self.projects.mkdir()

    def run_script(self, *args):
        env = {**os.environ, "CLAUDE_CONFIG_DIR": str(self.root)}
        return subprocess.run(
            [sys.executable, str(SCRIPT), *map(str, args)], env=env, capture_output=True, text=True, timeout=60
        )

    def test_totals_each_source_once_per_request_with_fresh_apart_from_cache_read(self):
        project = self.projects / "-home-u-repo"
        project.mkdir()
        # 40 chars = 10 tokens; 80 chars = 20 tokens.
        instr_text = "a" * 40
        hook_text = "h" * 80
        skill_text = "s" * 40
        rows = [
            # Startup instructions (10 tok) enters before request 1 -> 10 fresh on req1, 10 cache_read on req2 & req3.
            {
                "type": "attachment",
                "attachment": {
                    "type": "instructions",
                    "files": [{"path": "/tmp/proj/CLAUDE.md", "type": "project", "content": instr_text}],
                },
            },
            # Hook text (20 tok) enters before request 1 -> 20 fresh on req1, 20 cache_read on req2 & req3.
            {
                "type": "attachment",
                "attachment": {
                    "type": "hook_additional_context",
                    "hookName": "my-hook",
                    "content": [hook_text],
                },
            },
            # Skill load (10 tok) enters before request 1 -> 10 fresh on req1, 10 cache_read on req2 & req3.
            {
                "type": "attachment",
                "attachment": {
                    "type": "invoked_skills",
                    "skills": [{"name": "demo-skill", "content": skill_text}],
                },
            },
            # Request 1 (opus): calls Read(x.py).
            {
                "type": "assistant",
                "message": {
                    "id": "m1",
                    "model": "opus",
                    "content": [{"type": "tool_use", "id": "t1", "name": "Read", "input": {"file": "x.py"}}],
                },
            },
            {
                "type": "user",
                "message": {
                    "role": "user",
                    "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}],
                },
            },
            # Request 2 (opus): repeats identical Read(x.py) AND issues a Bash call that gets refused by a gate.
            {
                "type": "assistant",
                "message": {
                    "id": "m2",
                    "model": "opus",
                    "content": [
                        {"type": "tool_use", "id": "t2", "name": "Read", "input": {"file": "x.py"}},
                        {"type": "tool_use", "id": "t3", "name": "Bash", "input": {"cmd": "git push"}},
                    ],
                },
            },
            {
                "type": "user",
                "message": {
                    "role": "user",
                    "content": [
                        {"type": "tool_result", "tool_use_id": "t2", "content": "ok"},
                        {
                            "type": "tool_result",
                            "tool_use_id": "t3",
                            "is_error": True,
                            "content": "blocked by git-discipline-gate",
                        },
                    ],
                },
            },
            # Request 3 (sonnet): repeat:Read and refused:git-discipline-gate enter fresh on sonnet;
            # earlier sources charge cache_read on sonnet.
            {
                "type": "assistant",
                "message": {
                    "id": "m3",
                    "model": "sonnet",
                    "content": [{"type": "text", "text": "done"}],
                },
            },
            # Compaction clears active context; Request 4 adds nothing to pre-compaction sources.
            {"type": "system", "subtype": "compact_boundary"},
            {
                "type": "assistant",
                "message": {
                    "id": "m4",
                    "model": "sonnet",
                    "content": [{"type": "text", "text": "after compact"}],
                },
            },
        ]
        (project / "11111111-1111-4111-8111-111111111111.jsonl").write_text(
            "\n".join(json.dumps(r) for r in rows) + "\n"
        )

        done = self.run_script("--days", "7", "--json")
        self.assertEqual(done.returncode, 0, done.stderr)
        data = json.loads(done.stdout)
        by_source = {item["source"]: item for item in data["sources"]}

        self.assertEqual(
            by_source["startup:instructions:project-claude-md"]["models"],
            {"opus": {"fresh": 10, "cache_read": 10}, "sonnet": {"fresh": 0, "cache_read": 10}},
        )
        self.assertEqual(
            by_source["hook:my-hook"]["models"],
            {"opus": {"fresh": 20, "cache_read": 20}, "sonnet": {"fresh": 0, "cache_read": 20}},
        )
        self.assertEqual(
            by_source["skill:demo-skill"]["models"],
            {"opus": {"fresh": 10, "cache_read": 10}, "sonnet": {"fresh": 0, "cache_read": 10}},
        )
        self.assertEqual(by_source["repeat:Read"]["sessions"], 1)
        self.assertGreater(by_source["repeat:Read"]["models"]["sonnet"]["fresh"], 0)
        self.assertEqual(by_source["repeat:Read"]["models"]["sonnet"]["cache_read"], 0)
        self.assertEqual(by_source["refused:git-discipline-gate"]["sessions"], 1)
        self.assertGreater(by_source["refused:git-discipline-gate"]["models"]["sonnet"]["fresh"], 0)
        self.assertEqual(by_source["refused:git-discipline-gate"]["models"]["sonnet"]["cache_read"], 0)


if __name__ == "__main__":
    unittest.main()
