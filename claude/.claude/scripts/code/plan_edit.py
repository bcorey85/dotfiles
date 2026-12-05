#!/usr/bin/env python3
"""Make one-line plan edits without dispatching a coder agent: append one `## Plan Deviations` line or tick one
`## Phase Status` line, and refuse any other edit.

    python3 ~/.claude/scripts/code/plan_edit.py deviation <plan> "<line>"
    python3 ~/.claude/scripts/code/plan_edit.py tick <plan> <phase>
"""

import argparse
import pathlib
import re
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent.parent / "lib")]
import plan_format

HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


def _edit_deviation(plan_path, raw_line):
    if "\n" in raw_line or "\r" in raw_line:
        raise ValueError("deviation must be a single line with no newline characters")
    cleaned = raw_line.strip()
    if not cleaned:
        raise ValueError("deviation line must not be empty")
    entry_line = cleaned if cleaned.startswith(("- ", "* ")) else f"- {cleaned}"
    resolved = plan_format.plan_file_of(plan_path)
    plan_format.append_deviation(resolved, [entry_line])
    print(f"plan_edit: added deviation to {resolved}")


def _find_phase_status_line(lines, phase_id):
    in_status = False
    matches = []
    for index, line in enumerate(lines):
        heading = HEADING_RE.match(line)
        if heading:
            in_status = heading.group(2).strip() == "Phase Status"
            continue
        if not in_status:
            continue
        parsed = plan_format.PHASE_STATUS_LINE.match(line)
        if parsed and parsed.group(2) == phase_id:
            matches.append((index, parsed.group(1)))
    return matches


def _edit_tick(plan_path, phase_id):
    resolved = plan_format.plan_file_of(plan_path)
    text = resolved.read_text()
    lines = text.splitlines(keepends=True)
    matches = _find_phase_status_line(lines, phase_id)
    if not matches:
        raise ValueError(f"Phase {phase_id} not found under `## Phase Status` in {resolved}")
    if len(matches) > 1:
        raise ValueError(f"Phase {phase_id} appears {len(matches)} times under `## Phase Status` in {resolved}")
    line_index, mark = matches[0]
    if mark != " ":
        raise ValueError(f"Phase {phase_id} in {resolved} is already marked [{mark}], not [ ]")
    lines[line_index] = lines[line_index].replace("[ ]", "[x]", 1)
    resolved.write_text("".join(lines))
    print(f"plan_edit: ticked Phase {phase_id} in {resolved}")


def _plan_edit_parser():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="verb", required=True)

    dev = sub.add_parser("deviation", help="append one line under `## Plan Deviations`")
    dev.add_argument("plan", help="path to the plan file or task folder")
    dev.add_argument("line", help="single-line deviation text")

    tick = sub.add_parser("tick", help="tick one `- [ ] Phase <id>:` line under `## Phase Status`")
    tick.add_argument("plan", help="path to the plan file or task folder")
    tick.add_argument("phase", help="phase id (e.g. 1, 2, 5b)")
    return parser


def main(argv=None):
    args = _plan_edit_parser().parse_args(argv)
    try:
        if args.verb == "deviation":
            _edit_deviation(args.plan, args.line)
        elif args.verb == "tick":
            _edit_tick(args.plan, args.phase)
    except (plan_format.PlanFormatError, ValueError, OSError) as error:
        print(f"plan_edit: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
