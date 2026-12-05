#!/usr/bin/env python3
"""plan_edit.py: make one-line Phase Status tick or Plan Deviations edits without dispatching a coder agent.

Usage:
  plan_edit.py tick-phase <plan> <phase>
  plan_edit.py add-deviation <plan> --line <text>

Exit 0 on success, 2 on bad arguments, missing plan/phase, already-ticked phase, or multi-line deviation text.
"""
import argparse
import pathlib
import re
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent.parent / "lib")]
import plan_format
import script_utils

HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
OPEN_BOX_RE = re.compile(r"^(\s*-\s+)\[ \](\s+)")


class PlanEditError(Exception):
    """Refusal on an invalid or unsupported plan edit."""


def tick_phase(plan_path, phase_id):
    """Change `- [ ] Phase <phase_id>: ...` to `- [x] Phase <phase_id>: ...` under `## Phase Status`."""
    path = pathlib.Path(plan_path)
    if not path.is_file():
        raise PlanEditError(f"{plan_path}: file does not exist")
    text = path.read_text()
    lines = text.splitlines(keepends=True)
    parsed = plan_format.parse_plan([line.rstrip("\r\n") for line in lines])
    target = next((entry for entry in parsed["entries"] if str(entry["number"]) == str(phase_id)), None)
    if target is None:
        raise PlanEditError(f"{plan_path}: Phase {phase_id} not found under ## Phase Status")
    if not target["open"]:
        state = "done" if target["done"] else "moved"
        raise PlanEditError(f"{plan_path}:{target['line'] + 1}: Phase {phase_id} is already {state}")

    index = target["line"]
    old_line = lines[index]
    new_line, count = OPEN_BOX_RE.subn(r"\1[x]\2", old_line, count=1)
    if count != 1:
        raise PlanEditError(f"{plan_path}:{index + 1}: line is not an open `- [ ]` checkbox")
    lines[index] = new_line
    script_utils.write_text_atomically(path, "".join(lines))
    return f"ticked Phase {phase_id} in {path}:{index + 1}"


def add_deviation(plan_path, line_text):
    """Append one `- <line_text>` bullet under `## Plan Deviations` (creating the section at EOF if absent)."""
    path = pathlib.Path(plan_path)
    if not path.is_file():
        raise PlanEditError(f"{plan_path}: file does not exist")
    cleaned = line_text.strip()
    if not cleaned or "\n" in cleaned or "\r" in cleaned:
        raise PlanEditError("--line must be a single non-empty line")
    bullet = cleaned if cleaned.startswith("- ") else f"- {cleaned}"

    text = path.read_text()
    lines = text.splitlines(keepends=True)
    section_start = None
    section_level = 2
    for idx, raw in enumerate(lines):
        match = HEADING_RE.match(raw)
        if match and match.group(2).strip() == "Plan Deviations":
            section_start = idx
            section_level = len(match.group(1))
            break

    if section_start is None:
        sep = "" if (not text or text.endswith("\n\n")) else ("\n" if text.endswith("\n") else "\n\n")
        updated = f"{text}{sep}## Plan Deviations\n\n{bullet}\n"
        script_utils.write_text_atomically(path, updated)
        return f"added Plan Deviations section and entry to {path}"

    insert_at = len(lines)
    for idx in range(section_start + 1, len(lines)):
        match = HEADING_RE.match(lines[idx])
        if match and len(match.group(1)) <= section_level:
            insert_at = idx
            break
    while insert_at > section_start + 1 and not lines[insert_at - 1].strip():
        insert_at -= 1
    if insert_at > 0 and not lines[insert_at - 1].endswith("\n"):
        lines[insert_at - 1] += "\n"
    lines.insert(insert_at, f"{bullet}\n")
    script_utils.write_text_atomically(path, "".join(lines))
    return f"added deviation to {path}:{insert_at + 1}"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    verbs = parser.add_subparsers(dest="verb", required=True)

    tick = verbs.add_parser("tick-phase", help="tick one open phase under ## Phase Status")
    tick.add_argument("plan")
    tick.add_argument("phase")

    dev = verbs.add_parser("add-deviation", help="append one bullet under ## Plan Deviations")
    dev.add_argument("plan")
    dev.add_argument("--line", required=True, help="single-line deviation text")

    args = parser.parse_args(argv)
    try:
        if args.verb == "tick-phase":
            print(tick_phase(args.plan, args.phase))
        else:
            print(add_deviation(args.plan, args.line))
    except PlanEditError as error:
        print(f"plan_edit: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
