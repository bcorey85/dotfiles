#!/usr/bin/env python3
"""hillclimb_reads.py: list every transcript of a hillclimb run that has a page or is gone, and count the rest,
print each in pages (image data and the rows counted as `left out` aside, no text is cut), record what was printed
and quoted, and refuse a run with an unread transcript.

  hillclimb_reads.py list [<session id>...] [--since TS] [--until TS]    start a run (no id: this session and its lanes)
  hillclimb_reads.py list --run <id>                                   reprint a run, adding what appeared since
  hillclimb_reads.py next <run> <group> [--quote TEXT]                 first unread page of a group (--quote -: stdin)
  hillclimb_reads.py show <run> <transcript> <page>                      one page; <run> <ref> [<part>]: a repeat
  hillclimb_reads.py quote <run> <transcript> <page> --quote TEXT        quote a page that `show` printed
  hillclimb_reads.py moments <run> <group> [--done]                      save the moment lines on stdin (JSON, one each)
  hillclimb_reads.py check <run>                                         exit 0 only when every page was read and
                                                                         each group has a moments list
  hillclimb_reads.py steering <run>                                      save one answer per marked steering file
                                                                         (JSON lines on stdin); exit 1 until all

Nothing marks a page read except a print that reached stdout and a quote that is on that page. A Bash call prints one
page: a second page in one call is a stop. Exit codes: 0 done, 1 a stop, 2 a bad command line. State is under
`$XDG_STATE_HOME/hillclimb-reads/<run id>/`: `run.json` and `reads.jsonl` hold no transcript text, `moments.jsonl`
holds quotes, `steering.json` and `steering-answers.json` (`steering_answers`) hold file paths and line numbers, and
no transcript text."""
import argparse
import collections
import datetime
import os
import pathlib
import re
import sys
from typing import NamedTuple

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent.parent / "lib")]
import agy_transcripts
import bash_call
import iso_time
import lane_sessions
import page_groups
import page_print
import process_group
import read_run_store
import reader_compaction
import reader_moments
import run_rendering
import run_transcripts
import script_utils
import session_registry
import steering_answers
import steering_files
import transcript_pages
from transcript_time import epoch_of_timestamp

HELP_NOTE = "A printed and quoted page shows that the text reached a reader, not that it was understood."
SESSION_ENV = "CLAUDE_CODE_SESSION_ID"
SESSION_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]+")
SCRIPT = page_print.SCRIPT
DONE = 0
STOPPED = 1
# Measured per-page Sonnet reader tokens from run 11da15ff8f47 (993 pages, 146 readers:
# 11,115,168 fresh / 87,281,686 cache read / 580,252 output = 98,977,106 total).
READER_FRESH_PER_PAGE = 11_194
READER_CACHE_READ_PER_PAGE = 87_897
READER_OUTPUT_PER_PAGE = 584
MAIN_TURNS_PER_READER = 2


class StopError(Exception):
    """A loud stop: the message is printed on stderr and the exit code is 1."""


class CallAlreadyPrintedError(StopError):
    """A second page print in one Bash call."""


class UsageError(Exception):
    """A bad command line that argparse could not see: reported through parser.error, exit code 2."""


# ---- discovery and run state ------------------------------------------------------------------------------------

def parse_bound(text, flag):
    """The epoch seconds of a `--since` or `--until` text. A text with no offset is a stop."""
    try:
        moment = iso_time.parse_zoned_iso_timestamp(text)
    except ValueError as error:
        raise StopError(f"{flag} {text!r}: {error}; give a time with an offset, such as 2026-11-29T10:00:00Z") from None
    return moment.timestamp()


def item_id_of(transcript_file):
    """The item id of a transcript: `transcript:` and its path below the projects or agy brain folder. The prefix keeps
    an id from starting with `-`, so a command line reads it as a positional word."""
    path = pathlib.Path(transcript_file)
    projects = session_registry.projects_dir()
    if path.is_relative_to(projects):
        relative = path.relative_to(projects).as_posix()
        return f"{run_rendering.TRANSCRIPT}:{relative}"
    brain = agy_transcripts.brain_dir()
    if path.is_relative_to(brain):
        relative = path.relative_to(brain).as_posix()
        return f"{run_rendering.TRANSCRIPT}:agy/{relative}"
    relative = path.relative_to(projects).as_posix()
    return f"{run_rendering.TRANSCRIPT}:{relative}"


def transcript_entry(transcript):
    """The run.json entry of a transcript file."""
    return {"item": item_id_of(transcript.path), "kind": run_rendering.TRANSCRIPT, "path": str(transcript.path),
            "session": transcript.session_id, "agent_type": transcript_pages.escape_text(transcript.agent_type),
            "top_level": transcript.top_level}


def resolve_sessions(scope, heads, until_epoch, since_epoch):
    """(session ids, notes) of a scope: the explicit ids, or the current session and the lane sessions it started
    before `until_epoch` (None: any time). A file last written before `since_epoch` is old to the lane search."""
    if scope["explicit"]:
        return list(scope["explicit"]), []
    current = scope["current"]
    try:
        scan = lane_sessions.lane_sessions(current, heads, until_epoch, since_epoch)
    except lane_sessions.LaneBranchError as error:
        raise StopError(str(error)) from None
    notes = list(scan.notes)
    notes.extend(f"lane branch {branch}: no session found" for branch in scan.branches_without_session)
    return [current, *scan.sessions], notes


