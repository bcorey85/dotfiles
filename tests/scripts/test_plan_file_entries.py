import os
import pathlib
import sys
import unittest

import toolkit_paths

SCRIPT = pathlib.Path(os.environ.get("PLAN_FILE_ENTRIES_SCRIPT") or toolkit_paths.LIB_DIR / "plan_file_entries.py")
sys.path.insert(0, str(SCRIPT.parent))
sys.path.insert(1, str(toolkit_paths.LIB_DIR))
import plan_file_entries as entries  # noqa: E402


def whole(lines):
    return {"start": 0, "end": len(lines)}


def paths_of(lines):
    spans = whole(lines)
    return entries.file_entry_paths(lines, spans)


class EntryPathsTest(unittest.TestCase):
    def test_a_file_entry_on_a_dollar_path_names_that_path(self):
        lines = ["- **File**: `src/routes/$id.tsx`", "- **Files**: `src/routes/+page.svelte:3`"]
        self.assertEqual(paths_of(lines), {"src/routes/$id.tsx", "src/routes/+page.svelte"})

    def test_a_none_section_names_nothing(self):
        self.assertEqual(entries.file_entry_paths(["**File**: `a/b.py`"], None), set())
        self.assertEqual(entries.file_entries(["**File**: `a/b.py`"], None), [])

    def test_a_wrapped_files_line_names_every_path_on_it(self):
        # Mirrors the wrapped `**Files**:` line of docs/plans/tests-gate-state/plan.md:21 and the `**File**:` line of
        # docs/plans/toolkit-batch-3/plan.md:49, which both end in a comma and continue on a backtick line.
        lines = [
            "**Files**: `tests/scripts/isolated_state.py`, `tests/scripts/test_handback.py`, "
            "`tests/scripts/test_x.py`,",
            "`tests/review_gate_unchanged.py`, `tests/run.sh`, `tests/scripts/test_run_sh.py`",
            "**Test**: `tests/scripts/test_isolated_state.py`",
        ]
        self.assertEqual(paths_of(lines), {
            "tests/scripts/isolated_state.py", "tests/scripts/test_handback.py", "tests/scripts/test_x.py",
            "tests/review_gate_unchanged.py", "tests/run.sh", "tests/scripts/test_run_sh.py"})

    def test_a_wrapped_file_line_and_an_indented_wrap_repeat(self):
        lines = ["**File**: `a/one.py`,", "  `a/two.py`,", "`a/three.py`", "`a/never.py`"]
        self.assertEqual(paths_of(lines), {"a/one.py", "a/two.py", "a/three.py"})

    def test_a_line_after_a_comma_that_does_not_start_with_a_backtick_is_not_wrapped(self):
        lines = ["**Files**: `a/one.py`,", "and `a/prose.py` too"]
        self.assertEqual(paths_of(lines), {"a/one.py"})

    def test_a_line_after_a_line_with_no_comma_is_not_wrapped(self):
        lines = ["**Files**: `a/one.py`", "`a/two.py`"]
        self.assertEqual(paths_of(lines), {"a/one.py"})

    def test_the_first_path_of_each_top_level_bullet_under_an_empty_files_line_counts(self):
        lines = [
            "**Files**:",
            "- `a/one.py` and `a/other.py`",
            "  - `a/nested.py`",
            "- `a/two.py`",
            "",
            "Prose `a/no.py`",
        ]
        self.assertEqual(paths_of(lines), {"a/one.py", "a/two.py"})

    def test_a_fenced_file_line_is_not_an_entry(self):
        lines = ["```", "**File**: `a/fenced.py`", "```", "**File**: `a/real.py`"]
        self.assertEqual(paths_of(lines), {"a/real.py"})

    def test_a_bare_root_name_counts_and_a_bracketed_path_is_a_path_not_a_scope(self):
        lines = ["**Files**: `README.md`, `app/[id]/page.tsx`"]
        self.assertEqual(paths_of(lines), {"README.md", "app/[id]/page.tsx"})
        spans = whole(lines)
        found = entries.file_entries(lines, spans)
        self.assertEqual(found[0].scopes, ())


