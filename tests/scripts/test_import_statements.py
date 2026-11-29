"""Checks for import_statements.py: the names an import statement brings in and the files it can mean.
IMPORT_STATEMENTS_SCRIPT overrides the module path; it defaults to the one in the tree these tests sit in."""
import importlib.util
import os
import pathlib
import sys
import unittest

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))

SCRIPT = pathlib.Path(os.environ.get("IMPORT_STATEMENTS_SCRIPT") or toolkit_paths.LIB_DIR / "import_statements.py")
module_spec = importlib.util.spec_from_file_location("import_statements", SCRIPT)
imports = importlib.util.module_from_spec(module_spec)
module_spec.loader.exec_module(imports)

TAIL, RELATIVE, CRATE = imports.TAIL, imports.RELATIVE, imports.CRATE


def shapes(text, suffix):
    """(line, sorted names, anchor, ups, segments) of each statement."""
    return [(item.line, sorted(item.names), item.anchor, item.ups, item.segments)
            for item in imports.import_statements(text, suffix)]


class PythonReaderTest(unittest.TestCase):
    def test_each_python_form_gives_its_anchor_names_and_segments(self):
        cases = [
            ("from pkg.mod import a, b as c\n", [(1, ["a", "b"], TAIL, 0, ("pkg", "mod"))]),
            ("from . import x\n", [(1, ["x"], RELATIVE, 0, ())]),
            ("from .. import x\n", [(1, ["x"], RELATIVE, 1, ())]),
            ("from ..a.b import y\n", [(1, ["y"], RELATIVE, 1, ("a", "b"))]),
            ("from mod import *\n", []),
            ("import os\n", []),
            ("x = 1\nfrom mod import (\n    a,\n    b,\n)\n", [(2, ["a", "b"], TAIL, 0, ("mod",))]),
        ]
        for text, expected in cases:
            self.assertEqual(expected, shapes(text, ".py"), text)

    def test_a_syntax_error_raises(self):
        with self.assertRaises(imports.ImportReadError):
            imports.import_statements("from a import (\n", ".py")


class CommentAndBomTest(unittest.TestCase):
    def test_comments_inside_and_around_a_js_import_do_not_hide_or_add_one(self):
        cases = [
            ("line comment", "import {\n  a, // the a-helper\n  b,\n} from './u';", [(1, ["a", "b"])]),
            ("block comment", "import {\n  /* x */ b,\n} from './u';", [(1, ["b"])]),
            ("comment between", "import { a, /* note */ b } from './u';", [(1, ["a", "b"])]),
            ("require item comment", "const {\n  // keep\n  a,\n} = require('./u');", [(1, ["a"])]),
            ("commented import", "/*\nimport { a } from './u';\n*/\nimport { b } from './v';", [(4, ["b"])]),
            ("slashes in a spec string", "import { a } from './u//x';", [(1, ["a"])]),
        ]
        for label, text, expected in cases:
            found = [(item.line, sorted(item.names)) for item in imports.import_statements(text, ".ts")]
            self.assertEqual(expected, found, label)

    def test_comments_inside_and_around_a_rust_use_do_not_change_its_names(self):
        cases = [
            ("line comment", "use crate::u::{\n    // helper\n    b,\n    c,\n};", [["b"], ["c"]]),
            ("semicolon in a comment", "use crate::u::{b, // helper; x\n c};", [["b"], ["c"]]),
            ("commented use", "/*\nuse crate::u::b;\n*/\n", []),
        ]
        for label, text, expected in cases:
            found = [sorted(item.names) for item in imports.import_statements(text, ".rs")]
            self.assertEqual(expected, found, label)

    def test_import_text_inside_a_multi_line_string_is_no_statement(self):
        cases = [
            ("js template literal", ".ts", 'const code = `\nimport { foo } from "./foo"\n`\n'),
            ("js comment after a regex with a backtick", ".ts",
             'const a = /[`]/\n/* \nimport { foo } from "./foo"\n*/\n'),
            ("js require in a template literal", ".ts", 'const a = `\nconst { foo } = require("./foo")\n`\n'),
            ("rust raw string", ".rs", 'const S: &str = r#"\nuse crate::foo::bar;\n"#;\n'),
            ("rust raw string with two hashes", ".rs", 'const S: &str = r##"\nuse crate::foo::bar;\n"##;\n'),
            ("rust plain multi-line string", ".rs", 'const S: &str = "\nuse crate::foo::bar;\n";\n'),
        ]
        for label, suffix, text in cases:
            with self.subTest(label):
                self.assertEqual([], shapes(text, suffix))

    def test_a_real_import_after_a_closed_string_is_read_on_its_own_line(self):
        cases = [
            ("js template literal", ".ts", 'const a = `x\n// y\n`;\n// z\nimport { foo } from "./foo"\n',
             [(5, ["foo"], RELATIVE, 0, ("foo",))]),
            ("rust raw string", ".rs", 'const S: &str = r#"\n"quoted"\n"#;\nuse crate::foo::bar;\n',
             [(4, ["bar"], CRATE, 0, ("foo",))]),
            ("rust char literal quote", ".rs", "const C: char = '\"';\nuse crate::foo::bar;\n",
             [(2, ["bar"], CRATE, 0, ("foo",))]),
            ("rust escaped quote in a string", ".rs", 'const S: &str = "a\\"b\nc";\nuse crate::foo::bar;\n',
             [(3, ["bar"], CRATE, 0, ("foo",))]),
        ]
        for label, suffix, text, expected in cases:
            with self.subTest(label):
                self.assertEqual(expected, shapes(text, suffix))

    def test_a_leading_bom_does_not_hide_the_first_line_in_any_language(self):
        cases = [(".py", "from app.util import f\n"), (".ts", "import { f } from './util';\n"),
                 (".rs", "use crate::util::f;\n")]
        for suffix, text in cases:
            found = [item.line for item in imports.import_statements("\ufeff" + text, suffix)]
            self.assertEqual([1], found, suffix)

    def test_a_source_too_deep_to_parse_raises_a_read_error(self):
        with self.assertRaises(imports.ImportReadError):
            imports.import_statements("x = " + "-" * 100000 + "1\n", ".py")
        with self.assertRaises(imports.ImportReadError):
            imports.import_statements("x = " + "+".join(["1"] * 200000) + "\n", ".py")
        with self.assertRaises(imports.ImportReadError):
            imports.import_statements("use " + "a::{" * 5000 + "b" + "}" * 5000 + ";", ".rs")


