#!/usr/bin/env python3
"""hillclimb_waste.py: print each mechanical waste moment of the transcripts of a hillclimb run, and save each as a
`mechanical` row of the run's moments file through `reader_moments`.

  hillclimb_waste.py <run> [--collapse-file PATH]...

A moment is a call repeated with the same result, a failed call and its retry, a poll, an oversized result, a file
read again after a compaction, or a report delivered more than once. Each `--collapse-file` (the live path of a toolkit
file, as the skill writes it) adds a `collapse` moment at the first call of each transcript that names it.
Moments the harness causes print in their own section. Each line gives the transcript, the rows and times (as the
pages print them) and the moment's own cost. The last line names the moments file and how many rows were new; a
moment already saved is not saved again.
Exit codes: 0 done (also with no moment), 1 the run or a transcript of it cannot be read, or the moments could not be
saved (named on stderr; the rest still prints), 2 a bad command line."""
import argparse
import pathlib
import sys
from typing import NamedTuple

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent.parent / "lib")]
import read_run_store
import reader_moments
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


def ordered(labelled):
    """The `(label, moment)` pairs, largest item first, then by first row."""
    return sorted(labelled, key=lambda pair: (-pair[1].item_chars, pair[1].rows[0]))


def section_lines(title, labelled):
    """The title and the lines of `(label, moment)` pairs in print order."""
    return [title, *[moment_line(label, moment) for label, moment in ordered(labelled)]]


class RunScan(NamedTuple):
    """The labelled `(label, moment)` pairs of a run, the counts of transcripts read and not opened, of lines and of
    shell steps not read, and the names of transcripts that cannot be read."""
    labelled: list
    read: int
    not_opened: int
    unread_lines: int
    unread_steps: int
    unreadable: list


def scan_run(run, collapse_files=()):
    """The RunScan of a run."""
    window = run_rendering.run_window(run)
    labelled = []
    read = not_opened = unread = unread_steps = 0
    unreadable = []
    for entry in run_rendering.transcript_entries(run):
        label = run_rendering.entry_label(entry)
        try:
            scan = transcript_waste.transcript_moments(pathlib.Path(entry["path"]), window, collapse_files)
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


def split_by_harness(scanned):
    """(the toolkit pairs, the harness pairs) of a RunScan."""
    toolkit = [pair for pair in scanned.labelled if not pair[1].harness]
    harness = [pair for pair in scanned.labelled if pair[1].harness]
    return toolkit, harness


def waste_report_lines(scanned):
    toolkit, harness = split_by_harness(scanned)
    lines = [*section_lines(TOOLKIT_SECTION, toolkit), *section_lines(HARNESS_SECTION, harness)]
    lines.append(f"moments: {len(scanned.labelled)} ({len(harness)} harness-caused)")
    lines.append(f"transcripts: {scanned.read} read, {scanned.not_opened} not opened: last written before the window")
    if scanned.unread_lines:
        lines.append(f"lines not read: {scanned.unread_lines}")
    if scanned.unread_steps:
        lines.append(f"shell steps not read: {scanned.unread_steps}")
    return lines


def mechanical_rows(scanned):
    """The mechanical row of each moment, in print order, with its escaped printed line."""
    toolkit, harness = split_by_harness(scanned)
    rows = []
    for label, moment in [*ordered(toolkit), *ordered(harness)]:
        line = transcript_pages.escape_text(moment_line(label, moment))
        rows.append(reader_moments.mechanical_row(moment.kind, moment.harness, line))
    return rows


def save_moments(run_id, scanned):
    """(the `moments file:` line, None), or (None, the problem text) when the moments could not be saved."""
    try:
        written, already_saved = reader_moments.save_mechanical(run_id, mechanical_rows(scanned))
    except (read_run_store.RunStoreError, OSError) as error:
        return None, transcript_pages.escape_text(str(error))
    moments_path = reader_moments.moments_file(run_id)
    return f"moments file: {moments_path} ({written} new, {already_saved} already saved)", None


def main(argv=None):
    parser = argparse.ArgumentParser(prog=SCRIPT, description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run")
    parser.add_argument("--collapse-file", action="append", default=[], dest="collapse_files")
    args = parser.parse_args(argv)
    try:
        run = read_run_store.load_run(args.run)
    except read_run_store.RunStoreError as error:
        error_text = transcript_pages.escape_text(str(error))
        print(f"{SCRIPT}: {error_text}", file=sys.stderr)
        return STOPPED
    scanned = scan_run(run, args.collapse_files)
    saved_line, save_problem = save_moments(args.run, scanned)
    report = "\n".join(waste_report_lines(scanned))
    print(transcript_pages.escape_text(report))
    if saved_line:
        print(saved_line)
    for problem in scanned.unreadable:
        print(f"{SCRIPT}: cannot read {transcript_pages.escape_text(problem)}", file=sys.stderr)
    if save_problem:
        print(f"{SCRIPT}: the moments were not saved: {save_problem}", file=sys.stderr)
    return STOPPED if scanned.unreadable or save_problem else DONE


if __name__ == "__main__":
    sys.exit(main())
