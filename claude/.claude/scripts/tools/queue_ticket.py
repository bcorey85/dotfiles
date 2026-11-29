#!/usr/bin/env python3
"""queue_ticket.py: write a lane ticket from agent-evals queue items.

Usage: queue_ticket.py <ticket path> <slug>...

Each slug names ~/agent-evals/queue/<slug>.md. The ticket gets one `Source:` line per item, each item's text under its
title, and one criteria list in slug order. Prints the ticket's owner record as one JSON line. Exit 0 written; exit 2
nothing written (the ticket exists, or an item breaks the form)."""
import json
import pathlib
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1] / "lib")]
import plan_format
import queue_ticket_text
import script_utils


def refuse(reason, advice):
    print(f"queue_ticket: {reason}", file=sys.stderr)
    print(advice, file=sys.stderr)
    return 2


def main(argv):
    if len(argv) < 3:
        print(__doc__, file=sys.stderr)
        return 2

    ticket_path = pathlib.Path(argv[1]).expanduser()
    if ticket_path.exists() or ticket_path.is_symlink():
        return refuse(f"{ticket_path} already exists; keep it as the ticket, or move it away and rerun",
                      "nothing written.")

    try:
        text, owner = queue_ticket_text.build_ticket(ticket_path, argv[2:])
    except plan_format.PlanFormatError as error:
        return refuse(str(error), "nothing written; fix the item or update ~/agent-evals, then rerun. "
                                  "Do not write the ticket by hand.")

    ticket_path.parent.mkdir(parents=True, exist_ok=True)
    script_utils.write_text_atomically(ticket_path, text)
    real_path = str(ticket_path.resolve())
    record = json.dumps({**owner, "ticket": real_path})
    print(record)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
