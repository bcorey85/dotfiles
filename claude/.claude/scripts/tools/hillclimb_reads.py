#!/usr/bin/env python3
"""hillclimb_reads.py: list every transcript of a hillclimb run, print each in pages with no text cut, record what was
printed and quoted, and refuse a run with an unread transcript.

  hillclimb_reads.py list [<session id>...] [--since TS] [--until TS]    start a run (no id: this session and its lanes)
  hillclimb_reads.py list --run <id>                                   reprint a run, adding what appeared since
  hillclimb_reads.py next <run> <group> [--quote TEXT]                 first unread page of a group (--quote -: stdin)
  hillclimb_reads.py show <run> <transcript> <page>                      one page; <run> <ref> [<part>]: a repeat
  hillclimb_reads.py quote <run> <transcript> <page> --quote TEXT        quote a page that `show` printed
  hillclimb_reads.py check <run>                                         exit 0 only when every page was read

Nothing marks a page read except a print that reached stdout and a quote that is on that page. Exit codes: 0 done,
1 a stop (or a page that still needs its quote), 2 a bad command line. State is under
`$XDG_STATE_HOME/hillclimb-reads/<run id>/` and holds no transcript text."""
import argparse
import collections
import datetime
import os
import pathlib
import re
import sys
from typing import NamedTuple

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent.parent / "lib")]
import iso_time
import lane_sessions
import page_groups
import read_run_store
import reader_compaction
import run_transcripts
import session_registry
import transcript_pages
from transcript_time import epoch_of_timestamp

HELP_NOTE = "A printed and quoted page shows that the text reached a reader, not that it was understood."
SESSION_ENV = "CLAUDE_CODE_SESSION_ID"
SESSION_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]+")
TRANSCRIPT = "transcript"
STORED = "stored result"
SHARED = "shared block"
SCRIPT = "hillclimb_reads.py"
DONE = 0
STOPPED = 1


class StopError(Exception):
    """A loud stop: the message is printed on stderr and the exit code is 1."""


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
    """The item id of a transcript: `transcript:` and its path below the projects folder. The prefix keeps an id from
    starting with `-`, so a command line reads it as a positional word."""
    relative = pathlib.Path(transcript_file).relative_to(session_registry.projects_dir()).as_posix()
    return f"{TRANSCRIPT}:{relative}"


def transcript_entry(transcript):
    """The run.json entry of a transcript file."""
    return {"item": item_id_of(transcript.path), "kind": TRANSCRIPT, "path": str(transcript.path),
            "session": transcript.session_id, "agent_type": transcript_pages.escape_text(transcript.agent_type),
            "top_level": transcript.top_level}


def resolve_sessions(scope, heads, until_epoch):
    """(session ids, notes) of a scope: the explicit ids, or the current session and the lane sessions it started
    before `until_epoch` (None: any time)."""
    if scope["explicit"]:
        return list(scope["explicit"]), []
    current = scope["current"]
    try:
        scan = lane_sessions.lane_sessions(current, heads, until_epoch)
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
    sessions, notes = resolve_sessions(run["scope"], heads, run["until_epoch"])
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
                            "path": str(stored.path)} for stored in files.stored]
    run["bench"] = {"count": files.bench_count, "bytes": files.bench_bytes}
    run["other_files"] = [[str(path), size] for path, size in files.other_files]


def set_labels(run):
    """Name each transcript by its file name, or by its item id when two transcripts share the file name."""
    transcripts = [entry for entry in run["items"] if entry["kind"] == TRANSCRIPT]
    names = collections.Counter(pathlib.Path(entry["path"]).name for entry in transcripts)
    for entry in run["items"]:
        if entry["kind"] == TRANSCRIPT:
            name = pathlib.Path(entry["path"]).name
            entry["label"] = name if names[name] == 1 else entry["item"]


def stored_reader(session):
    """A reader of the stored results of one session by file name, for the renderer. It looks the name up on the disk
    now, in every project folder of the session; each distinct text is returned, one after the other."""
    def read(name):
        texts = []
        for stored_path in run_transcripts.stored_file_paths(session, name):
            text = read_stored_text(stored_path)
            if text is not None and text not in texts:
                texts.append(text)
        if not texts:
            return None
        return "\n[same name in another project folder]\n".join(texts)
    return read