def start_scope(session_ids):
    """The scope of a new run: the ids given, or the session in CLAUDE_CODE_SESSION_ID. An id that holds anything but
    letters, digits, `-` or `_` is a stop: it would be read as a glob."""
    for session_id in session_ids:
        if not SESSION_ID_PATTERN.fullmatch(session_id):
            raise StopError(f"{session_id!r} is not a session id (letters, digits, `-` and `_` only)")
    if session_ids:
        return {"explicit": list(dict.fromkeys(session_ids)), "current": os.environ.get(SESSION_ENV)}
    current = os.environ.get(SESSION_ENV)
    if not current:
        raise StopError(f"no session id given and {SESSION_ENV} is not set; give the session ids")
    return {"explicit": [], "current": current}


def discover(run):
    """(RunFiles, notes) of the run's scope as the disk holds it now."""
    heads = run_transcripts.HeadCache()
    sessions, notes = resolve_sessions(run["scope"], heads, run["until_epoch"], run["since_epoch"])
    files = run_transcripts.collect_run_files(sessions, heads, run["since_epoch"])
    return files, notes


def new_transcript_entries(run, files):
    """The run.json entries of the transcripts of `files` that the run does not hold yet."""
    known = {entry["item"] for entry in run["items"]}
    return [transcript_entry(transcript) for transcript in files.transcripts
            if item_id_of(transcript.path) not in known]


def add_discovered(run, files):
    """Add the transcripts of `files` that the run does not hold yet to the run's items, and take its stored files and
    bench count."""
    run["items"].extend(new_transcript_entries(run, files))
    apply_file_facts(run, files)


def apply_file_facts(run, files):
    """Set the run's stored files, bench count and other files from `files`."""
    run["stored_files"] = [{"session": stored.session_id, "project": stored.project, "name": stored.name,
                            "path": str(stored.path)} for stored in files.stored
                           if not run_transcripts.written_before(stored.path, run["since_epoch"])]
    run["bench"] = {"count": files.bench_count, "bytes": files.bench_bytes}
    run["other_files"] = [[str(path), size] for path, size in files.other_files]


# ---- printing ---------------------------------------------------------------------------------------------------

def emit(text):
    """Write and flush text to stdout, control characters and lone surrogates escaped. False when stdout is closed or
    cannot be written; nothing is recorded then."""
    text = transcript_pages.escape_text(text)
    stream = sys.stdout
    if stream is None:
        return False
    try:
        stream.write(text)
        stream.flush()
    except (OSError, ValueError):
        silence_stdout()
        return False
    return True


def emit_result(text):
    """Print the result of a verb. DONE when it reached stdout; else a line on stderr and STOPPED."""
    if emit(text):
        return DONE
    print("stdout could not be written; the result is not shown", file=sys.stderr)
    return STOPPED


def silence_stdout():
    """Point stdout at the null device so the interpreter's own flush at exit cannot fail again."""
    try:
        null_descriptor = os.open(os.devnull, os.O_WRONLY)
        os.dup2(null_descriptor, sys.stdout.fileno())
    except (OSError, ValueError, AttributeError):
        return


def require_unprinted_call(run_id, item):
    """The BashCall a print of `item` runs in, for a page print of a session that has an id; None for a `ref:` print
    or a call whose identity cannot be read. Raises CallAlreadyPrintedError when a page of this run printed in it."""
    if not os.environ.get(SESSION_ENV) or item.startswith(read_run_store.REF_PREFIX):
        return None
    try:
        call = bash_call.current_call()
    except process_group.ProcessQueryError as error:
        # Fail open on purpose: a reader that cannot be identified must still read, and the print is recorded with
        # no call.
        print(f"{SCRIPT}: the Bash call could not be identified ({error}); the one-page rule is not checked",
              file=sys.stderr)
        return None
    rows = read_run_store.read_log_rows(run_id)
    if read_run_store.printed_in_call(rows, call):
        raise CallAlreadyPrintedError("this Bash call already printed a page; run the next one in a new Bash call")
    return call


def print_and_record(run_id, entry, rendering, index, footer, group_first_page=1):
    """Print a page and, only after the flush worked, record the print. Returns the exit code."""
    print_id = read_run_store.new_print_id()
    text = page_print.page_text(run_id, entry, rendering, index, footer, print_id, group_first_page)
    call = require_unprinted_call(run_id, entry["item"])
    if not emit(text):
        print("stdout could not be written; the print is not recorded", file=sys.stderr)
        return STOPPED
    body = rendering.bodies()[index]
    session = os.environ.get(SESSION_ENV) or None
    read_run_store.record_print(run_id, entry["item"], index + 1, body, print_id, session, call)
    return DONE


def count_lines(run, summaries):
    """The two count lines of `list`: the items with no row in the window, and the files that are not transcripts.
    A line is left out when its count is 0."""
    lines = []
    empty = [summary for summary in summaries.values() if summary is not None and not summary.page_chars]
    if empty:
        unopened = sum(1 for summary in empty if not summary.opened)
        lines.append(f"items with no row in the window: {len(empty)} ({unopened} not opened: last written before it)")
    if run["other_files"]:
        total = sum(size for _name, size in run["other_files"])
        lines.append(f"files that are not transcripts: {len(run['other_files'])}, {total} bytes")
    return lines


