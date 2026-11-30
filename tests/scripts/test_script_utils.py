import argparse
import contextlib
import importlib.util
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = pathlib.Path(os.environ.get("SCRIPT_UTILS_SCRIPT")
                      or REPO_ROOT / "claude" / ".claude" / "scripts" / "lib" / "script_utils.py")
sys.path.insert(0, str(SCRIPT.parent.parent / "telemetry"))
sys.path.insert(0, str(SCRIPT.parent))
module_spec = importlib.util.spec_from_file_location("script_utils", SCRIPT)
script_utils = importlib.util.module_from_spec(module_spec)
module_spec.loader.exec_module(script_utils)


class ItemsMissingByKeyTest(unittest.TestCase):
    def test_returns_the_items_whose_key_no_other_item_has(self):
        missing = script_utils.items_missing_by_key({"a 1", "b 2"}, ["a 9"], lambda text: text[0])

        self.assertEqual({"b 2"}, missing)


class AgentEvalsDirTest(unittest.TestCase):
    def test_reads_the_variable_and_falls_back_to_the_home_checkout_when_unset_or_empty(self):
        home_checkout = pathlib.Path("~/agent-evals").expanduser()
        cases = [({"AGENT_EVALS_DIR": "/tmp/evals"}, pathlib.Path("/tmp/evals")),
                 ({"AGENT_EVALS_DIR": "~/my-evals"}, pathlib.Path("~/my-evals").expanduser()),
                 ({"AGENT_EVALS_DIR": ""}, home_checkout),
                 ({}, home_checkout)]
        for environment, expected in cases:
            with self.subTest(environment=environment):
                with unittest.mock.patch.dict(os.environ, environment):
                    if "AGENT_EVALS_DIR" not in environment:
                        os.environ.pop("AGENT_EVALS_DIR", None)
                    found = script_utils.agent_evals_dir()
                self.assertIsInstance(found, pathlib.Path)
                self.assertEqual(expected, found)


class RoundedPercentTest(unittest.TestCase):
    def test_rounds_half_up_and_gives_zero_for_an_empty_total(self):
        cases = [(0, 0, 0), (1, 2, 50), (1, 8, 13), (1, 3, 33), (2, 3, 67), (3, 3, 100)]
        for part, total, expected in cases:
            with self.subTest(part=part, total=total):
                self.assertEqual(expected, script_utils.rounded_percent(part, total))


class IsIntTest(unittest.TestCase):
    def test_only_a_real_integer_is_an_int(self):
        cases = [(3, True), (True, False), (3.0, False), ("3", False), (None, False)]
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertIs(script_utils.is_int(value), expected)


class PositiveIntTest(unittest.TestCase):
    def test_only_an_integer_above_zero_is_accepted(self):
        self.assertEqual(script_utils.positive_int("42"), 42)
        for text in ("0", "-3", "abc", "1.5", ""):
            with self.subTest(text=text), self.assertRaises(argparse.ArgumentTypeError):
                script_utils.positive_int(text)


class LargestEntriesTest(unittest.TestCase):
    def test_keeps_the_largest_totals_and_sorts_ties_by_key(self):
        totals = {"b": 5, "a": 5, "c": 9, "d": 1}

        self.assertEqual([("c", 9), ("a", 5)], script_utils.largest_entries(totals, 2, size=lambda total: total))

    def test_size_reads_the_sort_value_out_of_a_compound_total(self):
        totals = {"x": (1, "p"), "y": (7, "q")}

        top = script_utils.largest_entries(totals, 1, size=lambda total: total[0])

        self.assertEqual([("y", (7, "q"))], top)


class IsApiErrorRecordTest(unittest.TestCase):
    def test_is_api_error_record(self):
        self.assertTrue(script_utils.is_api_error_record({"isApiErrorMessage": True}))
        for record in ({}, {"isApiErrorMessage": False}, {"isApiErrorMessage": "true"}, {"isApiErrorMessage": 1}):
            with self.subTest(record):
                self.assertFalse(script_utils.is_api_error_record(record))


class PathIsUnderTest(unittest.TestCase):
    def test_a_path_is_under_its_prefix_or_equal_to_it_but_not_under_a_sibling_that_shares_the_start(self):
        self.assertTrue(script_utils.path_is_under("task", "task"))
        self.assertTrue(script_utils.path_is_under("task/notes.md", "task"))
        self.assertTrue(script_utils.path_is_under("task/notes.md", "task/"))
        self.assertFalse(script_utils.path_is_under("task-other.md", "task"))
        self.assertFalse(script_utils.path_is_under("tas", "task"))


class ParentFoldersTest(unittest.TestCase):
    def test_a_path_gives_each_folder_above_it_shortest_first(self):
        self.assertEqual(["a", "a/b"], script_utils.parent_folders("a/b/c.ts"))
        self.assertEqual([], script_utils.parent_folders("c.ts"))

    def test_folders_of_joins_the_folders_of_every_path(self):
        self.assertEqual({"a", "a/b", "d"}, script_utils.folders_of(["a/b/c.ts", "d/e.ts", "f.ts"]))


class MoveAsideTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.run_folder = pathlib.Path(self.temp.name)

    def test_move_aside_reports_a_failed_rename_under_the_caller_and_returns(self):
        (self.run_folder / "review-stop.md").write_text("Review converged.\n")
        blocking_folder = self.run_folder / "review-stop.prev.md"
        blocking_folder.mkdir()
        (blocking_folder / "inner.txt").write_text("x\n")

        with contextlib.redirect_stderr(io.StringIO()) as stderr:
            script_utils.move_aside(self.run_folder, "review-stop.md", "review-stop.prev.md", "a_caller")

        self.assertIn("a_caller: could not move", stderr.getvalue())
        self.assertTrue((self.run_folder / "review-stop.md").is_file(), "the stop file was lost")

    def test_move_aside_replaces_an_older_previous_file_and_keeps_the_mtime(self):
        current_file = self.run_folder / "review-stop.md"
        previous_file = self.run_folder / "review-stop.prev.md"
        current_file.write_text("new\n")
        previous_file.write_text("old\n")
        os.utime(current_file, ns=(5_000_000_000, 5_000_000_000))
        os.utime(previous_file, ns=(1_000_000_000, 1_000_000_000))

        script_utils.move_aside(self.run_folder, "review-stop.md", "review-stop.prev.md", "a_caller")

        self.assertEqual(previous_file.read_text(), "new\n")
        self.assertFalse(current_file.exists())
        self.assertEqual(previous_file.stat().st_mtime_ns, 5_000_000_000)

    def test_move_aside_with_no_file_to_move_does_nothing(self):
        with contextlib.redirect_stderr(io.StringIO()) as stderr:
            script_utils.move_aside(self.run_folder, "review-stop.md", "review-stop.prev.md", "a_caller")

        self.assertEqual(stderr.getvalue(), "")
        self.assertFalse((self.run_folder / "review-stop.prev.md").exists())


class NamesPathTest(unittest.TestCase):
    def test_the_default_boundary_rejects_a_trailing_dot_and_the_token_boundary_accepts_it(self):
        self.assertFalse(script_utils.names_path("app.py", "edit app.py."))
        self.assertTrue(script_utils.names_path("app.py", "edit app.py.", as_token=True))

    def test_the_token_boundary_rejects_a_longer_path_or_name_around_the_path(self):
        for text in ("pkg/app.py", "app.py/x", "app.pyc", "app.py.bak", "my-app.py", "xapp.py"):
            with self.subTest(text=text):
                self.assertFalse(script_utils.names_path("app.py", text, as_token=True))
        for text in ("`app.py:3`", "see app.py, then", "(app.py)"):
            with self.subTest(text=text):
                self.assertTrue(script_utils.names_path("app.py", text, as_token=True))


class PathCharsTest(unittest.TestCase):
    def test_a_path_with_a_dollar_or_plus_is_read_whole_with_its_line(self):
        cases = [
            ("see `src/routes/$postId.test.tsx:12` here", ("src/routes/$postId.test.tsx", 12)),
            ("src/routes/+page.svelte:3 is wrong", ("src/routes/+page.svelte", 3)),
            ("src/routes/plain.ts:7 is wrong", ("src/routes/plain.ts", 7)),
        ]
        for text, expected in cases:
            with self.subTest(text=text):
                locations = script_utils.locations_named(text)

                self.assertEqual([(location[0], location[1]) for location in locations], [expected])


class ReadCollapsedTextTest(unittest.TestCase):
    def test_a_file_reads_with_each_run_of_whitespace_as_one_space(self):
        with tempfile.TemporaryDirectory() as folder:
            file_path = pathlib.Path(folder) / "a.txt"
            file_path.write_text("one  two\n\n  three\t four\n")

            self.assertEqual(script_utils.read_collapsed_text(file_path), "one two three four")


class PathPatternsTest(unittest.TestCase):
    def test_bare_dot_slash_and_alone_patterns_read_a_dollar_or_plus_path_whole(self):
        bare = script_utils.BARE_PATH.findall("see src/routes/$id.tsx and src/routes/+page.svelte here")
        self.assertEqual(bare, ["src/routes/$id.tsx", "src/routes/+page.svelte"])
        dot_slash = script_utils.DOT_SLASH_PATH.search("run ./bin/$tool and more")
        self.assertEqual(dot_slash.group(0), "./bin/$tool")
        for location in ("src/routes/$id.tsx:12", "src/routes/+page.svelte:3"):
            with self.subTest(location=location):
                self.assertIsNotNone(script_utils.LOCATION_ALONE.fullmatch(location))


class NamesPathSigilTest(unittest.TestCase):
    def test_a_file_at_the_end_of_a_dollar_or_plus_name_is_not_named(self):
        cases = [
            ("id.ts", "see $id.ts here", True, False),
            ("id.ts", "see $id.ts here", False, False),
            ("page.svelte", "see +page.svelte:3", True, False),
            ("$id.ts", "see $id.ts here", True, True),
            ("id.ts", "see id.ts here", True, True),
            ("app.ts", "see @app.ts here", True, False),
            ("app.ts", "see @app.ts here", False, False),
            ("app.ts", "see app.ts$ here", True, False),
            ("app.ts", "see app.ts+ here", True, False),
            ("app.ts", "see app.ts@ here", True, False),
            ("app.ts", "see app.ts$ here", False, False),
            ("app.ts", "see app.ts+ here", False, False),
        ]
        for path, text, as_token, expected in cases:
            with self.subTest(path=path, text=text, as_token=as_token):
                self.assertEqual(script_utils.names_path(path, text, as_token=as_token), expected)


class TextsNamePathTest(unittest.TestCase):
    def test_a_path_under_the_root_counts_as_the_repo_relative_path_and_only_as_a_whole_token(self):
        cases = [
            (["- `/repo/app.py:3` wrong"], "app.py", True),
            (["- `app.py:3` wrong"], "app.py", True),
            (["- `pkg/app.py:3` wrong"], "app.py", False),
            (["- `/repo/pkg/app.py:3` wrong"], "app.py", False),
            ([], "app.py", False),
        ]
        for texts, path, expected in cases:
            with self.subTest(texts=texts):
                self.assertEqual(script_utils.texts_name_path(texts, path, "/repo"), expected)