class EntryBlockTest(unittest.TestCase):
    def test_a_block_runs_between_two_headings_of_any_level(self):
        lines = ["## Phase 1", "text", "**File**: `a/one.py`", "#### Sub", "**Files**: `a/two.py`", "### Next", "prose"]
        spans = whole(lines)
        found = entries.file_entries(lines, spans)
        self.assertEqual([(entry.start, entry.end, entry.paths) for entry in found],
                         [(1, 3, ("a/one.py",)), (4, 5, ("a/two.py",))])

    def test_a_fence_ends_a_list(self):
        lines = ["**Files**:", "- `a/one.py`", "```", "```", "- `a/after.py`"]
        self.assertEqual(paths_of(lines), {"a/one.py"})

    def test_file_text_under_a_later_heading_stays_out_of_an_earlier_block(self):
        lines = ["## Changes", "**File**: `a/one.py`", "## Success Criteria", "**File**: `a/two.py`"]
        spans = whole(lines)
        found = entries.file_entries(lines, spans)
        self.assertEqual([(entry.start, entry.end, entry.paths) for entry in found],
                         [(1, 2, ("a/one.py",)), (3, 4, ("a/two.py",))])

    def test_two_file_lines_under_one_heading_make_one_block(self):
        lines = ["## Changes", "**File**: `a/one.py`", "text", "**File**: `a/two.py`"]
        spans = whole(lines)
        found = entries.file_entries(lines, spans)
        self.assertEqual([(entry.start, entry.end, entry.paths) for entry in found], [(1, 4, ("a/one.py", "a/two.py"))])

    def test_a_block_with_no_file_line_gives_no_entry(self):
        lines = ["## Phase 1", "text `a/one.py`"]
        spans = whole(lines)
        found = entries.file_entries(lines, spans)
        self.assertEqual(found, [])


