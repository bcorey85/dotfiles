"""Checks for plan_importer_check.py: a symbol an open phase deletes, renames or re-signs, and that a file outside the
phase's list imports in the plan's base tree, fails `plan_check.py check`. Verdicts are read at the command, on real
git repos. Set PLAN_IMPORTER_CHECK_SCRIPT to run against another copy, such as a staged one."""
import importlib.util
import os
import pathlib
import subprocess
import sys
import unittest
from unittest import mock

import test_plan_named_path_check as named
import toolkit_paths
from test_plan_named_path_check import plan_text

SCRIPT = pathlib.Path(os.environ.get("PLAN_IMPORTER_CHECK_SCRIPT") or toolkit_paths.CODE_DIR / "plan_importer_check.py")
PLAN_CHECK = SCRIPT.parent / "plan_check.py"
module_spec = importlib.util.spec_from_file_location("plan_importer_check", SCRIPT)
importer_check = importlib.util.module_from_spec(module_spec)
module_spec.loader.exec_module(importer_check)

TS_DEFINITION = "export function formatThing(value: string) {\n  return value;\n}\n"
PY_DEFINITION = "def format_thing(value):\n    return value\n"
RS_DEFINITION = "pub fn format_thing() {}\n"
DELETE_BODY = "Delete the `formatThing` helper.\n"
TS_FILES = {"src/lib/util.ts": TS_DEFINITION, "src/page.ts": "import { formatThing } from './lib/util';\n"}
NOT_READ = "base tree not read"


class ImporterCase(named.NamedPathCase):
    def check(self, text):
        self.plan.write_text(text)
        return subprocess.run([sys.executable, str(PLAN_CHECK), "check", str(self.plan)], cwd=self.repo,
                              capture_output=True, text=True, check=False)

    def verdict(self, files, defining, body, listed=()):
        """The `check` result of a plan whose phase lists `defining` (and `listed`) and says `body`, over a base tree
        of `files`. Each call starts a new repo, so a plan committed by an earlier call cannot move the base."""
        self.setUp()
        self.commit(files)
        names = ", ".join(f"`{path}`" for path in (defining, *listed))
        return self.check(plan_text((names, body)))

    def assert_fails_for(self, done, importer):
        self.assertEqual(1, done.returncode, done.stdout + done.stderr)
        self.assertIn(f"`{importer}:", done.stdout)
        self.assertIn("imports it in the base tree", done.stdout)


