"""Checks that spec agent frontmatter declares the expected tool capabilities."""

import re
import unittest

import toolkit_paths

SPEC_AGENTS_THAT_WRITE = ["spec-questions", "spec-research", "spec-criteria"]


def agent_tools(agent_name):
    text = (toolkit_paths.CLAUDE_DIR / "agents" / f"{agent_name}.md").read_text()
    tools_line = re.search(r"^tools:\s*(.+)$", text, re.MULTILINE)
    return [tool.strip() for tool in tools_line.group(1).split(",")]


class SpecAgentToolsTest(unittest.TestCase):
    def test_every_spec_agent_that_writes_a_file_can_also_edit_it(self):
        for agent_name in SPEC_AGENTS_THAT_WRITE:
            with self.subTest(agent=agent_name):
                tools = agent_tools(agent_name)
                self.assertIn("Write", tools)
                self.assertIn("Edit", tools)

    def test_spec_research_uses_bash_not_grep_or_glob(self):
        tools = agent_tools("spec-research")
        self.assertNotIn("Grep", tools)
        self.assertNotIn("Glob", tools)
        self.assertIn("Bash", tools)


if __name__ == "__main__":
    unittest.main()