def read_stored_text(stored_path):
    """The text of a stored file; None when it cannot be read."""
    try:
        return pathlib.Path(stored_path).read_bytes().decode("utf-8", errors="surrogateescape")
    except OSError:
        return None


def render_run(run, wanted=None):
    """{item id: Rendering} for the run's items (`wanted` limits it to some). A shared item is rendered from the
    transcript its entry names as a holder; when that transcript is gone or no longer holds the block, every
    transcript is rendered. An item whose file or text is gone has no rendering."""
    wanted_shared = [entry for entry in run["items"] if entry["kind"] == SHARED and wanted is not None
                     and entry["item"] in wanted]
    needed = None if wanted is None else set(wanted) | {entry["holder"] for entry in wanted_shared}
    renderings, shared_texts = render_transcripts(run, needed)
    missing = [entry for entry in wanted_shared if entry["digest"] not in shared_texts]
    if missing:
        renderings, shared_texts = render_transcripts(run, None)
    for entry in run["items"]:
        if wanted is not None and entry["item"] not in wanted:
            continue
        if entry["kind"] == STORED:
            text = read_stored_text(entry["path"])
            if text is not None:
                renderings[entry["item"]] = transcript_pages.plain_rendering(text, undecodable=True)
        elif entry["kind"] == SHARED:
            text = shared_texts.get(entry["digest"])
            if text is not None:
                renderings[entry["item"]] = transcript_pages.plain_rendering(text)
    return renderings


def render_entry(run, entry):
    """The Rendering of one transcript entry as the run's window and frozen shared hashes read it; None when its file
    cannot be read."""
    window = transcript_pages.Window(run["since_epoch"], run["until_epoch"])
    shared = frozenset(run["shared_hashes"])
    try:
        raw = pathlib.Path(entry["path"]).read_bytes()
    except OSError:
        return None
    return transcript_pages.render_transcript(raw, window, shared, stored_reader(entry["session"]))


def render_transcripts(run, needed):
    """({item id: Rendering}, {digest: text}) of the run's transcripts: all of them when `needed` is None, else those
    items."""
    renderings = {}
    shared_texts = {}
    for entry in run["items"]:
        if entry["kind"] != TRANSCRIPT or not (needed is None or entry["item"] in needed):
            continue
        rendering = render_entry(run, entry)
        if rendering is None:
            continue
        renderings[entry["item"]] = rendering
        shared_texts.update(rendering.shared_texts)
    return renderings, shared_texts


def add_shared_items(run, renderings):
    """Freeze the blocks that SHARED_MIN_TRANSCRIPTS transcripts or more hold, as hashes, and add one item for each,
    with the item id of one transcript that holds it."""
    holders = collections.defaultdict(list)
    for item, rendering in sorted(renderings.items()):
        for digest in rendering.block_hashes:
            holders[digest].append(item)
    minimum = transcript_pages.SHARED_MIN_TRANSCRIPTS
    digests = sorted(digest for digest, items in holders.items() if len(items) >= minimum)
    run["shared_hashes"] = digests
    for digest in digests:
        run["items"].append({"item": transcript_pages.shared_item_id(digest), "kind": SHARED,
                             "digest": digest, "agent_type": SHARED, "holder": holders[digest][0]})


def add_unnamed_stored(run, renderings, named_by_new=()):
    """Add an item for each stored file that no row of its session's transcripts names. `named_by_new` are the
    (session, name) pairs that transcripts new since the list name. Returns how many were added."""
    sessions = {entry["item"]: entry["session"] for entry in run["items"] if entry["kind"] == TRANSCRIPT}
    named = set(named_by_new)
    for item, rendering in renderings.items():
        if item in sessions:
            named.update((sessions[item], name) for name in rendering.named_stored)
    known = {entry["item"] for entry in run["items"]}
    added = 0
    for stored in sorted(run["stored_files"], key=lambda found: found["path"]):
        item = f"stored:{stored['project']}/{stored['session']}/{stored['name']}"
        if (stored["session"], stored["name"]) in named or item in known:
            continue
        run["items"].append({"item": item, "kind": STORED, "session": stored["session"], "path": stored["path"],
                             "agent_type": STORED})
        known.add(item)
        added += 1
    return added


