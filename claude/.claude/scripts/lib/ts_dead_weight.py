#!/usr/bin/env python3
"""ts_dead_weight.py: dead exports and single-caller forwarding wrappers a branch adds to TS/JS code.

Two checks over non-test TS/JS source files the branch adds or touches:
  - dead-export: an `export function|const|let|var|class|type|interface|enum <name>` with no reference in any other
    non-test TS/JS file. Skip declarations in files with index names, but count references from them.
  - single-caller-forwarder: an added function/arrow whose body is a single forwarding call and that has exactly one
    call site across non-test TS/JS files.

    ts_dead_weight.py [--repo DIR] [--base REF]    prints {"entries": [...]} as JSON; exit 1 when any entry is found,
                                                   0 when clean, 2 on error.
"""

import argparse
import json
import pathlib
import re
import sys
from typing import NamedTuple

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent)]
import change_added_ranges
import diff_ranges
import script_utils
import source_paths

DEAD_EXPORT = "dead-export"
FORWARDER = "single-caller-forwarder"
TS_JS_SUFFIXES = (*source_paths.SCRIPT_SUFFIXES, ".cjs", ".cts")
HEADING = "TS dead-weight check (dead exports and single-caller forwarders; judge each entry):"

EXPORT_DECL = re.compile(
    r"^\s*export\s+(?:async\s+)?(?:function\*?|const|let|var|class|type|interface|enum)\s+(?P<name>[A-Za-z_$][\w$]*)"
)
BLOCK_FORWARDER = re.compile(
    r"^[ \t]*(?:export\s+)?(?:async\s+)?function\s+(?P<name>[A-Za-z_$][\w$]*)\s*\([^)]*\)"
    r"(?:\s*:\s*[^{]+)?\s*\{\s*return\s+(?:await\s+)?[A-Za-z_$][\w$.]*\s*\([^;{}]*\)\s*;?\s*\}",
    re.MULTILINE,
)
ARROW_FORWARDER = re.compile(
    r"^[ \t]*(?:export\s+)?const\s+(?P<name>[A-Za-z_$][\w$]*)\s*=\s*(?:async\s+)?\([^)]*\)"
    r"(?:\s*:\s*[^=]+)?\s*=>\s*(?:\{\s*return\s+(?:await\s+)?[A-Za-z_$][\w$.]*\s*\([^;{}]*\)\s*;?\s*\}"
    r"|(?:await\s+)?[A-Za-z_$][\w$.]*\s*\([^;{}]*\)\s*;?)",
    re.MULTILINE,
)


class DeadWeightError(Exception):
    """Git failed or its diff did not parse."""


class Entry(NamedTuple):
    kind: str
    path: str
    line: int
    name: str
    detail: str


def _is_ts_source(path):
    return (
        path.lower().endswith(TS_JS_SUFFIXES)
        and not source_paths.is_test_path(path)
        and not source_paths.is_uncounted_path(path)
    )


def _read_ts_texts(repo, paths):
    texts = {}
    for relative in paths:
        if not _is_ts_source(relative):
            continue
        file_path = pathlib.Path(repo, relative)
        if file_path.is_file():
            texts[relative] = file_path.read_text(errors="replace")
    return texts


def _line_number(text, offset):
    return text.count("\n", 0, offset) + 1


def _dead_export_entries(texts, added):
    entries = []
    for path, text in sorted(texts.items()):
        ranges = added.get(path)
        if not ranges or source_paths.is_index_file(path):
            continue
        for line_no, line in enumerate(text.splitlines(), 1):
            if not diff_ranges.ranges_touch(ranges, line_no, line_no):
                continue
            match = EXPORT_DECL.match(line)
            if not match:
                continue
            name = match.group("name")
            word = re.compile(rf"(?<![\w$]){re.escape(name)}(?![\w$])")
            imported_elsewhere = any(
                word.search(other_text) for other_path, other_text in texts.items() if other_path != path
            )
            if not imported_elsewhere:
                entries.append(Entry(DEAD_EXPORT, path, line_no, name, "export has no importer outside test files"))
    return entries


def _ts_forwarder_entries(texts, added):
    entries = []
    for path, text in sorted(texts.items()):
        ranges = added.get(path)
        if not ranges:
            continue
        seen_at = set()
        for pattern in (BLOCK_FORWARDER, ARROW_FORWARDER):
            for match in pattern.finditer(text):
                start_line = _line_number(text, match.start())
                end_line = _line_number(text, match.end())
                if not diff_ranges.ranges_cover(ranges, start_line, end_line):
                    continue
                name = match.group("name")
                if (name, start_line) in seen_at:
                    continue
                seen_at.add((name, start_line))
                call_re = re.compile(rf"(?<![\w$]){re.escape(name)}\s*\(")
                word_re = re.compile(rf"(?<![\w$]){re.escape(name)}(?![\w$])")
                # Subtract the declaration match itself from references in the defining file.
                total_calls = 0
                total_words = 0
                for other_path, other_text in texts.items():
                    stripped = other_text[: match.start()] + other_text[match.end() :]
                    source = stripped if other_path == path else other_text
                    total_calls += len(call_re.findall(source))
                    total_words += len(word_re.findall(source))
                if total_calls == 1 and total_words == 1:
                    entries.append(
                        Entry(
                            FORWARDER,
                            path,
                            start_line,
                            name,
                            "forwarding wrapper with a single call site outside tests",
                        )
                    )
    return entries


def check(repo, base="HEAD"):
    """Return sorted Entry list for TS/JS dead exports and single-caller forwarders against `base`."""
    try:
        added = change_added_ranges.change_added_ranges(repo, base, text_only=True, relative=True, no_renames=True)
    except ValueError as error:
        raise DeadWeightError(f"diff of {repo} against {base} did not parse: {error}") from error
    if added is None:
        raise DeadWeightError(f"`git diff` or `git ls-files` failed in {repo}")
    try:
        listed = script_utils.repo_file_paths_or_raise(repo)
    except script_utils.GitCallError as error:
        raise DeadWeightError(str(error)) from error
    texts = _read_ts_texts(repo, listed)
    if not texts:
        return []
    entries = _dead_export_entries(texts, added) + _ts_forwarder_entries(texts, added)
    entries.sort(key=lambda entry: (entry.path, entry.line, entry.kind))
    return entries


def ts_dead_weight_lines(repo, base, paths=None):
    """Prompt lines for TS/JS dead-weight findings in `paths`; empty list when none are found."""
    try:
        entries = check(repo, base)
    except DeadWeightError as error:
        return [HEADING, f"The TS dead-weight check did not run: {error}"]
    if paths is not None:
        entries = [entry for entry in entries if entry.path in paths]
    if not entries:
        return []
    lines = [f"{entry.path}:{entry.line} {entry.kind} `{entry.name}`: {entry.detail}" for entry in entries]
    return [HEADING, *lines]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", default=".")
    parser.add_argument("--base", default="HEAD")
    args = parser.parse_args(argv)
    try:
        entries = check(args.repo, args.base)
    except DeadWeightError as error:
        print(f"ts_dead_weight: {error}", file=sys.stderr)
        return 2
    print(json.dumps({"entries": [entry._asdict() for entry in entries]}, indent=2))
    return 1 if entries else 0


if __name__ == "__main__":
    sys.exit(main())
