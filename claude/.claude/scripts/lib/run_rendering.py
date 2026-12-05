"""run_rendering.py: the items of a hillclimb run (transcripts, stored results, shared blocks) rendered into pages, one
transcript at a time. A pass yields `(entry, rendering or None)` and drops the rendering before it makes the next one;
each consumer deletes its own name for it. A rendering of None means the item's file or text is gone. A transcript last
written before the run's window is not opened: it renders as an empty text. The hash pass keeps a count and the
smallest item id for each block digest. The page pass keeps the shared block texts and stored names (`PassFacts`)
until it ends, and its caller's `fold` keeps the `ItemSummary` of each item, which holds no text. Standard
library, `page_groups`, `run_transcripts` and `transcript_pages`."""
import collections
import pathlib
from typing import NamedTuple

import page_groups
import run_transcripts
import transcript_pages

TRANSCRIPT = "transcript"
STORED = "stored result"
SHARED = "shared block"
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
    turn_pages: tuple = ()


class PassFacts:
    """What the transcripts of one pass named: the stored files (session, name) and the text of each shared block."""

    def __init__(self, named_stored=()):
        self.named_stored = set(named_stored)
        self.shared_texts = {}

    def take(self, entry, rendering):
        self.named_stored.update((entry["session"], name) for name in rendering.named_stored)
        for digest, text in rendering.shared_texts.items():
            self.shared_texts.setdefault(digest, text)


def summarize(run, entry, rendering):
    """The ItemSummary of a rendering; None for a rendering of None (gone)."""
    if rendering is None:
        return None
    opened = not (entry["kind"] == TRANSCRIPT and is_stale(run, entry))
    page_chars = tuple(len(body) for body in rendering.bodies())
    return ItemSummary(len(rendering.text), page_chars, rendering.first_time,
                       rendering.last_time, {kind: list(found) for kind, found in rendering.left_out.items()},
                       frozenset(rendering.named_stored), opened, rendering.turn_pages)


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


def render_transcript_entry(run, entry, shared_hashes=None):
    """The Rendering of one transcript entry as the run's window and frozen shared hashes read it (`shared_hashes`
    replaces them); an empty one when the file is stale; None when the file cannot be read."""
    if is_stale(run, entry):
        return transcript_pages.plain_rendering("")
    window = run_window(run)
    shared = frozenset(run["shared_hashes"]) if shared_hashes is None else shared_hashes
    try:
        raw = pathlib.Path(entry["path"]).read_bytes()
    except OSError:
        return None
    return transcript_pages.render_transcript(raw, window, shared, stored_reader(entry["session"]))


def iter_transcripts(run, entries, facts=None, shared_hashes=None):
    """Yield `(entry, rendering or None)` for each transcript entry, one rendering alive at a time; `facts` (a
    PassFacts) takes what each names."""
    for entry in entries:
        rendering = render_transcript_entry(run, entry, shared_hashes)
        if rendering is not None and facts is not None:
            facts.take(entry, rendering)
        yield entry, rendering
        del rendering


def shared_text(run, entry, collected=None):
    """The text of a shared block. With `collected` given, the text it holds, or None: no transcript is rendered, so a
    caller passes it only when it is complete or holds the digest. Without it, the holder transcript is rendered
    first, then the others one at a time. None when no transcript holds it any more."""
    digest = entry["digest"]
    if collected is not None:
        return collected.get(digest)
    holder = [found for found in transcript_entries(run) if found["item"] == entry["holder"]]
    others = [found for found in transcript_entries(run) if found["item"] != entry["holder"]]
    for _entry, rendering in iter_transcripts(run, holder + others):
        text = rendering.shared_texts.get(digest) if rendering is not None else None
        del rendering
        if text is not None:
            return text
    return None


def render_one(run, entry, collected=None):
    """The Rendering of one item of any kind; None when its file or text is gone."""
    if entry["kind"] == TRANSCRIPT:
        return render_transcript_entry(run, entry)
    if entry["kind"] == STORED:
        text = read_stored_text(entry["path"])
        return None if text is None else transcript_pages.plain_rendering(text, undecodable=True)
    text = shared_text(run, entry, collected)
    return None if text is None else transcript_pages.plain_rendering(text)


