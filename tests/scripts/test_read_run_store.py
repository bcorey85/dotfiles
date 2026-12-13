"""Tests for lib/read_run_store.py: run state, prints and quotes."""

import hashlib
import os
import sys
import tempfile
import unittest
from unittest import mock

from toolkit_paths import LIB_DIR

sys.path.insert(0, str(LIB_DIR))
import read_run_store as store
from transcript_pages import text_hash

BODY = "a body of a page, long enough to carry a quote of thirty characters"
ITEM = "x/y.jsonl"


def quote_row(item=ITEM, page=1, body=BODY, **changes):
    """A hand-built quote row for BODY[10:50], with the fields in `changes` replaced."""
    quote = BODY[10:50]
    row = {
        "kind": store.QUOTE_ROW,
        "item": item,
        "page": page,
        "page_hash": text_hash(body),
        "offset": BODY.find(quote),
        "length": len(quote),
        "hash": text_hash(quote),
    }
    row.update(changes)
    return row


def print_row(body=BODY, item=ITEM, page=1, print_id=None):
    row = {"kind": store.PRINT_ROW, "item": item, "page": page, "hash": text_hash(body)}
    if print_id:
        row["print_id"] = print_id
    return row


def lost_row(print_id, item=ITEM, page=1):
    return {"kind": store.LOST_ROW, "item": item, "page": page, "print_id": print_id}


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patch = mock.patch.dict(os.environ, {"XDG_CACHE_HOME": self.tmp.name})
        patch.start()
        self.addCleanup(patch.stop)
        self.run_id = store.new_run_id()

    def test_run_roundtrip_and_bad_id(self):
        run = {"items": [], "groups": {"t1": [["item", 1, 2]]}}
        store.write_run(self.run_id, run)
        self.assertEqual(store.load_run(self.run_id), run)
        with self.assertRaises(store.RunStoreError):
            store.load_run("../escape")
        with self.assertRaises(store.RunStoreError):
            store.load_run(store.new_run_id())

    def test_malformed_run_file_is_refused_naming_the_file(self):
        bad_runs = {
            "range of two": {"items": [], "groups": {"t1": [["item", 1]]}},
            "groups a list": {"items": [], "groups": []},
            "items a dict": {"items": {}, "groups": {}},
            "group value a string": {"items": [], "groups": {"t1": "x"}},
            "items missing": {"groups": {}},
        }
        for case, run in bad_runs.items():
            with self.subTest(case=case):
                store.write_run(self.run_id, run)
                with self.assertRaisesRegex(store.RunStoreError, "run.json is not a run file"):
                    store.load_run(self.run_id)

    def test_read_needs_print_and_quote(self):
        self.assertEqual(store.unread_reason({}, ITEM, 1, BODY), store.NOT_PRINTED)
        store.record_print(self.run_id, ITEM, 1, BODY, "p1", "sess", None)
        rows = store.read_log_rows(self.run_id)
        self.assertEqual(rows[0]["hash"], hashlib.sha256(BODY.encode()).hexdigest())
        printed_index = store.index_rows(rows)
        self.assertEqual(store.unread_reason(printed_index, ITEM, 1, BODY), store.NO_QUOTE)
        store.record_quote(self.run_id, ITEM, 1, BODY[10:50], BODY)
        rows = store.index_rows(store.read_log_rows(self.run_id))
        self.assertIsNone(store.unread_reason(rows, ITEM, 1, BODY))
        self.assertEqual(store.unread_reason(rows, ITEM, 1, BODY + " more"), store.CHANGED)

    def test_print_of_another_text_is_changed_with_no_quote(self):
        rows = store.index_rows([print_row()])
        self.assertEqual(store.unread_reason(rows, ITEM, 1, BODY + " other"), store.CHANGED)

    def test_page_read_changed_and_printed_again_needs_a_new_quote(self):
        changed = BODY + " and then it changed"
        rows = store.index_rows([print_row(), quote_row(), print_row(changed)])
        self.assertEqual(store.unread_reason(rows, ITEM, 1, changed), store.NO_QUOTE)

    def test_quote_of_the_current_text_that_no_longer_holds_is_changed(self):
        rows = store.index_rows([print_row(), quote_row(hash="0" * 64)])
        self.assertEqual(store.unread_reason(rows, ITEM, 1, BODY), store.CHANGED)

    def test_quote_offset_length_and_hash_must_match(self):
        cases = {
            "wrong offset": {"offset": 11},
            "negative offset": {"offset": -5},
            "wrong length": {"length": 12},
            "wrong hash": {"hash": "f" * 64},
            "non-int offset": {"offset": "10"},
        }
        for label, changes in cases.items():
            with self.subTest(label):
                rows = store.index_rows([print_row(), quote_row(**changes)])
                self.assertEqual(store.unread_reason(rows, ITEM, 1, BODY), store.CHANGED)

    def test_quote_of_another_page_does_not_count(self):
        rows = store.index_rows([print_row(), quote_row(page=2)])
        self.assertEqual(store.unread_reason(rows, ITEM, 1, BODY), store.NO_QUOTE)

    def test_a_line_that_is_not_json_stops_the_read(self):
        store.record_print(self.run_id, "i", 1, BODY, "p1", None, None)
        with (store.run_dir(self.run_id) / "reads.jsonl").open("a") as rows_file:
            rows_file.write("{broken\n")
        with self.assertRaises(store.RunStoreError) as raised:
            store.read_log_rows(self.run_id)
        self.assertIn("line 2", str(raised.exception))

    def test_a_print_no_transcript_holds_does_not_count(self):
        rows = store.index_rows([print_row(print_id="p1"), quote_row()])
        self.assertIsNone(store.unread_reason(rows, ITEM, 1, BODY))
        self.assertEqual(store.unread_reason(rows, ITEM, 1, BODY, {"p1"}), store.NO_TRANSCRIPT)
        self.assertFalse(store.is_printed(rows, ITEM, 1, BODY, {"p1"}))

    def test_is_printed_needs_the_hash_of_the_current_text(self):
        rows = store.index_rows([print_row()])
        self.assertTrue(store.is_printed(rows, ITEM, 1, BODY))
        self.assertFalse(store.is_printed(rows, ITEM, 1, BODY + " other"))
        self.assertFalse(store.is_printed(rows, ITEM, 2, BODY))

    def test_a_lost_print_does_not_count_and_a_quote_before_a_live_print_does_not_either(self):
        rows = store.index_rows([print_row(print_id="a"), quote_row(), lost_row("a")])
        self.assertEqual(store.unread_reason(rows, ITEM, 1, BODY), store.LOST)
        self.assertFalse(store.is_printed(rows, ITEM, 1, BODY))
        again = store.index_rows([print_row(print_id="a"), quote_row(), lost_row("a"), print_row(print_id="b")])
        self.assertEqual(store.unread_reason(again, ITEM, 1, BODY), store.NO_QUOTE)
        read = store.index_rows(
            [print_row(print_id="a"), quote_row(), lost_row("a"), print_row(print_id="b"), quote_row()]
        )
        self.assertIsNone(store.unread_reason(read, ITEM, 1, BODY))

    def test_record_lost_and_new_print_id(self):
        store.record_print(self.run_id, ITEM, 1, BODY, "p1", "sess", None)
        row = store.read_log_rows(self.run_id)[0]
        store.record_lost(self.run_id, row)
        lost = store.read_log_rows(self.run_id)[1]
        self.assertEqual((lost["kind"], lost["print_id"], lost["page"]), (store.LOST_ROW, "p1", 1))
        print_id = store.new_print_id()
        self.assertEqual(len(print_id), store.PRINT_ID_LENGTH)
        self.assertNotEqual(store.new_print_id(), store.new_print_id())

    def test_state_holds_no_quote_text(self):
        quote = BODY[10:50]
        store.record_quote(self.run_id, "i", 1, quote, BODY)
        text = (store.run_dir(self.run_id) / "reads.jsonl").read_text()
        self.assertNotIn(quote, text)


if __name__ == "__main__":
    unittest.main()