class SymbolNamesTest(unittest.TestCase):
    def test_each_verb_form_finds_its_symbol(self):
        verbs = ["delete", "deletes", "deleted", "deleting", "remove", "removes", "removed", "removing", "drop",
                 "drops", "dropped", "dropping", "rename", "renames", "renamed", "renaming", "re-sign", "re-signs",
                 "re-signed", "re-signing", "resign", "resigns", "resigned", "resigning", "change the signature of",
                 "changes signature of", "changed the signature of", "changing signature of", "Delete"]
        for verb in verbs:
            self.assertEqual(["fooBar"], importer_check.symbol_names(f"{verb} `fooBar`"), verb)

    def test_a_list_of_symbols_with_fillers_and_each_joiner(self):
        cases = [
            ("Remove the old unused helper `a`, `b` and `c`.", ["a", "b", "c"]),
            ("Delete both exported functions `a` + `b`", ["a", "b"]),
            ("Drop `a`/`b`", ["a", "b"]),
            ("remove `a`, and the `b` hook", ["a", "b"]),
            ("Delete `a(x)` helper", ["a"]),
            ("Rename `oldThing` to `newThing`", ["oldThing"]),
            ("Keep `a`, delete `b` or rename `c`", ["b", "c"]),
            ("`useThing(id)` always gains an argument", ["useThing"]),
            ("Do not touch the index. Delete `a`.", ["a"]),
            ("Never skip it; remove `a`", ["a"]),
            ("**Do not touch the index.** Delete `a`.", ["a"]),
            ("(Do not touch the index.) Delete `a`.", ["a"]),
            ("**Not here:** delete `a`", ["a"]),
        ]
        for line, expected in cases:
            self.assertEqual(expected, importer_check.symbol_names(line), line)

    def test_each_listed_filler_word_may_stand_before_the_symbol(self):
        fillers = ["the", "both", "all", "its", "their", "two", "three", "old", "unused", "now-unused", "dead",
                   "exported", "export", "exports", "helper", "helpers", "function", "functions", "type", "types",
                   "class", "classes", "const", "consts", "constant", "constants", "hook", "hooks", "component",
                   "components"]
        for filler in fillers:
            self.assertEqual(["a"], importer_check.symbol_names(f"Delete {filler} `a`"), filler)

    def test_a_list_followed_by_a_left_out_word_and_a_foreign_phrase_give_no_symbol(self):
        lines = ["never `f(x)` gains a parameter", "not `f(x)` becomes async", "no longer `f(x)` loses its arg",
                 "Remove `a` where unused", "Remove `a` and `b` from the index", "Remove `a` if unused",
                 "Remove `a` imports", "Remove `a` import lines", "Drop the import of `a`",
                 "Delete the legacy adapter `a`", "Add `a` and delete nothing",
                 "Do not delete `a`.", "Never remove `a`", "We don't rename `a`", "Keep it without dropping `a`",
                 "Delete the file instead of removing `a`", "Remove `UserCard`'s dead prop", "Remove `a` calls",
                 "Remove `a` call sites", "drop `a` parameters", "delete `a`'s `b` row",
                 "Cannot delete `a`", "don\u2019t delete `a`", "Never delete or rename `a`", "Cannot remove `id`",
                 "not downgrade or remove `a`", "not blindly remove `a`", "Remove `UserCard`\u2019s dead prop",
                 "It no longer removes `a`", "Rather than dropping `a`, keep it", "We decided not to delete `a`",
                 "`useThing(id)` never gains an argument", "Do not delete `a` or rename `b`",
                 "Do not delete `a` or re-sign `b(x)`",
                 "Never delete, rename or re-sign `a`", "Do not rename, move, or delete `a`.",
                 "Do not delete or remove or rename `a`", "Do not delete the `a` helper or rename `b`",
                 "Do not delete `a`, `b` or rename `c`", "Neither delete nor rename `a`", "Do not yet delete `a`",
                 "Avoid deleting `a`", "Nothing deletes `a`", "Don't delete, rename or re-sign `a`",
                 "must not rename, or delete `a`", "Delete `a`, `b` and `c.d` from x",
                 "`foo(x)` test gains a case", "`foo(x)` caller gains a guard", "`foo(x)`'s caller gains y",
                 "`foo(x)` import becomes lazy", "remove `foo` callers in b.py", "Remove `foo` references in `b.py`",
                 "Remove `foo` mocks", "The test for `foo(x)` gains a case",
                 "Each caller of `foo(x)` gains a guard", "The import of `foo(x)` becomes lazy",
                 "No phase deletes `a`", "None of these delete `a`", "Nobody removes `a`",
                 "`foo(x)` gains no parameter", "`foo(x)` gains no new argument", "`foo(x)` loses nothing",
                 "Do not touch b.py, i.e. the page, or delete `a`", "Do not mix x vs. y or delete `a`",
                 "Do not edit it (cf. the page) or delete `a`",
                 "Do not edit util.ts or delete `a`","Remove `foo` importers", "Remove `foo` re-export",
                 "Remove `foo` callsites", "Remove `foo` consumers", "Remove `foo` unit tests",
                 "`foo(x)` unit test gains a case", "Do not change page.ts, or remove `formatThing`",
                 "Do not touch v1.2 or delete `a`", "Don't, e.g. in b.py, delete `a`",
                 "Do not touch x, y, etc. or delete `a`", "`foo(x)` loses none of its parameters",
                 "`foo(x)` gains neither a parameter nor a flag"]
        for line in lines:
            self.assertEqual([], importer_check.symbol_names(line), line)

    def test_the_re_sign_form_needs_a_parenthesis_a_short_gap_and_no_period(self):
        gap = " " + "x" * 40 + " "
        forty = " " + "x" * 38 + " "
        forty_one = " " + "x" * 39 + " "
        cases = [
            (f"`f(x)`{forty}becomes", ["f"]),
            (f"`f(x)`{forty_one}becomes", []),
            ("`f(x)` and `g` becomes", []),
            ("`useThing(id)` becomes `useThing(id, locale)`", ["useThing"]),
            ("`useThing(id)` gains a `locale` argument", ["useThing"]),
            ("`useThing(id)` then loses it", ["useThing"]),
            ("`f(x)` now takes a second argument", ["f"]),
            ("`foo(x)`'s second argument becomes optional", ["foo"]),
            (f"`f(x)`{gap}becomes", []),
            ("`f(x)` was used. It becomes", []),
            ("`f(x)` takes a new argument", []),
            ("`f` becomes `g`", []),
        ]
        for line, expected in cases:
            self.assertEqual(expected, importer_check.symbol_names(line), line)


