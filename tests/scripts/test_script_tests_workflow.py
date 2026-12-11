"""Check that script-tests runs on every non-master branch push."""

import pathlib
import re
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]
WORKFLOW = REPO / ".github" / "workflows" / "script-tests.yml"


class ScriptTestsWorkflowTest(unittest.TestCase):
    def test_push_excludes_only_master_and_has_no_path_filter(self):
        triggers = re.search(r"^on:\n((?:  .*\n|\n)*)", WORKFLOW.read_text(), re.MULTILINE)
        if triggers is None:
            self.fail("workflow has no triggers")
        push = re.search(r"^  push:\n((?:    .*\n|\n)*)", triggers[1], re.MULTILINE)
        if push is None:
            self.fail("workflow has no push trigger")
        filters = [line.partition("#")[0].strip() for line in push[1].splitlines()]
        self.assertEqual(list(filter(None, filters)), ["branches-ignore:", "- master"])


if __name__ == "__main__":
    unittest.main()
