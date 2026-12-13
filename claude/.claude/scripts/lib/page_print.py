"""page_print.py: the text of one page print of a hillclimb run: header, body and footer, and the size limit that keeps
a print inside one Bash result. Owner of page print text. Import it; never word a header or footer another way.
Standard library aside, `harness_limits`, `read_run_store`, `run_rendering`, `script_utils` and `transcript_pages`."""

import harness_limits
import read_run_store
import run_rendering
import script_utils
import transcript_pages

SCRIPT = "hillclimb_reads.py"
# A print stays this far under the size at which the harness stores a Bash result.
PRINT_BYTES = harness_limits.BASH_RESULT_BYTES - 1000
LABEL_CHARS = 120
AGENT_TYPE_CHARS = 80


class PrintTooLarge(read_run_store.RunStoreError):
    """A page print above PRINT_BYTES. The message names the item, the page and the size."""


def left_out_lines(left_out):
    """One line per kind left out, with rows and bytes; none when nothing was."""
    return [f"left out: {kind}: {rows} rows, {size} bytes" for kind, (rows, size) in sorted(left_out.items())]


def left_out_summary(left_out):
    """The one line of page 1 that counts what was left out; None when nothing was."""
    if not left_out:
        return None
    total_rows = 0
    total_bytes = 0
    for rows, size in left_out.values():
        total_rows += rows
        total_bytes += size
    return f"left out: {len(left_out)} kinds, {total_rows} rows, {total_bytes} bytes; list gives each kind"


def page_text(run_id, entry, rendering, index, footer, print_id, group_first_page=1):
    """The whole print of page `index` (0-based) of an item: header (with the print id), body, footer, escaped as it
    is written. Raises PrintTooLarge above PRINT_BYTES."""
    total = len(rendering.spans)
    label = script_utils.capped_text(run_rendering.entry_label(entry), LABEL_CHARS)
    agent_type = script_utils.capped_text(entry["agent_type"], AGENT_TYPE_CHARS)
    header = (
        f"=== run {run_id} · {label} · {agent_type} · page {index + 1} of {total}"
        f" · {read_run_store.print_mark(print_id)}"
    )
    span = rendering.row_span(index)
    if span:
        header += f" · rows #{span[0]}-#{span[1]}"
    lines = [header + " ==="]
    if group_first_page > 1:
        lines.append(
            f"mid-transcript group: starts at page {group_first_page}; "
            f"earlier pages 1-{group_first_page - 1} are outside this group"
        )
    if index == 0:
        summary = left_out_summary(rendering.left_out)
        if summary:
            lines.append(summary)
    body = rendering.bodies()[index]
    separator = "" if body.endswith("\n") else "\n"
    text = transcript_pages.escape_text("\n".join(lines) + "\n" + body + separator + footer + "\n")
    size = transcript_pages.utf8_size(text)
    if size > PRINT_BYTES:
        raise PrintTooLarge(
            f"the print of page {index + 1} of {entry['item']} is {size} bytes, above the limit of "
            f"{PRINT_BYTES}; the page was not printed and no print of it is recorded"
        )
    return text


def repeat_footer(run_id, ref, part, total):
    footer = f"=== part {part} of {total} of ref {ref}; this print makes no page read"
    if part < total:
        footer += f"; next part: {SCRIPT} show {run_id} {ref} {part + 1}"
    return footer + " ==="


def quote_wanted(body):
    """What a quote of the page `body` must be, as the footers word it."""
    if len(body) < transcript_pages.QUOTE_MIN_CHARS:
        return "the whole body of this page"
    return (
        f"an exact quote of at least {transcript_pages.QUOTE_MIN_CHARS} characters from the last "
        f"{transcript_pages.QUOTE_TAIL_CHARS:,} characters of the body of this page"
    )


def next_footer(run_id, group, body):
    return f"=== next: {SCRIPT} next {run_id} {group} --quote - ({quote_wanted(body)}) ==="


def show_footer(run_id, entry, page, body, total):
    label = run_rendering.entry_label(entry)
    footer = f"=== to count this page read: {SCRIPT} quote {run_id} {label} {page} --quote - ({quote_wanted(body)})"
    if page < total:
        footer += f"; next page: {SCRIPT} show {run_id} {label} {page + 1}"
    return footer + " ==="