class ScopeTest(unittest.TestCase):
    def read(self, line):
        lines = [line]
        spans = whole(lines)
        found = entries.file_entries(lines, spans)
        return found[0]

    def test_folder_glob_and_absolute_words_are_scopes_on_a_file_line(self):
        entry = self.read("**Files**: `src/lib/`, `tests/**/test_*.py`, `~/.claude/x.json`, `/etc/a.conf`, `a/b.py`")
        self.assertEqual(entry.scopes, ("src/lib/", "tests/**/test_*.py", "~/.claude/x.json", "/etc/a.conf"))
        self.assertEqual(entry.paths, ("a/b.py",))

    def test_an_extensionless_file_is_a_scope_that_names_the_tree_file(self):
        entry = self.read("**Files**: `bin/tool`, `zsh/.zshrc`, `Makefile`")
        self.assertEqual(entry.paths, ())
        self.assertEqual(entry.scopes, ("bin/tool", "zsh/.zshrc", "Makefile"))
        tree = {"scripts/bin/tool", "zsh/.zshrc", "Makefile", "other/Makefile"}
        matched = entries.entry_tree_paths(entry, tree)
        self.assertEqual(set(matched), {"scripts/bin/tool", "zsh/.zshrc", "Makefile"})

    def test_a_line_suffix_is_cut_from_an_absolute_word(self):
        entry = self.read("**File**: `~/x/lib/a.py:12-20`")
        self.assertEqual(entry.scopes, ("~/x/lib/a.py",))
        self.assertEqual(entries.entry_tree_paths(entry, {"lib/a.py"}), ["lib/a.py"])

    def test_a_line_list_suffix_is_cut_from_a_scope(self):
        entry = self.read("**File**: `src/a.py:12,20`")
        self.assertEqual(entry.scopes, ("src/a.py",))
        self.assertEqual(entries.entry_tree_paths(entry, {"src/a.py"}), ["src/a.py"])

    def test_a_span_with_a_blank_does_not_pair_the_wrong_backticks(self):
        cases = [
            ("**Files**: `a b`,`src/` `lib/`", ("src/", "lib/")),
            ("**Files**: `git mv`/`a/b.py`", ()),
        ]
        for line, scopes in cases:
            with self.subTest(line=line):
                self.assertEqual(self.read(line).scopes, scopes)

    def test_a_glob_folder_names_the_files_below_it(self):
        entry = self.read("**Files**: `packages/*/`")
        tree = {"packages/a/x.py", "other/y.py"}
        self.assertEqual(entries.entry_tree_paths(entry, tree), ["packages/a/x.py"])

    def test_a_scope_only_line_ending_in_a_comma_wraps(self):
        lines = ["**Files**: `docs/changes/`,", "`lib/a.py`"]
        self.assertEqual(paths_of(lines), {"lib/a.py"})

    def test_a_wrapped_line_that_names_a_path_closes_the_bullet_list(self):
        lines = ["**Files**: `docs/changes/`,", "`lib/a.py`", "", "- calls `lib/unlisted.py`"]
        self.assertEqual(paths_of(lines), {"lib/a.py"})

    def test_a_scope_is_read_on_a_wrapped_line(self):
        lines = ["**Files**: `a/b.py`,", "`docs/`"]
        spans = whole(lines)
        found = entries.file_entries(lines, spans)
        self.assertEqual(found[0].scopes, ("docs/",))

    def test_prose_scopes_are_not_read(self):
        lines = ["**Files**: `a/b.py`", "see `docs/` and `c/*.py`"]
        spans = whole(lines)
        found = entries.file_entries(lines, spans)
        self.assertEqual(found[0].scopes, ())

    def test_a_files_line_with_only_a_scope_still_opens_a_list_of_paths(self):
        lines = ["**Files**: under `src/`", "- `src/a.ts`", "- `src/b.ts`"]
        self.assertEqual(paths_of(lines), {"src/a.ts", "src/b.ts"})

    def test_a_list_bullet_keeps_its_first_path_and_every_scope(self):
        lines = ["**Files**:", "- `src/a.ts` and `lib/`, `gen/`"]
        spans = whole(lines)
        found = entries.file_entries(lines, spans)
        entry = found[0]
        self.assertEqual(entry.paths, ("src/a.ts",))
        self.assertEqual(entry.scopes, ("lib/", "gen/"))

    def test_a_word_with_no_letter_or_digit_is_never_a_scope(self):
        lines = ["**Files**: `src/a.ts`, `*`, `**`, `?`, `**/*`, `*:12`"]
        found = entries.file_entries(lines, whole(lines))[0]
        self.assertEqual(found.scopes, ())
        self.assertEqual(entries.line_scopes("see `*` and `src/` and `v2*` and `*:12`"), ["src/", "v2*"])

    def test_a_file_line_holding_only_a_star_still_wraps_onto_the_next_line(self):
        cases = {
            "a wrapped line": ["**Files**: `*`,", "`src/a.ts`"],
            "a wrapped line before a bullet": ["**Files**: every `*`,", "  `src/a.ts`", "- `src/c.ts`"],
        }
        for name, lines in cases.items():
            with self.subTest(shape=name):
                self.assertEqual(entries.file_entry_paths(lines, whole(lines)), {"src/a.ts"})

    def test_file_entry_paths_on_wrapped_and_listed_shapes(self):
        cases = {
            "unindented wrap": (["**Files**:", "- `src/a.ts`,", "`src/b.ts`: x", "- `src/c.ts`"], {"src/a.ts"}),
            "star wrap": (["**Files**: `*`,", "`src/a.ts`"], {"src/a.ts"}),
            "star bullet-file wrap then list": (["**Files**: every `*`,", "  `src/a.ts`", "- `src/c.ts`"],
                                                {"src/a.ts"}),
            "suffix star": (["**Files**: `src/a.ts`, `*:12`"], {"src/a.ts"}),
            "two + dir": (["**Files**:", "- `src/a.ts`, `src/b.ts`, `lib/`"], {"src/a.ts"}),
            "blank": (["**Files**:", "- `src/a.ts`,", "", "  `src/b.ts`"], {"src/a.ts"}),
            "next bullet": (["**Files**:", "- `src/a.ts`,", "- `src/b.ts`", "  `src/c.ts`"],
                            {"src/a.ts", "src/b.ts"}),
            "fence": (["**Files**:", "- `src/a.ts`,", "```", "x", "```", "  `src/b.ts`"], {"src/a.ts"}),
            "heading": (["**Files**:", "- `src/a.ts`,", "#### h", "  `src/b.ts`", "**File**: `z.ts`"],
                        {"src/a.ts", "z.ts"}),
            "fileline": (["**Files**:", "- `src/a.ts`,", "**File**: `src/q.ts`", "  `src/b.ts`"],
                         {"src/a.ts", "src/q.ts"}),
            "fileline comma": (["**Files**:", "- `src/a.ts`,", "**File**: `src/q.ts`,", "  `src/b.ts`"],
                               {"src/a.ts", "src/b.ts", "src/q.ts"}),
            "prose end": (["**Files**:", "- `src/a.ts`,", "  prose", "  `src/b.ts`"], {"src/a.ts"}),
            "three": (["**Files**:", "- `src/a.ts`,", "  `src/b.ts`,", "  `src/c.ts`", "- `src/d.ts`"],
                      {"src/a.ts", "src/d.ts"}),
            "nested": (["**Files**:", "- `src/a.ts`,", "  - `src/b.ts`"], {"src/a.ts"}),
            "filewrap then bullet": (["**Files**: `lib/`,", "  `gen/`,", "- `src/a.ts`, `src/b.ts`",
                                      "- `src/c.ts`"], {"src/a.ts", "src/c.ts"}),
        }
        for name, (lines, expected) in cases.items():
            with self.subTest(shape=name):
                self.assertEqual(entries.file_entry_paths(lines, whole(lines)), expected)

    def test_listing_of_joins_sections(self):
        lines = ["**File**: `a/b.py`", "**Files**: `src/`", "**File**: `c/d.py`"]
        listing = entries.listing_of(lines, [{"start": 0, "end": 2}, {"start": 2, "end": 3}])
        self.assertEqual(listing.paths, {"a/b.py", "c/d.py"})
        self.assertEqual(listing.scopes, {"src/"})