class OutsideImporterTest(ImporterCase):
    def test_a_deleted_helper_still_imported_by_an_unlisted_file_fails_and_passes_once_listed(self):
        cases = [("relative", "import { formatThing } from './lib/util';\n"),
                 ("alias", "import { formatThing } from '@/lib/util';\n")]
        for label, importer_text in cases:
            with self.subTest(label):
                files = {**TS_FILES, "src/page.ts": importer_text}
                done = self.verdict(files, "src/lib/util.ts", DELETE_BODY)

                self.assert_fails_for(done, "src/page.ts")
                base_id = named.git(self.repo, "rev-parse", "HEAD")[:12]
                expected = (f"{self.plan}:12: Phase 1 changes `formatThing` of `src/lib/util.ts`, and "
                            f"`src/page.ts:1` imports it in the base tree ({base_id}). Name `src/page.ts` in a "
                            "File entry of Phase 1 or of an earlier phase.\n")
                self.assertEqual(expected, done.stdout)
                listed_done = self.verdict(files, "src/lib/util.ts", DELETE_BODY, ["src/page.ts"])
                self.assert_passes(listed_done)

    def test_a_hook_that_gains_an_argument_fails_for_an_unlisted_caller_and_passes_once_listed(self):
        definition = "export function useThing(id: string) {\n  return id;\n}\n"
        body = "`useThing(id)` gains a `locale` argument.\n"
        for label, spec in (("relative", "./hooks/use"), ("alias", "@/hooks/use")):
            with self.subTest(label):
                files = {"src/hooks/use.ts": definition,
                         "src/page.ts": f"import {{ useThing }} from '{spec}';\n"}
                done = self.verdict(files, "src/hooks/use.ts", body)

                self.assert_fails_for(done, "src/page.ts")
                listed_done = self.verdict(files, "src/hooks/use.ts", body, ["src/page.ts"])
                self.assert_passes(listed_done)

    def test_an_importer_listed_by_an_earlier_phase_passes_and_by_a_later_phase_fails(self):
        self.commit(TS_FILES)
        symbol_phase = ("`src/lib/util.ts`", DELETE_BODY)
        importer_phase = ("`src/page.ts`", "")

        earlier = self.check(plan_text(importer_phase, symbol_phase))
        later = self.check(plan_text(symbol_phase, importer_phase))
        earlier_done = self.check(plan_text(importer_phase, symbol_phase, first_mark="x"))

        self.assert_passes(earlier)
        self.assert_fails_for(later, "src/page.ts")
        self.assert_passes(earlier_done)

    def test_an_importer_with_a_byte_that_is_no_utf8_is_read_and_fails(self):
        self.commit({"src/lib/util.ts": TS_DEFINITION})
        page = self.repo / "src" / "page.ts"
        page.write_bytes(b"// caf\xe9\nimport { formatThing } from './lib/util';\n")
        named.git(self.repo, "add", "-A")
        named.git(self.repo, "commit", "-q", "-m", "page")

        done = self.check(plan_text(("`src/lib/util.ts`", DELETE_BODY)))

        self.assert_fails_for(done, "src/page.ts")
        self.assertIn("`src/page.ts:2` imports it", done.stdout)

    def test_the_module_paths_of_a_language_are_read_once_per_check_call(self):
        definition = TS_DEFINITION + "export function otherThing() {\n}\n"
        files = {"src/lib/util.ts": definition,
                 "src/page.ts": "import { formatThing, otherThing } from './lib/util';\n"}
        self.commit(files)
        import plan_base
        import plan_format
        lines = plan_text(("`src/lib/util.ts`", "Delete `formatThing` and `otherThing`.\n")).splitlines()
        plan = plan_format.parse_plan_with_closing_phases(lines)
        base = plan_base.PlanBase(self.repo, str(self.plan))
        real_modules_of = importer_check.import_statements.modules_of

        with mock.patch.object(importer_check.import_statements, "modules_of", wraps=real_modules_of) as spy:
            rows = importer_check.importer_rows(lines, plan, str(self.plan), base)

        self.assertEqual(2, len(rows.failures), rows.failures)
        self.assertEqual(1, spy.call_count)

    def test_a_plan_with_no_symbol_reads_no_base_tree(self):
        text = plan_text(("`src/lib/util.ts`", "Edit it.\n"))
        self.plan.write_text(text)
        self.commit(TS_FILES, "root")

        done = self.check(text)
        self.assert_passes(done)
        self.assertEqual("", done.stdout)


