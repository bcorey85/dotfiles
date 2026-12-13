"""run_rendering.py: the items of a hillclimb run (transcripts and stored results) rendered into pages, one transcript
at a time. A transcript prints only the rows near its anchors (`transcript_anchors`). A pass yields `(entry, rendering
or None)` and drops the rendering before it makes the next one; each consumer deletes its own name for it. A rendering
of None means the item's file or text is gone. A transcript last written before the run's window is not opened: it
renders as an empty text. The page pass keeps the stored names (`PassFacts`) until it ends, and its caller's `fold`
keeps the `ItemSummary` of each item, which holds no text. Standard library, `number_runs`, `page_groups`,
`read_run_store`, `run_transcripts`, `transcript_anchors` and `transcript_pages`."""

import collections
import pathlib
from typing import NamedTuple

import number_runs
import page_groups
import read_run_store
import run_transcripts
import transcript_anchors
import transcript_pages

TRANSCRIPT = "transcript"
STORED = "stored result"
SAME_NAME_NOTE = "\n[same name in another project folder]\n"


class ItemSummary(NamedTuple):
    """What the caller of a page pass keeps of one rendering. `page_chars` holds the length of each
    page; `opened` is False for a transcript that was not read because it was last written before
    the window."""

    chars: int
    page_chars: tuple
    first_time: str | None
    last_time: str | None
    left_out: dict
    named_stored: frozenset
    opened: bool


class PassFacts:
    """What the transcripts of one pass named: the stored files (session, name)."""

    def __init__(self, named_stored=()):
        self.named_stored = set(named_stored)

    def take(self, entry, rendering):
        self.named_stored.update((entry["session"], name) for name in rendering.named_stored)


def summarize(run, entry, rendering):
    """The ItemSummary of a rendering; None for a rendering of None (gone)."""
    if rendering is None:
        return None
    opened = not (entry["kind"] == TRANSCRIPT and is_stale(run, entry))
    page_chars = tuple(len(body) for body in rendering.bodies())
    return ItemSummary(
        len(rendering.text),
        page_chars,
        rendering.first_time,
        rendering.last_time,
        {kind: list(found) for kind, found in rendering.left_out.items()},
        frozenset(rendering.named_stored),
        opened,
    )


def is_stale(run, entry):
    """Whether a transcript's file was last written before the run's window."""
    return run_transcripts.written_before(pathlib.Path(entry["path"]), run["since_epoch"])


def counts_as_transcript(summary):
    """Whether a transcript counts in `transcripts: N` and `read X of Y`: it has a page, or it is gone (no summary).
    One with no row in the window has nothing to read and is left out."""
    return summary is None or bool(summary.page_chars)


def transcript_entries(run):
    return [entry for entry in run["items"] if entry["kind"] == TRANSCRIPT]


def run_window(run):
    return transcript_pages.Window(run["since_epoch"], run["until_epoch"])


def counted_transcripts(run, summaries):
    """The transcript entries of the run that count in `transcripts: N` and `read X of Y`."""
    return [entry for entry in transcript_entries(run) if counts_as_transcript(summaries.get(entry["item"]))]


def set_labels(run):
    """Name each transcript by its file name, or by its item id when two transcripts share the file name."""
    transcripts = transcript_entries(run)
    names = collections.Counter(pathlib.Path(entry["path"]).name for entry in transcripts)
    for entry in transcripts:
        name = pathlib.Path(entry["path"]).name
        entry["label"] = name if names[name] == 1 else entry["item"]


def entry_label(entry):
    """The name of an item as the reader types it."""
    if entry.get("label"):
        return entry["label"]
    if entry["kind"] == TRANSCRIPT:
        return pathlib.Path(entry["path"]).name
    return entry["item"]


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
        return SAME_NAME_NOTE.join(texts)

    return read


def read_stored_text(stored_path):
    """The text of a stored file; None when it cannot be read."""
    try:
        return pathlib.Path(stored_path).read_bytes().decode("utf-8", errors="surrogateescape")
    except OSError:
        return None


def render_transcript_entry(run, entry):
    """The Rendering of one transcript entry as the run's window reads it; an empty one when the file is stale; None
    when the file cannot be read."""
    if is_stale(run, entry):
        return transcript_pages.plain_rendering("")
    window = run_window(run)
    try:
        transcript_path = pathlib.Path(entry["path"])
        status = transcript_path.stat()
        raw = transcript_path.read_bytes()
        saved = entry.get("shown")
        shown = _shown_rows(entry, status, raw, window)
    except OSError:
        return None
    if entry["shown"] != saved:
        read_run_store.save_shown(run["run_id"], entry["item"], entry["shown"])
    return transcript_pages.render_transcript(raw, window, stored_reader(entry["session"]), shown)