class RustCrateRootTest(unittest.TestCase):
    def test_a_symbol_in_the_crate_root_file_is_found_from_each_rust_path_form(self):
        modules = imports.modules_of(["c/src/lib.rs", "c/src/page.rs", "c/src/util.rs"], imports.RUST)
        for text in ("use crate::X;", "use super::X;", "use c::X;"):
            [statement] = imports.import_statements(text, ".rs")
            files = imports.imported_files(statement, "c/src/page.rs", modules)
            self.assertEqual(["c/src/lib.rs"], files, text)

    def test_a_root_file_at_the_repo_root_is_found_from_a_sibling(self):
        modules = imports.modules_of(["lib.rs", "page.rs"], imports.RUST)
        [statement] = imports.import_statements("use super::x;", ".rs")

        self.assertEqual(["lib.rs"], imports.imported_files(statement, "page.rs", modules))

    def test_main_rs_is_a_crate_root_target(self):
        modules = imports.modules_of(["c/src/main.rs", "c/src/page.rs"], imports.RUST)
        [statement] = imports.import_statements("use crate::X;", ".rs")

        self.assertEqual(["c/src/main.rs"], imports.imported_files(statement, "c/src/page.rs", modules))

    def test_a_crate_with_lib_rs_and_main_rs_is_ambiguous(self):
        modules = imports.modules_of(["c/src/lib.rs", "c/src/main.rs", "c/src/page.rs"], imports.RUST)
        [statement] = imports.import_statements("use crate::X;", ".rs")

        files = imports.imported_files(statement, "c/src/page.rs", modules)

        self.assertEqual(["c/src/lib.rs", "c/src/main.rs"], sorted(files))

    def test_a_js_import_does_not_resolve_to_a_lib_file(self):
        modules = imports.modules_of(["src/a/lib.ts", "src/page.ts"], imports.JS)
        [statement] = imports.import_statements("import { x } from './a';", ".ts")

        self.assertEqual([], imports.imported_files(statement, "src/page.ts", modules))