class ImporterLanguageTest(ImporterCase):
    def test_each_import_form_in_each_language_fails(self):
        ts = ("src/lib/util.ts", TS_DEFINITION, "formatThing")
        py = ("{}util.py", PY_DEFINITION, "format_thing")
        rs = ("mycrate/src/util.rs", RS_DEFINITION, "format_thing")
        cases = [
            ("ts multi-line", ts, "src/page.ts", "import {\n  other,\n  formatThing,\n} from './lib/util';\n"),
            ("ts import type", ts, "src/page.ts", "import type { formatThing } from './lib/util';\n"),
            ("ts export-from", ts, "src/page.ts", "export { formatThing } from './lib/util';\n"),
            ("ts require", ts, "src/page.ts", "const { formatThing } = require('./lib/util');\n"),
            ("ts default", ("src/lib/util.ts", "export default function formatThing(x) {\n}\n", "formatThing"),
             "src/page.ts", "import formatThing from './lib/util';\n"),
            ("ts index folder", ("src/lib/index.ts", TS_DEFINITION, "formatThing"),
             "src/page.ts", "import { formatThing } from './lib';\n"),
            ("py package", (py[0].format("app/pkg/"), *py[1:]), "app/page.py",
             "from app.pkg.util import format_thing\n"),
            ("py one segment", (py[0].format(""), *py[1:]), "page.py", "from util import format_thing\n"),
            ("py level 1", (py[0].format("pkg/"), *py[1:]), "pkg/page.py", "from .util import format_thing\n"),
            ("py level 2", (py[0].format("pkg/"), *py[1:]), "pkg/sub/page.py", "from ..util import format_thing\n"),
            ("py init symbol", ("pkg/__init__.py", PY_DEFINITION, "format_thing"), "pkg/page.py",
             "from . import format_thing\n"),
            ("rs crate", rs, "mycrate/src/page.rs", "use crate::util::format_thing;\n"),
            ("rs super", rs, "mycrate/src/util/inner.rs", "use super::format_thing;\n"),
            ("rs crate name", rs, "app/src/main.rs", "use mycrate::util::format_thing;\n"),
            ("rs braces", rs, "mycrate/src/page.rs", "use crate::util::{format_thing, other};\n"),
            ("rs mod.rs", ("mycrate/src/util/mod.rs", RS_DEFINITION, "format_thing"), "mycrate/src/page.rs",
             "use crate::util::format_thing;\n"),
        ]
        for label, (defining, text, symbol), importer, importer_text in cases:
            with self.subTest(label):
                files = {defining: text, importer: importer_text}
                done = self.verdict(files, defining, f"Delete `{symbol}`.\n")

                self.assert_fails_for(done, importer)


