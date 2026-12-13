#!/usr/bin/env python3
"""capture_packets.py: refresh tests/scripts/fixtures/packets from coder hand-back reports a real producer wrote.

Usage: capture_packets.py tree <bench run tree>          coder hand-back reports in the tree's transcripts

Categories claim in alphabetical order; each keeps the shortest packet that fits it and that no earlier category took.
A capture is kept as the producer wrote it, apart from one scrub: a home directory path becomes HOME_PLACEHOLDER.
A packet that names a credential word, or holds a token-like string or an email address, is dropped. The script writes
only under the fixtures folder and prints each file it wrote."""

import pathlib
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1] / folder) for folder in ("lib", "code")]
import coder_report
import redact_text
import script_utils

FIXTURES_DIR = pathlib.Path(__file__).resolve().parents[4] / "tests" / "scripts" / "fixtures" / "packets"


def tree_messages(tree):
    """Every SubagentHandback message, and every task notification's hand-back report, in the transcripts under a run
    tree."""
    for transcript in sorted(pathlib.Path(tree).rglob("*.jsonl")):
        for row in script_utils.read_jsonl(transcript):
            report = row.get("handback_report")
            if isinstance(report, dict) and isinstance(report.get("text"), str):
                yield report["text"]

            message = row.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            if not isinstance(content, list):
                continue

            for block in content:
                tool_input = block.get("input") if isinstance(block, dict) else None
                if (
                    isinstance(tool_input, dict)
                    and block.get("name") == "SubagentHandback"
                    and isinstance(tool_input.get("message"), str)
                ):
                    yield tool_input["message"]


def coder_categories(message):
    """The categories a coder report falls in, each decided by the reader that owns the line; a report with none of
    them is no coder report."""
    found = {
        "coder-why": bool(coder_report.why_by_file(message)),
        "coder-plan-impact": coder_report.has_plan_impact_block(message),
        "coder-open-questions": bool(coder_report.open_questions(message)),
        "coder-eng-spec": coder_report.recommends_eng_spec(message),
        "coder-behavior": bool(coder_report.behavior_lines(message)),
    }
    return [name for name, present in found.items() if present]


def shortest_per_category(messages, categories_of):
    """{category: shortest clean message}, a message used for one category only.
    Categories claim in alphabetical order, so a message that two categories share goes to the first alphabetically."""
    candidates = {}
    for message in messages:
        if redact_text.has_secret(message):
            continue
        for category in categories_of(message):
            candidates.setdefault(category, []).append(message)

    chosen, used = {}, set()
    for category in sorted(candidates):
        for message in sorted(candidates[category], key=len):
            if message not in used:
                chosen[category] = message
                used.add(message)
                break
    return chosen


def write_captures(chosen, out_dir):
    """Write each chosen message, scrubbed, as <category>.txt under out_dir; the files written, in name order."""
    out_dir = pathlib.Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    written = []

    for category, message in sorted(chosen.items()):
        target = out_dir / f"{category}.txt"
        script_utils.write_text_atomically(target, redact_text.scrub(message))
        written.append(target)
    return written


def capture(kind, source, out_dir):
    if kind != "tree":
        raise ValueError(f"unsupported capture kind: {kind}")
    chosen = shortest_per_category(tree_messages(source), coder_categories)
    return write_captures(chosen, out_dir)


def main(argv):
    kind = argv[1] if len(argv) > 1 else ""
    if kind != "tree" or len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2

    source = argv[2]
    written = capture(kind, source, FIXTURES_DIR)

    for target in written:
        print(f"wrote {target}")
    if not written:
        print(f"{source}: no packet fit a category", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