class JsReaderTest(unittest.TestCase):
    def test_each_js_form_gives_its_anchor_names_and_segments(self):
        cases = [
            ("import { a, b as c, type D } from './lib/util';", [(1, ["D", "a", "b"], RELATIVE, 0, ("lib", "util"))]),
            ("import def from '../x/index';", [(1, ["def"], RELATIVE, 1, ("x",))]),
            ("import type { T } from '../../t.ts';", [(1, ["T"], RELATIVE, 2, ("t",))]),
            ("import d, { e } from '@/lib/file';", [(1, ["d", "e"], TAIL, 0, ("lib", "file"))]),
            ("import { a } from '~/lib/file';", [(1, ["a"], TAIL, 0, ("lib", "file"))]),
            ("import { a } from '@/file';", [(1, ["a"], TAIL, 0, ("file",))]),
            ("import { a } from '#/file';", [(1, ["a"], TAIL, 0, ("file",))]),
            ("import { a } from '#lib/file';", []),
            ("import { a } from '~lib/file';", []),
            ("let { a } = require('./x');", [(1, ["a"], RELATIVE, 0, ("x",))]),
            ("var { a } = require('./x');", [(1, ["a"], RELATIVE, 0, ("x",))]),
            ("import { a } from 'src/lib/file.js';", [(1, ["a"], TAIL, 0, ("src", "lib", "file"))]),
            ("export { a, b as c } from './x';", [(1, ["a", "b"], RELATIVE, 0, ("x",))]),
            ("export type { A } from './x';", [(1, ["A"], RELATIVE, 0, ("x",))]),
            ("export * from './x';", []),
            ("import * as ns from './x';", []),
            ("const { a, b: c } = require('./x');", [(1, ["a", "b"], RELATIVE, 0, ("x",))]),
            ("import { a } from '.';", [(1, ["a"], RELATIVE, 0, ())]),
            ("import { a } from '..';", [(1, ["a"], RELATIVE, 1, ())]),
            ("import { a } from 'react';", []),
            ("import { a } from '~widget';", []),
            ("import { Button } from '@mui/material/Button';", []),
            ("import {\n  a,\n  b,\n} from './x';", [(1, ["a", "b"], RELATIVE, 0, ("x",))]),
        ]
        for text, expected in cases:
            self.assertEqual(expected, shapes(text, ".ts"), text)

    def test_every_js_suffix_reads_as_the_js_language(self):
        for suffix in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"):
            self.assertEqual(imports.JS, imports.language(suffix), suffix)

    def test_a_side_effect_import_before_a_named_one_gives_one_statement_with_the_second_lines_number(self):
        text = "import './polyfill'\nimport { a } from './x'\n"

        self.assertEqual([(2, ["a"], RELATIVE, 0, ("x",))], shapes(text, ".ts"))

    def test_a_file_with_no_semicolons_ends_each_statement_at_its_own_spec(self):
        text = "import { a } from './x'\nexport const b = 1\nimport { c } from './y'\nconst d = 2\n"

        self.assertEqual([(1, ["a"], RELATIVE, 0, ("x",)), (3, ["c"], RELATIVE, 0, ("y",))], shapes(text, ".js"))

    def test_an_export_before_an_import_without_a_semicolon_does_not_swallow_it(self):
        text = "export const base\nimport { a } from './x'\n"

        self.assertEqual([(2, ["a"], RELATIVE, 0, ("x",))], shapes(text, ".ts"))


class RustReaderTest(unittest.TestCase):
    def test_each_rust_form_gives_its_anchor_names_and_segments(self):
        cases = [
            ("use crate::a::Thing;", [(1, ["Thing"], CRATE, 0, ("a",))]),
            ("pub(crate) use super::Thing;", [(1, ["Thing"], RELATIVE, 1, ())]),
            ("use super::super::b::Thing;", [(1, ["Thing"], RELATIVE, 2, ("b",))]),
            ("use self::c::Thing;", [(1, ["Thing"], RELATIVE, 0, ("c",))]),
            ("use mycrate::a::Thing as Other;", [(1, ["Thing"], TAIL, 0, ("mycrate", "a"))]),
            ("use a::{b::{C, D}, E};", [(1, ["C"], TAIL, 0, ("a", "b")), (1, ["D"], TAIL, 0, ("a", "b")),
                                       (1, ["E"], TAIL, 0, ("a",))]),
            ("use a::*;\nuse a::{self};", []),
            ("use a::{\n    B,\n    C,\n};", [(1, ["B"], TAIL, 0, ("a",)), (1, ["C"], TAIL, 0, ("a",))]),
        ]
        for text, expected in cases:
            self.assertEqual(expected, shapes(text, ".rs"), text)

    def test_an_unclosed_brace_raises(self):
        with self.assertRaises(imports.ImportReadError):
            imports.import_statements("use a::{b;", ".rs")