def start_key(entry, renderings):
    """The sort key of an item in start order: its first row time, items with no row last."""
    rendering = renderings.get(entry["item"])
    first_time = rendering.first_time if rendering else None
    return (first_time or "~", entry["item"])


def group_kind(entry):
    """The page_groups kind of an item: shared, top-level, or subagent and stored."""
    if entry["kind"] == SHARED:
        return page_groups.SHARED_KIND
    if entry.get("top_level"):
        return page_groups.TOP_LEVEL_KIND
    return page_groups.OTHER_KIND


def assign_groups(run, renderings):
    """Give every page that no group holds a group (`page_groups.add_groups`). Shared items pack first, then
    top-level transcripts in run order, then the rest in start order. Groups already in the run never change."""
    in_order = [entry for entry in run["items"] if group_kind(entry) != page_groups.OTHER_KIND]
    others = [entry for entry in run["items"] if group_kind(entry) == page_groups.OTHER_KIND]
    others.sort(key=lambda entry: start_key(entry, renderings))
    items = []
    for entry in in_order + others:
        rendering = renderings.get(entry["item"])
        if rendering is not None:
            page_chars = tuple(len(body) for body in rendering.bodies())
            kind = group_kind(entry)
            items.append(page_groups.ItemPages(entry["item"], kind, page_chars))
    run["groups"] = page_groups.add_groups(run["groups"], items)


def item_groups(run):
    """{item id: [group names that hold a page of it]}, in group order."""
    found = collections.defaultdict(list)
    for name, ranges in run["groups"].items():
        for item, _first, _last in ranges:
            if name not in found[item]:
                found[item].append(name)
    return found


def render_settled(run, freeze_shared, named_by_new=()):
    """Name the transcripts, render the run, freeze the shared blocks (a new run only) and add unnamed stored files.
    Returns the renderings. `list` and `check` both go through it, so the page text they hash is the same."""
    set_labels(run)
    renderings = render_run(run)
    if freeze_shared:
        add_shared_items(run, renderings)
    added = add_unnamed_stored(run, renderings, named_by_new)
    if freeze_shared or added:
        renderings = render_run(run)
    return renderings


def settle(run, freeze_shared):
    """Render the run (`render_settled`) and give new items their group. Returns the renderings."""
    renderings = render_settled(run, freeze_shared)
    assign_groups(run, renderings)
    return renderings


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


def left_out_lines(left_out):
    """One line per kind left out, with rows and bytes; none when nothing was."""
    return [f"left out: {kind}: {rows} rows, {size} bytes" for kind, (rows, size) in sorted(left_out.items())]


def entry_label(entry):
    """The name of an item as the reader types it."""
    if entry.get("label"):
        return entry["label"]
    if entry["kind"] == TRANSCRIPT:
        return pathlib.Path(entry["path"]).name
    return entry["item"]


def page_text(run_id, entry, rendering, index, footer, print_id):
    """The whole print of page `index` (0-based) of an item: header (with the print id), body, footer."""
    total = len(rendering.spans)
    header = (f"=== run {run_id} · {entry_label(entry)} · {entry['agent_type']} · page {index + 1} of {total}"
              f" · {read_run_store.print_mark(print_id)}")
    span = rendering.row_span(index)
    if span:
        header += f" · rows #{span[0]}-#{span[1]}"
    lines = [header + " ==="]
    if index == 0:
        lines.extend(left_out_lines(rendering.left_out))
    body = rendering.bodies()[index]
    separator = "" if body.endswith("\n") else "\n"
    return "\n".join(lines) + "\n" + body + separator + footer + "\n"