def _shown_rows(entry, status, raw, window):
    """The shown rows saved in the entry, scanned again and saved in it when the file's size or mtime changed."""
    file_key = [status.st_size, status.st_mtime_ns]
    saved = entry.get("shown")
    if saved and saved["file_key"] == file_key:
        return number_runs.numbers_of(saved["rows"])
    shown = transcript_anchors.shown_rows(pathlib.Path(entry["path"]), raw, window)
    entry["shown"] = {"file_key": file_key, "rows": number_runs.runs_of(shown)}
    return shown


def iter_transcripts(run, entries, facts=None):
    """Yield `(entry, rendering or None)` for each transcript entry, one rendering alive at a time; `facts` (a
    PassFacts) takes what each names."""
    for entry in entries:
        rendering = render_transcript_entry(run, entry)
        if rendering is not None and facts is not None:
            facts.take(entry, rendering)
        yield entry, rendering
        del rendering


def render_one(run, entry):
    """The Rendering of one item of any kind; None when its file or text is gone."""
    if entry["kind"] == TRANSCRIPT:
        return render_transcript_entry(run, entry)
    text = read_stored_text(entry["path"])
    return None if text is None else transcript_pages.plain_rendering(text, undecodable=True)


def iter_others(run, entries):
    """Yield `(entry, rendering or None)` for each stored entry, one rendering alive at a time."""
    for entry in entries:
        rendering = render_one(run, entry)
        yield entry, rendering
        del rendering


def add_unnamed_stored(run, named):
    """Add an item for each stored file that no row of its session's transcripts names (`named`: (session, name)
    pairs)."""
    known = {entry["item"] for entry in run["items"]}
    for stored in sorted(run["stored_files"], key=lambda found: found["path"]):
        item = f"stored:{stored['project']}/{stored['session']}/{stored['name']}"
        if (stored["session"], stored["name"]) in named or item in known:
            continue
        run["items"].append(
            {"item": item, "kind": STORED, "session": stored["session"], "path": stored["path"], "agent_type": STORED}
        )
        known.add(item)


def page_pass(run, fold, named_by_new=(), include=None):
    """Render the run's items one at a time and call `fold(entry, rendering)` for each that `include` accepts (all
    when None), the transcripts first, then, after the unnamed stored files are added to the run, the stored items.
    `fold` keeps no rendering."""
    set_labels(run)
    facts = PassFacts(named_by_new)
    wanted = [entry for entry in transcript_entries(run) if include is None or include(entry)]
    for entry, rendering in iter_transcripts(run, wanted, facts):
        fold(entry, rendering)
        del rendering
    add_unnamed_stored(run, facts.named_stored)
    rest = [entry for entry in run["items"] if entry["kind"] != TRANSCRIPT and (include is None or include(entry))]
    for entry, rendering in iter_others(run, rest):
        fold(entry, rendering)
        del rendering


def settle(run):
    """Render the pages, add the unnamed stored files and give new items their group. Returns {item id: ItemSummary or
    None}; None is a gone item."""
    summaries = {}

    def fold(entry, rendering):
        summaries[entry["item"]] = summarize(run, entry, rendering)

    page_pass(run, fold)
    assign_groups(run, summaries)
    return summaries


def start_key(entry, summaries):
    """The sort key of an item in start order: its first row time, items with no row last."""
    summary = summaries.get(entry["item"])
    first_time = summary.first_time if summary else None
    return (first_time or "~", entry["item"])


def group_kind(entry):
    """The page_groups kind of an item: top-level, or subagent and stored."""
    if entry.get("top_level"):
        return page_groups.TOP_LEVEL_KIND
    return page_groups.OTHER_KIND


def assign_groups(run, summaries):
    """Give every page that no group holds a group (`page_groups.add_groups`): top-level transcripts in run order,
    then the rest in start order. Groups already in the run never change."""
    in_order = [entry for entry in run["items"] if group_kind(entry) != page_groups.OTHER_KIND]
    others = [entry for entry in run["items"] if group_kind(entry) == page_groups.OTHER_KIND]
    others.sort(key=lambda entry: start_key(entry, summaries))
    items = []
    for entry in in_order + others:
        summary = summaries.get(entry["item"])
        if summary is not None:
            kind = group_kind(entry)
            items.append(page_groups.ItemPages(entry["item"], kind, summary.page_chars))
    run["groups"] = page_groups.add_groups(run["groups"], items)


def item_groups(run):
    """{item id: [group names that hold a page of it]}, in group order."""
    found = collections.defaultdict(list)
    for name, ranges in run["groups"].items():
        for item, _first, _last in ranges:
            if name not in found[item]:
                found[item].append(name)
    return found