def projected_cost_line(groups):
    """Projected readers, pages and tokens for `list`, from the per-page rates of run 11da15ff8f47."""
    readers = len(groups)
    pages = sum(last - first + 1 for ranges in groups.values() for _item, first, last in ranges)
    fresh = pages * READER_FRESH_PER_PAGE
    cache_read = pages * READER_CACHE_READ_PER_PAGE
    output = pages * READER_OUTPUT_PER_PAGE
    total = fresh + cache_read + output
    main_turns = readers * MAIN_TURNS_PER_READER
    return (f"projected cost: {readers} readers, {pages} pages, ~{total:,} Sonnet tokens "
            f"({fresh:,} fresh / {cache_read:,} cache read / {output:,} output), ~{main_turns} main turns")


def list_text(run, summaries, notes):
    """The lines `list` prints. `notes` are not saved: they hold what was read from transcripts."""
    lines = [f"run {run['run_id']}"]
    groups_of = run_rendering.item_groups(run)
    if run.get("until_recorded"):
        lines.append(f"--until {run['until']} (the time of the first list; this run never reads its own readers)")
    total_left_out = collections.defaultdict(lambda: [0, 0])
    transcripts = run_rendering.counted_transcripts(run, summaries)
    lines.append(f"transcripts: {len(transcripts)}")
    lines.append(projected_cost_line(run["groups"]))
    for number, entry in enumerate(run["items"], 1):
        summary = summaries.get(entry["item"])
        if summary is None or summary.page_chars:
            item_groups_found = groups_of.get(entry["item"], [])
            lines.append(item_line(number, entry, summary, item_groups_found))
        if summary is None:
            continue
        for kind, (rows, size) in summary.left_out.items():
            total_left_out[kind][0] += rows
            total_left_out[kind][1] += size
    lines.extend(page_print.left_out_lines(total_left_out))
    lines.append(f"bench children not read: {run['bench']['count']}, {run['bench']['bytes']} bytes")
    lines.extend(count_lines(run, summaries))
    lines.extend(f"note: {note}" for note in notes)
    for group, ranges in run["groups"].items():
        pages = sum(last - first + 1 for _item, first, last in ranges)
        items = {item for item, _first, _last in ranges}
        lines.append(f"group {group}: {pages} pages, items {len(items)}")
    return "\n".join(lines) + "\n"


def item_line(number, entry, summary, groups):
    """One line per item that is gone or has a page: session, name, agent type, first and last row time, characters,
    pages, the groups that hold its pages (`-` for none)."""
    session = entry.get("session", "-")
    label = run_rendering.entry_label(entry)
    if summary is None:
        return f"{number}. {session} {label} {entry['agent_type']} GONE"
    span = "-"
    if summary.first_time:
        span = f"{summary.first_time} .. {summary.last_time}"
    return (f"{number}. {session} {label} {entry['agent_type']} {span} {summary.chars} chars "
            f"{len(summary.page_chars)} pages group {','.join(groups) or '-'}")


# ---- verbs ------------------------------------------------------------------------------------------------------

def new_run(args):
    """(run dict, notes) of a `list` with no `--run`."""
    scope = start_scope(args.sessions)
    for session_id in scope["explicit"] or [scope["current"]]:
        has_claude = bool(session_registry.session_transcripts(session_id))
        has_agy = agy_transcripts.transcript_path(session_id) is not None
        if not has_claude and not has_agy:
            raise StopError(f"session {session_id} has no transcript under {session_registry.projects_dir()} "
                            f"or {agy_transcripts.brain_dir()}")
    since_epoch = parse_bound(args.since, "--since") if args.since is not None else None
    until_epoch = parse_bound(args.until, "--until") if args.until is not None else None
    window_end = until_epoch if until_epoch is not None else datetime.datetime.now(datetime.timezone.utc).timestamp()
    if since_epoch is not None and since_epoch > window_end:
        raise StopError(f"--since {args.since} is later than the end of the window; the run would read nothing")
    started_epoch = datetime.datetime.now(datetime.timezone.utc).timestamp()
    run = {"run_id": read_run_store.new_run_id(), "scope": scope, "items": [], "groups": {}, "shared_hashes": [],
           "until": args.until, "since_epoch": since_epoch, "until_epoch": until_epoch,
           "started_epoch": started_epoch, "until_recorded": False, "stored_files": []}
    files, notes = discover(run)
    holds_current = scope["current"] in {transcript.session_id for transcript in files.transcripts}
    if holds_current and args.until is None:
        now = datetime.datetime.now(datetime.timezone.utc)
        run["until"] = iso_time.utc_millisecond_text(now)
        run["until_epoch"] = epoch_of_timestamp(run["until"])
        run["until_recorded"] = True
    add_discovered(run, files)
    return run, notes


def require_pages(args, run, summaries):
    """Stop a new run that has no page to read, before any state is written. A transcript with no summary is gone or
    unreadable, not empty: the run goes on, `list` shows it as GONE and `check` names it."""
    if run_rendering.counted_transcripts(run, summaries):
        return
    if any(summary.page_chars for summary in summaries.values() if summary is not None):
        return
    if args.since is None and args.until is None:
        raise StopError("no row of the run's transcripts holds text to read")
    if args.until is None:
        window = f"from {args.since}"
    elif args.since is None:
        window = f"to {args.until}"
    else:
        window = f"{args.since}..{args.until}"
    raise StopError(f"no row of the run's transcripts is in the window {window}; give another --since/--until")


