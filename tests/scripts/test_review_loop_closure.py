"""Checks for review_loop_closure.closure_check: a reply with no JSON object gets one retry under its own role, and
the prompt it sends holds the purpose check and asks for the members left alone."""
import pathlib
import sys
import unittest

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.REVIEW_DIR))
import review_loop_closure
import review_loop_findings

JSON_REPLY = 'Done.\n{"receipt": "all exits re-read", "open": ["a.py:3 - defect - fix"]}'


class ClosureCheckRetryTest(unittest.TestCase):
    def check(self, replies):
        calls = []

        def fake_claude_call(role, prompt, repo, out, **options):
            calls.append((role, prompt))
            return replies[len(calls) - 1]

        result = review_loop_closure.closure_check(
            pathlib.Path("/repo"), pathlib.Path("/out"), ["finding one"], fake_claude_call
        )
        return result, calls

    def test_a_prose_reply_is_retried_once_and_the_second_reply_is_parsed(self):
        prose = "I will answer in prose. " + "x" * 500
        result, calls = self.check([prose, JSON_REPLY])

        self.assertEqual(result, {"receipt": "all exits re-read", "open": ["a.py:3 - defect - fix"], "left_alone": []})
        self.assertEqual([role for role, _ in calls], ["class-closure", "class-closure-retry"])
        retry_prompt = calls[1][1]
        self.assertIn("could not be used", retry_prompt)
        self.assertIn("Reply with the JSON object only.", retry_prompt)
        shape = '{"receipt": .., "open": [..], "left_alone": [..]}'
        error = f'the class-closure reply holds no {shape} object: {prose!r}'
        self.assertIn(error[: review_loop_findings.RETRY_ERROR_CHARS], retry_prompt)
        self.assertNotIn(error[: review_loop_findings.RETRY_ERROR_CHARS + 1], retry_prompt)

    def test_the_prompt_checks_each_members_purpose_and_asks_the_reply_for_a_left_alone_list(self):
        _, calls = self.check([JSON_REPLY])
        prompt = calls[0][1]

        self.assertIn("say what it reads the value for, next to what the fixed line reads it for", prompt)
        self.assertIn("list it under left_alone with that purpose", prompt)
        self.assertIn('"left_alone": ["<file:line - what it reads the value for>", ...]', prompt)

    def test_the_members_left_alone_come_back_beside_the_open_list(self):
        reply = '{"receipt": "two readers", "open": [], "left_alone": ["log.py:9 - prints the limit"]}'
        result, calls = self.check([reply])

        self.assertEqual(["log.py:9 - prints the limit"], result["left_alone"])
        self.assertEqual(1, len(calls))

    def test_a_malformed_list_is_retried_and_the_second_reply_is_used(self):
        good = '{"receipt": "two readers", "open": [], "left_alone": ["log.py:9 - prints the limit"]}'
        malformed_replies = [
            ('{"receipt": "r", "open": [], "left_alone": "log.py:9 - prints the limit"}', "left_alone"),
            ('{"receipt": "r", "open": [], "left_alone": ["log.py:9 - prints the limit", " "]}', "left_alone"),
            ('{"receipt": "r", "open": [], "left_alone": ["log.py:9 - prints the limit", 3]}', "left_alone"),
            ('{"receipt": "r", "open": "a.py:3 - defect - fix"}', "open"),
            # A raw quote in the receipt: only closure_from_open_list decodes it, and its list is then rejected.
            ('{"receipt": "the "limit" readers", "open": ["a.py:3 - defect - fix"], '
             '"left_alone": ["log.py:9 - prints the limit", " "]}', "left_alone"),
        ]
        for malformed, rejected_key in malformed_replies:
            with self.subTest(malformed=malformed):
                result, calls = self.check([malformed, good])

                self.assertEqual(["log.py:9 - prints the limit"], result["left_alone"])
                self.assertEqual("two readers", result["receipt"])
                self.assertEqual(["class-closure", "class-closure-retry"], [role for role, _ in calls])
                self.assertIn(f"'{rejected_key}' must be a list of non-blank strings", calls[1][1])

    def test_a_left_alone_object_is_repaired_to_one_string_with_no_retry(self):
        reply = ('{"receipt": "r", "open": [], '
                 '"left_alone": [{"file": "a.py", "line": 3, "purpose": "logs it"}]}')
        result, calls = self.check([reply])

        self.assertEqual(["a.py:3 - logs it"], result["left_alone"])
        self.assertEqual(["class-closure"], [role for role, _ in calls])

    def test_object_entries_read_their_purpose_from_the_first_purpose_key_and_keep_other_keys(self):
        cases = [
            ({"path": "b.py", "line": 7, "reason": "prints"}, "b.py:7 - prints"),
            ({"file": "c.py", "line": 1, "why": "echo", "kind": "log"}, "c.py:1 - echo; kind: log"),
            ({"file": "d.py", "reads": "the limit", "what": "x"}, "d.py - the limit; what: x"),
            ({"file": "e.py"}, "e.py"),
            ({"line": 3, "reason": "x"}, "x; line: 3"),
            ({"file": "", "line": 3, "reason": "x"}, "x; line: 3"),
        ]
        for member, expected in cases:
            with self.subTest(member=member):
                self.assertEqual(expected, review_loop_closure.member_object_text(member))

    def test_an_open_object_is_repaired_only_with_a_file_key_and_other_entries_still_retry(self):
        repaired = '{"receipt": "r", "open": [{"file": "a.py", "line": 3, "reason": "bad"}], "left_alone": []}'
        result, calls = self.check([repaired])
        self.assertEqual(["a.py:3 - bad"], result["open"])
        self.assertEqual(1, len(calls))

        no_file = '{"receipt": "r", "open": [{"line": 3, "reason": "bad"}], "left_alone": []}'
        number = '{"receipt": "r", "open": [], "left_alone": [3]}'
        cases = [
            (no_file, 'each one string "<file>:<line> - <defect> - <correction>"'),
            (number, 'each one string "<file>:<line> - <purpose>"'),
        ]
        for reply, expected_shape in cases:
            with self.subTest(reply=reply):
                _, calls = self.check([reply, JSON_REPLY])
                self.assertEqual(["class-closure", "class-closure-retry"], [role for role, _ in calls])
                self.assertIn("must be a list of non-blank strings", calls[1][1])
                self.assertIn(expected_shape, calls[1][1])

    def test_an_open_object_without_a_file_key_in_both_replies_raises_after_one_retry(self):
        no_file = '{"receipt": "r", "open": [{"line": 3, "reason": "bad"}], "left_alone": []}'

        with self.assertRaises(review_loop_findings.ReplyShapeError) as raised:
            self.check([no_file, no_file])
        self.assertIn("'open' must be a list of non-blank strings", str(raised.exception))

    def test_two_malformed_replies_raise(self):
        malformed = '{"receipt": "r", "open": [], "left_alone": "log.py:9 - prints the limit"}'

        with self.assertRaises(review_loop_findings.ReplyShapeError) as raised:
            self.check([malformed, malformed])
        self.assertIn("'left_alone' must be a list of non-blank strings", str(raised.exception))

    def test_a_reply_without_the_left_alone_key_gives_an_empty_list(self):
        result, _ = self.check([JSON_REPLY])

        self.assertEqual([], result["left_alone"])

    def test_a_raw_quote_receipt_keeps_the_members_left_alone(self):
        reply = ('{"receipt": "the "limit" readers", "open": ["a.py:3 - defect - fix"], '
                 '"left_alone": ["log.py:9 - prints the limit"]}')
        result, calls = self.check([reply])

        self.assertEqual(["log.py:9 - prints the limit"], result["left_alone"])
        self.assertEqual(["a.py:3 - defect - fix"], result["open"])
        self.assertEqual(1, len(calls))

    def test_a_raw_quote_receipt_with_left_alone_before_open_keeps_the_receipt_clean(self):
        reply = ('{"receipt": "the "limit" readers", "left_alone": ["log.py:9 - prints the limit"], '
                 '"open": ["a.py:3 - defect - fix"]}')
        result, _ = self.check([reply])

        self.assertEqual('the "limit" readers', result["receipt"])
        self.assertNotIn("left_alone", result["receipt"])
        self.assertEqual(["log.py:9 - prints the limit"], result["left_alone"])
        self.assertEqual(["a.py:3 - defect - fix"], result["open"])

    def test_a_raw_quote_receipt_between_left_alone_and_open_keeps_the_receipt(self):
        reply = ('{"left_alone": ["log.py:9 - prints the limit"], "receipt": "the "limit" readers", '
                 '"open": ["a.py:3 - defect - fix"]}')
        result, _ = self.check([reply])

        self.assertEqual('the "limit" readers', result["receipt"])
        self.assertEqual(["log.py:9 - prints the limit"], result["left_alone"])
        self.assertEqual(["a.py:3 - defect - fix"], result["open"])

    def test_a_raw_quote_receipt_without_left_alone_gives_an_empty_list(self):
        reply = '{"receipt": "the "limit" readers", "open": ["a.py:3 - defect - fix"]}'
        result, _ = self.check([reply])

        self.assertEqual([], result["left_alone"])

    def test_a_raw_quote_reply_with_a_malformed_left_alone_list_retries(self):
        malformed = ('{"receipt": "the "limit" readers", "open": ["a.py:3 - defect - fix"], '
                     '"left_alone": ["log.py:9 - prints the limit" "x"]}')
        result, calls = self.check([malformed, JSON_REPLY])

        self.assertEqual(2, len(calls))
        self.assertEqual("all exits re-read", result["receipt"])

    def test_a_raw_quote_reply_with_open_before_receipt_keeps_both_lists_without_a_retry(self):
        reply = ('{"open": ["a.py:3 - defect - fix"], "receipt": "the "limit" readers", '
                 '"left_alone": ["log.py:9 - prints the limit"]}')
        result, calls = self.check([reply])

        self.assertEqual(1, len(calls))
        self.assertEqual("", result["receipt"])
        self.assertEqual(["a.py:3 - defect - fix"], result["open"])
        self.assertEqual(["log.py:9 - prints the limit"], result["left_alone"])

    def test_a_truncated_left_alone_list_retries_in_place_of_dropping_the_members(self):
        truncated = ('{"receipt": "the "limit" readers", "open": ["a.py:3 - defect - fix"], '
                     '"left_alone": ["log.py:9 - prints the lim')
        result, calls = self.check([truncated, JSON_REPLY])

        self.assertEqual(2, len(calls))
        self.assertEqual(["a.py:3 - defect - fix"], result["open"])

    def test_two_prose_replies_raise(self):
        with self.assertRaises(review_loop_findings.ReplyShapeError):
            self.check(["prose", "more prose"])

    def test_a_json_first_reply_makes_one_call(self):
        _, calls = self.check([JSON_REPLY])

        self.assertEqual([role for role, _ in calls], ["class-closure"])

    def test_non_behavior_fixes_skip_the_closure_session_while_behavior_fixes_run_it(self):
        calls = []

        def fake_claude_call(role, prompt, repo, out, **options):
            calls.append((role, prompt))
            return JSON_REPLY

        non_behavior_cases = [
            ["a.py:10 [docs] docstring names the old parameter"],
            ["a.py:12 a docstring nit and a list separator"],
            ["a.py:20 [smell] missing blank line between steps"],
            ["a.py:30 [other] line length exceeds limit"],
            ["tests/test_app.py:15 [smell] duplicate setup in test"],
        ]
        for fixed in non_behavior_cases:
            with self.subTest(fixed=fixed):
                result = review_loop_closure.closure_check(
                    pathlib.Path("/repo"), pathlib.Path("/out"), fixed, fake_claude_call
                )
                self.assertEqual([], result["open"])
                self.assertEqual([], calls)

        behavior_result = review_loop_closure.closure_check(
            pathlib.Path("/repo"),
            pathlib.Path("/out"),
            ["a.py:40 [bug] wrong comment-stripping guard drops valid lines"],
            fake_claude_call,
        )
        self.assertEqual(1, len(calls))
        self.assertEqual(["a.py:3 - defect - fix"], behavior_result["open"])

    def test_test_gap_finding_stays_open_without_a_test_file_in_the_fix_diff_and_closes_with_one(self):
        calls = []

        def fake_claude_call(role, prompt, repo, out, **options):
            calls.append((role, prompt))
            return JSON_REPLY

        finding = "app.py:12 [test-gap] missing test for empty input"
        self.addCleanup(review_loop_closure.FIX_DIFF_STATS.clear)

        review_loop_closure.FIX_DIFF_STATS[:] = [
            {"path": "docs/notes.md", "added": 3, "removed": 0, "diff_file": "/out/fix-diffs/1.diff"}
        ]
        docs_only = review_loop_closure.closure_check(
            pathlib.Path("/repo"), pathlib.Path("/out"), [finding], fake_claude_call
        )
        self.assertEqual(1, len(docs_only["open"]))
        self.assertIn(finding, docs_only["open"][0])
        self.assertIn("no test file", docs_only["open"][0])
        self.assertEqual([], calls)

        review_loop_closure.FIX_DIFF_STATS[:] = [
            {"path": "tests/test_app.py", "added": 8, "removed": 0, "diff_file": "/out/fix-diffs/1.diff"}
        ]
        with_test = review_loop_closure.closure_check(
            pathlib.Path("/repo"), pathlib.Path("/out"), [finding], fake_claude_call
        )
        self.assertEqual([], with_test["open"])
        self.assertEqual([], calls)


