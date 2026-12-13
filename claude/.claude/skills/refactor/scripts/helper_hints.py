#!/usr/bin/env python3
"""Opt-in, advisory PreToolUse reader. No registration, cache, or writes to the checkout.

    python3 helper_hints.py --tools /repo/tools --library /repo/shared < event.json

Read one Write or Edit. Compare new public module functions with the current library, never with tests or
other functions being written. Python uses the public naming convention; TS uses directly exported named
functions and function-valued variables. A similar TS body can also match by the members it uses, even
when the helper names differ. A hint is a search result, not evidence of equivalent behavior.
"""

import argparse
import ast
import json
import math
import os
import re
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts" / "lib"))
import hook_input
import script_utils
import sequence_similarity
import shape_clones
import source_paths
import tree_sitter_xml

MAX_BYTES = 512 * 1024
MAX_LIBRARY_BYTES = 4 * 1024 * 1024
MAX_FILES = 300
WORDS = re.compile(r"[A-Z]+(?=[A-Z][a-z]|\b)|[A-Z]?[a-z]+|[A-Z]+")


class Helper(NamedTuple):
    name: str
    line: int
    words: frozenset
    body: Counter
    references: frozenset
    members: frozenset
    tokens: tuple


def helper(name, line, parameters, doc, tokens, references, members=frozenset()):
    first = next((s.strip(" /*\t") for s in doc.splitlines() if s.strip(" /*\t")), "")
    words = frozenset(w.lower() for w in WORDS.findall(f"{name} {parameters} {first}") if len(w) > 2)
    return Helper(
        name,
        line,
        words,
        sequence_similarity.ngram_counts(tokens, shape_clones.NGRAM_SIZE),
        references,
        members,
        tokens,
    )


def python_helpers(text):
    for node in ast.parse(text).body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or node.name.startswith("_"):
            continue
        if node.name == "main":
            continue
        references = frozenset(
            n.id if isinstance(n, ast.Name) else n.attr
            for n in ast.walk(node)
            if isinstance(n, (ast.Name, ast.Attribute))
        )
        params = " ".join(arg.arg for arg in ast.walk(node.args) if isinstance(arg, ast.arg))
        yield helper(
            node.name,
            node.lineno,
            params,
            ast.get_docstring(node) or "",
            shape_clones.python_body_tokens(node),
            references,
        )


def exported_functions(statement):
    declaration = tree_sitter_xml.field_child(statement, "declaration")
    if declaration is None:
        return
    if declaration.tag in shape_clones.TS_FUNCTION_TAGS:
        yield declaration, statement
    for variable in declaration.findall("variable_declarator"):
        value = tree_sitter_xml.field_child(variable, "value")
        if value is not None and value.tag in shape_clones.TS_FUNCTION_TAGS:
            yield value, variable


def ts_members(node):
    """Distinguish reading a value from calling a method of the same name."""
    body = tree_sitter_xml.field_child(node, "body")
    if body is None:
        return
    for member in body.iter("member_expression"):
        prop = tree_sitter_xml.field_child(member, "property")
        if prop is not None and prop.text:
            yield prop.text, member.get("field") == "function"


def typescript_helpers(source, text):
    lines = text.encode().split(b"\n")
    doc = ""
    for statement in source.findall("program/*"):
        if statement.tag == "export_statement":
            for node, parent in exported_functions(statement):
                binding = parent if parent.tag == "variable_declarator" else node
                name = shape_clones.ts_function_name(binding, None)
                if name and name.replace("$", "_").isidentifier():
                    references = frozenset(
                        n.text
                        for n in node.iter()
                        if n.tag in ("identifier", "property_identifier") and n.get("field") != "name"
                    )
                    signature = shape_clones.ts_signature(name, node, lines)
                    yield helper(
                        name,
                        int(node.get("srow")) + 1,
                        signature,
                        doc,
                        shape_clones.ts_body_tokens(node),
                        references,
                        frozenset(ts_members(node)),
                    )
        doc = statement.text or "" if statement.tag == "comment" else ""


def read_helpers(files, suffix):
    if suffix == ".py":
        return {key: list(python_helpers(text)) for key, text in files.items()}
    language = "tsx" if suffix == ".tsx" else "typescript"
    command = tree_sitter_xml.tree_sitter_command()
    grammar = tree_sitter_xml.parser_dir() / f"{language}.so"
    if not command or not grammar.is_file():
        raise ValueError(f"missing tree-sitter CLI or {language} grammar")
    with tempfile.TemporaryDirectory() as folder:
        keys = {}
        for i, (key, text) in enumerate(files.items()):
            path = Path(folder) / f"{i}{suffix}"
            script_utils.write_text_atomically(path, text)
            keys[str(path)] = key
        root, note = tree_sitter_xml.run_tree_sitter(command, grammar, language, list(keys))
        if root is None:
            raise ValueError(note)
        result = {}
        for source in root:
            key = keys[source.get("name")]
            if source.find(".//ERROR") is not None:
                raise ValueError(f"could not parse {key}")
            result[key] = list(typescript_helpers(source, files[key]))
        return result