def quote_wanted(body):
    """What a quote of the page `body` must be, as the footers word it."""
    if len(body) < transcript_pages.QUOTE_MIN_CHARS:
        return "the whole body of this page"
    return f"an exact quote of at least {transcript_pages.QUOTE_MIN_CHARS} characters from the body of this page"


def next_footer(run_id, group, body):
    return f"=== next: {SCRIPT} next {run_id} {group} --quote - ({quote_wanted(body)}) ==="


def show_footer(run_id, entry, page, body, total):
    footer = (f"=== to count this page read: {SCRIPT} quote {run_id} {entry_label(entry)} {page} --quote - "
              f"({quote_wanted(body)})")
    if page < total:
        footer += f"; next page: {SCRIPT} show {run_id} {entry_label(entry)} {page + 1}"
    return footer + " ==="


def print_and_record(run_id, entry, rendering, index, footer, prefix=""):
    """Print a page and, only after the flush worked, record the print. Returns the exit code."""
    print_id = read_run_store.new_print_id()
    text = prefix + page_text(run_id, entry, rendering, index, footer, print_id)
    if not emit(text):
        print("stdout could not be written; the print is not recorded", file=sys.stderr)
        return STOPPED
    body = rendering.bodies()[index]
    session = os.environ.get(SESSION_ENV) or None
    read_run_store.record_print(run_id, entry["item"], index + 1, body, print_id, session)
    return DONE


def list_text(run, renderings, notes):
    """The lines `list` prints. `notes` are not saved: they hold what was read from transcripts."""
    lines = [f"run {run['run_id']}"]
    groups_of = item_groups(run)
    if run.get("until_recorded"):
        lines.append(f"--until {run['until']} (the time of the first list; this run never reads its own readers)")
    total_left_out = collections.defaultdict(lambda: [0, 0])
    transcripts = counted_transcripts(run, renderings)
    lines.append(f"transcripts: {len(transcripts)}")
    for number, entry in enumerate(run["items"], 1):
        rendering = renderings.get(entry["item"])
        item_groups_found = groups_of.get(entry["item"], [])
        lines.append(item_line(number, entry, rendering, item_groups_found))
        if rendering is None:
            continue
        for kind, (rows, size) in rendering.left_out.items():
            total_left_out[kind][0] += rows
            total_left_out[kind][1] += size
    lines.extend(left_out_lines(total_left_out))
    lines.append(f"bench children not read: {run['bench']['count']}, {run['bench']['bytes']} bytes")
    lines.extend(f"file that is not a transcript: {name}, {size} bytes" for name, size in run["other_files"])
    lines.extend(f"note: {note}" for note in notes)
    for group, ranges in run["groups"].items():
        pages = sum(last - first + 1 for _item, first, last in ranges)
        items = {item for item, _first, _last in ranges}
        lines.append(f"group {group}: {pages} pages, items {len(items)}")
    return "\n".join(lines) + "\n"


def item_line(number, entry, rendering, groups):
    """One line per item: session, name, agent type, first and last row time, characters, pages, the groups that
    hold its pages (`-` for none)."""
    session = entry.get("session", "-")
    if rendering is None:
        return f"{number}. {session} {entry_label(entry)} {entry['agent_type']} GONE"
    pages = len(rendering.spans)
    span = "-"
    if rendering.first_time:
        span = f"{rendering.first_time} .. {rendering.last_time}"
    elif not pages:
        span = "no row in the window"
    return (f"{number}. {session} {entry_label(entry)} {entry['agent_type']} {span} {len(rendering.text)} chars "
            f"{pages} pages group {','.join(groups) or '-'}")


# ---- verbs ------------------------------------------------------------------------------------------------------