class ReceiptTest(unittest.TestCase):
    RULED_CLAUSE = "; skipped, ruled out of scope by the user: n.py:1 - defect"
    HELD_CLAUSE = "; skipped, held by another session: h.py:2 - defect"

    def test_the_ruled_out_clause_stands_apart_from_the_held_clause_in_every_receipt(self):
        receipts = [
            review_loop_closure.receipt_after_class_repair(["a.py:3"], ["h.py:2 - defect"], ["n.py:1 - defect"]),
            review_loop_closure.receipt_all_held(["h.py:2 - defect"], ["n.py:1 - defect"]),
            review_loop_closure.receipt_still_open(["a.py:3"], ["h.py:2 - defect"], ["n.py:1 - defect"]),
        ]
        for receipt in receipts:
            with self.subTest(receipt):
                self.assertTrue(receipt.endswith(self.HELD_CLAUSE + self.RULED_CLAUSE), receipt)

    def test_only_ruled_out_members_give_a_receipt_with_no_held_clause(self):
        receipt = review_loop_closure.receipt_all_held([], ["n.py:1 - defect"])

        self.assertTrue(receipt.endswith(self.RULED_CLAUSE), receipt)
        self.assertNotIn("held by another session", receipt)
        self.assertIn("another session holds or the user ruled out of scope", receipt)


if __name__ == "__main__":
    unittest.main()
