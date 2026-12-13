"""lib/herdr_agents.py: the herdr agent list as plain dicts, which agents run inside a folder, and the transcript of
an agent's session."""

import io
import os
import pathlib
import sys
import tempfile
import unittest
import unittest.mock

import toolkit_paths
from stubs import write_stub

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import herdr_agents


class HerdrAgentsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = pathlib.Path(temp.name).resolve()
        self.bin_dir = self.root / "bin"
        self.bin_dir.mkdir()
        path_env = unittest.mock.patch.dict(os.environ, {"PATH": f"{self.bin_dir}:{os.environ['PATH']}"})
        path_env.start()
        self.addCleanup(path_env.stop)

    def stub_herdr_api(self, body):
        write_stub(self.bin_dir / "herdr-api", body)

    def test_claude_agents_keeps_only_claude_agents(self):
        self.stub_herdr_api("""echo '{"result":{"agents":[{"agent":"claude","pane_id":"p1"},
            {"agent":"codex","pane_id":"p2"}]}}'""")

        self.assertEqual([{"agent": "claude", "pane_id": "p1"}], herdr_agents.claude_agents())

    def test_each_failed_call_raises_naming_the_call(self):
        cases = {
            "a non-zero exit": ("exit 1", "herdr-api agent list failed with exit 1"),
            "text that is not JSON": ("echo nope", "herdr-api agent list printed no JSON"),
            "JSON that is not an object": ("echo '[]'", "herdr-api agent list printed no JSON object"),
            "a reply with no agents list": ("echo '{\"result\":{}}'", "herdr-api agent list printed no agents list"),
        }
        for label, (body, message) in cases.items():
            with self.subTest(label):
                self.stub_herdr_api(body)
                with self.assertRaises(herdr_agents.PaneCallError) as raised:
                    herdr_agents.claude_agents()
                self.assertIn(message, str(raised.exception))

    def test_a_missing_herdr_api_raises_naming_the_call(self):
        empty_path = {"PATH": str(self.root / "empty")}
        with unittest.mock.patch.dict(os.environ, empty_path), self.assertRaises(herdr_agents.PaneCallError) as raised:
            herdr_agents.herdr_reply(["pane", "current"])
        self.assertIn("herdr-api pane current failed", str(raised.exception))

    def test_a_call_past_the_timeout_raises_naming_the_call(self):
        self.stub_herdr_api("exec sleep 5")

        with (
            unittest.mock.patch.object(herdr_agents, "HERDR_CALL_TIMEOUT_SECONDS", 0.2),
            self.assertRaises(herdr_agents.PaneCallError) as raised,
        ):
            herdr_agents.herdr_reply(["agent", "list"])
        self.assertIn("herdr-api agent list failed", str(raised.exception))

    def test_herdr_api_gives_stdout_on_success_and_none_on_each_failure(self):
        self.stub_herdr_api('echo "got $@"')
        answered = herdr_agents.herdr_api("agent", "read", "p1")
        self.stub_herdr_api("echo partial; exit 1")
        failed_exit = herdr_agents.herdr_api("agent", "read", "p1")
        self.stub_herdr_api("exec sleep 5")
        with unittest.mock.patch.object(herdr_agents, "HERDR_CALL_TIMEOUT_SECONDS", 0.2):
            timed_out = herdr_agents.herdr_api("agent", "read", "p1")
        with unittest.mock.patch.dict(os.environ, {"PATH": str(self.root / "empty")}):
            missing = herdr_agents.herdr_api("agent", "read", "p1")

        self.assertEqual("got agent read p1\n", answered)
        self.assertEqual((None, None, None), (failed_exit, timed_out, missing))

    def test_agents_in_matches_the_folder_itself_a_nested_folder_and_a_symlink_to_it(self):
        folder = self.root / "lane"
        (folder / "deeper").mkdir(parents=True)
        link = self.root / "link"
        link.symlink_to(folder)
        agents = [
            {"pane_id": "same", "cwd": str(folder)},
            {"pane_id": "nested", "cwd": str(folder / "deeper")},
            {"pane_id": "linked", "cwd": str(link)},
        ]

        inside = herdr_agents.agents_in(folder, agents)

        self.assertEqual(["same", "nested", "linked"], [agent["pane_id"] for agent in inside])

    def test_is_waiting_is_true_for_idle_and_done_only(self):
        for status, expected in (("idle", True), ("done", True), ("working", False), ("blocked", False), (None, False)):
            with self.subTest(status):
                self.assertEqual(expected, herdr_agents.is_waiting({"agent_status": status}))
        self.assertFalse(herdr_agents.is_waiting({}))

    def test_agents_in_skips_a_sibling_with_a_shared_prefix_and_an_agent_without_a_usable_cwd(self):
        folder = self.root / "lane"
        folder.mkdir()
        sibling = self.root / "lane-2"
        sibling.mkdir()
        agents = [
            {"pane_id": "sibling", "cwd": str(sibling)},
            {"pane_id": "none"},
            {"pane_id": "null", "cwd": None},
            {"pane_id": "empty", "cwd": ""},
        ]

        with unittest.mock.patch("os.getcwd", return_value=str(folder)):
            inside = herdr_agents.agents_in(folder, agents)

        self.assertEqual([], inside)

    def test_herdr_agent_transcript_finds_the_session_file_or_none(self):
        project = self.root / "config" / "projects" / "-work-a"
        project.mkdir(parents=True)
        transcript = project / "s-1.jsonl"
        transcript.write_text("{}\n")
        named = {"agent_session": {"value": "s-1"}}
        unnamed = [
            {},
            {"agent_session": None},
            {"agent_session": {"value": ""}},
            {"agent_session": {"value": "s-missing"}},
        ]

        with unittest.mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.root / "config")}):
            found = herdr_agents.herdr_agent_transcript(named)
            missing = [herdr_agents.herdr_agent_transcript(agent) for agent in unnamed]

        self.assertEqual(transcript, found)
        self.assertEqual([None] * 4, missing)

    def test_herdr_agent_transcript_refuses_a_session_that_matches_several_files(self):
        for project_name in ("-work-a", "-work-b"):
            project = self.root / "config" / "projects" / project_name
            project.mkdir(parents=True)
            (project / "s-1.jsonl").write_text("{}\n")
        named = {"agent_session": {"value": "s-1"}}

        config_env = {"CLAUDE_CONFIG_DIR": str(self.root / "config")}
        with (
            unittest.mock.patch.dict(os.environ, config_env),
            unittest.mock.patch("sys.stderr", new_callable=io.StringIO) as stderr,
        ):
            found = herdr_agents.herdr_agent_transcript(named)

        self.assertIsNone(found)
        self.assertIn("s-1", stderr.getvalue())
        self.assertIn("2", stderr.getvalue())
        self.assertEqual(1, len(stderr.getvalue().splitlines()))


if __name__ == "__main__":
    unittest.main()