def ranked_matches(added, catalog):
    frequency = Counter(word for _, item in catalog for word in item.words)
    total = len(catalog)
    member_counts = Counter(member for _, item in catalog for member in item.members)

    def weight(words):
        return sum(1 + math.log((total + 1) / (1 + frequency[word])) for word in sorted(words))

    for new in added:
        operators = shape_clones.calculation_operators(new.tokens)
        matches = []
        distinctive = {m for m in new.members if member_counts[m] <= max(1, total // 10)}
        for path, other in catalog:
            if other.name in new.references:
                continue
            shared = new.words & other.words
            same_shape = sum(new.body.values()) >= 32 and new.body == other.body
            overlap = distinctive & other.members
            shared_members = len(overlap) * 2 >= max(len(new.members), len(other.members)) and {
                called for _, called in overlap
            } == {True, False}
            near = (
                operators
                and abs(len(new.tokens) - len(other.tokens)) <= shape_clones.MAX_CALCULATION_EDITS
                and shape_clones.calculation_distance(
                    new.tokens, other.tokens, operators, shape_clones.calculation_operators(other.tokens)
                )
                is not None
            )
            if not same_shape and len(shared) < 3 and not shared_members and not near:
                continue
            lexical = weight(shared) / weight(new.words | other.words) if shared else 0
            body = sequence_similarity.multiset_similarity(new.body, other.body)
            text_match = len(shared) >= 3 and (lexical >= 0.5 or (lexical >= 0.35 and body >= 0.9))
            if same_shape or near or text_match or (shared_members and body >= 0.75):
                matches.append((-(lexical + body), path, other.line, other.name))
        for _, path, line, name in sorted(matches)[: shape_clones.MAX_NEIGHBOURS]:
            yield f"{new.name}: {json.dumps(path)}:{line} {name}"


def library_files(root, target):
    suffixes = (".py",) if target.suffix == ".py" else (".ts", ".tsx")
    files = {}
    size = 0
    for directory, folders, names in os.walk(root):
        folders[:] = [f for f in folders if not f.startswith(".") and f not in ("node_modules", "dist", "vendor")]
        for name in sorted(names):
            path = Path(directory, name)
            relative = path.relative_to(root).as_posix()
            if path.suffix not in suffixes or path == target or not source_paths.is_counted_source(relative):
                continue
            if path.is_symlink() or not path.is_file() or name.endswith(".d.ts"):
                continue
            size += path.stat().st_size
            if len(files) >= MAX_FILES or size > MAX_LIBRARY_BYTES:
                raise ValueError("library too large; choose a narrower --library")
            files[relative] = path.read_text(encoding="utf-8")
    return files


def proposed_text(tool, data, before):
    if tool == "Write":
        return data["content"]
    old = data["old_string"]
    if not old or old not in before or (not data.get("replace_all") and before.count(old) != 1):
        raise ValueError("Edit does not identify the current text")
    if len(data["new_string"]) * before.count(old) > MAX_BYTES:
        raise ValueError("replacement too large")
    return before.replace(old, data["new_string"])


def hints(event, tools, library):
    tool = event.get("tool_name")
    if event.get("hook_event_name") != "PreToolUse" or tool not in ("Write", "Edit"):
        return []
    data = hook_input.tool_input_of(event)
    target = (Path(event.get("cwd", ".")) / hook_input.edited_file_path(data)).resolve()
    if target.suffix not in (".py", ".ts", ".tsx") or not target.is_relative_to(tools):
        return []
    if not source_paths.is_counted_source(target.relative_to(tools).as_posix()):
        return []
    if target.exists() and (not target.is_file() or target.stat().st_size > MAX_BYTES):
        raise ValueError("expected a small regular file")
    before = target.read_text(encoding="utf-8") if target.exists() else ""
    after = proposed_text(tool, data, before)
    if max(len(before.encode()), len(after.encode())) > MAX_BYTES:
        raise ValueError("target too large")
    pair = read_helpers({"before": before, "after": after}, target.suffix)
    existing = {item.name for item in pair["before"]}
    added = [item for item in pair["after"] if item.name not in existing]
    if not added:
        return []
    files = library_files(library, target)
    library_index = {}
    for suffix in sorted({Path(path).suffix for path in files}):
        group = {path: text for path, text in files.items() if path.endswith(suffix)}
        library_index.update(read_helpers(group, suffix))
    catalog = [(path, item) for path, items in library_index.items() for item in items]
    return list(ranked_matches(added[: shape_clones.MAX_CATALOG_FUNCTIONS], catalog))[: shape_clones.MAX_NEIGHBOURS]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tools", type=Path, required=True)
    parser.add_argument("--library", type=Path, required=True)
    args = parser.parse_args()
    try:
        library = args.library.resolve(strict=True)
        matches = hints(json.load(sys.stdin), args.tools.resolve(strict=True), library)
        if matches:
            hook_input.emit_added_context(
                "PreToolUse",
                f"Possible helpers under {json.dumps(str(library))}. "
                "Compare boundaries, defaults and guards before reuse:\n" + "\n".join(matches),
            )
    except Exception as error:
        # Advisory only: an incomplete edit or unavailable index must never block the write.
        hook_input.emit_stderr(f"helper_hints: {error}\n")


if __name__ == "__main__":
    main()