class ImporterModuleMatchTest(ImporterCase):
    def test_an_import_that_resolves_elsewhere_or_to_two_files_passes(self):
        cases = [
            ("same stem, relative", "bookmarks/views.py", PY_DEFINITION,
             {"chat/views.py": PY_DEFINITION, "chat/page.py": "from .views import format_thing\n"}, "format_thing"),
            ("same stem, package path", "bookmarks/views.py", PY_DEFINITION,
             {"chat/views.py": PY_DEFINITION, "app.py": "from chat.views import format_thing\n"}, "format_thing"),
            ("ambiguous tail", "x/pkg/util.py", PY_DEFINITION,
             {"y/pkg/util.py": "x = 1\n", "app.py": "from pkg.util import format_thing\n"}, "format_thing"),
            ("one segment, two files", "a/util.py", PY_DEFINITION,
             {"b/util.py": "x = 1\n", "page.py": "from util import format_thing\n"}, "format_thing"),
            ("foo.ts and foo/index.ts", "src/foo.ts", TS_DEFINITION,
             {"src/foo/index.ts": "export const other = 1;\n",
              "src/page.ts": "import { formatThing } from './foo';\n"}, "formatThing"),
            ("bare npm package", "src/formatThing.ts", TS_DEFINITION,
             {"src/page.ts": "import { formatThing } from 'formatThing';\n"}, "formatThing"),
            ("scoped package", "material/formatThing.ts", TS_DEFINITION,
             {"src/page.ts": "import { formatThing } from '@mui/material/formatThing';\n"}, "formatThing"),
            ("std path", "src/fs.rs", "pub struct File;\n", {"src/main.rs": "use std::fs::File;\n"}, "File"),
            ("importer of another language", "util.ts", TS_DEFINITION,
             {"page.py": "from util import formatThing\n"}, "formatThing"),
            ("above the root", "util.ts", TS_DEFINITION,
             {"page.ts": "import { formatThing } from '../util';\n"}, "formatThing"),
        ]
        for label, defining, text, others, symbol in cases:
            with self.subTest(label):
                done = self.verdict({defining: text, **others}, defining, f"Delete `{symbol}`.\n")

                self.assert_passes(done)

    def test_a_super_import_in_an_inline_module_of_a_file_that_declares_the_symbol_passes(self):
        files = {"src/mod.rs": RS_DEFINITION,
                 "src/page.rs": "pub fn format_thing() {}\nmod tests {\n    use super::format_thing;\n}\n"}

        done = self.verdict(files, "src/mod.rs", "Delete `format_thing`.\n")
        self.assert_passes(done)

    def test_the_accepted_misses_pass(self):
        ts_misses = ("import * as util from './lib/util';\nconst a = util.formatThing('x');\n"
                     "const b = import('./lib/util');\n")
        cases = [("ts", "src/lib/util.ts", TS_DEFINITION, "src/page.ts", ts_misses, "formatThing"),
                 ("rust path call", "src/util.rs", RS_DEFINITION, "src/page.rs",
                  "fn run() {\n    crate::util::format_thing();\n}\n", "format_thing"),
                 ("py wildcard", "util.py", PY_DEFINITION, "page.py", "from util import *\nformat_thing()\n",
                  "format_thing")]
        for label, defining, text, importer, importer_text, symbol in cases:
            with self.subTest(label):
                done = self.verdict({defining: text, importer: importer_text}, defining, f"Delete `{symbol}`.\n")

                self.assert_passes(done)