def iter_others(run, entries, collected):
    """Yield `(entry, rendering or None)` for each stored and shared entry, one rendering alive at a time."""
    for entry in entries:
        rendering = render_one(run, entry, collected)
        yield entry, rendering
        del rendering


def hash_pass(run):
    """{digest: [number of transcripts, smallest item id]} over the run's transcripts, rendered with no shared block."""
    holders = {}
    for entry, rendering in iter_transcripts(run, transcript_entries(run), shared_hashes=frozenset()):
        if rendering is not None:
            for digest in rendering.block_hashes:
                found = holders.setdefault(digest, [0, entry["item"]])
                found[0] += 1
                found[1] = min(found[1], entry["item"])
        del rendering
    return holders


def add_shared_items(run, holders):
    """Freeze the blocks that SHARED_MIN_TRANSCRIPTS transcripts or more hold, as hashes, and add one item for each,
    with the smallest item id of the transcripts that hold it."""
    minimum = transcript_pages.SHARED_MIN_TRANSCRIPTS
    digests = sorted(digest for digest, (count, _holder) in holders.items() if count >= minimum)
    run["shared_hashes"] = digests
    for digest in digests:
        run["items"].append({"item": transcript_pages.shared_item_id(digest), "kind": SHARED,
                             "digest": digest, "agent_type": SHARED, "holder": holders[digest][1]})


def add_unnamed_stored(run, named):
    """Add an item for each stored file that no row of its session's transcripts names (`named`: (session, name)
    pairs)."""
    known = {entry["item"] for entry in run["items"]}
    for stored in sorted(run["stored_files"], key=lambda found: found["path"]):
        item = f"stored:{stored['project']}/{stored['session']}/{stored['name']}"
        if (stored["session"], stored["name"]) in named or item in known:
            continue
        run["items"].append({"item": item, "kind": STORED, "session": stored["session"], "path": stored["path"],
                             "agent_type": STORED})
        known.add(item)


def page_pass(run, fold, named_by_new=(), include=None):
    """Render the run's items one at a time and call `fold(entry, rendering)` for each that `include` accepts (all
    when None), the transcripts first, then, after the unnamed stored files are added to the run, the stored and
    shared items. `fold` keeps no rendering."""
    set_labels(run)
    facts = PassFacts(named_by_new)
    wanted = [entry for entry in transcript_entries(run) if include is None or include(entry)]
    for entry, rendering in iter_transcripts(run, wanted, facts):
        fold(entry, rendering)
        del rendering
    add_unnamed_stored(run, facts.named_stored)
    rest = [entry for entry in run["items"]
            if entry["kind"] != TRANSCRIPT and (include is None or include(entry))]
    for entry, rendering in iter_others(run, rest, facts.shared_texts):
        fold(entry, rendering)
        del rendering


def settle(run, freeze_shared):
    """Make the hash pass (a new run only), render the pages, add the unnamed stored files and give
    new items their group. Returns {item id: ItemSummary or None}; None is a gone item."""
    if freeze_shared:
        add_shared_items(run, hash_pass(run))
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
    """The page_groups kind of an item: shared, top-level, or subagent and stored."""
    if entry["kind"] == SHARED:
        return page_groups.SHARED_KIND
    if entry.get("top_level"):
        return page_groups.TOP_LEVEL_KIND
    return page_groups.OTHER_KIND


def assign_groups(run, summaries):
    """Give every page that no group holds a group (`page_groups.add_groups`). Shared items pack first, then
    top-level transcripts in run order, then the rest in start order. Groups already in the run never change."""
    in_order = [entry for entry in run["items"] if group_kind(entry) != page_groups.OTHER_KIND]
    others = [entry for entry in run["items"] if group_kind(entry) == page_groups.OTHER_KIND]
    others.sort(key=lambda entry: start_key(entry, summaries))
    items = []
    for entry in in_order + others:
        summary = summaries.get(entry["item"])
        if summary is not None:
            kind = group_kind(entry)
            items.append(page_groups.ItemPages(entry["item"], kind, summary.page_chars, summary.turn_pages))
    run["groups"] = page_groups.add_groups(run["groups"], items)


def item_groups(run):
    """{item id: [group names that hold a page of it]}, in group order."""
    found = collections.defaultdict(list)
    for name, ranges in run["groups"].items():
        for item, _first, _last in ranges:
            if name not in found[item]:
                found[item].append(name)
    return found
