"""page_groups.py: the page ranges of the groups of a hillclimb run. Pure: it reads no file and keeps no state.

A group is a list of page ranges `[item, first page, last page]` (pages from 1, both ends included). A group holds at
most MAX_GROUP_PAGES pages and at most MAX_GROUP_CHARS rendered characters, whichever is reached first. A transcript
longer than that is split into consecutive ranges, and a short range packs with the next ones of its kind. Kinds
never mix, and each kind names its groups with its own prefix and a number. A group's ranges never change: pages
that no group holds yet go to new groups. Standard library only."""
from typing import NamedTuple

MAX_GROUP_PAGES = 8
MAX_GROUP_CHARS = 180000
SHARED_KIND = "shared"
TOP_LEVEL_KIND = "t"
OTHER_KIND = "s"
KIND_ORDER = (SHARED_KIND, TOP_LEVEL_KIND, OTHER_KIND)
NO_GROUP_NAME = "none"


class ItemPages(NamedTuple):
    """An item of a run, its kind (SHARED_KIND, TOP_LEVEL_KIND or OTHER_KIND, which is also the prefix of its group
    names), the rendered characters of each of its pages, and optional 1-based turn-start pages."""
    item: str
    kind: str
    page_chars: tuple
    turn_pages: tuple = ()


def covered_pages(groups):
    """{item: the last page that some group holds} over all `groups` ({name: [[item, first, last], ...]})."""
    covered = {}
    for ranges in groups.values():
        for item, _first, last in ranges:
            covered[item] = max(covered.get(item, 0), last)
    return covered


def group_of_page(groups, item, page):
    """The name of the group that holds page `page` of `item`; NO_GROUP_NAME when none does."""
    for name, ranges in groups.items():
        for range_item, first, last in ranges:
            if range_item == item and first <= page <= last:
                return name
    return NO_GROUP_NAME


def add_groups(groups, items):
    """A new `groups` dict: every group of `groups` unchanged, then new groups for the pages that none holds. `items`
    is a list of ItemPages in the order in which they pack. Every page of every item is then in exactly one group."""
    result = {name: [list(found) for found in ranges] for name, ranges in groups.items()}
    covered = covered_pages(groups)
    for kind in KIND_ORDER:
        waiting = _waiting_items([entry for entry in items if entry.kind == kind], covered)
        for pages in _pack_items(waiting):
            result[_next_name(result, kind)] = _ranges_of(pages)
    return result


def _fits_one_group(pages):
    """Whether pages (a list of (item, page, characters)) fit one group."""
    return len(pages) <= MAX_GROUP_PAGES and sum(chars for _item, _page, chars in pages) <= MAX_GROUP_CHARS


def _waiting_items(items, covered):
    """[(pages_list, turn_pages_set)] for each item of `items` that has pages not held in `covered`, in order."""
    waiting = []
    for entry in items:
        item_pages = [(entry.item, page, entry.page_chars[page - 1])
                      for page in range(covered.get(entry.item, 0) + 1, len(entry.page_chars) + 1)]
        if item_pages:
            waiting.append((item_pages, set(entry.turn_pages)))
    return waiting


def _split_long_item(item_pages, turn_pages):
    """Split an item larger than one group into consecutive groups, cutting at turn-start pages when available."""
    chunks = []
    position = 0
    total = len(item_pages)
    while position < total:
        limit = position + 1
        while limit < total and _fits_one_group(item_pages[position:limit + 1]):
            limit += 1
        if limit < total and turn_pages:
            turn_cuts = [cut for cut in range(position + 1, limit + 1) if item_pages[cut][1] in turn_pages]
            if turn_cuts:
                limit = turn_cuts[-1]
        chunks.append(item_pages[position:limit])
        position = limit
    return chunks


def _pack_items(waiting):
    """Pack waiting items into groups: an item that fits one group is never split; longer items split between turns."""
    packs = []
    current = []
    for item_pages, turn_pages in waiting:
        if not _fits_one_group(item_pages):
            if current:
                packs.append(current)
                current = []
            packs.extend(_split_long_item(item_pages, turn_pages))
            continue
        if current and not _fits_one_group([*current, *item_pages]):
            packs.append(current)
            current = []
        current.extend(item_pages)
    if current:
        packs.append(current)
    return packs


def _ranges_of(pages):
    """The ranges [item, first, last] that join the consecutive pages of one item."""
    ranges = []
    for item, page, _chars in pages:
        if ranges and ranges[-1][0] == item and ranges[-1][2] == page - 1:
            ranges[-1][2] = page
        else:
            ranges.append([item, page, page])
    return ranges


def _next_name(groups, prefix):
    """The next unused name of the form `prefix` plus a number."""
    numbers = [int(name[len(prefix):]) for name in groups if name.startswith(prefix) and name[len(prefix):].isdigit()]
    return f"{prefix}{max(numbers, default=0) + 1}"