class TextsNamePathBySuffixTest(unittest.TestCase):
    def test_a_trailing_part_names_a_path_only_when_no_other_known_path_ends_with_it(self):
        known = ["lib/x.py", "a/dup.py", "b/dup.py", "bin/todo"]
        cases = [
            (["- `x.py:1` wrong"], "lib/x.py", True),
            (["- fix the todo flow"], "bin/todo", False),
            (["- `lib/x.py:1` wrong"], "lib/x.py", False),
            (["- `dup.py:1` wrong"], "a/dup.py", False),
            (["- `dup.py:1` wrong"], "b/dup.py", False),
            (["- `y.py:1` wrong"], "lib/x.py", False),
        ]
        for texts, path, expected in cases:
            with self.subTest(texts=texts, path=path):
                self.assertEqual(script_utils.texts_name_path_by_suffix(texts, path, "/repo", known), expected)

    def test_path_has_tail_matches_whole_path_segments_only(self):
        cases = [
            ("lib/x.py", "lib/x.py", True),
            ("a/lib/x.py", "lib/x.py", True),
            ("a/xlib/x.py", "lib/x.py", False),
            ("x.py", "lib/x.py", False),
        ]
        for path, tail, expected in cases:
            with self.subTest(path=path, tail=tail):
                self.assertEqual(script_utils.path_has_tail(path, tail), expected)

    def test_a_middle_trailing_part_of_a_deep_path_is_tried(self):
        known = ["a/b/x.py", "c/x.py"]
        cases = [
            (["- `b/x.py:1` wrong"], "a/b/x.py", True),
            (["- `x.py:1` wrong"], "a/b/x.py", False),
        ]
        for texts, path, expected in cases:
            with self.subTest(texts=texts, path=path):
                self.assertEqual(script_utils.texts_name_path_by_suffix(texts, path, "/repo", known), expected)

    def test_texts_name_repo_file_takes_a_full_name_a_dot_slash_name_or_a_unique_trailing_part(self):
        known = ["lib/x.py", "a/dup.py", "b/dup.py"]
        cases = [
            (["- `lib/x.py:1` wrong"], "lib/x.py", True),
            (["- `./lib/x.py:1` wrong"], "lib/x.py", True),
            (["- `x.py:1` wrong"], "lib/x.py", True),
            (["- `dup.py:1` wrong"], "a/dup.py", False),
            (["- `y.py:1` wrong"], "lib/x.py", False),
        ]
        for texts, path, expected in cases:
            with self.subTest(texts=texts, path=path):
                self.assertEqual(script_utils.texts_name_repo_file(texts, path, "/repo", known), expected)

    def test_a_dot_slash_prefix_reads_as_the_repo_relative_path(self):
        self.assertTrue(script_utils.texts_name_path(["- `./lib/x.py:1` wrong"], "lib/x.py", "/repo"))
        self.assertFalse(script_utils.texts_name_path(["- `../lib/x.py:1` wrong"], "lib/x.py", "/repo"))

    def test_a_dot_slash_inside_a_path_is_not_cut(self):
        self.assertEqual(["`lib/./x.py`"], script_utils.texts_relative_to(["`lib/./x.py`"], "/repo"))
        self.assertFalse(script_utils.texts_name_path(["`lib/./x.py:1`"], "lib/x.py", "/repo"))


class NextNumberedDirTest(unittest.TestCase):
    def test_the_next_folder_is_one_above_the_highest_digit_folder_and_nothing_is_created(self):
        with tempfile.TemporaryDirectory() as temp:
            parent = pathlib.Path(temp) / "put-back"
            self.assertEqual(parent / "1", script_utils.next_numbered_dir(parent))
            (parent / "2").mkdir(parents=True)
            (parent / "x").mkdir()
            (parent / "7").write_text("a file, not a folder\n")
            self.assertEqual(parent / "3", script_utils.next_numbered_dir(parent))
            self.assertFalse((parent / "3").exists())

    def test_a_folder_named_with_a_superscript_or_non_ascii_digit_is_ignored(self):
        with tempfile.TemporaryDirectory() as temp:
            parent = pathlib.Path(temp) / "put-back"
            (parent / "2").mkdir(parents=True)
            (parent / "²").mkdir()
            (parent / "٣").mkdir()
            self.assertEqual(parent / "3", script_utils.next_numbered_dir(parent))


class CommitParentsTest(unittest.TestCase):
    def test_a_root_commit_has_no_parents_and_a_git_failure_gives_none(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = pathlib.Path(folder)
            git = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]
            subprocess.run([*git, "init", "-q"], cwd=repo, check=True)
            subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "one"], cwd=repo, check=True)
            self.assertEqual([], script_utils.commit_parents(repo, "HEAD"))
            subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "two"], cwd=repo, check=True)
            first = subprocess.run(["git", "rev-parse", "HEAD~1"], cwd=repo, capture_output=True, text=True,
                                   check=True).stdout.strip()
            self.assertEqual([first], script_utils.commit_parents(repo, "HEAD"))
            self.assertIsNone(script_utils.commit_parents(repo, "no-such-ref"))


class WithoutPathsTest(unittest.TestCase):
    def test_a_mapping_and_a_list_each_keep_their_shape_less_the_named_paths(self):
        self.assertEqual({"b": 2}, script_utils.without_paths({"a": 1, "b": 2}, ["a"]))
        self.assertEqual(["b", "c"], script_utils.without_paths(["a", "b", "c"], ("a",)))
        self.assertEqual(["a"], script_utils.without_paths(["a"], []))


class XdgStateHomeTest(unittest.TestCase):
    def test_only_an_absolute_value_is_used_else_the_home_state_folder(self):
        home_state = pathlib.Path("/home/someone/.local/state")
        cases = {"unset": None, "empty": "", "relative": "relstate", "absolute": "/var/state"}
        for label, value in cases.items():
            environ = {"HOME": "/home/someone"}
            if value is not None:
                environ["XDG_STATE_HOME"] = value
            with self.subTest(label), unittest.mock.patch.dict(os.environ, environ, clear=True):
                expected = pathlib.Path(value) if label == "absolute" else home_state
                self.assertEqual(expected, script_utils.xdg_state_home(), label)


class CanAppendTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = pathlib.Path(temp.name)

    @unittest.skipIf(os.geteuid() == 0, "root writes to a read-only file")
    def test_a_file_needs_to_be_writable_and_a_missing_one_needs_a_writable_folder(self):
        writable = self.folder / "w.jsonl"
        writable.write_text("")
        read_only = self.folder / "r.jsonl"
        read_only.write_text("")
        os.chmod(read_only, 0o444)

        self.assertTrue(script_utils.can_append(writable))
        self.assertFalse(script_utils.can_append(read_only))
        self.assertTrue(script_utils.can_append(self.folder / "new.jsonl"))
        os.chmod(self.folder, 0o555)
        self.addCleanup(os.chmod, self.folder, 0o755)
        self.assertFalse(script_utils.can_append(self.folder / "new.jsonl"))


class StateFilePathTest(unittest.TestCase):
    def test_every_character_outside_the_safe_set_becomes_an_underscore_and_the_suffix_is_added(self):
        cases = [
            ("session-1_a.b", ".jsonl", "/state/session-1_a.b.jsonl"),
            ("shop/feature x", ".json", "/state/shop_feature_x.json"),
            ("../escape", ".jsonl", "/state/.._escape.jsonl"),
        ]
        for name, suffix, expected in cases:
            with self.subTest(name=name):
                self.assertEqual(pathlib.Path(expected), script_utils.state_file_path("/state", name, suffix))


class DetailsWithOutcomeTest(unittest.TestCase):
    def test_only_the_entries_with_the_outcome_are_kept_in_map_order(self):
        outcomes = {"b": {"outcome": "x", "detail": "one"}, "a": {"outcome": "y", "detail": "two"},
                    "c": {"outcome": "x", "detail": "three"}}

        self.assertEqual(["b", "c"], list(script_utils.details_with_outcome(outcomes, "x")))
        self.assertEqual({"b": "one", "c": "three"}, script_utils.details_with_outcome(outcomes, "x"))
        self.assertEqual({}, script_utils.details_with_outcome(outcomes, "z"))
        self.assertEqual({}, script_utils.details_with_outcome({}, "x"))


class SubagentTypeTest(unittest.TestCase):
    def test_coder_types_match_each_coder_and_its_deep_variant_only(self):
        for name in ("coder", "coder-deep", "backend-coder", "frontend-coder-deep"):
            self.assertTrue(script_utils.CODERS.match(name), name)
        for name in ("code-reviewer", "coder-helper", "plan-coder", "Explore"):
            self.assertFalse(script_utils.CODERS.match(name), name)

    def test_reviewer_types_match_each_reviewer_and_its_deep_variant_only(self):
        for name in ("code-reviewer", "perf-reviewer-deep", "reviewer"):
            self.assertTrue(script_utils.REVIEWERS.match(name), name)
        for name in ("review-loop", "coder", "reviewer-notes", "Explore"):
            self.assertFalse(script_utils.REVIEWERS.match(name), name)


class FencedLineIndexesTest(unittest.TestCase):
    def test_lines_between_backtick_fences_and_the_fences_themselves_are_fenced(self):
        lines = ["# a", "```bash", "# not a heading", "```", "# b"]
        self.assertEqual({1, 2, 3}, script_utils.fenced_line_indexes(lines))

    def test_tilde_fence_is_closed_only_by_tildes(self):
        lines = ["~~~", "```", "# x", "~~~", "# y"]
        self.assertEqual({0, 1, 2, 3}, script_utils.fenced_line_indexes(lines))

    def test_a_longer_fence_is_not_closed_by_a_shorter_one(self):
        lines = ["````md", "```", "# x", "```", "````", "# y"]
        self.assertEqual({0, 1, 2, 3, 4}, script_utils.fenced_line_indexes(lines))

    def test_an_unclosed_fence_runs_to_the_end(self):
        self.assertEqual({1, 2}, script_utils.fenced_line_indexes(["# a", "```", "# b"]))

    def test_an_indented_fence_inside_a_list_item_counts(self):
        lines = ["- step", "    ```sh", "    # comment", "    ```", "# h"]
        self.assertEqual({1, 2, 3}, script_utils.fenced_line_indexes(lines))

    def test_closed_fence_indexes_leave_out_an_unclosed_fence(self):
        self.assertEqual(set(), script_utils.closed_fence_indexes(["# a", "```", "# b"]))
        lines = ["```", "x", "```", "# a", "~~~", "# b"]
        self.assertEqual({0, 1, 2}, script_utils.closed_fence_indexes(lines))
        self.assertEqual({0, 1, 2, 4, 5}, script_utils.fenced_line_indexes(lines))

    def test_text_with_no_fence_has_no_fenced_lines(self):
        self.assertEqual(set(), script_utils.fenced_line_indexes(["# a", "b `code` c"]))


class HeadingSectionIndexesTest(unittest.TestCase):
    def test_the_lines_under_the_heading_run_to_the_next_heading_of_its_level(self):
        lines = ["# t", "## Notes", "a", "## Other", "b"]
        self.assertEqual([2], script_utils.heading_section_indexes(lines, "Notes"))

    def test_a_deeper_heading_and_its_lines_stay_inside_the_section(self):
        lines = ["## Notes", "a", "#### Deep", "b", "## Other", "c"]
        self.assertEqual([1, 2, 3], script_utils.heading_section_indexes(lines, "Notes"))

    def test_a_higher_heading_ends_the_section(self):
        lines = ["### Notes", "a", "## Up", "b"]
        self.assertEqual([1], script_utils.heading_section_indexes(lines, "Notes"))

    def test_a_hash_line_inside_a_fence_is_not_a_heading_and_stays_in_the_section(self):
        lines = ["## Notes", "```", "## Other", "```", "tail", "## End"]
        self.assertEqual([1, 2, 3, 4], script_utils.heading_section_indexes(lines, "Notes"))

    def test_the_heading_text_must_match_exactly_and_every_matching_section_counts(self):
        lines = ["## Notes later", "a", "## Notes", "b", "## X", "## Notes", "c"]
        self.assertEqual([3, 6], script_utils.heading_section_indexes(lines, "Notes"))

    def test_text_with_no_such_heading_gives_no_lines(self):
        self.assertEqual([], script_utils.heading_section_indexes(["## A", "b"], "Notes"))


class TopLevelSectionsTest(unittest.TestCase):
    def test_only_two_hash_headings_outside_code_fences_start_a_section(self):
        lines = ["# Title", "## A", "### Deeper", "```", "## in a fence", "```", "text", "## B", "##C"]
        self.assertEqual([1, 7], script_utils.top_level_sections(lines))

    def test_text_with_no_section_gives_no_indexes(self):
        self.assertEqual([], script_utils.top_level_sections(["a", "# b"]))