class ImporterFalseHitTest(ImporterCase):
    def test_a_plan_text_that_is_no_deletion_of_an_imported_symbol_passes(self):
        other_ts = {"src/other.ts": "export function formatThing() {\n}\n",
                    "src/page.ts": "import { formatThing } from './other';\n"}
        undefined = {"src/page.ts": "import { missingThing } from './lib/util';\n"}
        renamed = {"src/lib/util.ts": TS_DEFINITION + "export function oldThing() {\n}\n"}
        under_docs = {
            "src/page.ts": "export const x = 1;\n",
            "docs/page.ts": "import { formatThing } from '../src/lib/util';\n",
        }
        cases = [
            ("noun phrase", {}, "Delete the legacy adapter `formatThing`.\n"),
            ("drop the import", {}, "Drop the import of `formatThing`.\n"),
            ("list then from", {}, "Remove `formatThing` from the barrel.\n"),
            ("list then if", {}, "Remove `formatThing` if unused.\n"),
            ("list then imports", {}, "Remove `formatThing` imports.\n"),
            ("list then where", {}, "Remove `formatThing` where it repeats.\n"),
            ("negated verb", {}, "Do not delete `formatThing`.\n"),
            ("never drop", {}, "Never drop `formatThing`.\n"),
            ("deletes a part of it", {}, "Remove `formatThing`'s dead prop.\n"),
            ("deletes its calls", {}, "Remove `formatThing` calls.\n"),
            ("same name from another module", other_ts, DELETE_BODY),
            ("symbol not defined in the files", undefined, "Delete `missingThing`.\n"),
            ("rename's new name", renamed, "Rename `oldThing` to `formatThing`.\n"),
            ("importer under docs", under_docs, DELETE_BODY),
            ("fenced line", {}, f"```\n{DELETE_BODY}```\n"),
        ]
        for label, overrides, body in cases:
            with self.subTest(label):
                done = self.verdict({**TS_FILES, **overrides}, "src/lib/util.ts", body)

                self.assert_passes(done)

    def test_import_text_inside_a_template_literal_is_no_importer(self):
        files = {"src/foo.ts": "export function foo() {}\n",
                 "src/gen.test.ts": 'const code = `\nimport { foo } from "./foo"\n`;\n'}

        done = self.verdict(files, "src/foo.ts", "Remove `foo`.\n")

        self.assert_passes(done)

    def test_a_closing_phase_is_not_read(self):
        self.commit(TS_FILES)
        text = ("## Phase Status\n\n- [ ] Phase 1: First (risk: low)\n"
                "- [ ] Phase 2: Refactor pass - /refactor cleanup sweep (risk: low)\n\n"
                + named.phase_text(1, "First", "`src/other.ts`")
                + named.phase_text(2, "Refactor pass", "`src/lib/util.ts`", DELETE_BODY))

        self.assert_passes(self.check(text))

    def test_a_wrapped_files_line_a_folder_and_a_glob_list_the_importer(self):
        self.commit(TS_FILES)
        for label, files in (("wrapped", "`src/lib/util.ts`,\n`src/page.ts`"), ("folder", "`src/`"),
                             ("glob", "`src/**/*.ts`")):
            with self.subTest(label):
                text = plan_text((files, DELETE_BODY))
                self.assert_passes(self.check(text))

    def test_a_done_phase_is_not_read(self):
        self.commit(TS_FILES)

        text = plan_text(("`src/lib/util.ts`", DELETE_BODY), first_mark="x")
        self.assert_passes(self.check(text))


