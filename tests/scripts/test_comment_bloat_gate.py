"""Checks for comment_bloat_gate.py, the PostToolUse hook.

It blocks workflow-marker leaks and comment blocks of three or more lines that are not a kept kind.
"""

import importlib.util
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import toolkit_paths

SCRIPTS_DIR = pathlib.Path(os.environ.get("HOOK_SCRIPTS_DIR") or toolkit_paths.GATES_DIR)
SCRIPT = SCRIPTS_DIR / "comment_bloat_gate.py"

# Split so this file does not itself carry the plan-path marker the gate looks for.
MARKER_LINE = "# see dev/agent-ledger-LED-7/docs/" + "plans/LED-7-watch-metrics/spec.md"

PHASE_WORD = "Pha" + "se"

COMMENT_LEADERS = ("#", "//", "--")


def load_gate():
    spec = importlib.util.spec_from_file_location("comment_bloat_gate_under_test", SCRIPT)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {SCRIPT}")
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    return gate


GATE = load_gate()
BLOCKED_RUN_LENGTH = GATE.MAX_FREE_BLOCK_LINES + 1

DOC_ALLOWED = (
    ("a.py", 'import os\n\n\ndef load(path):\n    """Read the file."""\n    return os.path.exists(path)\n'),
    ("b.py", '"""The module does one thing."""\nimport os\n'),
    ("c.py", 'class Loader:\n    """Reads files."""\n\n    def read(self):\n        """Read it."""\n'),
    ("d.py", "x = 1\n\n# Read the file.\ndef load():\n    pass\n"),
    ("e.ts", "const a = 1;\n/**\n * Reads the file.\n */\nexport function load() {}\n"),
    ("f.go", "package a\n\n// Load reads the file.\nfunc Load() {}\n"),
    ("g.rs", "// Reads the file.\npub fn load() {}\n"),
    ("h.java", "class A {\n    /** Reads the file. */\n    public void load() {}\n}\n"),
    ("i.kt", "// Reads the file.\nfun load() {}\n"),
    ("j.swift", "// Reads the file.\npublic func load() {}\n"),
    ("k.php", "<?php\n// Reads the file.\npublic function load() {}\n"),
    ("l.rb", "x = 1\n# Reads the file.\ndef load\nend\n"),
    ("m.h", "int a;\n// Reads the file.\nint load(void);\n"),
    ("n.py", "x = 1\n\n# Reads the file.\n@cache\ndef load():\n    pass\n"),
    ("a.go", "package a\n\n// A is a type.\ntype A struct{}\n"),
    ("b.go", "package a\n\n// B is a var.\nvar B = 1\n"),
    ("c.go", "package a\n\n// C is a const.\nconst C = 1\n"),
    ("d.go", "package a\n\n// Load reads.\nfunc (r *T) Load() {}\n"),
    ("f.java", '// Reads.\n@Named("x")\npublic void load() {}\n'),
    ("g.swift", "// Reads.\nopen class A {}\n"),
    ("h.kt", "// Reads.\nclass A\n"),
    ("i.php", "<?php\n// Reads.\nabstract class A {}\n"),
    ("j.rb", "# Reads.\nmodule M\nend\n"),
    ("k.rb", "x = 1\n# Reads.\ndef self.load\nend\n"),
    ("l.hpp", "int a;\n// Reads.\nint load();\n"),
    ("m.js", "const a = 1;\n// Reads.\nexport const b = 2;\n"),
    ("n.tsx", "const a = 1;\n// Reads.\nexport default function A() {}\n"),
    ("o.py", "class Loader:\n    # Builds it.\n    def __init__(self):\n        pass\n"),
    ("p.py", 'class Loader:\n    def __call__(self):\n        """Call it."""\n'),
    ("q.py", 'class Loader(\n    Base,\n):\n    """Reads."""\n'),
    ("r.py", "class Loader:\n    x = 1\n\n    # Reads.\n    def read(self):\n        pass\n"),
    ("s.mjs", "const a = 1;\n// Reads.\nexport { a };\n"),
    ("t.py", 'class Loader(\n    Base,\n):\n    def read(self):\n        """Read it."""\n'),
    ("u.py", 'class Loader:\n    x = """\nraw\n"""\n\n    def read(self):\n        """Read it."""\n'),
    ("v.py", 'class Pub:\n    x = """\ntext\n"""\n    # Reads.\n    def m(self):\n        pass\n'),
    ("w.java", "// Reads.\n@Override public void load() {}\n"),
    ("code.py", 'x = 1  # trailing\nprint(2 *\n      3)\nsql = """\nselect 1\n"""\nargs = f(*args, **kw)\n'),
    ("code.ts", "const a = 1; // trailing\nconst b = f(x\n  * 2);\nconst s = `\n// in a template\n`;\n"),
    ("code.json", '{\n  "a": "# not a comment",\n  "b": 1\n}\n'),
    ("a.py", "#!/usr/bin/env python3\n# SPDX-License-Identifier: MIT\nx = 1\n"),
    ("b.ts", "// Copyright 2026 Example Corp\nexport const x = 1;\n"),
    ("c.go", "/*\n * Licensed under the Apache License, Version 2.0.\n * Unless required.\n */\npackage a\n"),
    ("d.sh", "#!/bin/sh\n# This file is released under the MIT License.\n# Do what you want.\nx=1\n"),
    ("a.ts", "const a = 1;\n/** explains a */\nconst b = 2;\n"),
    ("q.sql", "SELECT\n    *\nFROM users\n;\n"),
    ("q.lua", "local n = f\n  #t\n"),
    ("s.sh", "cat > conf <<CONF\n# setting for foo\nfoo=1\nCONF\n"),
    ("a.go", "// Package a does a thing.\npackage a\n"),
    ("a.rs", "//! Crate docs.\n//! More docs.\n\nfn f() {}\n"),
    ("a.py", "x = 1\n# see https://example.com/spec for the format\n"),
    ("a.go", "x := 1\n// http://example.com/rfc\n"),
    ("docs/guide/example.py", "x = 1\n# explains the thing\n"),
    ("docs/example.ts", "// explains the thing\nconst a = 1;\n"),
    ("a.ts", "const a = 1;\n/**\n */\nexport const b = 2;\n"),
    ("a.py", 'x = 1\n"""\n"""\n'),
    ("a.py", "#!/usr/bin/env python3\nx = 1\n"),
    ("b.sh", "#!/bin/sh\nx=1\n"),
    ("c1.py", "# Max retries.\nMAX_RETRIES = 3\n"),
    ("c2.py", "# Max retries.\nMAX_RETRIES: int = 3\n"),
    ("a.ts", "export class C {\n  // Send one request.\n  send(): void {}\n}\n"),
    ("b.ts", "export interface O {\n  // Timeout in ms.\n  timeout: number;\n}\n"),
    ("g.ts", "export class A<\n  T,\n> {\n  // Doc of run.\n  run() {}\n}\n"),
    ("h.ts", "export declare class A {\n  // Doc of run.\n  run(): void;\n}\n"),
    ("a.cjs", "/** Adds two. */\nmodule.exports.add = () => 1;\n"),
    ("b.js", "// Subtracts.\nexports.sub = () => 1;\n"),
    ("k.kt", "class A {\n    // Reads.\n    fun load() {}\n}\n"),
    ("d.kt", "data class Foo(\n    val a: Int,\n) {\n    // Doc of bar.\n    fun bar() {}\n}\n"),
    ("n.kt", "// Reads.\n@JvmStatic fun f() {}\n"),
    ("a.go", "package a\n\ntype T struct {\n\t// Name is the name.\n\tName string\n}\n"),
    ("a.go", "package a\n\nconst (\n\t// Max is the limit.\n\tMax = 3\n)\n"),
    ("b.go", 'package a\n\nvar (\n\t// Name is the name.\n\tName = "x"\n)\n'),
    ("a.ts", "export enum E {\n  // First one.\n  A,\n}\n"),
    ("b.ts", "export type T = {\n  // Name of it.\n  name: string;\n}\n"),
    ("c.ts", "export namespace N {\n  // Helper.\n  export const x = 1;\n}\n"),
    ("a.rs", "pub enum E {\n    // First one.\n    A,\n}\n"),
    ("b.rs", "pub trait T {\n    // Runs it.\n    fn run(&self);\n}\n"),
    ("a.py", "class C:\n    # Upper bound.\n    LIMIT = 3\n"),
    ("b.py", 'class C:\n    t = """\nend\n"""\n    # Upper bound.\n    LIMIT = 3\n'),
)
DOC_BLOCKED = (
    ("a.py", "x = 1\n\n# Reads the file.\ndef _load():\n    pass\n"),
    (
        "b.py",
        'def run():\n    x = 1\n    def _inner():\n        """Inner.\n        more\n        more\n        again."""\n',
    ),
    ("c.ts", "// Reads the file.\nfunction load() {}\n"),
    ("d.go", "package a\n\n// reads the file.\nfunc load() {}\n"),
    ("e.rs", "// Reads the file.\nfn load() {}\n"),
    ("f.java", "class A {\n    // Reads the file.\n    private void load() {}\n}\n"),
    ("g.kt", "// Reads the file.\nprivate fun load() {}\n"),
    ("h.swift", "// Reads the file.\nfunc load() {}\n"),
    ("i.php", "<?php\n// Reads the file.\nprivate function load() {}\n"),
    ("j.rb", "x = 1\n# Reads the file.\nx = 2\n"),
    ("k.h", "int a;\n// Reads the file.\nstatic int load(void);\n"),
    ("l.c", "int a;\n// Reads the file.\nint load(void) { return 1; }\n"),
    ("m.py", "x = 1\n# Reads the file.\n\ndef load():\n    pass\n"),
    ("a.sh", "x=1\n# Reads the file.\nload() { :; }\n"),
    ("b.lua", "x = 1\n-- Reads the file.\nfunction load() end\n"),
    ("c.sql", "select 1;\n-- Reads the file.\ncreate view v as select 1;\n"),
    ("d.yml", "a: 1\n# Reads the file.\nb: 2\n"),
    ("e.qml", "Item {\n    // Reads the file.\n    function load() {}\n}\n"),
    ("f.sh", "x=1\n# explains\n"),
    ("f.yaml", "a: 1\n# explains\n"),
    ("f.rb", "x = 1\n# explains\n"),
    ("f.js", "const a = 1;\n// explains\n"),
    ("f.go", "x := 1\n// explains\n"),
    ("f.c", "int x;\n// explains\n"),
    ("f.lua", "x = 1\n-- explains\n"),
    ("f.sql", "select 1;\n-- explains\n"),
    ("f.qml", "Item {\n    // explains\n}\n"),
    ("g.qml", "Item {\n    /* explains\n       the item\n       and more\n       again */\n}\n"),
    ("b.ts", "const a = 1;\n/*\n   explains without a star\n   and more\n   and more\n   and more\n*/\n"),
    ("stray.py", 'x = 1\n"""\nexplains in a stray string\nand more\nand more\nand more\n"""\n'),
    ("a.java", 'class A {\n    // explain\n    String s = "public";\n}\n'),
    ("b.swift", "func f() {\n    // read before close\n    let h = open(path)\n}\n"),
    ("c.h", "static inline int f(void) {\n    // explain\n    return 1;\n}\n"),
    ("d.py", "def _run():\n    # helper\n    def helper():\n        pass\n"),
    ("e.py", "class _Hidden:\n    # Reads.\n    def read(self):\n        pass\n"),
    ("f.py", 'def run():\n    def inner():\n        """Inner.\n        more\n        more\n        again."""\n'),
    (
        "g.py",
        'class _Hidden:\n    def read(self):\n        """Read it.\n        more\n        more\n        again."""\n',
    ),
    ("h.py", "class Loader:\n    def run(self):\n        # Helper.\n        def inner():\n            pass\n"),
    ("j.py", 'def pub():\n    if x:\n        """not a docstring\n        more\n        more\n        again"""\n'),
    (
        "i.py",
        "class Loader:\n    def _helper(self):\n        pass\n\n    # Reads.\n    def _read(self):\n        pass\n",
    ),
    ("a.py", "x = 1\n# License is checked here\n"),
    ("q.sql", "SELECT 1\n-- note\n"),
    ("q.lua", "local x = 1\n-- note\n"),
    ("s.sh", "cat > conf <<CONF\nfoo=1\nCONF\n# note after it\n"),
    ("b.go", "package b\n\n// helper note\nvar x = 1\n"),
    ("b.rs", "fn f() {}\n\n//! not leading\n"),
    ("c.rs", "// plain\n//! docs\nfn f() {}\n"),
    ("a.rs", "fn f() {\n    // clippy complains here\n}\n"),
    ("b.kt", "fun f() {\n    // @Suppress is used here\n}\n"),
    ("src/docsy/example.py", "x = 1\n# explains the thing\n"),
    ("c3.py", "# Max retries.\n_MAX_RETRIES = 3\n"),
    ("c4.py", "# note\nCONSTANT == 3\n"),
    ("c5.py", "# note\nX == y\n"),
    ("c6.py", "def f():\n    # note\n    LIMIT = 3\n    return LIMIT\n"),
    ("c.ts", "export class C {\n  // Secret.\n  private x = 1;\n}\n"),
    ("d.ts", "export class C {\n  // Secret.\n  #x = 1;\n}\n"),
    ("f.ts", "export class C {\n  // Secret.\n  protected y = 1;\n}\n"),
    ("i.ts", "export class C {\n  // Secret.\n  static private z = 1;\n}\n"),
    ("e.ts", "class C {\n  // Send.\n  send(): void {}\n}\n"),
    ("n.ts", "export namespace N {\n  // Helper.\n  const y = 1;\n}\n"),
    ("l.kt", "fun main() {\n    // compute the total\n    val total = 1\n}\n"),
    ("p.kt", "private class A {\n    // Reads.\n    fun load() {}\n}\n"),
    ("i.kt", "internal object O {\n    // Reads.\n    fun load() {}\n}\n"),
    ("q.kt", "class A {\n    // Reads.\n    protected fun load() {}\n}\n"),
    ("a.kt", "private fun f() {\n    // narrate\n        val x = 1\n}\n"),
    ("c.py", 'class _C:\n    t = """\nend\n"""\n    # Upper bound.\n    LIMIT = 3\n'),
    ("d.py", "class _C:\n    # Upper bound.\n    LIMIT = 3\n"),
    ("a.go", "package a\n\nfunc f() {\n\t// call the helper now\n\tDoThing()\n}\n"),
    ("b.go", "package a\n\nfunc f() {\n\t// set result\n\tResult := 1\n}\n"),
    ("c.go", "package a\n\nfunc run() {\n\t// loop over the items and process each\n\tProcess(items)\n}\n"),
    ("a.rs", "// internal\npub(crate) fn f() {}\n"),
)


class CommentBloatGateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        subprocess.run(["git", "init", "-q", self.tmp.name], check=True)
        self.home = pathlib.Path(self.tmp.name) / "home"
        self.home.mkdir()

    def source(self, relative, content):
        path = pathlib.Path(self.tmp.name) / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        return str(path)

    def scratch_source(self, relative, content):
        """A file in a folder that is not inside any git work tree."""
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        path = pathlib.Path(scratch.name) / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        return str(path)

    def run_hook(self, stdin, env=None):
        environment = {"PATH": os.environ["PATH"], "HOME": str(self.home), "TMPDIR": self.tmp.name}
        environment.update(env or {})
        return subprocess.run(
            [sys.executable, str(SCRIPT)], input=stdin, capture_output=True, text=True, env=environment
        )

    def edit(self, path, new_text, tool="Edit", env=None):
        key = "content" if tool == "Write" else "new_string"
        payload = {
            "hook_event_name": "PostToolUse",
            "tool_name": tool,
            "tool_input": {"file_path": path, key: new_text},
        }
        return self.run_hook(json.dumps(payload), env)

    def edit_replacing(self, path, old_text, new_text, env=None, replace_all=False):
        tool_input = {"file_path": path, "old_string": old_text, "new_string": new_text}
        if replace_all:
            tool_input["replace_all"] = True
        payload = {"hook_event_name": "PostToolUse", "tool_name": "Edit", "tool_input": tool_input}
        return self.run_hook(json.dumps(payload), env)

    def assert_blocked(self, finished):
        self.assertEqual(finished.returncode, 2, finished.stderr)
        self.assertEqual(finished.stdout, "")
        return finished.stderr

    def assert_allowed(self, finished):
        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(finished.stdout, "")
        self.assertEqual(finished.stderr, "")

    def assert_no_marker(self, finished):
        """For a marker case: a plain comment sample is blocked by the kept-kind rule, a code sample passes, and a
        marker never blocks either."""
        self.assertNotIn("marker", finished.stderr)
        self.assertNotIn("private-workflow", finished.stderr)
        if finished.returncode == 0:
            self.assertEqual(finished.stderr, "")
            return
        self.assertEqual(finished.returncode, 2, finished.stderr)
        self.assertIn("not a kept kind", finished.stderr)

    def assert_fails_open(self, finished):
        self.assertEqual(finished.returncode, 0)
        self.assertEqual(finished.stdout, "")
        self.assertTrue(
            finished.stderr.startswith("comment-bloat-gate: skipped after JSONDecodeError"), finished.stderr
        )

    def test_invalid_json_and_missing_fields_pass(self):
        self.assert_fails_open(self.run_hook("not json"))
        self.assert_fails_open(self.run_hook(""))
        self.assert_allowed(self.run_hook(json.dumps({"tool_input": {}})))
        self.assert_allowed(self.run_hook(json.dumps({"tool_input": {"file_path": "/nonexistent/a.py"}})))

    def test_repo_scope_and_exempt_paths(self):
        self.assert_allowed(
            self.edit(self.scratch_source("probe/check.py", MARKER_LINE + "\n"), MARKER_LINE, tool="Write")
        )
        stderr = self.assert_blocked(
            self.edit(self.source("repo/probe/check.py", MARKER_LINE + "\n"), MARKER_LINE, tool="Write")
        )
        self.assertIn("  1:" + MARKER_LINE + "  <- marker ", stderr)
        for rel, text in (
            ("notes.md", "# phase 2 per the plan"),
            ("repo/.claude/agents/a.py", "# phase 2 notes"),
            ("repo/.claude/worktrees/feature/.claude/agents/a.py", "# phase 2 notes"),
        ):
            with self.subTest(rel=rel):
                self.assert_allowed(self.edit(self.source(rel, text + "\n"), text))
        wt_path = self.source("repo/.claude/worktrees/feature/src/a.py", "# phase 2 notes\n")
        self.assertIn("a.py", self.assert_blocked(self.edit(wt_path, "# phase 2 notes")))
        empty_path = self.source("a.py", "# phase 2\n")
        self.assert_allowed(self.edit(empty_path, ""))
        self.assert_allowed(self.run_hook(json.dumps({"tool_input": {"file_path": empty_path}})))
        target = self.source("repo/probe/check.py", MARKER_LINE + "\n")
        link = pathlib.Path(self.scratch_source("keep.txt", "x\n")).parent / "link.py"
        link.symlink_to(target)
        self.assert_blocked(self.edit(str(link), MARKER_LINE, tool="Write"))
        without_git = {"PATH": self.tmp.name}
        self.assert_blocked(self.edit(self.source("repo/a.py", MARKER_LINE + "\n"), MARKER_LINE, env=without_git))
        self.assert_allowed(self.edit(self.scratch_source("b.py", MARKER_LINE + "\n"), MARKER_LINE, env=without_git))
        self.source(".gitignore", "probe/\n")
        self.assert_allowed(self.edit(self.source("probe/check.py", MARKER_LINE + "\n"), MARKER_LINE, tool="Write"))
        tracked = self.source("probe/tracked.py", MARKER_LINE + "\n")
        subprocess.run(["git", "-C", self.tmp.name, "add", "-f", "probe/tracked.py"], check=True)
        self.assert_blocked(self.edit(tracked, MARKER_LINE, tool="Write"))

    def test_markers_in_added_lines_block(self):
        samples = [
            "# phase 3 cleanup",
            "x = 1  # see docs/plans/auth.md",
            "# fixed in PR #123",
            "# issue #9",
            "# per the architect",
            "# written by the coder",
            "# the decision ledger says",
            "# acceptance criteria",
            "# acceptance contract",
            "# plan impact: none",
            "# plan-impact",
            "# user ruling",
            "# end-of-branch",
            "# (D4) chosen",
            "# D12: rule",
            "# PD3 applies",
            "# AC4 covered",
            "x = 1 # AC4",
            "AC9 = 1",
        ]
        for sample in samples:
            with self.subTest(sample=sample):
                path = self.source("a.py", "x = 1\n" + sample + "\ny = 2\n")
                stderr = self.assert_blocked(self.edit(path, sample))
                self.assertTrue(
                    stderr.startswith(
                        "comment-bloat-gate: private-workflow marker in an added line (a.py). Zero exceptions"
                    ),
                    stderr,
                )
                self.assertIn("  2:" + sample + "  <- marker ", stderr)

    def test_the_deny_names_the_bare_marker_text(self):
        cases = [
            ("# AC4 covered", "AC4"),
            ("# AC12a covered", "AC12a"),
            ("x = 1 # AC4", "AC4"),
            ("AC1 holds here", "AC1"),
            ("x = 1  # (AC2) done", "AC2"),
            ("# phase 2 docs/plans/x", "docs/plans/"),
        ]
        for sample, expected in cases:
            with self.subTest(sample=sample):
                path = self.source("a.py", "x = 1\n" + sample + "\n")
                stderr = self.assert_blocked(self.edit(path, sample))
                self.assertTrue(stderr.endswith(f'  2:{sample}  <- marker "{expected}"\n'), stderr)

    def edit_line(self, name, line, prefix="x = 1\n", env=None):
        return self.edit(self.source(name, prefix + line + "\n"), line, env=env)

    def assert_written_cases(self, allowed=(), blocked=()):
        for name, content in allowed:
            with self.subTest(allowed=name, sample=content[:30]):
                self.assert_allowed(self.written(name, content))
        for name, content in blocked:
            with self.subTest(blocked=name, sample=content[:30]):
                self.assert_blocked(self.written_block(name, content))

    def test_domain_words_and_string_literals_versus_comments(self):
        plan_path = "docs/" + "plans/x.md"
        for checkout in ("agent-evals", "agent-evals-intake"):
            for sample in (
                '"""Count the plan impacts each work plan names."""',
                "class PlanImpactsTest(unittest.TestCase):",
                "# acceptance criteria per ticket",
            ):
                with self.subTest(checkout=checkout, sample=sample):
                    self.assert_no_marker(self.edit_line(f"{checkout}/bin/work_plan_impacts.py", sample))
        self.assert_blocked(self.edit_line("agent-evals/bin/work_plan_impacts.py", "# phase 3 cleanup"))
        self.assertEqual(self.edit_line("agent-evals/bin/bench.py", f'plant_files("{plan_path}")').returncode, 0)
        self.assertEqual(self.edit_line("agent-evals/bin/bench.py", f"# see {plan_path}").returncode, 2)
        self.assert_allowed(self.edit_line("bin/work-intake.sh", 'run plan-impacts "$repo"', prefix="set -e\n"))
        self.assert_blocked(self.edit_line("bin/work-intake.sh", "# plan impact: none", prefix="set -e\n"))
        stderr = self.assert_blocked(self.written("a.py", "# phase 2\nx = 1\n# docs/plans/y\n"))
        self.assertTrue(
            stderr.endswith('  1:# phase 2  <- marker "phase 2"\n  3:# docs/plans/y  <- marker "docs/plans/"\n'), stderr
        )

    def test_things_that_are_not_markers_and_fixture_strings_pass(self):
        for sample in (
            "# decode utf-8 phase 2 bytes",
            "# sha-256 phase 1",
            "x = f(**AC1_args)",
            "# ACID rules",
            "# #AC4",
            "# 3D: model",
            "# quad2 phase",
            "# pull request notes",
            "# plan of attack",
        ):
            with self.subTest(sample=sample):
                self.assert_no_marker(self.edit_line("a.py", sample))
        fixture = f'plan = "## {PHASE_WORD} 1: Build\\n## {PHASE_WORD} 2: Refactor"'
        self.assert_allowed(self.edit_line("test_plan.py", fixture))
        self.assert_blocked(self.edit_line("test_plan.py", f"{fixture}  # {PHASE_WORD} 3"))
        plan_path = "docs/" + "plans/auth.md"
        for name, sample in (
            ("a.py", f'raise ValueError("token expired, see {plan_path}")'),
            ("a.ts", f'throw new Error("token expired, see {plan_path}");'),
            ("a.py", 'log.info("retry ' + 'per the spec")'),
            ("a.go", 'return errors.New("written by the ' + 'agent")'),
        ):
            with self.subTest(sample=sample):
                self.assert_blocked(self.edit_line(name, sample))
        self.assert_allowed(self.edit_line("test_plan.py", f'plan = "## {PHASE_WORD} 1: Build"'))
        for name in ("tests/fixtures.py", "test_plan.py", "plan.test.ts"):
            with self.subTest(name=name):
                self.assert_allowed(self.edit_line(name, f'PLAN_PATH = "{plan_path}"'))
        self.assert_blocked(self.edit_line("tests/fixtures.py", f"x = 2  # see {plan_path}"))

    def test_multi_line_data_strings_and_plan_fixtures_pass(self):
        samples = (
            ("test_plan.py", f'PLAN = """\n## {PHASE_WORD} 1: Build\n## {PHASE_WORD} 2: Refactor\n"""\n'),
            ("test_plan.py", f'PLAN = """## {PHASE_WORD} 1: Build\n## {PHASE_WORD} 2: Refactor\n"""\n'),
            ("plan.test.ts", f"const plan = `## {PHASE_WORD} 1: Build\n## {PHASE_WORD} 2: Refactor\n`;\n"),
            ("plan.test.ts", f"const plan = `\n## {PHASE_WORD} 1: Build\n## {PHASE_WORD} 2: Refactor\n`;\n"),
            (
                "test_plan.py",
                f'PLAN = textwrap.dedent(\n    """## {PHASE_WORD} 1: Build\n'
                f'    ## {PHASE_WORD} 2: Refactor\n    """)\n',
            ),
            ("a.py", f'x = render("{PHASE_WORD} 2 note", """\ndata\n""")\n'),
            ("a.ts", f'const x = render("{PHASE_WORD} 2 note", `\ndata\n`);\n'),
            ("a.py", f'plan = textwrap.dedent(\n    """\n    ## {PHASE_WORD} 1: Build\n    """\n)\n'),
            ("a.py", f'PLANS = [\n    """\n## {PHASE_WORD} 1\n""",\n]\n'),
            (
                "refactor-flow-6ff1271d5972.json",
                '{\n  "branch": "x",\n  "files": [\n    {\n      "file": '
                '"docs/plans/LED-5-yield-view/dotfiles-writer-switch.patch",\n      "path": '
                '"docs/plans/LED-5-yield-view/dotfiles-writer-switch.patch"\n    }\n  ]\n}\n',
            ),
        )
        for name, content in samples:
            with self.subTest(name=name, content=content[:30]):
                self.assert_allowed(self.edit(self.source(name, content), content, tool="Write"))

    def test_marker_before_data_string_or_in_block_and_trailing_comments_blocks(self):
        ac_word = "A" + "C7"
        write_cases = (
            ("a.py", f'x = f({ac_word}, """\ndata\n""")\n'),
            ("a.py", f'def f():\n    """{PHASE_WORD} 6 renderer.\n    body\n    """\n'),
            ("a.ts", f'it("{PHASE_WORD} 2 leftover", () => run(`\ndata\n`));\n'),
            ("a.ts", f"it(`{PHASE_WORD} 2 leftover`, () => run(`\ndata\n`));\n"),
            ("a.ts", f"const x = 1;\n/*\n    It's the {PHASE_WORD} 6 renderer, isn't it.\n*/\n"),
        )
        for name, content in write_cases:
            with self.subTest(content=content):
                self.assert_blocked(self.edit(self.source(name, content), content, tool="Write"))
        for sample in ("x = 1  # it's Phase 3 now, isn't it", 'foo("a")  # see "Phase 3"'):
            with self.subTest(sample=sample):
                self.assert_blocked(self.edit(self.source("a.py", "x = 1\n" + sample + "\n"), sample))
        for sample in (f"    It's the {PHASE_WORD} 6 renderer, isn't it.", f'    Returns the "{PHASE_WORD} 3" rows.'):
            for prefix in ("", "r"):
                with self.subTest(sample=sample, prefix=prefix):
                    content = f'def f():\n    {prefix}"""Render.\n{sample}\n    """\n'
                    self.assert_blocked(self.edit(self.source("a.py", content), content, tool="Write"))

    def test_marker_in_test_names_and_param_ids_blocks_while_non_test_strings_pass(self):
        ac_word = "A" + "C3"
        blocked = (
            ("a.test.ts", f'it("{ac_word} rejects an empty name", () => {{'),
            ("a.test.ts", f'describe("{PHASE_WORD} 6 render", () => {{'),
            ("a.test.ts", f'it.each([1, 2])("{ac_word} rejects %s", (n) => {{'),
            ("a.test.ts", f'test.each`a`("{ac_word} x", () => {{'),
            ("a_test.go", f't.Run("{ac_word} rejects an empty name", func(t *testing.T) {{'),
            ("test_a.py", f'    with self.subTest("{PHASE_WORD} 6 render"):'),
            ("test_a.py", f'    pytest.param(1, id="{ac_word} rejects empty"),'),
            ("test_a.py", f'    pytest.mark.parametrize("n", [1, 2], ids=["{ac_word} empty", "b"])'),
            ("test_a.py", f'    with self.subTest(msg="{PHASE_WORD} 6 render"):'),
            ("a.test.ts", f'it("renders", () => {{ it("{ac_word} x", () => {{}}); it("{ac_word} y", () => {{}}); }});'),
        )
        for name, sample in blocked:
            with self.subTest(blocked=sample):
                self.assert_blocked(self.edit(self.source(name, "x = 1\n" + sample + "\n"), sample))
        allowed = (
            ("a.ts", f'const ok = pattern.test("{PHASE_WORD} 2");'),
            ("a.ts", f'it("renders", () => f("## {PHASE_WORD} 3"));'),
            ("a.py", f'half = len(rows) // 2; plan = "## {PHASE_WORD} 1"'),
            ("a.ts", f'this.#plan = parse("## {PHASE_WORD} 1")'),
        )
        for name, sample in allowed:
            with self.subTest(allowed=sample):
                self.assert_allowed(self.edit(self.source(name, "x = 1\n" + sample + "\n"), sample))

    def test_marker_edge_cases_and_extensions(self):
        self.assert_no_marker(
            self.edit(self.source("a.py", "x = 1\n# ac4 done\n# d4: x\n# pd3\n"), "# ac4 done\n# d4: x\n# pd3")
        )
        self.assert_allowed(self.edit(self.source("a.py", "# phase 2\nx = 1\n"), "x = 1"))
        whole_path = self.source("a.py", "# phase 2 notes\n")
        self.assert_allowed(self.edit(whole_path, "# phase 2"))
        self.assert_blocked(self.edit(whole_path, "keep\n# phase 2 notes\nmore"))
        sql_path = self.source("q.sql", "select 1;\n-- see docs/plans/x\n")
        self.assertIn(
            "  2:-- see docs/plans/x  <- marker ",
            self.assert_blocked(self.edit(sql_path, "select 1;\n-- see docs/plans/x")),
        )
        self.assert_blocked(self.edit(self.source("q.sql", "-e phase 2\n"), "-e phase 2"))
        for extension in ("ts", "go", "rs", "sh", "yaml", "json", "sql"):
            with self.subTest(extension=extension):
                self.assert_blocked(self.edit(self.source("a." + extension, "# phase 2\n"), "# phase 2"))
        self.assert_blocked(self.edit(self.source("a.py", "# phase 2\n"), "# phase 2", env={"CLAUDE_SKIP_HOOKS": "1"}))

    def written(self, name, content):
        """Write the file, then report the same text as a Write: every line of it is added."""
        path = self.source(name, content)
        return self.edit(path, content, tool="Write")

    def written_block(self, name, content):
        """Like `written`, with each whole comment line of `content` repeated to a run of four, the shortest run the
        gate blocks."""
        lines = []
        for line in content.split("\n"):
            is_comment = line.lstrip().startswith(COMMENT_LEADERS) and not line.startswith(GATE.SHEBANG)
            lines.extend([line] * BLOCKED_RUN_LENGTH if is_comment else [line])
        return self.written(name, "\n".join(lines))

    def test_non_kept_comment_block_thresholds_and_ignored_file(self):
        stderr = self.assert_blocked(self.written_block("a.py", "x = 1\n# x counts the retries\n_y = 2\n"))
        self.assertIn("2: # x counts the retries", stderr)
        self.assertIn("Delete each one, or turn it into a name", stderr)
        for length in (1, 2):
            with self.subTest(length=length):
                self.assert_allowed(self.written("a.py", "x = 1\n" + "# note\n" * length + "_y = 2\n"))
        nudged = self.written("c.py", "x = 1\n" + "# note\n" * 3 + "_y = 2\n")
        self.assertEqual(nudged.returncode, 0, nudged.stderr)
        self.assertEqual(nudged.stderr, "")
        output = json.loads(nudged.stdout)["hookSpecificOutput"]
        self.assertEqual(output["hookEventName"], "PostToolUse")
        self.assertIn("Reread it", output["additionalContext"])
        self.assertIn("2: # note\n  3: # note\n  4: # note\n", output["additionalContext"])
        stderr = self.assert_blocked(self.written("b.py", "x = 1\n" + "# note\n" * 4 + "_y = 2\n"))
        self.assertIn("architecture docs", stderr)
        self.assertIn("coder-core", stderr)
        self.assertIn("2: # note\n  3: # note\n  4: # note\n  5: # note\n", stderr)
        pathlib.Path(self.tmp.name, ".gitignore").write_text("scratch/\n")
        self.assert_allowed(self.written("scratch/a.py", "x = 1\n" + "# note\n" * 3 + "_y = 2\n"))

    def test_comment_run_splitting_and_non_splitting(self):
        self.assert_allowed(self.written("a.py", "x = 1\n# one\n# two\ny = 2\n# three\n# four\nz = 3\n"))
        self.assert_allowed(self.written("b.py", "x = 1\n# one\n# two\n\n# three\n# four\nz = 3\n"))
        docstring = '"""Summary.\nMore detail.\n\nEven more.\nThird para.\n\nAnd more.\nLast one.\n"""'
        self.assert_blocked(
            self.written("a.py", "def _f():\n    " + docstring.replace("\n", "\n    ") + "\n    return 1\n")
        )
        for middle in ("# see https://example.com", "# noqa: E501", "# mypy: ignore-errors"):
            with self.subTest(middle=middle):
                self.assert_blocked(self.written("a.py", f"x = 1\n# one\n# two\n{middle}\n# three\n# four\nprint(x)\n"))

    def commit_all(self):
        subprocess.run(["git", "-C", self.tmp.name, "add", "-A"], check=True)
        subprocess.run(
            ["git", "-C", self.tmp.name, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "base"],
            check=True,
        )

    def test_incremental_edits_and_writes_charge_only_new_lines(self):
        path = self.source("a.py", "x = 1\n# a\n# b\n# c\n# d\nprint(x)\n")
        self.commit_all()
        self.assert_allowed(self.edit_replacing(path, "# b", "# b\n# c\n# d"))
        path = self.source("b.py", "x = 1\n_y = 2\n")
        self.commit_all()
        pathlib.Path(path).write_text("x = 1\n# one\n# two\n_y = 2\n")
        self.assert_allowed(self.edit_replacing(path, "# one", "# one\n# two"))
        pathlib.Path(path).write_text("x = 1\n# one\n# two\n# three\n# four\n_y = 2\n")
        stderr = self.assert_blocked(self.edit_replacing(path, "# two", "# two\n# three\n# four"))
        self.assertIn("4: # three\n  5: # four", stderr)
        self.assertNotIn("# one", stderr)
        self.assert_allowed(self.written("u.py", "x = 1\n# one\n# two\n_y = 2\n"))
        uncommitted = str(pathlib.Path(self.tmp.name) / "u.py")
        pathlib.Path(uncommitted).write_text("x = 1\n# one\n# two\n# three\n# four\n_y = 2\n")
        self.assert_blocked(self.edit_replacing(uncommitted, "# two", "# two\n# three\n# four"))
        new_note = "# new note\n# new note\n# new note\n# new note"
        path = self.source("c.py", "# old note\nx = 1\n" + new_note + "\n")
        self.assert_allowed(self.edit(path, "x = 1"))
        self.assert_allowed(self.edit_replacing(path, new_note, new_note))
        stderr = self.assert_blocked(self.edit_replacing(path, "x = 1", "x = 1\n" + new_note))
        self.assertIn("3: # new note", stderr)
        self.assertNotIn("1: # old note", stderr)
        path = self.source("d.py", "x = 1\n# stays\n")
        self.commit_all()
        content = "x = 1\n# stays\ny = 2\n# fresh\n# fresh\n# fresh\n# fresh\n"
        pathlib.Path(path).write_text(content)
        stderr = self.assert_blocked(self.edit(path, content, tool="Write"))
        self.assertIn("4: # fresh", stderr)
        self.assertNotIn("# stays", stderr)
        moved = self.source("m.py", "x = 1\n# stays\ny = 2\n")
        self.commit_all()
        pathlib.Path(moved).write_text("x = 1\ny = 2\n# stays\n")
        self.assert_allowed(self.edit_replacing(moved, "y = 2", "y = 2\n# stays"))
        self.assert_allowed(
            self.edit_replacing(
                self.source("r.py", "if y:\n    # note\n    x = 1\n"), "# note\nx = 1", "    # note\n    x = 1"
            )
        )

    def test_suppressions_and_tool_directives(self):
        suppressions = {
            "a.ts": (
                "// eslint-disable-next-line no-console\n// prettier-ignore\n// @ts-ignore\n"
                "// @ts-expect-error legacy\n// @ts-nocheck\n//nolint:errcheck\n"
                "// biome-ignore lint/style: ok\n// NOLINT(runtime/int)\n"
                "/* istanbul ignore next */\n// c8 ignore next\n"
                '/// <reference types="node" />\n// @ts-check\n'
                "/** @type {import('x').Y} */\n/** @typedef {number} N */"
            ),
            "a.py": (
                "# noqa: E501\n# type: ignore\n# pylint: disable=unused-import\n# fmt: off\n# fmt: on\n"
                "# mypy: ignore-errors\n# pyright: basic\n# pragma: no cover\n# -*- coding: utf-8 -*-"
            ),
            "a.rb": "# rubocop:disable Style/Foo",
            "a.sh": "# shellcheck disable=SC2086",
            "a.yaml": "# yamllint disable-line rule:line-length",
            "a.go": "//go:generate stringer -type=X\n// +build linux\n//go:build linux",
            "a.c": "// clang-format off\n// clang-format on",
            "a.swift": "// swiftlint:disable force_cast\n// swiftlint:enable force_cast",
        }
        for name, block in suppressions.items():
            for line in block.splitlines():
                with self.subTest(name=name, line=line):
                    self.assert_allowed(self.written(name, "x = 1\n" + line + "\ny = 2\n"))
        for name in ("a.ts", "a.py", "a.rb", "a.sh", "a.yaml"):
            leader = "//" if name.endswith(".ts") else "#"
            self.assert_blocked(self.written_block(name, f"x = 1\n{leader} plain\n_y = 2\n"))

    def test_original_file_and_duplicate_line_and_replace_all_charging(self):
        def write_orig(name, content, original):
            payload = {
                "hook_event_name": "PostToolUse",
                "tool_name": "Write",
                "tool_input": {"file_path": self.source(name, content), "content": content},
                "tool_response": {"originalFile": original},
            }
            return self.assert_blocked(self.run_hook(json.dumps(payload)))

        stderr = write_orig("a.py", "x = 1\n# user note\n# new note\n# new note\n# new note\n", "x = 1\n# user note\n")
        self.assertIn("3: # new note", stderr)
        self.assertNotIn("# user note", stderr)
        stderr = write_orig("b.py", "x = 1\n# alpha\n# beta\n#\n# gamma\n# delta\n", "x = 1\n#\n")
        self.assertIn("2: # alpha", stderr)
        self.assertIn("6: # delta", stderr)
        self.assertNotIn("4: #\n", stderr)
        old_js = "function helper() {\n  /*\n   *\n   */\n  return 1;\n}\n"
        new_js = "/**\n *\n * Reads.\n */\nexport function f() {}"
        js_path = self.source("a.js", old_js + "export function f() {}\n")
        pathlib.Path(js_path).write_text(old_js + new_js + "\n")
        self.assert_allowed(self.edit_replacing(js_path, "export function f() {}", new_js))
        old_py = "def a():\n    #\n    x = 1\n\n\n"
        new_py = "def b():\n    #\n    #\n    #\n    #\n    y = 2"
        py_path = self.source("c.py", old_py + "def b():\n    y = 2\n")
        pathlib.Path(py_path).write_text(old_py + new_py + "\n")
        self.assertIn("7: #", self.assert_blocked(self.edit_replacing(py_path, "def b():\n    y = 2", new_py)))
        block = "    # reset state\n" * 4 + "    x = 1"
        dup_path = self.source("d.py", "def _a():\n" + block + "\n\n\ndef _b():\n    y = 2\n")
        pathlib.Path(dup_path).write_text("def _a():\n" + block + "\n\n\ndef _b():\n" + block + "\n")
        self.assertIn("10: # reset state", self.assert_blocked(self.edit_replacing(dup_path, "    y = 2", block)))
        ra_path = self.source("e.py", "def _a():\n    x = 1\n\n\ndef _b():\n    x = 1\n")
        note = "    # note\n" * 4
        pathlib.Path(ra_path).write_text("def _a():\n" + note + "    x = 1\n\n\ndef _b():\n" + note + "    x = 1\n")
        ra_stderr = self.assert_blocked(self.edit_replacing(ra_path, "    x = 1", note + "    x = 1", replace_all=True))
        self.assertIn("2: # note", ra_stderr)
        self.assertIn("11: # note", ra_stderr)
        fb_path = self.source("f.py", "x = 1\n" + "# plain comment\n" * 4)
        self.assertIn(
            "2: # plain comment",
            self.assert_blocked(self.edit_replacing(fb_path, "x = 1", "x = 1\n" + "# plain comment\n" * 4 + "missing")),
        )
        state = "    # reset state\n"
        same_path = self.source("g.py", "def _a():\n" + state + "    x = 1\n\n\ndef _b():\n    y = 2\n")
        pathlib.Path(same_path).write_text(
            "def _a():\n" + state + "    x = 1\n\n\ndef _b():\n" + state * 4 + "    y = 2\n"
        )
        same_stderr = self.assert_blocked(
            self.edit_replacing(same_path, "def _b():\n    y = 2", "def _b():\n" + state * 4 + "    y = 2")
        )
        self.assertIn("7: # reset state", same_stderr)
        self.assertNotIn("2: # reset state", same_stderr)
        for name, content, hit, miss in (
            ("h.py", 'def f():\n    """Doc."""\n    # inner note\n    return 1\n', "3: # inner note", "Doc."),
            ("m.py", 'def f():\n    """Doc\n    more."""\n    # note\n    return 1\n', "4: # note", "more."),
        ):
            doc_stderr = self.assert_blocked(self.written_block(name, content))
            self.assertIn(hit, doc_stderr)
            self.assertNotIn(miss, doc_stderr)

    def test_doc_comments_and_language_families(self):
        self.assert_written_cases(allowed=DOC_ALLOWED, blocked=DOC_BLOCKED)
        self.assert_blocked(
            self.written(
                "b.ts", "const a = 1;\n/**\n * explains a\n * and more\n * and more\n * and more\n */\nconst b = 2;\n"
            )
        )
        stderr = self.assert_blocked(self.written_block("c.py", "#!/usr/bin/env python3\n# explains\n_x = 1\n"))
        self.assertIn("2: # explains", stderr)
        self.assertNotIn("1: #!", stderr)
        path = self.source("a.py", "class C:\n    x = 1\n# aside\n    # Upper bound.\n    LIMIT = 3\n")
        self.assert_allowed(self.edit_replacing(path, "    LIMIT = 3", "    # Upper bound.\n    LIMIT = 3"))

    def test_docstring_distance_docs_ancestor_symlink_and_staged_write(self):
        path = self.source("docs/a.py", "x = 1\n" + MARKER_LINE + "\n")
        self.assertIn(
            "private-workflow marker", self.assert_blocked(self.edit(path, "x = 1\n" + MARKER_LINE, tool="Write"))
        )
        fresh = "x = 1\n" + "# plain comment\n" * 4
        self.assertIn(
            "2: # plain comment", self.assert_blocked(self.edit(self.source("fresh.py", fresh), fresh, tool="Write"))
        )
        doc = '    """Doc.\n    more\n    more\n    again."""\n'
        self.assert_blocked(self.written("a.py", "def load(\n" + "    a,\n" * 14 + "):\n" + doc))
        self.assert_blocked(self.written("b.py", "x = 1\nif x:\n" + doc))
        real = self.source("real.py", "x = 1\n# stays\n")
        self.commit_all()
        link = pathlib.Path(self.tmp.name) / "link.py"
        link.symlink_to(real)
        self.assert_allowed(self.edit(str(link), "x = 1\n# stays\n", tool="Write"))
        repo = pathlib.Path(self.tmp.name) / "docs" / "myrepo"
        repo.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        content = "x = 1\n" + "# explains\n" * 4
        for rel, expect_block in (("src/a.py", True), ("docs/b.py", False)):
            target = repo / rel
            target.parent.mkdir(exist_ok=True)
            target.write_text(content)
            res = self.edit(str(target), content, tool="Write")
            (self.assert_blocked if expect_block else self.assert_allowed)(res)
        self.assert_allowed(
            self.edit(self.scratch_source("out.py", "x = 1\n# plain\n"), "x = 1\n# plain\n", tool="Write")
        )
        staged_content = "x = 1\n" + "# plain comment\n" * 4
        staged = self.source("n.py", staged_content)
        subprocess.run(["git", "-C", self.tmp.name, "add", "n.py"], check=True)
        self.assertIn("2: # plain comment", self.assert_blocked(self.edit(staged, staged_content, tool="Write")))

    def test_git_unavailable_and_silent_comment_paths(self):
        no_git = {"PATH": self.tmp.name}
        path = self.source("a.py", "x = 1\n# stays\n")
        subprocess.run(["git", "-C", self.tmp.name, "add", "a.py"], check=True)
        for finished in (
            self.edit(path, "x = 1\n# stays\n", tool="Write", env=no_git),
            self.edit_replacing(path, "x = 1", "x = 1\n# stays", env=no_git),
        ):
            self.assertEqual(finished.returncode, 0, finished.stderr)
            self.assertIn("comment check skipped for a.py", finished.stderr)
        self.assert_allowed(self.edit(self.source("b.py", "x = 1\n"), "x = 1\n", tool="Write", env=no_git))
        self.assert_allowed(
            self.edit_replacing(
                self.source("c.py", "x = 1\n# stays\ny = 2\n"), "x = 1\n# stays", "x = 1\n# stays\ny = 2", env=no_git
            )
        )

    def test_a_crash_is_reported_on_stderr_with_the_gate_name_and_the_edit_goes_on(self):
        gate = load_gate()
        captured = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
        with (
            mock.patch.object(gate, "check", side_effect=ValueError("boom")),
            mock.patch.object(sys, "stderr", captured),
        ):
            code = gate.main()
        captured.flush()
        self.assertEqual(code, 0)
        self.assertEqual(captured.buffer.getvalue().decode(), "comment-bloat-gate: skipped after ValueError: boom\n")

    def test_shebang_files_and_shell_syntax_error_heredoc(self):
        def write_tool(first_line, run_length):
            text = first_line + "\n" + "".join(f"# note {n}\n" for n in range(run_length)) + "echo hi\n"
            return self.edit(self.source("bin/tool", text), text, tool="Write")

        self.assert_blocked(write_tool("#!/usr/bin/env bash", BLOCKED_RUN_LENGTH))
        self.assert_allowed(write_tool("#!/usr/bin/env bash", GATE.MAX_FREE_BLOCK_LINES - 1))
        self.assert_blocked(write_tool("#!/usr/bin/env python3", BLOCKED_RUN_LENGTH))
        self.assert_allowed(write_tool("echo start", BLOCKED_RUN_LENGTH))
        body = "".join(f"# note {n}\n" for n in range(BLOCKED_RUN_LENGTH))
        text = f"#!/usr/bin/env bash\nif true; then\ncat <<'EOF'\n{body}EOF\n"
        self.assert_allowed(self.edit(self.source("bin/broken.sh", text), text, tool="Write"))


if __name__ == "__main__":
    unittest.main()