def cmd_list(args):
    if args.run is not None:
        if args.sessions or args.since is not None or args.until is not None:
            raise UsageError("`list --run` takes no session ids, --since or --until")
        run = read_run_store.load_run(args.run)
        files, notes = discover(run)
        add_discovered(run, files)
        summaries = run_rendering.settle(run, freeze_shared=False)
    else:
        run, notes = new_run(args)
        summaries = run_rendering.settle(run, freeze_shared=True)
        require_pages(args, run, summaries)
    read_run_store.write_run(run["run_id"], run)
    if emit(list_text(run, summaries, notes)):
        return DONE
    print("stdout could not be written; the list is not shown (the run is saved)", file=sys.stderr)
    return STOPPED


def find_item(run, target):
    """The entry that `target` names: an item id, or the file name of one transcript. None when it names none; a file
    name that two transcripts share is a stop."""
    for entry in run["items"]:
        if entry["item"] == target:
            return entry
    transcripts = run_rendering.transcript_entries(run)
    named = [entry for entry in transcripts if pathlib.Path(entry["path"]).name == target]
    if len(named) > 1:
        raise StopError(f"{target} names {len(named)} transcripts; give one of: " + ", ".join(e["item"] for e in named))
    return named[0] if named else None


def require_item(run, target):
    entry = find_item(run, target)
    if entry is None:
        raise StopError(f"run {run['run_id']} has no transcript {target}; `list --run {run['run_id']}` names them")
    return entry


def read_quote(argument):
    """The quote text: the argument, or stdin less one final newline for `-`; None when none was given."""
    if argument is None:
        return None
    if argument != "-":
        return argument
    text = sys.stdin.read()
    return text.removesuffix("\n")


def require_rendering(run, entry, collected=None):
    """The Rendering of one item, rendered now, or a stop that names it when its file or text is gone. `collected` is
    the shared block texts already read."""
    rendering = run_rendering.render_one(run, entry, collected)
    if rendering is None:
        raise StopError(f"{run_rendering.entry_label(entry)} is gone from the disk; `check {run['run_id']}` names it")
    return rendering


def reader_verdicts(run, rows):
    """{print id: verdict} for each print with no `lost` row, from a look at its reader. Writes nothing. `rows` is the
    list from `read_log_rows`."""
    prints = read_run_store.unlost_prints(rows)
    return reader_compaction.look_up(prints, run["since_epoch"])


def not_held_ids(verdicts):
    """The print ids whose verdict says that no transcript holds the print."""
    return {print_id for print_id, verdict in verdicts.items() if verdict == reader_compaction.NO_TRANSCRIPT_HOLDS}


class GroupPage(NamedTuple):
    """One page of a group: its item's entry, its 0-based page_index and its body."""
    entry: dict
    page_index: int
    body: str


def group_shared_texts(run, group):
    """{digest: text} of every shared block that the holder transcripts of a group's shared items hold, rendering each
    distinct holder once, one at a time. A holder that lost its file adds nothing."""
    wanted = set()
    for item, _first_page, _last_page in run["groups"][group]:
        entry = require_item(run, item)
        if entry["kind"] == run_rendering.SHARED:
            wanted.add(entry["holder"])
    holders = [entry for entry in run_rendering.transcript_entries(run) if entry["item"] in wanted]
    facts = run_rendering.PassFacts()
    for _entry, rendering in run_rendering.iter_transcripts(run, holders, facts):
        del rendering
    return facts.shared_texts


def group_pages(run, group):
    """The GroupPage of each page the group holds, rendering each item once, one at a time, and keeping only the
    bodies."""
    shared_texts = group_shared_texts(run, group)
    pages = []
    for item, first_page, last_page in run["groups"][group]:
        entry = require_item(run, item)
        collected = None
        if entry["kind"] == run_rendering.SHARED and entry["digest"] in shared_texts:
            collected = shared_texts
        rendering = require_rendering(run, entry, collected)
        bodies = rendering.bodies()
        del rendering
        end_page = min(last_page, len(bodies))
        for index in range(first_page - 1, end_page):
            pages.append(GroupPage(entry, index, bodies[index]))
    return pages


def next_target(pages, rows, not_held):
    """The GroupPage that `next` works on: a printed page of the group with no quote, else the first page with no
    valid print and quote; None when every page is read."""
    first = None
    for page in pages:
        reason = read_run_store.unread_reason(rows, page.entry["item"], page.page_index + 1, page.body, not_held)
        if reason is None:
            continue
        if reason == read_run_store.NO_QUOTE:
            return page
        if first is None:
            first = page
    return first


def range_first_page(run, group, item, page):
    """The first page of `item`'s range in `group` that holds `page`, or 1."""
    for range_item, first_page, last_page in run["groups"][group]:
        if range_item == item and first_page <= page <= last_page:
            return first_page
    return 1


def print_next_page(run_id, entry, rendering, index, footer, quoted_page, group_first_page=1):
    """Print the page `next` works on. A one-page-rule refusal after this call recorded a quote (`quoted_page` names
    its page) says so."""
    try:
        return print_and_record(run_id, entry, rendering, index, footer, group_first_page)
    except CallAlreadyPrintedError as error:
        if quoted_page is None:
            raise
        raise CallAlreadyPrintedError(f"the quote for {quoted_page} is recorded; {error}") from None


