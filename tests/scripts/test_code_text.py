"""Checks for lib/code_text.py helpers."""
import re
import sys
import unittest

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))

from code_text import blank_slash_comments, sub_outside_strings

COMMA_NEWLINE = re.compile(r",\n")


class SubOutsideStringsTest(unittest.TestCase):
    def test_match_in_code_is_replaced_and_match_in_a_string_is_kept(self):
        cases = {
            "code": ("f(a,\nb)", "f(a; b)"),
            "triple-quoted string": ('f("""a,\nb""", c,\nd)', 'f("""a,\nb""", c; d)'),
            "triple single quotes": ("f('''a,\nb''')", "f('''a,\nb''')"),
            "escaped quote before a triple-quoted string": ('f("a\\"b", """x,\ny""")', 'f("a\\"b", """x,\ny""")'),
        }
        for shape, (text, expected) in cases.items():
            with self.subTest(shape=shape):
                self.assertEqual(sub_outside_strings(COMMA_NEWLINE, "; ", text), expected)


class BlankSlashCommentsTest(unittest.TestCase):
    def test_each_rule_gives_its_exact_output_with_newlines_kept(self):
        cases = {
            "line comment": ("a // b\nc", "a     \nc"),
            "block comment keeps newlines": ("a /* b\nc */ d", "a     \n     d"),
            "comment marks in a string": ('x = "// y" // z', 'x = "// y"     '),
            "backslash escape": ('"a\\"//b" // c', '"a\\"//b"     '),
            "newline ends a quote": ("'a\n// b", "'a\n    "),
            "backtick string runs on": ("`a\n// b`", "`a\n// b`"),
            "unclosed block comment": ("a /* b\nc", "a     \n "),
        }
        for shape, (text, expected) in cases.items():
            with self.subTest(shape=shape):
                self.assertEqual(blank_slash_comments(text), expected)

    def test_a_quote_outside_the_quotes_argument_opens_no_string(self):
        self.assertEqual(blank_slash_comments("it's // x", quotes='"'), "it's     ")


if __name__ == "__main__":
    unittest.main()
