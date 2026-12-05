import sys
import unittest

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import shebang


class ShebangInterpreterTest(unittest.TestCase):
    def test_names_the_program_of_each_shebang_form(self):
        cases = [
            ("#!/bin/bash", "bash"),
            ("#!/usr/bin/env bash", "bash"),
            ("#!/usr/bin/env -S python3 -u", "python3"),
            ("#!/usr/bin/env FOO=1 zsh", "zsh"),
            ("#!/usr/bin/python3\n", "python3"),
            ("#! /bin/sh -e", "sh"),
        ]
        for line, expected in cases:
            with self.subTest(line=line):
                self.assertEqual(expected, shebang.shebang_interpreter(line))

    def test_no_program_gives_none(self):
        for line in ("", "# comment", "#!", "#!/usr/bin/env", "#!/usr/bin/env -S"):
            with self.subTest(line=line):
                self.assertIsNone(shebang.shebang_interpreter(line))


if __name__ == "__main__":
    unittest.main()