def new_run(args):
    """(run dict, notes) of a `list` with no `--run`."""
    scope = start_scope(args.sessions)
    for session_id in scope["explicit"] or [scope["current"]]:
        if not session_registry.session_transcripts(session_id):
            raise StopError(f"session {session_id} has no transcript under {session_registry.projects_dir()}")
    since_epoch = parse_bound(args.since, "--since") if args.since is not None else None
    until_epoch = parse_bound(args.until, "--until") if args.until is not None else None
    window_end = until_epoch if until_epoch is not None else datetime.datetime.now(datetime.timezone.utc).timestamp()
    if since_epoch is not None and since_epoch > window_end:
        raise StopError(f"--since {args.since} is later than the end of the window; the run would read nothing")
    run = {"run_id": read_run_store.new_run_id(), "scope": scope, "items": [], "groups": {}, "shared_hashes": [],
           "until": args.until, "since_epoch": since_epoch, "until_epoch": until_epoch,
           "until_recorded": False, "stored_files": []}
    files, notes = discover(run)
    holds_current = scope["current"] in {transcript.session_id for transcript in files.transcripts}
    if holds_current and args.until is None:
        now = datetime.datetime.now(datetime.timezone.utc)
        run["until"] = iso_time.utc_millisecond_text(now)
        run["until_epoch"] = epoch_of_timestamp(run["until"])
        run["until_recorded"] = True
    add_discovered(run, files)
    return run, notes


def require_pages(args, run, renderings):
    """Stop a new run that has no page to read, before any state is written. A transcript with no rendering is gone or
    unreadable, not empty: the run goes on, `list` shows it as GONE and `check` names it."""
    if counted_transcripts(run, renderings):
        return
    if any(rendering.spans for rendering in renderings.values()):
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
        renderings = settle(run, freeze_shared=False)
    else:
        run, notes = new_run(args)
        renderings = settle(run, freeze_shared=True)
        require_pages(args, run, renderings)
    read_run_store.write_run(run["run_id"], run)
    if emit(list_text(run, renderings, notes)):
        return DONE
    print("stdout could not be written; the list is not shown (the run is saved)", file=sys.stderr)
    return STOPPED


def find_item(run, target):
    """The entry that `target` names: an item id, or the file name of one transcript. None when it names none; a file
    name that two transcripts share is a stop."""
    for entry in run["items"]:
        if entry["item"] == target:
            return entry
    transcripts = [entry for entry in run["items"] if entry["kind"] == TRANSCRIPT]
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


def group_pages(run, group, renderings):
    """[(entry, rendering, index)] for every page of the group, in order of its ranges."""
    pages = []
    for item, first, last in run["groups"][group]:
        entry = next(candidate for candidate in run["items"] if candidate["item"] == item)
        rendering = require_rendering(run, entry, renderings)
        end_page = min(last, len(rendering.spans))
        pages.extend((entry, rendering, index) for index in range(first - 1, end_page))
    return pages


def require_rendering(run, entry, renderings):
    """The Rendering of an item, or a stop that names it when its file or text is gone."""
    rendering = renderings.get(entry["item"])
    if rendering is None:
        raise StopError(f"{entry_label(entry)} is gone from the disk; `check {run['run_id']}` names it")
    return rendering


def reader_verdicts(rows):
    """{print id: verdict} for each print with no `lost` row, from a look at its reader. Writes nothing. `rows` is the
    list from `read_log_rows`."""
    prints = read_run_store.unlost_prints(rows)
    return reader_compaction.look_up(prints)


def not_held_ids(verdicts):
    """The print ids whose verdict says that no transcript holds the print."""
    return {print_id for print_id, verdict in verdicts.items() if verdict == reader_compaction.NO_TRANSCRIPT_HOLDS}


def next_target(rows, pages, not_held):
    """The (entry, rendering, index) page that `next` works on: a printed page of the group with no quote, else the
    first page with no valid print and quote; None when every page is read."""
    first = None
    for entry, rendering, index in pages:
        body = rendering.bodies()[index]
        reason = read_run_store.unread_reason(rows, entry["item"], index + 1, body, not_held)
        if reason is None:
            continue
        if reason == read_run_store.NO_QUOTE:
            return entry, rendering, index
        if first is None:
            first = (entry, rendering, index)
    return first