class FrontmatterLineNumberTest(unittest.TestCase):
    def test_the_key_line_inside_the_frontmatter_gives_its_1_based_line(self):
        text = '---\ntype: "X"\ngenerated: {"by": "a"}\n---\n\nbody\n'
        self.assertEqual(3, script_utils.frontmatter_line_number(text, "generated"))

    def test_a_body_line_with_the_key_is_not_the_frontmatter_key(self):
        text = '---\ntype: "X"\n---\n\ngenerated: in the body\n'
        self.assertEqual(1, script_utils.frontmatter_line_number(text, "generated"))

    def test_text_with_no_frontmatter_gives_line_1(self):
        self.assertEqual(1, script_utils.frontmatter_line_number("generated: x\n", "generated"))


class FrontmatterCrlfTest(unittest.TestCase):
    CRLF_TEXT = '---\r\ntype: "X"\r\ngenerated: {"by": "a"}\r\n---\r\n\r\nbody\r\n'

    def test_a_crlf_frontmatter_value_is_read_without_the_carriage_return(self):
        self.assertEqual('{"by": "a"}', script_utils.frontmatter_value(self.CRLF_TEXT, "generated"))

    def test_a_crlf_frontmatter_key_line_gives_its_1_based_line(self):
        self.assertEqual(3, script_utils.frontmatter_line_number(self.CRLF_TEXT, "generated"))


class SubagentTranscriptPathTest(unittest.TestCase):
    def test_the_subagent_transcript_sits_in_a_folder_named_for_the_session_transcript(self):
        self.assertEqual("/t/s/subagents/agent-a1.jsonl", script_utils.subagent_transcript_path("/t/s.jsonl", "a1"))


class SubagentMetaNameTest(unittest.TestCase):
    def test_the_meta_name_and_its_inverse_agree(self):
        self.assertEqual("agent-a1.meta.json", script_utils.subagent_meta_name("a1"))
        self.assertEqual("a1", script_utils.subagent_id_from_meta_name("agent-a1.meta.json"))
        self.assertEqual("a1", script_utils.subagent_id_from_meta_name(script_utils.subagent_meta_name("a1")))


class LastTranscriptRecordTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.transcript = os.path.join(tmp.name, "agent-a1.jsonl")

    def write(self, text):
        with open(self.transcript, "w", encoding="utf-8") as fh:
            fh.write(text)

    def test_a_missing_file_and_an_empty_file_have_no_record(self):
        self.assertIsNone(script_utils.last_transcript_record(self.transcript))
        self.write("")
        self.assertIsNone(script_utils.last_transcript_record(self.transcript))

    def test_a_torn_last_line_has_no_record(self):
        self.write('{"a": 1}\n{"b": ')
        self.assertIsNone(script_utils.last_transcript_record(self.transcript))

    def test_a_last_record_that_is_a_list_has_no_record(self):
        self.write('{"a": 1}\n[1, 2]\n')
        self.assertIsNone(script_utils.last_transcript_record(self.transcript))


class VisibleTextTest(unittest.TestCase):
    def test_a_line_without_comments_comes_back_whole(self):
        self.assertEqual(("plain text", False), script_utils.visible_text("plain text", False))

    def test_an_inline_comment_is_removed(self):
        self.assertEqual(("a  b", False), script_utils.visible_text("a <!-- x --> b", False))

    def test_an_unclosed_comment_hides_the_rest_and_stays_open(self):
        self.assertEqual(("a ", True), script_utils.visible_text("a <!-- x", False))

    def test_an_open_comment_closes_on_a_later_line(self):
        self.assertEqual((" tail", False), script_utils.visible_text("end --> tail", True))
        self.assertEqual(("", True), script_utils.visible_text("still inside", True))

    def test_a_comment_opener_inside_inline_code_opens_nothing(self):
        self.assertEqual(("write `<!--` to open", False), script_utils.visible_text("write `<!--` to open", False))

    def test_a_real_comment_after_an_inline_code_span_still_opens(self):
        self.assertEqual(("`a` ", True), script_utils.visible_text("`a` <!-- x", False))


class WaitForTest(unittest.TestCase):
    def test_returns_the_value_the_check_finds_at_once(self):
        self.assertEqual("row", script_utils.wait_for(lambda: "row", 5, 0.01))

    def test_polls_until_the_check_finds_something(self):
        found = []
        threading.Timer(0.3, lambda: found.append("late")).start()
        result = script_utils.wait_for(lambda: found[0] if found else None, 5, 0.05)
        self.assertEqual("late", result)

    def test_gives_up_at_the_limit_with_none(self):
        started = time.monotonic()
        self.assertIsNone(script_utils.wait_for(lambda: None, 0.3, 0.05))
        self.assertLess(time.monotonic() - started, 2)

    def test_a_zero_limit_checks_once(self):
        calls = []
        self.assertIsNone(script_utils.wait_for(lambda: calls.append(1), 0, 0.05))
        self.assertEqual(1, len(calls))


class RunRetryingTest(unittest.TestCase):
    """A planted program that exits with the next code of a list on each run, or sleeps when the code is `hang`."""

    PROGRAM = (
        "import pathlib, sys, time\n"
        "folder = pathlib.Path(sys.argv[1])\n"
        "runs = len(list(folder.glob('run-*')))\n"
        "(folder / f'run-{runs}').write_text('')\n"
        "codes = (folder / 'codes').read_text().split()\n"
        "code = codes[min(runs, len(codes) - 1)]\n"
        "if code == 'hang':\n"
        "    time.sleep(30)\n"
        "print(f'run {runs} exit {code}')\n"
        "sys.exit(int(code))\n")

    def plant(self, codes):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)
        (self.folder / "codes").write_text(" ".join(codes))
        (self.folder / "program.py").write_text(self.PROGRAM)
        self.sleeps = []
        return [sys.executable, str(self.folder / "program.py"), str(self.folder)]

    def runs(self):
        return len(list(self.folder.glob("run-*")))

    def run_retrying(self, argv, attempts=4, timeout_seconds=10):
        return script_utils.run_retrying(argv, (75,), attempts, 2, timeout_seconds, sleep=self.sleeps.append)

    def test_a_clean_run_is_not_repeated(self):
        done = self.run_retrying(self.plant(["0"]))
        self.assertEqual((0, 1, []), (done.returncode, self.runs(), self.sleeps))
        self.assertEqual("run 0 exit 0\n", done.stdout)

    def test_a_retry_code_is_run_again_with_a_growing_pause_until_it_clears(self):
        done = self.run_retrying(self.plant(["75", "75", "0"]))
        self.assertEqual((0, 3, [2, 4]), (done.returncode, self.runs(), self.sleeps))

    def test_a_retry_code_on_the_last_attempt_is_returned_not_raised(self):
        done = self.run_retrying(self.plant(["75"]), attempts=3)
        self.assertEqual((75, 3, [2, 4]), (done.returncode, self.runs(), self.sleeps))

    def test_any_other_failure_is_returned_at_once_without_a_retry(self):
        done = self.run_retrying(self.plant(["1", "0"]))
        self.assertEqual((1, 1, []), (done.returncode, self.runs(), self.sleeps))

    def test_a_timed_out_run_is_run_again(self):
        done = self.run_retrying(self.plant(["hang", "0"]), timeout_seconds=1)
        self.assertEqual((0, 2, [2]), (done.returncode, self.runs(), self.sleeps))

    def test_a_timeout_on_the_last_attempt_raises(self):
        argv = self.plant(["hang"])
        with self.assertRaises(subprocess.TimeoutExpired):
            self.run_retrying(argv, attempts=2, timeout_seconds=1)
        self.assertEqual((2, [2]), (self.runs(), self.sleeps))


class AttemptsWithinTest(unittest.TestCase):
    def test_the_tries_are_the_most_whose_growing_pauses_fit_the_wait(self):
        cases = [(18, 3, 4), (90, 3, 8), (2, 3, 1), (3, 3, 2), (0, 3, 1), (83, 3, 7), (84, 3, 8)]
        for wait, backoff, expected in cases:
            with self.subTest(wait=wait, backoff=backoff):
                self.assertEqual(expected, script_utils.attempts_within(wait, backoff))


class LedgerFailureReasonTest(unittest.TestCase):
    def test_the_reason_is_the_last_stderr_line_or_the_exit_code(self):
        cases = [("first\nlast\n", "last"), ("", "exited 3"), ("\n  \n", "exited 3")]
        for stderr, expected in cases:
            with self.subTest(stderr=stderr):
                done = subprocess.CompletedProcess(["ledger"], 3, stdout="", stderr=stderr)
                self.assertEqual(expected, script_utils.ledger_failure_reason(done))