def group_read_text(run, run_id, group):
    """What `next` prints when every page of the group was read: the done text when the group has its moments list,
    else the command that saves it and the pages to read again with `show`."""
    done = reader_moments.done_groups(reader_moments.load_moments(run_id))
    if group in done:
        return f"group {group} is done: every page was printed and quoted\n"
    lines = [f"every page of group {group} was read; no moments list is saved",
             f"save it: {SCRIPT} moments {run_id} {group} --done  (the lines of any moment not saved yet on stdin)",
             f"pages of the group, to read again with `show {run_id} <item> <page>`:"]
    for item, first_page, last_page in run["groups"][group]:
        lines.append(f"  {item} pages {first_page}-{last_page}")
    return "\n".join(lines) + "\n"


def cmd_next(args):
    run = read_run_store.load_run(args.run)
    if args.group not in run["groups"]:
        raise StopError(f"run {args.run} has no group {args.group}; groups: {', '.join(run['groups'])}")
    quote = read_quote(args.quote)
    run_rows = read_run_store.read_log_rows(args.run)
    verdicts = reader_verdicts(run, run_rows)
    not_held = not_held_ids(verdicts)
    pages = group_pages(run, args.group)
    quoted_page = None
    while True:
        rows = read_run_store.index_rows(read_run_store.read_log_rows(args.run))
        target = next_target(pages, rows, not_held)
        if target is None:
            return emit_result(group_read_text(run, args.run, args.group))
        entry, index, body = target
        label = run_rendering.entry_label(entry)
        is_printed = read_run_store.is_printed(rows, entry["item"], index + 1, body, not_held)
        if quote is not None and not is_printed:
            raise StopError("no printed page waits for a quote; run `next` without --quote first")
        if quote is None:
            footer = page_print.next_footer(args.run, args.group, body)
            rendering = require_rendering(run, entry)
            first_page = range_first_page(run, args.group, entry["item"], index + 1)
            return print_next_page(args.run, entry, rendering, index, footer, quoted_page, first_page)
        problem = transcript_pages.check_quote(body, quote)
        if problem:
            raise StopError(f"NEEDS A QUOTE for page {index + 1} of {label}: {problem}; run `next` without --quote "
                            "for the page again")
        read_run_store.record_quote(args.run, entry["item"], index + 1, quote, body)
        quoted_page = f"page {index + 1} of {label}"
        quote = None


def require_page(run, entry, page):
    """The Rendering of one item, when it still renders and holds page `page`; else a stop."""
    rendering = require_rendering(run, entry)
    if not 1 <= page <= len(rendering.spans):
        raise StopError(f"{run_rendering.entry_label(entry)} has {len(rendering.spans)} pages; there is no page {page}")
    return rendering


def cmd_show(args):
    run = read_run_store.load_run(args.run)
    entry = find_item(run, args.target)
    if entry is None:
        return show_repeat(run, args)
    if len(args.rest) != 1 or not args.rest[0].isdecimal():
        raise UsageError("show <run> <transcript> <page>: give the page number")
    page = int(args.rest[0])
    rendering = require_page(run, entry, page)
    body = rendering.bodies()[page - 1]
    footer = page_print.show_footer(args.run, entry, page, body, len(rendering.spans))
    return print_and_record(args.run, entry, rendering, page - 1, footer)


def show_repeat(run, args):
    """Print the block or row that the ref `args.target` names, whole, in parts of one page."""
    if len(args.rest) > 1 or (args.rest and not args.rest[0].isdecimal()):
        raise UsageError("show <run> <ref> [<part>]")
    part = int(args.rest[0]) if args.rest else 1
    text = find_ref_text(run, args.target)
    pieces = transcript_pages.plain_rendering(text)
    if not 1 <= part <= len(pieces.spans):
        raise StopError(f"ref {args.target} has {len(pieces.spans)} parts; there is no part {part}")
    entry = {"item": f"{read_run_store.REF_PREFIX}{args.target}", "kind": "repeat", "agent_type": "repeat"}
    footer = page_print.repeat_footer(args.run, args.target, part, len(pieces.spans))
    return print_and_record(args.run, entry, pieces, part - 1, footer)


def find_ref_text(run, ref):
    """The whole text of the block or row that `ref` names, by rendering the run's transcripts one at a time until one
    holds it."""
    shared_digest = next((digest for digest in run["shared_hashes"] if transcript_pages.ref_of(digest) == ref), None)
    for _entry, rendering in run_rendering.iter_transcripts(run, run_rendering.transcript_entries(run)):
        if rendering is None:
            continue
        if ref in rendering.blocks:
            return rendering.blocks[ref]
        if shared_digest in rendering.shared_texts:
            return rendering.shared_texts[shared_digest]
        del rendering
    if shared_digest is not None:
        raise StopError(f"no transcript of run {run['run_id']} holds the shared block {ref} any more")
    raise StopError(f"{ref} is neither a transcript of run {run['run_id']} nor a ref of one of its repeats")


def cmd_quote(args):
    run = read_run_store.load_run(args.run)
    entry = require_item(run, args.transcript)
    rendering = require_page(run, entry, args.page)
    body = rendering.bodies()[args.page - 1]
    run_rows = read_run_store.read_log_rows(args.run)
    not_held = not_held_ids(reader_verdicts(run, run_rows))
    rows = read_run_store.index_rows(run_rows)
    if not read_run_store.is_printed(rows, entry["item"], args.page, body, not_held):
        label = run_rendering.entry_label(entry)
        raise StopError(f"page {args.page} of {label} was not printed as it renders now; `show` it first")
    quote = read_quote(args.quote)
    problem = transcript_pages.check_quote(body, quote)
    if problem:
        raise StopError(f"quote refused for page {args.page}: {problem}")
    read_run_store.record_quote(args.run, entry["item"], args.page, quote, body)
    return emit_result(f"quote accepted for page {args.page} of {run_rendering.entry_label(entry)}\n")


