"""merge_gate_paths.py: the rule-prose pattern the merge gate's rule-meter check reads."""

import sys
import unittest

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import merge_gate_paths


class RuleProsePathsTests(unittest.TestCase):
    def test_matches_agents_skills_rules_and_top_level_markdown(self):
        paths = [
            "claude/.claude/agents/a.md",
            "claude/.claude/skills/s/SKILL.md",
            "claude/.claude/rules/r.md",
            "claude/.claude/top.md",
            "claude/.claude/scripts/lib/x.md",
            "claude/.claude/sub/y.md",
            "docs/a.md",
            "claude/.claude/top.txt",
        ]
        found = merge_gate_paths.rule_prose_paths(paths)
        self.assertEqual(
            found,
            [
                "claude/.claude/agents/a.md",
                "claude/.claude/rules/r.md",
                "claude/.claude/skills/s/SKILL.md",
                "claude/.claude/top.md",
            ],
        )


if __name__ == "__main__":
    unittest.main()