class RequiredStructureTest(unittest.TestCase):
    def test_files_sorted_and_deviations_in_order(self):
        lines = [
            "## Phase 1: A", "**Files**: `b/two.py`,", "`a/one.py`", "## Phase 2: B", "**File**: `a/one.py`",
            "## Plan Deviations", "", "- first", "- second"]
        structure = entries.required_structure(lines)
        self.assertEqual(structure, {"files": ["a/one.py", "b/two.py"], "deviations": ["- first", "- second"]})


def listed(*paths, scopes=()):
    listed_paths = frozenset(paths)
    listed_scopes = frozenset(scopes)
    return entries.Listing(listed_paths, listed_scopes)


def names(word, tree):
    listing = listed(word)
    return entries.listed_tree_paths(listing, tree)


class ListedTreePathsTest(unittest.TestCase):
    TREE = frozenset(
        {
            "a/b.py", "x/a/b.py", "b.py", "src/lib/m.py", "src/lib/n.py", "lib/m.py", "docs/a/b.py",
            "top/src/lib/m.py", "a/x/q.py", "b/x/q.py",
        }
    )

    def test_an_equal_path_names_itself_and_nothing_else(self):
        self.assertEqual(names("a/b.py", self.TREE), {"a/b.py"})
        self.assertEqual(names("./a/b.py", self.TREE), {"a/b.py"})

    def test_the_result_is_a_frozenset(self):
        self.assertIsInstance(names("a/b.py", self.TREE), frozenset)

    def test_a_shortened_path_names_every_tree_path_ending_with_it(self):
        self.assertEqual(names("lib/m.py", self.TREE), {"lib/m.py"})
        self.assertEqual(names("lib/n.py", self.TREE), {"src/lib/n.py"})
        self.assertEqual(names("src/lib/m.py", self.TREE), {"src/lib/m.py"})
        self.assertEqual(names("x/q.py", self.TREE), {"a/x/q.py", "b/x/q.py"})
        self.assertEqual(names("lib/q.py", self.TREE), set())

    def test_a_bare_name_names_the_root_file_only(self):
        self.assertEqual(names("b.py", self.TREE), {"b.py"})
        self.assertEqual(names("n.py", self.TREE), set())

    def test_a_relative_path_never_names_a_tree_path_that_is_its_own_tail(self):
        self.assertEqual(names("y/a/b.py", {"b.py", "a/b.py"}), set())
        self.assertEqual(names("docs/README.md", {"README.md"}), set())

    def test_a_word_is_anchored_at_a_slash(self):
        self.assertEqual(names("xa.ts", {"lib/a.ts"}), set())
        self.assertEqual(names("lib/xa.ts", {"lib/a.ts"}), set())

    def test_a_listed_path_that_exists_names_only_itself(self):
        self.assertEqual(names("src/index.ts", {"src/index.ts", "packages/a/src/index.ts"}), {"src/index.ts"})
        self.assertEqual(names("src/index.ts", {"packages/a/src/index.ts"}), {"packages/a/src/index.ts"})

    def test_an_absolute_word_names_the_longest_tree_path_it_ends_with(self):
        self.assertEqual(names("/home/me/repo/a/b.py", self.TREE), {"a/b.py"})
        self.assertEqual(names("~/dev/x/a/b.py", self.TREE), {"x/a/b.py"})
        self.assertEqual(names("/home/me/none.py", self.TREE), set())
        self.assertEqual(names("~/repo/docs/README.md", {"README.md", "docs/README.md"}), {"docs/README.md"})

    def test_entry_tree_paths_takes_a_shortened_path_only_when_one_fits(self):
        def entry_names(word):
            entry = entries.FileEntry(0, 1, (word,), ())
            return entries.entry_tree_paths(entry, self.TREE)

        self.assertEqual(entry_names("x/q.py"), [])
        self.assertEqual(entry_names("lib/n.py"), ["src/lib/n.py"])
        self.assertEqual(entry_names("a/b.py"), ["a/b.py"])

    def test_entry_tree_paths_is_sorted_over_paths_and_scopes(self):
        entry = entries.FileEntry(0, 1, ("b.py",), ("a/",))
        self.assertEqual(entries.entry_tree_paths(entry, self.TREE), ["a/b.py", "a/x/q.py", "b.py"])

    def test_entry_tree_paths_takes_a_shortened_folder_only_when_one_fits(self):
        tree = {"w/lib/x/a.py", "z/lib/x/b.py", "v/src/y/q.py"}
        two = entries.FileEntry(0, 1, (), ("lib/x/",))
        one = entries.FileEntry(0, 1, (), ("src/y/",))
        self.assertEqual(entries.entry_tree_paths(two, tree), [])
        self.assertEqual(entries.entry_tree_paths(one, tree), ["v/src/y/q.py"])