class ReadLedgerTest(unittest.TestCase):
    """A planted `ledger` that logs each call. The pause between tries is 0 unless a test sets it."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)
        self.calls = self.folder / "calls"
        environment = unittest.mock.patch.dict(os.environ, {
            "PATH": os.pathsep.join([str(self.folder), "/usr/bin", "/bin"]),
            "CARGO_HOME": str(self.folder / "cargo"),
            script_utils.LEDGER_BACKOFF_ENV: "0", script_utils.LEDGER_CALL_TIMEOUT_ENV: "10"})
        environment.start()
        self.addCleanup(environment.stop)

    def plant(self, body):
        stub = self.folder / "ledger"
        stub.write_text(f'#!/bin/sh\necho x >> "{self.calls}"\ntries=$(wc -l < "{self.calls}")\n{body}')
        stub.chmod(0o755)

    def tries(self):
        return len(self.calls.read_text().split())

    def test_a_ledger_busy_for_six_tries_is_waited_for_and_its_answer_returned(self):
        self.plant('[ "$tries" -le 6 ] && { echo "cache behind" >&2; exit 75; }\necho "the answer: $*"\n')

        done = script_utils.read_ledger(["yield", "--deferred"])

        self.assertEqual((0, "the answer: yield --deferred\n", 7), (done.returncode, done.stdout, self.tries()))

    def test_another_failure_is_returned_after_one_try(self):
        self.plant('echo "broken schema" >&2\nexit 1\n')

        done = script_utils.read_ledger(["yield", "--deferred"])

        self.assertEqual((1, "broken schema\n", 1), (done.returncode, done.stderr, self.tries()))

    def test_a_ledger_that_stays_busy_raises_with_its_stderr_line_and_the_wait(self):
        self.plant('echo "cache behind: too many shard rows are not loaded yet; retry" >&2\nexit 75\n')

        with self.assertRaises(script_utils.LedgerBusyError) as raised:
            script_utils.read_ledger(["yield", "--deferred"])

        self.assertEqual("ledger yield --deferred: cache behind: too many shard rows are not loaded yet; retry "
                         "(0 s of pauses)", str(raised.exception))
        self.assertEqual(8, self.tries())

    def test_the_wait_in_the_message_is_the_sum_of_the_pauses(self):
        busy = subprocess.CompletedProcess(["ledger"], 75, "", "cache behind\n")
        with unittest.mock.patch.dict(os.environ, {script_utils.LEDGER_BACKOFF_ENV: "3"}), \
                unittest.mock.patch.object(script_utils, "run_retrying", return_value=busy) as retrying:
            self.plant("exit 75\n")
            with self.assertRaises(script_utils.LedgerBusyError) as raised:
                script_utils.read_ledger(["yield", "--deferred"])

        self.assertEqual("ledger yield --deferred: cache behind (84 s of pauses)", str(raised.exception))
        self.assertEqual(8, retrying.call_args.args[2])

    def test_a_ledger_that_never_answers_raises_busy(self):
        self.plant("exec sleep 30\n")
        os.environ[script_utils.LEDGER_CALL_TIMEOUT_ENV] = "0.3"

        with self.assertRaises(script_utils.LedgerBusyError) as raised:
            script_utils.read_ledger(["yield", "--deferred"])

        self.assertIn("no answer within 0.3 s", str(raised.exception))
        self.assertEqual(8, self.tries())

    def test_no_ledger_on_path_or_in_the_cargo_folder_raises_not_installed(self):
        with self.assertRaises(script_utils.LedgerNotInstalledError):
            script_utils.read_ledger(["yield", "--deferred"])

    def test_the_ledger_in_the_cargo_bin_folder_answers_when_path_has_none(self):
        cargo_bin = self.folder / "cargo" / "bin"
        cargo_bin.mkdir(parents=True)
        stub = cargo_bin / "ledger"
        stub.write_text('#!/bin/sh\necho "cargo ledger: $*"\n')
        stub.chmod(0o755)

        done = script_utils.read_ledger(["yield", "--deferred"])

        self.assertEqual((0, "cargo ledger: yield --deferred\n"), (done.returncode, done.stdout))


class MissingLedgerWarningTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)
        environment = unittest.mock.patch.dict(os.environ, {
            "PATH": os.pathsep.join([str(self.folder), "/usr/bin", "/bin"]),
            "CARGO_HOME": str(self.folder / "cargo"), "CLAUDE_TOOLKIT_TELEMETRY": "1"})
        environment.start()
        self.addCleanup(environment.stop)

    def test_telemetry_on_with_no_ledger_names_the_jsonl_fallback(self):
        warning = script_utils.missing_ledger_warning()

        self.assertIn("No ledger found on PATH or in the cargo bin folder ($CARGO_HOME/bin, default ~/.cargo/bin)",
                      warning)
        self.assertIn("jsonl files under ~/.claude", warning)

    def test_no_ledger_when_cargo_home_and_home_are_unset_gives_none_not_a_guess(self):
        del os.environ["CARGO_HOME"]
        os.environ["HOME"] = ""

        self.assertIsNone(script_utils.ledger_bin())

    def test_a_directory_named_ledger_in_the_cargo_bin_folder_is_not_a_ledger(self):
        (self.folder / "cargo" / "bin" / "ledger").mkdir(parents=True)

        self.assertIsNone(script_utils.ledger_bin())

    def test_telemetry_off_gives_no_warning(self):
        os.environ["CLAUDE_TOOLKIT_TELEMETRY"] = "0"

        self.assertIsNone(script_utils.missing_ledger_warning())

    def test_a_ledger_on_path_gives_no_warning(self):
        stub = self.folder / "ledger"
        stub.write_text("#!/bin/sh\n")
        stub.chmod(0o755)

        self.assertIsNone(script_utils.missing_ledger_warning())


class RunProcessTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)

    def test_a_list_command_returns_its_exit_code_and_both_streams(self):
        code, stdout, stderr = script_utils.run_process(
            [sys.executable, "-c", "import sys; print('out'); print('err', file=sys.stderr); sys.exit(3)"],
            self.folder)
        self.assertEqual((3, "out\n", "err\n"), (code, stdout, stderr))

    def test_a_string_command_runs_in_the_shell_in_the_given_folder(self):
        code, stdout, _ = script_utils.run_process("pwd && echo $((1 + 2))", self.folder)
        self.assertEqual(0, code)
        self.assertEqual([str(self.folder.resolve()), "3"], stdout.split())

    def test_stdin_reaches_the_command(self):
        command = [sys.executable, "-c", "import sys; print(sys.stdin.read().upper())"]
        code, stdout, _ = script_utils.run_process(command, self.folder, stdin="hello")
        self.assertEqual((0, "HELLO\n"), (code, stdout))

    def test_a_command_that_outlives_the_timeout_returns_no_exit_code_with_what_it_printed(self):
        started = time.monotonic()
        code, stdout, _ = script_utils.run_process("echo before; sleep 30", self.folder, timeout=1)
        self.assertIsNone(code)
        self.assertEqual("before\n", stdout)
        self.assertLess(time.monotonic() - started, 10)

    def test_a_timeout_kills_a_child_that_holds_the_pipes_open(self):
        marker = self.folder / "survived"
        command = f"(sleep 3; touch {marker}) & wait"
        code, _, _ = script_utils.run_process(command, self.folder, timeout=1)
        self.assertIsNone(code)
        time.sleep(3.5)
        self.assertFalse(marker.exists())


class GitOutputTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = pathlib.Path(folder.name)
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)

    def test_stdout_comes_back_without_its_trailing_newline(self):
        top = script_utils.git_output(self.repo, "rev-parse", "--show-toplevel")
        self.assertEqual(str(self.repo.resolve()), top)

    def test_stderr_of_a_command_that_succeeds_is_not_part_of_the_answer(self):
        self.assertEqual("", script_utils.git_output(self.repo, "checkout", "-q", "-b", "topic"))
        self.assertEqual("", script_utils.git_output(self.repo, "checkout", "-b", "other"))

    def test_a_failing_command_a_folder_outside_any_repo_and_a_missing_folder_give_none(self):
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)

        self.assertIsNone(script_utils.git_output(self.repo, "rev-parse", "--verify", "-q", "HEAD"))
        self.assertIsNone(script_utils.git_output(outside.name, "rev-parse", "--show-toplevel"))
        self.assertIsNone(script_utils.git_output(self.repo / "missing", "status"))

    def test_a_non_ascii_name_comes_back_unquoted(self):
        (self.repo / "café.txt").write_text("x\n")
        self.assertEqual("café.txt", script_utils.git_output(self.repo, "ls-files", "--others"))

    @unittest.skipUnless(sys.platform.startswith("linux"), "only Linux file systems take a name that is not UTF-8")
    def test_a_name_that_is_not_utf8_round_trips_through_fsencode(self):
        name = b"caf\xe9.txt"
        (self.repo / os.fsdecode(name)).write_text("x\n")

        listing = script_utils.git_output(self.repo, "ls-files", "--others", "-z")

        self.assertEqual(name + b"\0", os.fsencode(listing))


class RemoteDefaultBranchTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = pathlib.Path(folder.name)
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)

    def test_origin_head_set_to_trunk_gives_origin_trunk(self):
        subprocess.run(["git", "-C", str(self.repo), "symbolic-ref", "refs/remotes/origin/HEAD",
                        "refs/remotes/origin/trunk"], check=True)

        self.assertEqual("origin/trunk", script_utils.remote_default_branch(self.repo, RuntimeError))

    def test_origin_head_not_set_gives_none(self):
        self.assertIsNone(script_utils.remote_default_branch(self.repo, RuntimeError))

    def test_a_folder_outside_any_repo_raises_the_passed_error_type(self):
        # A folder that does not exist cannot sit inside an enclosing repo, whatever TMPDIR is.
        missing = self.repo / "missing"

        with self.assertRaises(KeyError):
            script_utils.remote_default_branch(missing, KeyError)

    def test_origin_head_holding_a_detached_ref_gives_none(self):
        head = subprocess.run(["git", "-C", str(self.repo), "hash-object", "-w", "--stdin"], input="x",
                              capture_output=True, text=True, check=True).stdout.strip()
        subprocess.run(["git", "-C", str(self.repo), "update-ref", "--no-deref", "refs/remotes/origin/HEAD", head],
                       check=True)

        self.assertIsNone(script_utils.remote_default_branch(self.repo, RuntimeError))


class DiffPathsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = pathlib.Path(folder.name)
        self.git("init", "-q")
        (self.repo / "old.txt").write_text("one\ntwo\nthree\nfour\n")
        self.git("add", "old.txt")
        self.git("commit", "-q", "-m", "base")

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-C", str(self.repo), *args],
                       check=True, capture_output=True)

    def test_only_the_staged_path_comes_back(self):
        (self.repo / "staged.txt").write_text("s\n")
        self.git("add", "staged.txt")
        (self.repo / "old.txt").write_text("changed\n")
        self.assertEqual({"staged.txt"}, script_utils.diff_paths(self.repo, "--cached"))

    def test_a_staged_rename_names_the_old_and_the_new_path(self):
        self.git("mv", "old.txt", "new.txt")
        self.assertEqual({"old.txt", "new.txt"}, script_utils.diff_paths(self.repo, "--cached"))

    def test_an_empty_diff_is_an_empty_set(self):
        self.assertEqual(set(), script_utils.diff_paths(self.repo, "--cached"))

    def test_a_failure_is_none(self):
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        self.assertIsNone(script_utils.diff_paths(outside.name, "--cached"))
        self.assertIsNone(script_utils.diff_paths(self.repo, "no-such-revision"))

    def test_names_that_git_would_quote_come_back_as_they_are(self):
        names = ['a"b.txt', "back\\slash.txt", "tab\there.txt", "new\nline.txt"]
        for name in names:
            (self.repo / name).write_text("x\n")
        self.git("add", "--", *names)
        self.assertEqual(set(names), script_utils.diff_paths(self.repo, "--cached"))


class RepoFilePathsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = pathlib.Path(folder.name)
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)

    def test_tracked_and_untracked_files_come_back_sorted_and_ignored_ones_do_not(self):
        (self.repo / ".gitignore").write_text("skip.txt\n")
        (self.repo / "tracked.py").write_text("x = 1\n")
        subprocess.run(["git", "add", "tracked.py"], cwd=self.repo, check=True)
        (self.repo / "sub").mkdir()
        (self.repo / "sub" / "new.py").write_text("y = 2\n")
        (self.repo / "skip.txt").write_text("z\n")

        self.assertEqual([".gitignore", "sub/new.py", "tracked.py"], script_utils.repo_file_paths(self.repo))

    def test_a_tracked_file_deleted_in_the_work_tree_is_still_listed_and_a_modified_one_appears_once(self):
        (self.repo / "gone.py").write_text("x = 1\n")
        (self.repo / "edited.py").write_text("y = 1\n")
        subprocess.run(["git", "add", "."], cwd=self.repo, check=True)
        (self.repo / "gone.py").unlink()
        (self.repo / "edited.py").write_text("y = 2\n")

        self.assertEqual(["edited.py", "gone.py"], script_utils.repo_file_paths(self.repo))

    def test_a_folder_outside_any_repo_gives_none(self):
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)

        self.assertIsNone(script_utils.repo_file_paths(outside.name))


class JoinedDistinctTest(unittest.TestCase):
    def test_equal_values_appear_once_and_empty_values_are_dropped(self):
        self.assertEqual("Q? (a.ts:3)", script_utils.joined_distinct(["Q? (a.ts:3)", "", "Q? (a.ts:3)"]))

    def test_different_values_are_joined_in_order(self):
        self.assertEqual("a - b", script_utils.joined_distinct(["a", "b"]))
        self.assertEqual("a | b", script_utils.joined_distinct(["a", "b"], " | "))


class HangingIndentLinesTest(unittest.TestCase):
    def test_the_first_line_takes_the_lead_and_later_lines_the_indent(self):
        self.assertEqual(["1. a", "   b", "   c"], script_utils.hanging_indent_lines("1. ", "a\nb\nc"))
        self.assertEqual(["- a", "  b"], script_utils.hanging_indent_lines("- ", "a\nb", indent="  "))

    def test_empty_text_gives_no_lines(self):
        self.assertEqual([], script_utils.hanging_indent_lines("1. ", ""))

    def test_a_value_that_is_not_text_prints_as_text(self):
        self.assertEqual(["- 5"], script_utils.hanging_indent_lines("- ", 5))


class SortableUniqueIdTest(unittest.TestCase):
    def test_ids_made_in_one_second_differ_and_later_seconds_sort_later(self):
        first = script_utils.sortable_unique_id(1000)
        self.assertNotEqual(first, script_utils.sortable_unique_id(1000))
        self.assertLess(first, script_utils.sortable_unique_id(1001))


class LastChangeNsTest(unittest.TestCase):
    def test_a_renamed_file_with_an_old_mtime_reports_its_newer_ctime(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        source = pathlib.Path(temp_dir.name) / "source.md"
        source.write_text("x\n")
        os.utime(source, (50, 50))
        moved = pathlib.Path(temp_dir.name) / "moved.md"
        source.rename(moved)

        self.assertEqual(50 * 10**9, moved.stat().st_mtime_ns)
        self.assertGreater(script_utils.last_change_ns(moved), 50 * 10**9)

    def test_a_file_whose_mtime_was_set_into_the_future_reports_the_mtime(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        path = pathlib.Path(temp_dir.name) / "future.md"
        path.write_text("x\n")
        future = time.time() + 1000
        os.utime(path, (future, future))

        self.assertEqual(path.stat().st_mtime_ns, script_utils.last_change_ns(path))


class TextAndFileHelpersTest(unittest.TestCase):
    def test_one_line_collapses_whitespace_and_cuts(self):
        self.assertEqual(script_utils.one_line("a \n  b\t c"), "a b c")
        self.assertEqual(script_utils.one_line("abcdef", 3), "abc")

    def test_first_line_takes_the_first_line_of_the_stripped_text_or_empty(self):
        self.assertEqual(script_utils.first_line("\n  one\ntwo\n"), "one")
        self.assertEqual(script_utils.first_line("  \n"), "")
        self.assertEqual(script_utils.first_line(ValueError("bad\nmore")), "bad")

    def test_first_number(self):
        self.assertEqual(script_utils.first_number("2 of 3"), 2)
        self.assertIsNone(script_utils.first_number("two"))
        self.assertIsNone(script_utils.first_number(None))

    def test_normalize_path_strips_ticks_dot_slash_and_line_suffix(self):
        self.assertEqual(script_utils.normalize_path("`./src/a.ts:12-20`"), "src/a.ts")
        self.assertEqual(script_utils.normalize_path("a.ts:1, b.ts:2"), "a.ts")
        self.assertEqual(script_utils.normalize_path("src/a.ts"), "src/a.ts")

    def test_split_location_returns_path_and_first_line(self):
        self.assertEqual(script_utils.split_location("a.ts:12-20, b.ts:3"), ("a.ts", 12))
        self.assertEqual(script_utils.split_location("a.ts"), ("a.ts", 0))
        self.assertEqual(script_utils.split_location("a.ts:x"), ("a.ts", 0))

    def test_paths_named_collects_the_first_path_and_every_path_line_token_once(self):
        paths = script_utils.paths_named("./a.ts:1", "see b.ts:2 and `c.ts:3-4` and a.ts:9", None)
        self.assertEqual(paths, ["a.ts", "b.ts", "c.ts"])

    def test_append_jsonl_and_read_jsonl_round_trip_and_skip_torn_lines(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = pathlib.Path(directory.name) / "deep" / "rows.jsonl"
        script_utils.append_jsonl(path, {"n": 1})
        script_utils.append_jsonl(path, {"n": 2})
        with open(str(path), "a") as handle:
            handle.write('{"torn": \n[1]\n')
        self.assertEqual(script_utils.read_jsonl(path), [{"n": 1}, {"n": 2}])
        self.assertEqual(script_utils.read_jsonl(path.parent / "missing.jsonl"), [])

    def test_concurrent_appends_never_interleave_inside_a_row(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = pathlib.Path(directory.name) / "rows.jsonl"
        threads = [threading.Thread(target=lambda n=n: [script_utils.append_jsonl(path, {"n": n, "pad": "x" * 500})
                                                          for _ in range(20)]) for n in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(len(script_utils.read_jsonl(path)), 160)


class NearestFileUpwardTest(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.root = pathlib.Path(temp_dir.name) / "repo"
        (self.root / "pkg/src/deep").mkdir(parents=True)
        (self.root / "pkg/package.json").write_text("{}")

    def test_the_nearest_file_above_the_start_is_found(self):
        found = script_utils.nearest_file_upward(self.root / "pkg/src/deep", "package.json", self.root)

        self.assertEqual(self.root / "pkg/package.json", found)

    def test_a_file_in_the_stop_directory_itself_is_found(self):
        (self.root / "Cargo.toml").write_text("")

        found = script_utils.nearest_file_upward(self.root / "other", "Cargo.toml", self.root)

        self.assertEqual(self.root / "Cargo.toml", found)

    def test_the_search_stops_at_the_stop_directory(self):
        found = script_utils.nearest_file_upward(self.root / "pkg/src", "package.json", self.root / "pkg/src")

        self.assertIsNone(found)

    def test_a_start_that_climbs_out_through_dot_dot_finds_nothing_in_the_sibling_tree(self):
        sibling = self.root.parent / "sibling"
        sibling.mkdir()
        (sibling / "package.json").write_text("{}")

        found = script_utils.nearest_file_upward(self.root / "../sibling", "package.json", self.root)

        self.assertIsNone(found)


class DirectoryRelativeToTest(unittest.TestCase):
    def test_a_directory_under_the_root_reads_as_its_relative_path(self):
        root = pathlib.Path("/work/repo")

        self.assertEqual("crates/api", script_utils.directory_relative_to(root, root / "crates/api"))

    def test_the_root_itself_reads_as_empty_text(self):
        root = pathlib.Path("/work/repo")

        self.assertEqual("", script_utils.directory_relative_to(root, root))


class IsExecutableFileInsideTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = pathlib.Path(directory.name) / "root"
        (self.root / "bin").mkdir(parents=True)

    def make_file(self, path, mode):
        path.write_text("#!/bin/sh\n")
        path.chmod(mode)
        return path

    def test_an_executable_file_under_the_root_is_one_by_a_relative_or_absolute_path(self):
        tool = self.make_file(self.root / "bin" / "tool", 0o755)

        for path in ("bin/tool", "./bin/tool", str(tool)):
            with self.subTest(path=path):
                self.assertTrue(script_utils.is_executable_file_inside(self.root, path))

    def test_a_root_reached_through_a_symlink_accepts_relative_and_resolved_absolute_paths(self):
        tool = self.make_file(self.root / "bin" / "tool", 0o755)
        alias = self.root.parent / "alias"
        alias.symlink_to(self.root)

        for path in ("bin/tool", str(tool)):
            with self.subTest(path=path):
                self.assertTrue(script_utils.is_executable_file_inside(alias, path))

    def test_the_root_may_be_given_as_text(self):
        self.make_file(self.root / "bin" / "tool", 0o755)

        self.assertTrue(script_utils.is_executable_file_inside(str(self.root), "bin/tool"))

    def test_a_file_without_the_execute_bit_a_folder_and_a_missing_file_are_not_one(self):
        self.make_file(self.root / "bin" / "plain", 0o644)

        for path in ("bin/plain", "bin", "bin/missing"):
            with self.subTest(path=path):
                self.assertFalse(script_utils.is_executable_file_inside(self.root, path))

    def test_a_path_that_leaves_the_root_by_dots_or_by_an_absolute_path_is_not_one(self):
        outside = self.make_file(self.root.parent / "outside-tool", 0o755)

        self.make_file(self.root / "bin" / "tool", 0o755)
        far = self.root.parent / "far" / "deep"
        far.mkdir(parents=True)
        self.make_file(self.root.parent / "far" / "tool", 0o755)
        (self.root / "bin" / "link").symlink_to(far)

        for path in (
            "../outside-tool",
            "bin/../../outside-tool",
            str(outside),
            "bin/../bin/tool",
            "bin/link/../tool",
            "bin/link/../../tool",
        ):
            with self.subTest(path=path):
                self.assertFalse(script_utils.is_executable_file_inside(self.root, path))

    def test_a_dangling_link_and_a_link_to_a_non_executable_target_are_not_one(self):
        plain = self.make_file(self.root.parent / "plain", 0o644)
        (self.root / "bin" / "dangling").symlink_to(self.root.parent / "missing")
        (self.root / "bin" / "to-plain").symlink_to(plain)

        for path in ("bin/dangling", "bin/to-plain"):
            with self.subTest(path=path):
                self.assertFalse(script_utils.is_executable_file_inside(self.root, path))

    def test_a_venv_or_node_modules_link_to_a_target_outside_the_root_is_one(self):
        outside = self.make_file(self.root.parent / "python3.12", 0o755)
        (self.root / ".venv" / "bin").mkdir(parents=True)
        (self.root / ".venv" / "bin" / "python").symlink_to(outside)
        (self.root / "node_modules" / ".bin").mkdir(parents=True)
        (self.root / "node_modules" / ".bin" / "vitest").symlink_to(outside)

        for path in (".venv/bin/python", "node_modules/.bin/vitest", str(self.root / ".venv" / "bin" / "python")):
            with self.subTest(path=path):
                self.assertTrue(script_utils.is_executable_file_inside(self.root, path))


class InsideGitWorkTreeTest(unittest.TestCase):
    def folder(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        return pathlib.Path(temp_dir.name)

    def test_a_file_in_a_repo_is_inside_and_a_file_outside_any_repo_is_not(self):
        repo = self.folder()
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        (repo / "a.py").write_text("x\n")
        elsewhere = self.folder()
        (elsewhere / "b.py").write_text("x\n")

        self.assertTrue(script_utils.inside_git_work_tree(str(repo / "a.py")))
        self.assertFalse(script_utils.inside_git_work_tree(str(elsewhere / "b.py")))

    def test_a_path_in_folders_that_do_not_exist_yet_is_judged_from_the_nearest_existing_parent(self):
        repo = self.folder()
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        elsewhere = self.folder()

        self.assertTrue(script_utils.inside_git_work_tree(str(repo / "new" / "deeper" / "a.py")))
        self.assertFalse(script_utils.inside_git_work_tree(str(elsewhere / "new" / "deeper" / "b.py")))

    def test_when_git_cannot_run_a_dot_git_entry_in_a_parent_decides(self):
        repo = self.folder()
        (repo / ".git").mkdir()
        (repo / "src").mkdir()
        elsewhere = self.folder()

        with unittest.mock.patch.dict(os.environ, {"PATH": str(self.folder())}):
            self.assertTrue(script_utils.inside_git_work_tree(str(repo / "src" / "a.py")))
            self.assertFalse(script_utils.inside_git_work_tree(str(elsewhere / "b.py")))

    def test_a_file_symlink_from_outside_a_repo_into_a_repo_is_inside(self):
        repo = self.folder()
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        (repo / "a.py").write_text("x\n")
        elsewhere = self.folder()
        link = elsewhere / "link.py"
        link.symlink_to(repo / "a.py")

        self.assertTrue(script_utils.inside_git_work_tree(str(link)))

    def test_a_repo_root_folder_passed_in_is_inside(self):
        repo = self.folder()
        subprocess.run(["git", "init", "-q", str(repo)], check=True)

        self.assertTrue(script_utils.inside_git_work_tree(str(repo)))

    def test_when_git_refuses_the_folder_a_dot_git_entry_in_a_parent_decides(self):
        repo = self.folder()
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        (repo / "a.py").write_text("x\n")
        elsewhere = self.folder()
        (elsewhere / "b.py").write_text("x\n")

        with unittest.mock.patch.dict(os.environ, {"GIT_TEST_ASSUME_DIFFERENT_OWNER": "1"}):
            refused = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"], cwd=str(repo),
                                     capture_output=True)
            self.assertNotEqual(0, refused.returncode)
            self.assertTrue(script_utils.inside_git_work_tree(str(repo / "a.py")))
            self.assertFalse(script_utils.inside_git_work_tree(str(elsewhere / "b.py")))

    def test_the_inside_of_a_dot_git_folder_is_not_a_work_tree_with_or_without_git(self):
        repo = self.folder()
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        hook = repo / ".git" / "hooks" / "x.sh"
        hook.write_text("x\n")

        self.assertFalse(script_utils.inside_git_work_tree(str(hook)))
        with unittest.mock.patch.dict(os.environ, {"PATH": str(self.folder())}):
            self.assertFalse(script_utils.inside_git_work_tree(str(hook)))

    def test_the_inside_of_a_bare_repo_is_not_a_work_tree_with_or_without_git(self):
        bare = self.folder()
        subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
        hook = bare / "hooks" / "x.sh"
        hook.write_text("x\n")

        self.assertFalse(script_utils.inside_git_work_tree(str(hook)))
        with unittest.mock.patch.dict(os.environ, {"PATH": str(self.folder())}):
            self.assertFalse(script_utils.inside_git_work_tree(str(hook)))


class IsGitIgnoredTest(unittest.TestCase):
    def folder(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return pathlib.Path(tmp.name)

    def test_an_ignored_path_is_ignored_even_before_it_exists_and_a_tracked_one_is_not(self):
        repo = self.folder()
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        (repo / ".gitignore").write_text("probe/\n")
        (repo / "probe").mkdir()
        (repo / "probe" / "tracked.py").write_text("x\n")
        subprocess.run(["git", "-C", str(repo), "add", "-f", "probe/tracked.py"], check=True)

        self.assertTrue(script_utils.is_git_ignored(str(repo / "probe" / "new" / "a.py")))
        self.assertFalse(script_utils.is_git_ignored(str(repo / "probe" / "tracked.py")))
        self.assertFalse(script_utils.is_git_ignored(str(repo / "other.py")))

    def test_a_path_outside_a_repo_or_with_git_missing_is_not_ignored(self):
        repo = self.folder()
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        (repo / ".gitignore").write_text("probe/\n")
        elsewhere = self.folder()

        self.assertFalse(script_utils.is_git_ignored(str(elsewhere / "a.py")))
        with unittest.mock.patch.dict(os.environ, {"PATH": str(self.folder())}):
            self.assertFalse(script_utils.is_git_ignored(str(repo / "probe" / "a.py")))


class LeadingEnvAssignmentsTest(unittest.TestCase):
    def test_a_line_gives_the_assignments_it_starts_with_as_written(self):
        self.assertEqual(["A=1", "B=/x/y.py"], script_utils.leading_env_assignments(["A=1 B=/x/y.py cargo test"]))

    def test_a_quoted_value_with_spaces_is_kept_whole(self):
        self.assertEqual(['GREETING="a b"'], script_utils.leading_env_assignments(['GREETING="a b" bash -c true']))

    def test_the_first_line_to_set_a_name_decides_its_value_and_order_is_first_seen(self):
        lines = ["B=1 make", "A=2 make", "B=3 make"]

        self.assertEqual(["B=1", "A=2"], script_utils.leading_env_assignments(lines))

    def test_a_line_with_no_leading_assignment_or_only_an_assignment_sets_nothing(self):
        lines = ["cargo test", "echo A=1", "A=1", "  ", ""]

        self.assertEqual([], script_utils.leading_env_assignments(lines))

    def test_an_assignment_after_the_command_is_not_a_leading_one(self):
        self.assertEqual([], script_utils.leading_env_assignments(["cargo test A=1", "cargo test A=1 --quiet"]))

    def test_no_lines_give_no_assignments(self):
        self.assertEqual([], script_utils.leading_env_assignments([]))

    def test_an_assignment_whose_value_the_shell_would_run_or_expand_is_not_a_setting(self):
        lines = ['n=$(ledger count) && test "$n" = 3', "S=...; cargo test", "PATH=/x/bin:$PATH cargo test",
                 "T=$(find . -name x) cargo test", "Q=`date` cargo test", "A=1&&cargo test", "B=x|cargo test",
                 "C=<in cargo test", 'D="a $HOME" cargo test', "E='a;b' cargo test", "F=1 && cargo test",
                 "G=1 ; cargo test", "H=1 | cat", "I=1 # note", "J=1 > out.txt", "K=1 (cargo test)", "L=1 {cargo test}",
                 "M=1 ! cargo test", 'N="x\\" cmd"', 'O="a\\b" cargo test', "X=~/a cargo test",
                 "X=a:~/b cargo test"]

        self.assertEqual([], script_utils.leading_env_assignments(lines))

    def test_a_literal_assignment_followed_by_one_the_shell_would_expand_gives_nothing(self):
        self.assertEqual([], script_utils.leading_env_assignments(["A=1 B=$(x) cargo test"]))

    def test_a_quoted_literal_value_and_a_path_value_are_settings(self):
        lines = ['LEDGER_ORACLE="on" cargo test', "ROOT='/x/y z' cargo test", "HOOK=/home/u/dotfiles/a.sh bash t.sh"]

        self.assertEqual(['LEDGER_ORACLE="on"', "ROOT='/x/y z'", "HOOK=/home/u/dotfiles/a.sh"],
                         script_utils.leading_env_assignments(lines))

    def test_a_span_of_only_assignments_is_prose_not_a_setting(self):
        self.assertEqual(
            [], script_utils.leading_env_assignments(["src=index pass=done", "src=index", "src=index ", "A=1  "])
        )

    def test_a_span_of_assignments_then_a_word_gives_the_assignments(self):
        self.assertEqual(["src=index"], script_utils.leading_env_assignments(["src=index pass"]))


class FirstCommandWordTest(unittest.TestCase):
    def test_the_word_after_the_leading_assignments_is_the_command(self):
        self.assertEqual("RUN", script_utils.first_command_word("FOO=1 RUN x"))
        self.assertEqual("cargo", script_utils.first_command_word("A=1 B='x y' cargo test"))
        self.assertEqual("npm", script_utils.first_command_word("  npm test "))
        self.assertEqual("cargo", script_utils.first_command_word("CARGO_BUILD_JOBS=4 cargo test --lib a::b"))
        self.assertEqual(["CARGO_BUILD_JOBS=4"], script_utils.leading_env_assignments(
            ["CARGO_BUILD_JOBS=4 cargo test --test side_streams"]))

    def test_a_command_of_only_blanks_has_no_first_word(self):
        self.assertEqual("", script_utils.first_command_word("   "))

    def test_the_command_after_an_assignment_that_runs_or_expands_something_is_the_command(self):
        commands = {"T=$(find . -name x) cargo test": "cargo",
                    "LEDGER_REAL_DOTFILES=$HOME/dotfiles cargo test --test x": "cargo",
                    "PATH=/x/bin:$PATH cargo test": "cargo",
                    'DATABASE_URL="$TEST_DB" pytest -q': "pytest",
                    "A=1 B=$(x) C='y z' make all": "make"}
        for command, word in commands.items():
            with self.subTest(command=command):
                self.assertEqual(word, script_utils.first_command_word(command))

    def test_an_assignment_followed_by_a_control_operator_has_no_command_after_it(self):
        for command in ("A=1 && cargo test", "A=1 ; cargo test", "A=1 | cat", "A=1 # note", "S=...; cargo test"):
            with self.subTest(command=command):
                self.assertEqual(command, script_utils.without_leading_env_assignments(command))

    def test_the_command_after_the_assignments_is_given_back(self):
        self.assertEqual("npm test", script_utils.without_leading_env_assignments(" CI=1 npm test"))
        self.assertEqual("npm test", script_utils.without_leading_env_assignments("npm test"))
        self.assertEqual("cargo test", script_utils.without_leading_env_assignments('PATH=/x:$PATH A="$B" cargo test'))


class BacktickedSpansTest(unittest.TestCase):
    def test_backticked_spans_are_the_text_between_backticks_in_order(self):
        self.assertEqual(["a b", "c"], script_utils.backticked_spans("x `a b` y `c` z"))
        self.assertEqual([], script_utils.backticked_spans("no code here"))


class WriteTextAtomicallyTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = pathlib.Path(directory.name)

    def test_the_text_replaces_the_old_file_and_no_temp_file_stays(self):
        target = self.folder / "state.json"
        target.write_text("old")

        script_utils.write_text_atomically(target, "new")

        self.assertEqual("new", target.read_text())
        self.assertEqual(["state.json"], sorted(path.name for path in self.folder.iterdir()))

    def test_a_new_file_gets_the_mode_that_write_text_gives_under_the_umask(self):
        for umask, expected_mode in ((0o022, 0o644), (0o077, 0o600), (0o002, 0o664)):
            with self.subTest(umask=oct(umask)):
                target = self.folder / f"state-{umask:o}.json"
                previous_umask = os.umask(umask)
                try:
                    script_utils.write_text_atomically(target, "new")
                finally:
                    os.umask(previous_umask)

                self.assertEqual(expected_mode, target.stat().st_mode & 0o777)

    def test_an_existing_file_keeps_its_mode(self):
        for mode in (0o600, 0o664, 0o755):
            with self.subTest(mode=oct(mode)):
                target = self.folder / f"state-{mode:o}.json"
                target.write_text("old")
                target.chmod(mode)

                script_utils.write_text_atomically(target, "new")

                self.assertEqual("new", target.read_text())
                self.assertEqual(mode, target.stat().st_mode & 0o777)

    def test_a_failed_replace_keeps_the_old_file_and_removes_the_temp_file(self):
        target = self.folder / "state.json"
        target.write_text("old")

        with unittest.mock.patch("os.replace", side_effect=OSError("disk full")), self.assertRaises(OSError):
            script_utils.write_text_atomically(target, "new")

        self.assertEqual("old", target.read_text())
        self.assertEqual(["state.json"], sorted(path.name for path in self.folder.iterdir()))


class AgentTranscriptPathTest(unittest.TestCase):
    def test_the_path_the_event_names_wins_over_the_one_built_from_the_session_transcript(self):
        named = {"agent_transcript_path": "/t/named.jsonl", "transcript_path": "/t/s.jsonl", "agent_id": "a1"}
        built = {"transcript_path": "/t/s.jsonl", "agent_id": "a1"}
        self.assertEqual("/t/named.jsonl", script_utils.agent_transcript_path(named))
        self.assertEqual("/t/s/subagents/agent-a1.jsonl", script_utils.agent_transcript_path(built))


class PopOptionTest(unittest.TestCase):
    def test_flag_and_value_are_removed_wherever_they_sit(self):
        cases = [
            ("flag first", ["--by", "session", "accepted"], (["accepted"], "session")),
            ("flag last with value", ["accepted", "--by", "user"], (["accepted"], "user")),
            ("flag in the middle", ["a", "--by", "x", "b"], (["a", "b"], "x")),
            ("flag absent", ["a", "b"], (["a", "b"], None)),
            ("flag with no value", ["a", "--by"], (["a"], "")),
        ]
        for message, arguments, expected in cases:
            with self.subTest(message):
                self.assertEqual(expected, script_utils.pop_option(arguments, "--by"))

    def test_the_given_list_is_not_changed(self):
        arguments = ["a", "--by", "x"]

        script_utils.pop_option(arguments, "--by")

        self.assertEqual(["a", "--by", "x"], arguments)


class PreloadedSkillsPromptTest(unittest.TestCase):
    def claude_home(self, agent_text, skill_texts):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        home = pathlib.Path(folder.name)
        (home / "agents").mkdir()
        (home / "agents" / "coder.md").write_text(agent_text)
        for name, skill_text in skill_texts.items():
            (home / "skills" / name).mkdir(parents=True)
            (home / "skills" / name / "SKILL.md").write_text(skill_text)
        return home

    def test_each_preloaded_skill_comes_without_its_frontmatter_under_its_base_directory(self):
        skill_texts = {"coder-core": "---\nname: coder-core\n---\n\n# Core\nRule one.\n", "extra": "# Extra\n"}
        home = self.claude_home("---\nname: coder\nskills:\n  - coder-core\n  - extra\n---\n\nBody.\n", skill_texts)

        prompt = script_utils.preloaded_skills_prompt("coder", home)

        self.assertEqual(f"Base directory for this skill: {home}/skills/coder-core\n\n# Core\nRule one.\n\n"
                         f"Base directory for this skill: {home}/skills/extra\n\n# Extra", prompt)

    def test_an_inline_skills_value_raises(self):
        with self.assertRaises(ValueError):
            script_utils.frontmatter_skills("---\nskills: [coder-core]\n---\n")

    def test_an_inline_skills_value_raises_naming_the_agent_file(self):
        home = self.claude_home("---\nname: coder\nskills: [coder-core]\n---\n\nBody.\n", {})

        with self.assertRaises(ValueError) as raised:
            script_utils.preloaded_skills_prompt("coder", home)

        self.assertIn(str(home / "agents" / "coder.md"), str(raised.exception))

    def test_a_missing_skill_raises_naming_the_agent_file_and_the_skill_path(self):
        home = self.claude_home("---\nname: coder\nskills:\n  - gone\n---\n\nBody.\n", {})

        with self.assertRaises(FileNotFoundError) as raised:
            script_utils.preloaded_skills_prompt("coder", home)

        self.assertIn(str(home / "agents" / "coder.md"), str(raised.exception))
        self.assertIn(str(home / "skills" / "gone" / "SKILL.md"), str(raised.exception))

    def test_no_skills_key_or_no_agent_file_gives_no_prompt(self):
        home = self.claude_home("---\nname: coder\n---\n\nBody.\n", {})

        self.assertEqual("", script_utils.preloaded_skills_prompt("coder", home))
        self.assertEqual("", script_utils.preloaded_skills_prompt("code-reviewer", home))
        self.assertEqual([], script_utils.frontmatter_skills("---\nname: coder\n---\n\nskills:\n  - body-text\n"))

    def test_json_string_list_reads_only_a_json_list_of_strings(self):
        self.assertEqual(["a", "b"], script_utils.json_string_list('["a", "b"]'))
        self.assertEqual([], script_utils.json_string_list("[]"))
        for text in ("not json", '["a", 1]', '{"a": "b"}', '"a"', "null"):
            with self.subTest(text):
                self.assertIsNone(script_utils.json_string_list(text))


class IsBlockerTest(unittest.TestCase):
    def test_a_mapping_is_a_blocker_only_when_its_blocker_field_reads_true_or_yes(self):
        for value in (True, "true", "Yes", " YES "):
            with self.subTest(value=value):
                self.assertTrue(script_utils.is_blocker({"blocker": value}))
        for item in ({"blocker": False}, {"blocker": "no"}, {}, "blocker: yes", None):
            with self.subTest(item=item):
                self.assertFalse(script_utils.is_blocker(item))


class EndsOnApiErrorTest(unittest.TestCase):
    def test_only_a_last_record_flagged_as_an_api_error_counts(self):
        fixture = pathlib.Path(__file__).resolve().parent / "fixtures" / "subagent_api_error_last_record.json"
        error = json.dumps(json.loads(fixture.read_text(encoding="utf-8")))
        work = json.dumps({"type": "assistant"})
        cases = {"error last": ([work, error, ""], True), "error then blank lines": ([error, "", ""], True),
                 "work after error": ([error, work], False),
                 "no error": ([work], False), "empty": ([], False), "torn last line": ([error, "{"], False)}
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for name, (lines, expected) in cases.items():
            with self.subTest(name):
                transcript = pathlib.Path(folder.name, "agent.jsonl")
                transcript.write_text("\n".join(lines), encoding="utf-8")
                stderr = io.StringIO()
                with contextlib.redirect_stderr(stderr):
                    self.assertEqual(script_utils.ends_on_api_error(transcript), expected)
                self.assertEqual(stderr.getvalue(), "")

    def test_a_directory_in_place_of_a_transcript_is_not_an_api_error_and_is_reported_on_stderr(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        stderr = io.StringIO()

        with contextlib.redirect_stderr(stderr):
            self.assertFalse(script_utils.ends_on_api_error(folder.name))

        self.assertIn("could not read", stderr.getvalue())

    def test_sibling_transcript_path_shares_the_subagent_file_name(self):
        session = "/p/sess.jsonl"
        subagent = script_utils.subagent_transcript_path(session, "abc")

        self.assertEqual(script_utils.sibling_transcript_path(subagent, "def"), "/p/sess/subagents/agent-def.jsonl")

    def test_a_missing_transcript_is_not_an_api_error(self):
        stderr = io.StringIO()

        with contextlib.redirect_stderr(stderr):
            self.assertFalse(script_utils.ends_on_api_error("/nonexistent/agent.jsonl"))

        self.assertEqual(stderr.getvalue(), "")


class SharedHelpersTest(unittest.TestCase):
    def test_the_last_assignment_for_a_name_wins_and_names_keep_first_seen_order(self):
        self.assertEqual(["A=3", "B=2"], script_utils.last_per_name(["A=1", "B=2", "A=3"]))

    def test_a_remote_url_gives_the_repo_name_without_git_or_trailing_slash(self):
        for url in ("git@host:org/app.git", "https://host/org/app/", "https://host/org/app", "/srv/git/app.git"):
            with self.subTest(url=url):
                self.assertEqual("app", script_utils.repo_name_from_url(url))

    def test_dropping_numbered_items_renumbers_the_kept_numbers_and_removes_a_dropped_one(self):
        cases = [
            ("drop the first", ["a", "b", "c"], [1], [2, 3], (["b", "c"], [1, 2])),
            ("drop a kept number's item", ["a", "b"], [2], [1, 2], (["a"], [1])),
            ("drop nothing", ["a", "b"], [], [2], (["a", "b"], [2])),
            ("drop everything", ["a"], [1], [1], ([], [])),
        ]
        for label, items, dropped, kept, expected in cases:
            with self.subTest(label):
                self.assertEqual(expected, script_utils.drop_numbered(items, dropped, kept))

    def test_repo_relative_reads_a_relative_path_against_the_repo_and_gives_none_outside_it(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = pathlib.Path(folder).resolve()
            outside = repo.parent / "elsewhere.txt"

            self.assertEqual("a/b.py", script_utils.repo_relative(repo, "a/b.py"))
            self.assertEqual("a/b.py", script_utils.repo_relative(repo, repo / "a" / "b.py"))
            self.assertIsNone(script_utils.repo_relative(repo, outside))

    def test_is_ancestor_is_true_for_an_ancestor_and_false_for_a_descendant_or_a_bad_ref(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = pathlib.Path(folder).resolve()
            identity = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(repo)]
            subprocess.run([*identity, "init", "-q"], check=True)
            subprocess.run([*identity, "commit", "-q", "--allow-empty", "-m", "one"], check=True)
            subprocess.run([*identity, "commit", "-q", "--allow-empty", "-m", "two"], check=True)

            self.assertTrue(script_utils.is_ancestor(repo, "HEAD~1", "HEAD"))
            self.assertFalse(script_utils.is_ancestor(repo, "HEAD", "HEAD~1"))
            self.assertFalse(script_utils.is_ancestor(repo, "no-such-ref", "HEAD"))

    def test_numbered_items_returns_the_named_items_in_order_and_a_number_past_the_end_raises(self):
        self.assertEqual(["c", "a"], script_utils.numbered_items([3, 1], ["a", "b", "c"]))
        self.assertEqual([], script_utils.numbered_items([], ["a"]))
        for number in (0, 4, -1):
            with self.subTest(number=number), self.assertRaises(script_utils.ItemNumberError) as raised:
                script_utils.numbered_items([1, number], ["a", "b", "c"])
            self.assertEqual((number, 3), (raised.exception.number, raised.exception.item_count))


GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.com", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}


class ReadJsonObjectTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.meta_path = os.path.join(tmp.name, "agent-a1.meta.json")

    def write_meta(self, text):
        with open(self.meta_path, "w", encoding="utf-8") as fh:
            fh.write(text)

    def test_a_missing_file_reads_as_empty(self):
        self.assertEqual(script_utils.read_json_object(self.meta_path), {})

    def test_a_str_path_and_a_path_read_the_same_object(self):
        self.write_meta('{"finished": true}')
        self.assertEqual(script_utils.read_json_object(self.meta_path), {"finished": True})
        self.assertEqual(script_utils.read_json_object(pathlib.Path(self.meta_path)), {"finished": True})

    def test_a_file_that_is_a_list_reads_as_empty(self):
        self.write_meta("[1, 2]")
        self.assertEqual(script_utils.read_json_object(self.meta_path), {})

    def test_a_torn_file_reads_as_empty_and_is_named_on_stderr_only_when_asked(self):
        self.write_meta('{"finished": tr')
        with contextlib.redirect_stderr(io.StringIO()) as quiet_stderr:
            quiet = script_utils.read_json_object(self.meta_path)
        with contextlib.redirect_stderr(io.StringIO()) as stderr:
            found = script_utils.read_json_object(self.meta_path, report_torn=True)
        self.assertEqual(quiet, {})
        self.assertEqual(quiet_stderr.getvalue(), "")
        self.assertEqual(found, {})
        self.assertIn(self.meta_path, stderr.getvalue())


class WorkTreeBlobRestoreTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = pathlib.Path(folder.name).resolve()
        (self.repo / "a.md").write_text("one\n\n")
        for argv in (["init", "-q", "-b", "main"], ["add", "."], ["commit", "-q", "-m", "init"]):
            subprocess.run(["git", *argv], cwd=self.repo, env={**os.environ, **GIT_ENV}, check=True,
                           capture_output=True)

    def test_a_kept_blob_restores_the_file_byte_for_byte_after_an_edit(self):
        (self.repo / "a.md").write_text("phase edit\n\n")
        blob = script_utils.work_tree_blob(self.repo, "a.md", keep_object=True)
        (self.repo / "a.md").write_text("coder edit\n")

        self.assertTrue(script_utils.restore_blob(self.repo, "a.md", blob))

        self.assertEqual((self.repo / "a.md").read_text(), "phase edit\n\n")

    def git_run(self, *argv):
        subprocess.run(["git", *argv], cwd=self.repo, env={**os.environ, **GIT_ENV}, check=True, capture_output=True)

    def test_an_index_entry_is_restored_after_the_path_is_staged_again(self):
        before = script_utils.index_entry(self.repo, "a.md")
        (self.repo / "a.md").write_text("staged\n")
        self.git_run("add", "a.md")
        self.assertNotEqual(script_utils.index_entry(self.repo, "a.md"), before)

        self.assertTrue(script_utils.restore_index_entry(self.repo, "a.md", before))

        self.assertEqual(script_utils.index_entry(self.repo, "a.md"), before)
        self.assertEqual((self.repo / "a.md").read_text(), "staged\n", "the work tree is left alone")

    def test_a_path_that_was_not_in_the_index_is_taken_out_again(self):
        (self.repo / "new.md").write_text("new\n")
        self.assertIsNone(script_utils.index_entry(self.repo, "new.md"))
        self.git_run("add", "new.md")

        self.assertTrue(script_utils.restore_index_entry(self.repo, "new.md", None))

        self.assertIsNone(script_utils.index_entry(self.repo, "new.md"))
        self.assertTrue((self.repo / "new.md").exists())

    def test_a_glob_character_path_is_taken_out_without_touching_a_path_the_glob_matches(self):
        (self.repo / "ab.txt").write_text("tracked\n")
        self.git_run("add", "ab.txt")
        self.git_run("commit", "-q", "-m", "ab")
        (self.repo / "a[b].txt").write_text("new\n")
        self.git_run("add", "a[b].txt")

        self.assertTrue(script_utils.restore_index_entry(self.repo, "a[b].txt", None))

        self.assertIsNone(script_utils.index_entry(self.repo, "a[b].txt"))
        self.assertIsNotNone(script_utils.index_entry(self.repo, "ab.txt"))

    def test_a_failed_index_listing_raises_in_place_of_reading_as_not_in_the_index(self):
        with unittest.mock.patch.object(script_utils, "git_output", return_value=None), \
                self.assertRaises(RuntimeError):
            script_utils.index_entry(self.repo, "a.md")

    def test_head_commit_or_unborn_raises_when_git_cannot_name_head_in_a_repo_with_a_commit(self):
        real_git_output = script_utils.git_output
        for failing_command in ("symbolic-ref", "for-each-ref"):
            def lookup_fails(repo, *args, failing_command=failing_command, **kwargs):
                if failing_command in args:
                    return None
                return real_git_output(repo, *args, **kwargs)

            with self.subTest(failing_command=failing_command), \
                    unittest.mock.patch.object(script_utils, "head_commit", return_value=None), \
                    unittest.mock.patch.object(script_utils, "git_output", side_effect=lookup_fails), \
                    self.assertRaises(RuntimeError):
                script_utils.head_commit_or_unborn(self.repo)

    def test_head_commit_or_unborn_raises_when_head_fails_but_the_branch_names_a_commit(self):
        with unittest.mock.patch.object(script_utils, "head_commit", return_value=None), \
                self.assertRaises(RuntimeError):
            script_utils.head_commit_or_unborn(self.repo)

    def test_head_commit_or_unborn_names_the_commit_or_none_for_a_repo_with_no_commit(self):
        self.assertEqual(script_utils.head_commit_or_unborn(self.repo), script_utils.head_commit(self.repo))
        unborn = tempfile.TemporaryDirectory()
        self.addCleanup(unborn.cleanup)
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=unborn.name, env={**os.environ, **GIT_ENV},
                       check=True, capture_output=True)

        self.assertIsNone(script_utils.head_commit_or_unborn(pathlib.Path(unborn.name)))

    def test_index_entries_reads_tracked_untracked_and_oddly_named_paths_with_one_answer_each(self):
        odd_names = ["with space.md", "naïve é.md"]
        for name in odd_names:
            (self.repo / name).write_text("odd\n")
        self.git_run("add", *odd_names)
        (self.repo / "new.md").write_text("new\n")
        paths = ["a.md", "new.md", *odd_names]

        entries = script_utils.index_entries(self.repo, paths)

        self.assertEqual(sorted(entries), sorted(paths))
        for name in paths:
            self.assertEqual(entries[name], script_utils.index_entry(self.repo, name), name)
        self.assertIsNone(entries["new.md"])
        self.assertIsNotNone(entries["naïve é.md"])

    def test_index_entries_of_no_paths_runs_no_git_call(self):
        with unittest.mock.patch.object(script_utils, "git_output") as fake_git:
            self.assertEqual(script_utils.index_entries(self.repo, []), {})

        fake_git.assert_not_called()

    def test_the_blob_at_a_commit_matches_the_index_and_is_none_for_a_missing_file(self):
        head = script_utils.head_commit(self.repo)

        self.assertEqual(script_utils.blob_at_commit(self.repo, head, "a.md"), script_utils.index_entry(
            self.repo, "a.md").blob)
        self.assertIsNone(script_utils.blob_at_commit(self.repo, head, "missing.md"))

    def test_a_crlf_file_comes_back_with_its_crlf_line_endings_under_autocrlf(self):
        subprocess.run(["git", "config", "core.autocrlf", "true"], cwd=self.repo, check=True, capture_output=True)
        (self.repo / "a.md").write_bytes(b"phase\r\nedit\r\n")
        blob = script_utils.work_tree_blob(self.repo, "a.md", keep_object=True)
        (self.repo / "a.md").write_bytes(b"coder edit\r\n")

        self.assertTrue(script_utils.restore_blob(self.repo, "a.md", blob))

        self.assertEqual((self.repo / "a.md").read_bytes(), b"phase\r\nedit\r\n")

    def test_no_blob_deletes_the_file_and_an_unknown_blob_leaves_it(self):
        (self.repo / "b.md").write_text("new\n")
        self.assertTrue(script_utils.restore_blob(self.repo, "b.md", None))
        self.assertFalse((self.repo / "b.md").exists())

        self.assertFalse(script_utils.restore_blob(self.repo, "a.md", "0" * 40))
        self.assertEqual((self.repo / "a.md").read_text(), "one\n\n")

    def test_a_target_that_cannot_be_written_or_deleted_returns_false(self):
        blob = script_utils.work_tree_blob(self.repo, "a.md", keep_object=True)
        (self.repo / "dir.md").mkdir()
        (self.repo / "dir.md" / "inner").write_text("x\n")

        self.assertFalse(script_utils.restore_blob(self.repo, "dir.md", blob))
        self.assertFalse(script_utils.restore_blob(self.repo, "dir.md", None))
        self.assertEqual(sorted(entry.name for entry in self.repo.iterdir() if entry.name.endswith(".tmp")), [])

    def test_a_failed_atomic_write_returns_false_and_leaves_the_file_unchanged(self):
        blob = script_utils.work_tree_blob(self.repo, "a.md", keep_object=True)
        (self.repo / "a.md").write_text("coder edit\n")

        with unittest.mock.patch.object(script_utils, "write_text_atomically", side_effect=OSError("disk full")):
            restored = script_utils.restore_blob(self.repo, "a.md", blob)

        self.assertFalse(restored)
        self.assertEqual((self.repo / "a.md").read_text(), "coder edit\n")

    def test_matches_head_in_a_repo_with_no_commit_is_a_diff_for_a_present_file_and_none_for_an_absent_one(self):
        fresh = self.repo / "fresh"
        fresh.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=fresh, env={**os.environ, **GIT_ENV}, check=True,
                       capture_output=True)
        (fresh / "new.md").write_text("x\n")

        self.assertFalse(script_utils.matches_head(fresh, "new.md"))
        self.assertTrue(script_utils.matches_head(fresh, "missing.md"))

    def test_matches_head_reads_tracked_changed_deleted_new_and_absent_files(self):
        self.assertTrue(script_utils.matches_head(self.repo, "a.md"))
        self.assertTrue(script_utils.matches_head(self.repo, "gone.md"))
        (self.repo / "new.md").write_text("x\n")
        self.assertFalse(script_utils.matches_head(self.repo, "new.md"))
        (self.repo / "a.md").write_text("changed\n")
        self.assertFalse(script_utils.matches_head(self.repo, "a.md"))
        (self.repo / "a.md").unlink()
        self.assertFalse(script_utils.matches_head(self.repo, "a.md"))

    def test_an_unchanged_entry_is_not_written_back_and_a_changed_one_is(self):
        (self.repo / "b.md").write_text("two\n")
        self.git_run("add", "b.md")
        entries_before = script_utils.index_entries(self.repo, ["a.md", "b.md"])
        (self.repo / "b.md").write_text("two edited\n")
        self.git_run("add", "b.md")

        with unittest.mock.patch.object(script_utils, "restore_index_entry", return_value=False) as restore:
            failed = script_utils.restore_index_entries(self.repo, entries_before)

        restore.assert_called_once_with(self.repo, "b.md", entries_before["b.md"])
        self.assertEqual(failed, {"b.md"}, "only the changed path is attempted, and a path it fails on is named")

    def test_an_index_git_cannot_read_names_every_path_and_writes_none(self):
        entries_before = script_utils.index_entries(self.repo, ["a.md", "new.md"])
        unreadable = unittest.mock.patch.object(script_utils, "index_entries",
                                                side_effect=script_utils.GitCallError("no index"))

        with unreadable, unittest.mock.patch.object(script_utils, "restore_index_entry") as restore:
            failed = script_utils.restore_index_entries(self.repo, entries_before)

        restore.assert_not_called()
        self.assertEqual(failed, set(entries_before))

    def test_every_entry_unchanged_makes_no_write_and_fails_no_path(self):
        entries_before = script_utils.index_entries(self.repo, ["a.md", "new.md"])

        with unittest.mock.patch.object(script_utils, "restore_index_entry", return_value=False) as restore:
            failed = script_utils.restore_index_entries(self.repo, entries_before)

        restore.assert_not_called()
        self.assertEqual(failed, set())


class CommitsSinceTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = pathlib.Path(folder.name).resolve()
        self.git_run("init", "-q", "-b", "main")

    def git_run(self, *argv):
        subprocess.run(["git", *argv], cwd=self.repo, env={**os.environ, **GIT_ENV}, check=True, capture_output=True)

    def commit(self, subject):
        self.git_run("commit", "-q", "--allow-empty", "-m", subject)

    def test_commits_after_a_commit_come_back_oldest_first_with_short_hash_and_subject(self):
        self.commit("first")
        first = script_utils.head_commit_or_unborn(self.repo)
        self.commit("second")
        self.commit("third")

        listing = script_utils.commits_since(self.repo, first)

        self.assertEqual([line.split(" ", 1)[1] for line in listing], ["second", "third"])

    def test_no_new_commit_gives_an_empty_list(self):
        self.commit("first")
        first = script_utils.head_commit_or_unborn(self.repo)

        self.assertEqual(script_utils.commits_since(self.repo, first), [])

    def test_a_repo_that_had_no_commit_counts_every_commit_of_head(self):
        self.commit("only")

        listing = script_utils.commits_since(self.repo, None)

        self.assertEqual([line.split(" ", 1)[1] for line in listing], ["only"])

    def test_an_unborn_repo_with_no_commit_before_gives_an_empty_list(self):
        with unittest.mock.patch.object(script_utils, "head_commit_or_unborn", return_value=None), \
                unittest.mock.patch.object(script_utils, "git_output") as git_output:
            self.assertEqual(script_utils.commits_since(self.repo, None), [])

        git_output.assert_not_called()

    def test_a_head_that_git_cannot_read_gives_none(self):
        error = script_utils.GitCallError("head unreadable")
        with unittest.mock.patch.object(script_utils, "head_commit_or_unborn", side_effect=error), \
                unittest.mock.patch.object(script_utils, "git_output") as git_output:
            self.assertIsNone(script_utils.commits_since(self.repo, None))

        git_output.assert_not_called()

    def test_a_failed_git_log_gives_none_not_an_empty_list(self):
        with unittest.mock.patch.object(script_utils, "git_output", return_value=None):
            self.assertIsNone(script_utils.commits_since(self.repo, "abc123"))


class CommittedTextTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repo = pathlib.Path(self.temp.name).resolve() / "repo"
        self.repo.mkdir()
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)

    def commit_file(self, name, text):
        (self.repo / name).write_text(text)
        identity = ["-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(["git", "-C", str(self.repo), "add", name], check=True)
        subprocess.run(["git", "-C", str(self.repo), *identity, "commit", "-q", "-m", "c"], check=True)

    def test_a_file_outside_a_work_tree_has_no_committed_text(self):
        with tempfile.TemporaryDirectory() as outside:
            stray = pathlib.Path(outside) / "a.py"
            stray.write_text("x = 1\n")

            self.assertEqual("", script_utils.committed_text(str(stray)))

    def test_a_committed_file_gives_its_text_at_head(self):
        self.commit_file("a.py", "x = 1\n# note\n")
        (self.repo / "a.py").write_text("changed\n")

        self.assertEqual("x = 1\n# note", script_utils.committed_text(str(self.repo / "a.py")))

    def test_a_committed_empty_file_gives_empty_text_not_none(self):
        self.commit_file("empty.py", "")

        self.assertEqual("", script_utils.committed_text(str(self.repo / "empty.py")))

    def test_an_untracked_file_has_no_committed_text(self):
        self.commit_file("a.py", "x = 1\n")
        (self.repo / "new.py").write_text("y = 2\n")

        self.assertEqual("", script_utils.committed_text(str(self.repo / "new.py")))

    def test_a_repo_with_no_commit_has_no_committed_text(self):
        (self.repo / "new.py").write_text("y = 2\n")

        self.assertEqual("", script_utils.committed_text(str(self.repo / "new.py")))

    def test_a_git_failure_gives_none(self):
        self.commit_file("a.py", "x = 1\n")
        with unittest.mock.patch.object(script_utils, "git_output", return_value=None), \
                unittest.mock.patch.object(script_utils, "inside_git_work_tree", return_value=True):
            self.assertIsNone(script_utils.committed_text(str(self.repo / "a.py")))

    def test_a_failed_show_of_a_listed_file_gives_none(self):
        self.commit_file("a.py", "x = 1\n")
        answers = {"show": None, "ls-tree": "a.py", "rev-parse": ".git"}

        def answer(folder, *arguments, **options):
            return answers[arguments[0]]

        with unittest.mock.patch.object(script_utils, "git_output", side_effect=answer), \
                unittest.mock.patch.object(script_utils, "inside_git_work_tree", return_value=True):
            self.assertIsNone(script_utils.committed_text(str(self.repo / "a.py")))


if __name__ == "__main__":
    unittest.main()