def require_group_read(run_id, run, group, pages):
    """Stop when a page of the group is unread, as `next` would judge it."""
    run_rows = read_run_store.read_log_rows(run_id)
    not_held = not_held_ids(reader_verdicts(run, run_rows))
    rows = read_run_store.index_rows(run_rows)
    target = next_target(pages, rows, not_held)
    if target is None:
        return
    label = run_rendering.entry_label(target.entry)
    raise StopError(f"group {group} has an unread page: page {target.page_index + 1} of {label}; "
                    f"run `next {run_id} {group}` before --done")


def reader_moment(run, group, bodies, number, moment):
    """The moment with its file as a label, when its item exists, its page is in `group` and its quote is on the
    page. `bodies` is {(item, page): body} of the group. `number` counts the moments of the call."""
    entry = require_item(run, moment["file"])
    label = run_rendering.entry_label(entry)
    page = moment["page"]
    if page is None:
        raise StopError(f"moment {number}: page is null; only group {reader_moments.RUN_GROUP} takes a null page")
    owner = page_groups.group_of_page(run["groups"], entry["item"], page)
    if owner != group:
        raise StopError(f"moment {number}: page {page} of {label} is in group {owner}, not group {group}")
    body = bodies.get((entry["item"], page))
    if body is None:
        raise StopError(f"moment {number}: {label} has no page {page}")
    if moment["quote"] not in body:
        raise StopError(f"moment {number}: the quote is not an exact substring of page {page} of {label}")
    return {**moment, "file": label}


def reader_group_moments(run_id, run, group, moments, done):
    """The checked moments of a reader's group; a stop when one fails or, with `done`, a page is unread."""
    pages = group_pages(run, group)
    bodies = {(page.entry["item"], page.page_index + 1): page.body for page in pages}
    checked = []
    for number, moment in enumerate(moments, 1):
        checked.append(reader_moment(run, group, bodies, number, moment))
    if done:
        require_group_read(run_id, run, group, pages)
    return checked


def run_moment(run, saved_rows, number, moment):
    """The moment of group `run` with its file as a label, when its (file, row, quote) is that of a reader's moment."""
    if moment["page"] is not None:
        raise StopError(f"moment {number}: page is {moment['page']}; group {reader_moments.RUN_GROUP} takes "
                        "a null page")
    entry = find_item(run, moment["file"])
    label = moment["file"]
    if entry is not None:
        label = run_rendering.entry_label(entry)
    if not reader_moments.matches_reader_moment(saved_rows, label, moment["row"], moment["quote"]):
        raise StopError(f"moment {number}: no moment of a reader's group has file {label}, row {moment['row']} and "
                        "this quote")
    return {**moment, "file": label}


def run_group_moments(run_id, run, moments, done):
    """The checked moments of group `run`; a stop when one fails or `done` is given."""
    if done:
        raise StopError(f"group {reader_moments.RUN_GROUP} takes no --done: it has no pages to read")
    saved_rows = reader_moments.load_moments(run_id)
    checked = []
    for number, moment in enumerate(moments, 1):
        checked.append(run_moment(run, saved_rows, number, moment))
    return checked


def saved_moments_text(group, result, done):
    text = f"saved {result.saved} moments for group {group} ({result.already_saved} already saved)"
    if done:
        text += f"; group {group} is done, {result.group_total} in all"
    return text + "\n"


def cmd_moments(args):
    run = read_run_store.load_run(args.run)
    group = args.group
    if group != reader_moments.RUN_GROUP and group not in run["groups"]:
        names = ", ".join([*run["groups"], reader_moments.RUN_GROUP])
        raise StopError(f"run {args.run} has no group {group}; groups: {names}")
    moments = reader_moments.parse_moment_lines(script_utils.piped_stdin_text())
    if not moments and not args.done:
        raise StopError("no moment lines on stdin and no --done; give one JSON object per line, or --done")
    if group == reader_moments.RUN_GROUP:
        checked = run_group_moments(args.run, run, moments, args.done)
    else:
        checked = reader_group_moments(args.run, run, group, moments, args.done)
    result = reader_moments.save_group(args.run, group, checked, args.done)
    return emit_result(saved_moments_text(group, result, args.done))


def new_items_with_rows(run, candidates):
    """(entries, named) of the new transcript entries: those that hold a row in the run's window (one with none has
    nothing to read; one that cannot be read counts as new), and the (session, name) pairs of the stored files that
    every new transcript that was opened names (one last written before the window is not opened)."""
    found = []
    named = set()
    for entry, rendering in run_rendering.iter_transcripts(run, candidates):
        summary = run_rendering.summarize(run, entry, rendering)
        del rendering
        if run_rendering.counts_as_transcript(summary):
            found.append(entry)
        if summary is not None:
            named.update((entry["session"], name) for name in summary.named_stored)
    return found, named


def counting_verdict(rows, item, page, body, verdicts, not_held):
    """The reader look-up verdict of the prints that count for the page `body` (the live ones a valid quote follows):
    HELD when any print was, else the verdict of the first; None when no print counts."""
    counted = read_run_store.counted_prints(rows, item, page, body, not_held)
    if not counted:
        return None
    found = [verdicts.get(row.get("print_id")) for _position, row in counted]
    if reader_compaction.HELD in found:
        return reader_compaction.HELD
    return found[0]