def cmd_next(args):
    run = read_run_store.load_run(args.run)
    if args.group not in run["groups"]:
        raise StopError(f"run {args.run} has no group {args.group}; groups: {', '.join(run['groups'])}")
    members = {item for item, _first, _last in run["groups"][args.group]}
    renderings = render_run(run, members)
    pages = group_pages(run, args.group, renderings)
    quote = read_quote(args.quote)
    run_rows = read_run_store.read_log_rows(args.run)
    verdicts = reader_verdicts(run_rows)
    not_held = not_held_ids(verdicts)
    while True:
        rows = read_run_store.index_rows(read_run_store.read_log_rows(args.run))
        target = next_target(rows, pages, not_held)
        if target is None:
            return emit_result(f"group {args.group} is done: every page was printed and quoted\n")
        entry, rendering, index = target
        body = rendering.bodies()[index]
        footer = next_footer(args.run, args.group, body)
        if not read_run_store.is_printed(rows, entry["item"], index + 1, body, not_held):
            if quote is not None:
                raise StopError("no printed page waits for a quote; run `next` without --quote first")
            return print_and_record(args.run, entry, rendering, index, footer)
        problem = transcript_pages.check_quote(body, quote)
        if problem:
            note = f"NEEDS A QUOTE for page {index + 1} of {entry_label(entry)}: {problem}. The page again:\n"
            print_and_record(args.run, entry, rendering, index, footer, prefix=note)
            return STOPPED
        read_run_store.record_quote(args.run, entry["item"], index + 1, quote, body)
        quote = None


def require_page(run, entry, page):
    """The Rendering of one item, when it still renders and holds page `page`; else a stop."""
    rendering = require_rendering(run, entry, render_run(run, {entry["item"]}))
    if not 1 <= page <= len(rendering.spans):
        raise StopError(f"{entry_label(entry)} has {len(rendering.spans)} pages; there is no page {page}")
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
    footer = show_footer(args.run, entry, page, body, len(rendering.spans))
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
    entry = {"item": f"ref:{args.target}", "kind": "repeat", "agent_type": "repeat"}
    footer = f"=== part {part} of {len(pieces.spans)} of ref {args.target}; this print makes no page read"
    if part < len(pieces.spans):
        footer += f"; next part: {SCRIPT} show {args.run} {args.target} {part + 1}"
    footer += " ==="
    return print_and_record(args.run, entry, pieces, part - 1, footer)


def find_ref_text(run, ref):
    """The whole text of the block or row that `ref` names, by rendering the run again."""
    renderings = render_run(run)
    for rendering in renderings.values():
        if ref in rendering.blocks:
            return rendering.blocks[ref]
    for digest in run["shared_hashes"]:
        if transcript_pages.ref_of(digest) == ref:
            for rendering in renderings.values():
                if digest in rendering.shared_texts:
                    return rendering.shared_texts[digest]
            raise StopError(f"no transcript of run {run['run_id']} holds the shared block {ref} any more")
    raise StopError(f"{ref} is neither a transcript of run {run['run_id']} nor a ref of one of its repeats")


def cmd_quote(args):
    run = read_run_store.load_run(args.run)
    entry = require_item(run, args.transcript)
    rendering = require_page(run, entry, args.page)
    body = rendering.bodies()[args.page - 1]
    run_rows = read_run_store.read_log_rows(args.run)
    not_held = not_held_ids(reader_verdicts(run_rows))
    rows = read_run_store.index_rows(run_rows)
    if not read_run_store.is_printed(rows, entry["item"], args.page, body, not_held):
        raise StopError(f"page {args.page} of {entry_label(entry)} was not printed as it renders now; `show` it first")
    quote = read_quote(args.quote)
    problem = transcript_pages.check_quote(body, quote)
    if problem:
        raise StopError(f"quote refused for page {args.page}: {problem}")
    read_run_store.record_quote(args.run, entry["item"], args.page, quote, body)
    return emit_result(f"quote accepted for page {args.page} of {entry_label(entry)}\n")


def new_items_with_rows(run, candidates):
    """(entries, named) of the new transcript entries: those that hold a row in the run's window (one with none has
    nothing to read; one that cannot be read counts as new), and the (session, name) pairs of the stored files that
    every readable new transcript names, in the window or out of it."""
    found = []
    named = set()
    for entry in candidates:
        rendering = render_entry(run, entry)
        if counts_as_transcript(rendering):
            found.append(entry)
        if rendering is not None:
            named.update((entry["session"], name) for name in rendering.named_stored)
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