class ModulePathTest(unittest.TestCase):
    def test_a_suffix_and_a_last_index_part_are_cut(self):
        cases = [("a/b.ts", "a/b"), ("a/b/index.tsx", "a/b"), ("pkg/__init__.py", "pkg"), ("pkg/mod.py", "pkg/mod"),
                 ("src/a/mod.rs", "src/a"), ("src/index.rs", "src/index"), ("a/__init__.ts", "a/__init__")]
        for path, expected in cases:
            self.assertEqual(expected, imports.module_path(path), path)

    def test_modules_of_groups_the_files_of_one_language(self):
        paths = ["a/foo.ts", "a/foo/index.ts", "a/foo.py", "b.rs"]

        modules = imports.modules_of(paths, imports.JS)

        self.assertEqual({"a/foo": ["a/foo.ts", "a/foo/index.ts"]}, modules)


class ImportedFilesTest(unittest.TestCase):
    def files(self, text, suffix, importer, paths):
        modules = imports.modules_of(paths, imports.language(suffix))
        results = [imports.imported_files(statement, importer, modules)
                   for statement in imports.import_statements(text, suffix)]
        return results[0] if results else None

    def test_each_anchor_resolves_to_the_files_it_can_mean(self):
        cases = [
            ("from .util import a", ".py", "pkg/page.py", ["pkg/util.py", "util.py"], ["pkg/util.py"]),
            ("from . import a", ".py", "pkg/page.py", ["pkg/__init__.py"], ["pkg/__init__.py"]),
            ("from ..util import a", ".py", "pkg/sub/page.py", ["pkg/util.py"], ["pkg/util.py"]),
            ("from pkg.util import a", ".py", "app/page.py", ["pkg/util.py", "other/util.py"], ["pkg/util.py"]),
            ("from util import a", ".py", "app/page.py", ["a/util.py", "b/util.py"], ["a/util.py", "b/util.py"]),
            ("import { a } from './util'", ".ts", "src/page.ts", ["src/util/index.ts"], ["src/util/index.ts"]),
            ("import { a } from '../../x'", ".ts", "page.ts", ["x.ts"], []),
            ("import { a } from './x'", ".ts", "page.ts", ["x.ts", "x/index.ts"], ["x.ts", "x/index.ts"]),
            ("import { a } from './sub/../x'", ".ts", "src/page.ts", ["src/x.ts"], ["src/x.ts"]),
            ("use crate::a::Thing;", ".rs", "mycrate/src/lib.rs", ["mycrate/src/a.rs"], ["mycrate/src/a.rs"]),
            ("use crate::a::Thing;", ".rs", "page.rs", ["a.rs"], []),
            ("use crate::a::T;", ".rs", "src/c/src/page.rs", ["src/c/src/a.rs", "src/a.rs"], ["src/c/src/a.rs"]),
            ("use super::Thing;", ".rs", "src/a/inner.rs", ["src/a.rs", "src/a/mod.rs"],
             ["src/a.rs", "src/a/mod.rs"]),
            ("use super::b::Thing;", ".rs", "src/a/inner.rs", ["src/a/b.rs"], ["src/a/b.rs"]),
            ("use self::b::Thing;", ".rs", "src/a.rs", ["src/a/b.rs"], ["src/a/b.rs"]),
            ("use self::b::Thing;", ".rs", "src/lib.rs", ["src/b.rs"], ["src/b.rs"]),
            ("use my_crate::a::Thing;", ".rs", "src/main.rs", ["my-crate/src/a.rs"], ["my-crate/src/a.rs"]),
            ("use std::fs::File;", ".rs", "src/main.rs", ["src/fs.rs"], []),
        ]
        for text, suffix, importer, paths, expected in cases:
            with self.subTest(text=text, importer=importer):
                self.assertEqual(expected, self.files(text, suffix, importer, [*paths, importer]))

    def test_a_one_segment_tail_with_no_segments_resolves_to_nothing(self):
        statement = imports.ImportStatement(1, frozenset({"a"}), TAIL, 0, ())

        self.assertEqual([], imports.imported_files(statement, "x.py", {"x": ["x.py"]}))


if __name__ == "__main__":
    unittest.main()