class ScopeTreePathsTest(unittest.TestCase):
    TREE = frozenset(
        {
            "components/a.tsx", "components/ui/b.tsx", "app/components/c.tsx", "src/x.py", "src/y/z.py",
            "src/[id]/p.tsx", "README.md",
        }
    )

    def scope(self, word, tree=None):
        listing = listed(scopes=[word])
        searched = self.TREE if tree is None else tree
        return entries.listed_tree_paths(listing, searched)

    def test_a_one_segment_folder_names_the_root_folder_only(self):
        self.assertEqual(self.scope("components/"), {"components/a.tsx", "components/ui/b.tsx"})

    def test_a_longer_folder_that_equals_none_matches_by_tail(self):
        self.assertEqual(self.scope("lib/", {"a/lib/x.py", "lib2/y.py"}), set())
        self.assertEqual(self.scope("src/y/"), {"src/y/z.py"})
        self.assertEqual(self.scope("x/src/y/", {"w/x/src/y/z.py", "q.py"}), {"w/x/src/y/z.py"})

    def test_a_folder_is_anchored_at_a_slash(self):
        self.assertEqual(self.scope("src/", {"srcs/a.ts"}), set())

    def test_a_glob_crosses_slashes_and_may_cut_double_star_folders(self):
        self.assertEqual(self.scope("src/*.py"), {"src/x.py", "src/y/z.py"})
        self.assertEqual(self.scope("components/**/*.tsx"), {"components/a.tsx", "components/ui/b.tsx"})

    def test_each_double_star_folder_of_a_glob_is_cut_on_its_own(self):
        tree = {"tests/conftest.py", "tests/unit/conftest.py", "a/tests/conftest.py", "a/tests/unit/conftest.py"}
        self.assertEqual(self.scope("**/tests/**/conftest.py", tree), tree)

    def test_a_glob_is_compared_literally_first_and_brackets_are_literal(self):
        self.assertEqual(self.scope("src/[id]/*.tsx"), {"src/[id]/p.tsx"})
        self.assertEqual(self.scope("src/[id]/p.tsx"), {"src/[id]/p.tsx"})

    def test_an_absolute_file_word_goes_through_the_listed_path_steps(self):
        self.assertEqual(self.scope("/home/me/repo/src/x.py"), {"src/x.py"})

    def test_paths_and_scopes_join(self):
        listing = listed("README.md", scopes=["src/y/"])
        found = entries.listed_tree_paths(listing, self.TREE)
        self.assertEqual(found, {"README.md", "src/y/z.py"})