def look_up_readers(run_id):
    """Look up the reader of each print that has no `lost` row, append one `lost` row for each print a compaction
    followed, and return {print id: verdict}."""
    rows = read_run_store.read_log_rows(run_id)
    prints = read_run_store.unlost_prints(rows)
    verdicts = reader_compaction.look_up(prints)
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


def counts_as_transcript(rendering):
    """Whether a transcript counts in `transcripts: N` and `read X of Y`: it has a page, or it is gone or unreadable
    (no rendering). One with no row in the window has nothing to read and is left out."""
    return rendering is None or bool(rendering.spans)


def counted_transcripts(run, renderings):
    """The transcript entries of the run that count in `transcripts: N` and `read X of Y`."""
    return [entry for entry in run["items"]
            if entry["kind"] == TRANSCRIPT and counts_as_transcript(renderings.get(entry["item"]))]


def judge_items(run, run_id, known, renderings, rows, verdicts, not_held):
    """The CheckTally of the run's items. A stored item that `check` just found is named as new; the caller adds the
    new transcripts."""
    covered = page_groups.covered_pages(run["groups"])
    problems = []
    read_pages = 0
    total_pages = 0
    not_looked_up = 0
    unread_transcripts = set()
    for entry in run["items"]:
        if entry["item"] not in known:
            problems.append(new_line(entry, run_id))
            continue
        rendering = renderings.get(entry["item"])
        if rendering is None:
            problems.append(f"{entry_label(entry)} ({entry['agent_type']}): gone from the disk since it was listed")
            unread_transcripts.add(entry["item"])
            continue
        unread = unread_pages(entry, rendering, rows, covered, not_held)
        read_pages += len(rendering.spans) - len(unread)
        total_pages += len(rendering.spans)
        not_looked_up += pages_not_looked_up(entry, rendering, rows, unread, verdicts, not_held)
        if unread:
            unread_transcripts.add(entry["item"])
            problems.append(unread_line(entry, unread, run["groups"]))
    return CheckTally(problems, read_pages, total_pages, not_looked_up, unread_transcripts)


def check_text(run, tally, transcripts, notes):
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
        return "\n".join([f"INCOMPLETE: {count}", *note_lines, *tally.problems, bench]) + "\n"
    return "\n".join([f"{count}, every read page quoted", *note_lines, bench]) + "\n"


def cmd_check(args):
    run = read_run_store.load_run(args.run)
    files, notes = discover(run)
    known = {entry["item"] for entry in run["items"]}
    new_entries = new_transcript_entries(run, files)
    new_items, named_by_new = new_items_with_rows(run, new_entries)
    apply_file_facts(run, files)
    renderings = render_settled(run, freeze_shared=False, named_by_new=named_by_new)
    verdicts = look_up_readers(args.run)
    not_held = not_held_ids(verdicts)
    rows = read_run_store.index_rows(read_run_store.read_log_rows(args.run))
    tally = judge_items(run, args.run, known, renderings, rows, verdicts, not_held)
    for entry in new_items:
        tally.unread_transcripts.add(entry["item"])
        tally.problems.append(new_line(entry, args.run))
    if not tally.problems and not tally.total_pages:
        tally.problems.append("the run has no page to read")
    listed = counted_transcripts(run, renderings)
    text = check_text(run, tally, listed + new_items, notes)
    if tally.problems:
        emit_result(text)
        return STOPPED
    return emit_result(text)


def new_line(entry, run_id):
    """The check line of an item that the run's list did not hold."""
    return (f"{entry_label(entry)} ({entry['agent_type']}): new since the run's list; "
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
    return f"{entry_label(entry)} ({entry['agent_type']}): unread {'; '.join(parts)}"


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
    checking = commands.add_parser("check", help="exit 0 only when every page was read")
    checking.add_argument("run")
    return parser


VERBS = {"list": cmd_list, "next": cmd_next, "show": cmd_show, "quote": cmd_quote, "check": cmd_check}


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