def page_reason(entry, page, body, rows, covered, not_held):
    """Why page `page` of an item is unread; None when it is read."""
    item = entry["item"]
    if page > covered.get(item, 0):
        return read_run_store.NO_GROUP
    return read_run_store.unread_reason(rows, item, page, body, not_held)


def unread_pages(entry, rendering, rows, covered, not_held):
    """[(page, reason)] of each unread page of an item."""
    found = []
    for index, body in enumerate(rendering.bodies()):
        reason = page_reason(entry, index + 1, body, rows, covered, not_held)
        if reason is not None:
            found.append((index + 1, reason))
    return found


def pages_not_looked_up(entry, rendering, rows, unread, verdicts, not_held):
    """How many read pages of an item had no look at their reader."""
    unread_numbers = {page for page, _reason in unread}
    count = 0
    for index, body in enumerate(rendering.bodies()):
        if index + 1 in unread_numbers:
            continue
        verdict = counting_verdict(rows, entry["item"], index + 1, body, verdicts, not_held)
        if verdict == reader_compaction.NOT_LOOKED_UP:
            count += 1
    return count


def look_up_readers(run):
    """Look up the reader of each print that has no `lost` row, append one `lost` row for each print a compaction
    followed, and return {print id: verdict}."""
    run_id = run["run_id"]
    rows = read_run_store.read_log_rows(run_id)
    prints = read_run_store.unlost_prints(rows)
    verdicts = reader_compaction.look_up(prints, run["since_epoch"])
    for print_row in prints:
        if verdicts.get(print_row["print_id"]) == reader_compaction.LOST:
            read_run_store.record_lost(run_id, print_row)
    return verdicts


class CheckTally(NamedTuple):
    """What `check` found over the run's items."""
    problems: list
    read_pages: int
    total_pages: int
    not_looked_up: int
    unread_transcripts: set


class ItemJudgment(NamedTuple):
    """What `check` found in one item, judged while its rendering was alive. `problems` is a list of lines."""
    problems: list
    read_pages: int
    total_pages: int
    not_looked_up: int


def is_shared_group(run, group):
    """Whether `group` holds only shared prompt-block items, which `check` does not require a reader to open."""
    ranges = run["groups"].get(group)
    if not ranges:
        return False
    prefix = f"{transcript_pages.SHARED_ITEM_PREFIX}:"
    return all(item.startswith(prefix) for item, _first, _last in ranges)


def judge_rendered_item(run, entry, rendering, covered, rows, verdicts, not_held):
    """The ItemJudgment of one item's rendering (None: the item is gone). Shared prompt-block items are boilerplate
    and need no reader."""
    if entry["kind"] == run_rendering.SHARED:
        return ItemJudgment([], 0, 0, 0)
    if rendering is None:
        line = f"{run_rendering.entry_label(entry)} ({entry['agent_type']}): gone from the disk since it was listed"
        return ItemJudgment([line], 0, 0, 0)
    unread = unread_pages(entry, rendering, rows, covered, not_held)
    total_pages = len(rendering.spans)
    not_looked_up = pages_not_looked_up(entry, rendering, rows, unread, verdicts, not_held)
    problems = [unread_line(entry, unread, run["groups"])] if unread else []
    return ItemJudgment(problems, total_pages - len(unread), total_pages, not_looked_up)


def assemble_tally(run, known, judgments):
    """The CheckTally of the run's items, in the order of `run["items"]`. An item that `check` just found is named as
    new; the caller adds the new transcripts."""
    problems = []
    read_pages = 0
    total_pages = 0
    not_looked_up = 0
    unread_transcripts = set()
    for entry in run["items"]:
        if entry["item"] not in known:
            problems.append(new_line(entry, run["run_id"]))
            continue
        judged = judgments[entry["item"]]
        problems.extend(judged.problems)
        read_pages += judged.read_pages
        total_pages += judged.total_pages
        not_looked_up += judged.not_looked_up
        if judged.problems:
            unread_transcripts.add(entry["item"])
    return CheckTally(problems, read_pages, total_pages, not_looked_up, unread_transcripts)


def missing_moment_lists(run, moment_rows):
    """The problem line of each non-shared group of the run that has no done row."""
    done = reader_moments.done_groups(moment_rows)
    return [f"group {group}: no moments list is saved" for group in run["groups"]
            if not is_shared_group(run, group) and group not in done]


def check_text(run, tally, transcripts, notes, moment_lines):
    """The text `check` prints: INCOMPLETE with the problems, or the done line."""
    read_transcripts = sum(1 for entry in transcripts if entry["item"] not in tally.unread_transcripts)
    count = (f"read {read_transcripts} of {len(transcripts)} transcripts, "
             f"{tally.read_pages} of {tally.total_pages} pages")
    bench = f"bench children not read: {run['bench']['count']}, {run['bench']['bytes']} bytes"
    note_lines = [f"note: {note}" for note in notes]
    look_up_line = reader_compaction.not_looked_up_line(tally.not_looked_up)
    if look_up_line:
        note_lines.append(look_up_line)
    if tally.problems:
        return "\n".join([f"INCOMPLETE: {count}", *moment_lines, *note_lines, *tally.problems, bench]) + "\n"
    return "\n".join([f"{count}, every read page quoted", *moment_lines, *note_lines, bench]) + "\n"


