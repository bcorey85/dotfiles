#!/usr/bin/env python3
"""hillclimb_waste.py: print each mechanical waste moment of the transcripts of a hillclimb run.

  hillclimb_waste.py <run>

A moment is a call repeated with the same result, a failed call and its retry, a poll, an oversized result, a file
read again after a compaction, or a report delivered more than once. Moments the harness causes print in their own
section. Each line gives the transcript, the rows and times (as the pages print them) and the moment's own cost.
Writes no file. Exit codes: 0 done (also with no moment), 1 the run or a transcript of it cannot be read (named on
stderr; the rest still prints), 2 a bad command line."""
import argparse
import pathlib
import sys
from typing import NamedTuple

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent.parent / "lib")]
import read_run_store
import run_rendering
import script_utils
import transcript_pages
import transcript_waste

SCRIPT = "hillclimb_waste.py"
DONE = 0
STOPPED = 1
TARGET_CHARS = 120
TOOLKIT_SECTION = "Toolkit and model"
HARNESS_SECTION = "Harness"
CHARS_PER_TOKEN = 4


def moment_line(label, moment):
    """The printed line of one moment."""
    rows = f"#{moment.rows[0]},#{moment.rows[-1]}"
    escaped_target = transcript_pages.escape_text(moment.target)
    target = script_utils.one_line(escaped_target, TARGET_CHARS)
    what = f"{moment.tool}: {target}" if moment.tool else target
    if moment.request_usage is None:
        request = "request: not read"
    else:
        request = f"request {sum(moment.request_usage.values())} input tokens (usage)"
    item = f"item ~{moment.item_chars // CHARS_PER_TOKEN} tokens (chars/4)"
    detail = " ".join(moment.detail.split())
    return (f"{moment.kind} | {label} | {rows} {moment.first_time}..{moment.last_time} | {what} | {detail} | "
            f"{item}, {request}")


def section_lines(title, labelled):
    """The title and the lines of `(label, moment)` pairs, largest item first, then by first row."""
    ordered = sorted(labelled, key=lambda pair: (-pair[1].item_chars, pair[1].rows[0]))
    return [title, *[moment_line(label, moment) for label, moment in ordered]]


class RunScan(NamedTuple):
    """The labelled `(label, moment)` pairs of a run, the counts of transcripts read and not opened, of lines and of
    shell steps not read, and the names of transcripts that cannot be read."""
    labelled: list
    read: int
    not_opened: int
    unread_lines: int
    unread_steps: int
    unreadable: list


def scan_run(run):
    """The RunScan of a run."""
    window = run_rendering.run_window(run)
    labelled = []
    read = not_opened = unread = unread_steps = 0
    unreadable = []
    for entry in run_rendering.transcript_entries(run):
        label = run_rendering.entry_label(entry)
        try:
            scan = transcript_waste.transcript_moments(pathlib.Path(entry["path"]), window)
        except OSError as error:
            unreadable.append(f"{label}: {error}")
            continue
        unread += scan.unread_lines
        unread_steps += scan.unread_steps
        if scan.opened:
            read += 1
        else:
            not_opened += 1
        labelled.extend((label, moment) for moment in scan.moments)
    return RunScan(labelled, read, not_opened, unread, unread_steps, unreadable)


def waste_report_lines(scanned):
    toolkit = [pair for pair in scanned.labelled if not pair[1].harness]
    harness = [pair for pair in scanned.labelled if pair[1].harness]
    lines = [*section_lines(TOOLKIT_SECTION, toolkit), *section_lines(HARNESS_SECTION, harness)]
    lines.append(f"moments: {len(scanned.labelled)} ({len(harness)} harness-caused)")
    lines.append(f"transcripts: {scanned.read} read, {scanned.not_opened} not opened: last written before the window")
    if scanned.unread_lines:
        lines.append(f"lines not read: {scanned.unread_lines}")
    if scanned.unread_steps:
        lines.append(f"shell steps not read: {scanned.unread_steps}")
    return lines


def main(argv=None):
    parser = argparse.ArgumentParser(prog=SCRIPT, description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run")
    args = parser.parse_args(argv)
    try:
        run = read_run_store.load_run(args.run)
    except read_run_store.RunStoreError as error:
        error_text = transcript_pages.escape_text(str(error))
        print(f"{SCRIPT}: {error_text}", file=sys.stderr)
        return STOPPED
    scanned = scan_run(run)
    report = "\n".join(waste_report_lines(scanned))
    print(transcript_pages.escape_text(report))
    for problem in scanned.unreadable:
        print(f"{SCRIPT}: cannot read {transcript_pages.escape_text(problem)}", file=sys.stderr)
    return STOPPED if scanned.unreadable else DONE


if __name__ == "__main__":
    sys.exit(main())