class MarkedNewTest(unittest.TestCase):
    def test_the_new_forms_are_marked_in_file_order_with_their_lines(self):
        lines = [
            "- `a/one.py` (new)", "- `a/two.py` (New file)", "`a/three.py` (new module), `a/four.py` (new script)",
            "`a/five.py` (new, extra)", "`a/six.py` (new; x)", "`a/seven.py` (new: y)"]
        spans = whole(lines)
        marked = entries.marked_new_paths(lines, spans)
        self.assertEqual(marked, [
            (0, "a/one.py"), (1, "a/two.py"), (2, "a/three.py"), (2, "a/four.py"), (3, "a/five.py"),
            (4, "a/six.py"), (5, "a/seven.py")])

    def test_looser_forms_and_fenced_marks_are_not_marked(self):
        lines = ["`a/one.py` - new", "`a/two.py` (create", "`a/three.py` (newer)", "`a/five.py` (new `symbol`)",
                 "`a/six.py` (new copy)", "```", "`a/four.py` (new)", "```"]
        spans = whole(lines)
        marked = entries.marked_new_paths(lines, spans)
        self.assertEqual(marked, [])

    def test_only_the_given_section_is_read_and_a_none_section_gives_nothing(self):
        lines = ["`a/one.py` (new)", "`a/two.py` (new)", "`a/three.py` (new)"]
        self.assertEqual(entries.marked_new_paths(lines, {"start": 1, "end": 2}), [(1, "a/two.py")])
        self.assertEqual(entries.marked_new_paths(lines, None), [])


if __name__ == "__main__":
    unittest.main()