def cmd_check(args):
    run = read_run_store.load_run(args.run)
    files, notes = discover(run)
    known = {entry["item"] for entry in run["items"]}
    new_entries = new_transcript_entries(run, files)
    new_items, named_by_new = new_items_with_rows(run, new_entries)
    apply_file_facts(run, files)
    verdicts = look_up_readers(run)
    not_held = not_held_ids(verdicts)
    rows = read_run_store.index_rows(read_run_store.read_log_rows(args.run))
    covered = page_groups.covered_pages(run["groups"])
    summaries = {}
    judgments = {}
    steering = steering_files.SteeringFacts()

    def fold(entry, rendering):
        summary = run_rendering.summarize(run, entry, rendering)
        summaries[entry["item"]] = summary
        if summary is not None:
            steering.take(entry, rendering, summary.opened)
        judgments[entry["item"]] = judge_rendered_item(run, entry, rendering, covered, rows, verdicts, not_held)

    run_rendering.page_pass(run, fold, named_by_new, include=lambda entry: entry["item"] in known)
    tally = assemble_tally(run, known, judgments)
    for entry in new_items:
        tally.unread_transcripts.add(entry["item"])
        tally.problems.append(new_line(entry, args.run))
    if not tally.problems and not tally.total_pages:
        tally.problems.append("the run has no page to read")
    moment_rows = reader_moments.load_moments(args.run)
    tally.problems.extend(missing_moment_lists(run, moment_rows))
    listed = run_rendering.counted_transcripts(run, summaries)
    reader_groups = {group: ranges for group, ranges in run["groups"].items() if not is_shared_group(run, group)}
    counts_line = reader_moments.counts_text(args.run, reader_groups, moment_rows)
    kinds_line = reader_moments.kinds_text(moment_rows)
    moment_lines = [counts_line, kinds_line]
    if not tally.problems:
        listing = steering.listing()
        steering_answers.save_list(args.run, listing.files)
        moment_lines.extend(steering_files.steering_lines(listing.files, listing.left_out, steering.not_opened))
    text = check_text(run, tally, listed + new_items, notes, moment_lines)
    if tally.problems:
        emit_result(text)
        return STOPPED
    return emit_result(text)


def cmd_steering(args):
    read_run_store.load_run(args.run)
    listed_files = steering_answers.read_list(args.run)
    if listed_files is None:
        raise StopError(f"run {args.run} has no steering list; run `check {args.run}`: it writes the list at exit 0")
    marked = steering_answers.marked_files(listed_files)
    found = steering_answers.parse_answer_lines(script_utils.piped_stdin_text(), marked)
    answers = steering_answers.save_answers(args.run, found)
    text, complete = steering_answers.state_text(marked, answers)
    shown = emit_result(text)
    return shown if complete else STOPPED


def new_line(entry, run_id):
    """The check line of an item that the run's list did not hold."""
    return (f"{run_rendering.entry_label(entry)} ({entry['agent_type']}): new since the run's list; "
            f"`list --run {run_id}` adds it")


def unread_line(entry, unread, groups):
    """The check line of an item with unread pages: pages grouped by reason and by the group that holds them."""
    by_reason = collections.defaultdict(lambda: collections.defaultdict(list))
    for page, reason in unread:
        group = page_groups.group_of_page(groups, entry["item"], page)
        by_reason[reason][group].append(str(page))
    parts = []
    for reason, by_group in by_reason.items():
        for group, pages in by_group.items():
            parts.append(f"pages {','.join(pages)} (group {group}): {reason}")
    return f"{run_rendering.entry_label(entry)} ({entry['agent_type']}): unread {'; '.join(parts)}"


# ---- command line -----------------------------------------------------------------------------------------------

def build_reads_parser():
    parser = argparse.ArgumentParser(prog=SCRIPT, description=(__doc__ or "") + "\n\n" + HELP_NOTE,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="start a run, or reprint one")
    listing.add_argument("sessions", nargs="*")
    listing.add_argument("--since")
    listing.add_argument("--until")
    listing.add_argument("--run")
    following = commands.add_parser("next", help="the first unread page of a group")
    following.add_argument("run")
    following.add_argument("group")
    following.add_argument("--quote")
    showing = commands.add_parser("show", help="one page, or one repeat whole")
    showing.add_argument("run")
    showing.add_argument("target")
    showing.add_argument("rest", nargs="*")
    quoting = commands.add_parser("quote", help="quote a page that show printed")
    quoting.add_argument("run")
    quoting.add_argument("transcript")
    quoting.add_argument("page", type=int)
    quoting.add_argument("--quote", required=True)
    saving = commands.add_parser("moments", help="save the moment lines on stdin, one JSON object each")
    saving.add_argument("run")
    saving.add_argument("group")
    saving.add_argument("--done", action="store_true")
    checking = commands.add_parser("check", help="exit 0 only when every page was read and each group has a list")
    checking.add_argument("run")
    answering = commands.add_parser("steering", help="save an answer for each marked steering file")
    answering.add_argument("run")
    return parser


VERBS = {"list": cmd_list, "next": cmd_next, "show": cmd_show, "quote": cmd_quote, "moments": cmd_moments,
         "check": cmd_check, "steering": cmd_steering}


def main(argv=None):
    parser = build_reads_parser()
    args = parser.parse_args(argv)
    try:
        return VERBS[args.command](args)
    except UsageError as error:
        parser.error(str(error))
    except (StopError, read_run_store.RunStoreError) as error:
        message = transcript_pages.escape_text(str(error))
        print(f"{SCRIPT}: {message}", file=sys.stderr)
        return STOPPED


if __name__ == "__main__":
    sys.exit(main())