class ImporterRowsTest(ImporterCase):
    def test_two_entries_of_one_phase_naming_the_symbol_give_one_row_at_the_first_line(self):
        body = f"{DELETE_BODY}\n### More\n\n**Files**: `src/lib/util.ts`\n\n{DELETE_BODY}"

        done = self.verdict(TS_FILES, "src/lib/util.ts", body)

        self.assert_fails_for(done, "src/page.ts")
        output_lines = done.stdout.splitlines()
        self.assertEqual(1, len(output_lines), done.stdout)
        self.assertIn(f"{self.plan}:12:", done.stdout)

    def test_an_importer_committed_as_a_symlink_is_not_read(self):
        self.commit({"src/lib/util.ts": TS_DEFINITION})
        link = self.repo / "src" / "page.ts"
        link.symlink_to("import { formatThing } from './lib/util';")
        named.git(self.repo, "add", "-A")
        named.git(self.repo, "commit", "-q", "-m", "link")

        text = plan_text(("`src/lib/util.ts`", DELETE_BODY))
        self.assert_passes(self.check(text))

    def test_a_bom_importer_fails_in_each_language(self):
        cases = [("src/lib/util.ts", TS_DEFINITION, "src/page.ts", "import { formatThing } from './lib/util';\n",
                  "formatThing"),
                 ("app/util.py", PY_DEFINITION, "app/page.py", "from app.util import format_thing\n", "format_thing")]
        for defining, text, importer, importer_text, symbol in cases:
            with self.subTest(importer):
                files = {defining: text, importer: "\ufeff" + importer_text}

                done = self.verdict(files, defining, f"Delete `{symbol}`.\n")

                self.assert_fails_for(done, importer)

    def test_a_bom_defining_file_is_read_from_its_first_line(self):
        files = {"src/lib/util.ts": "\ufeff" + TS_DEFINITION, "src/page.ts": TS_FILES["src/page.ts"]}

        done = self.verdict(files, "src/lib/util.ts", DELETE_BODY)

        self.assert_fails_for(done, "src/page.ts")

    def test_a_read_that_fails_after_a_hit_keeps_the_failure_rows_found(self):
        definition = TS_DEFINITION + "export function otherThing() {\n}\n"
        self.commit({**TS_FILES, "src/lib/util.ts": definition})
        sys.path.insert(0, str(toolkit_paths.CODE_DIR))
        import plan_base
        import plan_format
        lines = plan_text(("`src/lib/util.ts`", "Delete `formatThing` and `otherThing`.\n")).splitlines()
        plan = plan_format.parse_plan_with_closing_phases(lines)
        base = plan_base.PlanBase(self.repo, str(self.plan))
        error = importer_check.GitTreeError("git grep failed")

        # A mock: a real git failure on the second call is hard to reproduce.
        with mock.patch.object(importer_check.git_tree_files, "files_naming", side_effect=[["src/page.ts"], error]):
            rows = importer_check.importer_rows(lines, plan, str(self.plan), base)

        self.assertEqual(1, len(rows.failures))
        self.assertEqual(1, len(rows.not_read))


class ImporterNotReadTest(ImporterCase):
    def assert_one_not_read_line(self, done, what):
        self.assertEqual(0, done.returncode, done.stdout + done.stderr)
        output_lines = done.stdout.splitlines()
        self.assertEqual(1, len(output_lines), done.stdout)
        self.assertTrue(done.stdout.startswith(f"{self.plan}: {NOT_READ}: {what}"), done.stdout)

    def test_an_importer_that_does_not_parse_prints_one_line_and_passes(self):
        files = {"app/util.py": PY_DEFINITION, "app/page.py": "from app.util import (\nformat_thing\n"}

        done = self.verdict(files, "app/util.py", "Delete `format_thing`.\n")

        self.assert_one_not_read_line(done, "importer `app/page.py`")

    def test_an_importer_path_with_a_newline_prints_one_escaped_line(self):
        files = {"app/util.py": PY_DEFINITION, "app/pa\nge.py": "from app.util import (\nformat_thing\n"}

        done = self.verdict(files, "app/util.py", "Delete `format_thing`.\n")

        self.assert_one_not_read_line(done, "importer `app/pa")

    def test_a_plan_added_in_the_root_commit_prints_one_line_and_passes(self):
        text = plan_text(("`src/lib/util.ts`", DELETE_BODY))
        self.plan.write_text(text)
        self.commit(TS_FILES, "root")

        done = self.check(text)
        self.assert_one_not_read_line(done, "git read of the base")

    def test_a_missing_blob_gives_the_unreadable_base_line_and_no_failure(self):
        self.commit(TS_FILES)
        sys.path.insert(0, str(toolkit_paths.CODE_DIR))
        import plan_base
        import plan_format
        lines = plan_text(("`src/lib/util.ts`", DELETE_BODY)).splitlines()
        plan = plan_format.parse_plan_with_closing_phases(lines)
        base = plan_base.PlanBase(self.repo, str(self.plan))
        error = importer_check.GitTreeError("git cat-file did not give a blob for abc")

        # A mock: a real missing blob is hard to reproduce.
        with mock.patch.object(importer_check.git_tree_files, "read_blobs", side_effect=error):
            rows = importer_check.importer_rows(lines, plan, str(self.plan), base)

        self.assertEqual([], rows.failures)
        self.assertEqual(1, len(rows.not_read))
        self.assertIn("did not give a blob", rows.not_read[0])


if __name__ == "__main__":
    unittest.main()
