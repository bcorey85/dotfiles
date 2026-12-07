#!/usr/bin/env python3
"""queue_ticket.py: write a lane ticket from GitHub issues, or from agent-evals queue items.

Usage: queue_ticket.py <ticket path> <issue>... [--repo owner/name]
       queue_ticket.py <ticket path> <slug>...

An issue is a number, an issue url or `owner/name#n`; a bare number is read in --repo, else in $GH_QUEUE_REPO. A slug
names ~/agent-evals/queue/<slug>.md. One ticket takes refs of one kind. The ticket gets one `Source:` line per item,
each item's text under its title, one criteria list in ref order and the issue comments. Prints the ticket's owner
record as one JSON line. Exit 0 written; exit 2 nothing written (the ticket exists, gh cannot read an issue, a ref is bad or
repeated, or an item breaks the form)."""
import argparse
import json
import os
import pathlib
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1] / "lib")]
import plan_format
import queue_ticket_text
import script_utils

REPO_ENV = "GH_QUEUE_REPO"
ISSUE_ADVICE = "nothing written; fix the issue or check gh access, then rerun. Do not write the ticket by hand."
LOGIN_ADVICE = "nothing written; run `gh auth login`, then rerun. Do not write the ticket by hand."
SLUG_ADVICE = ("nothing written; fix the item or update ~/agent-evals, then rerun. "
               "Do not write the ticket by hand.")


def refuse(reason, advice):
    print(f"queue_ticket: {reason}", file=sys.stderr)
    print(advice, file=sys.stderr)
    return 2


def refusal_advice(error, refs):
    if getattr(error, "needs_login", False):
        return LOGIN_ADVICE
    if any(queue_ticket_text.is_issue_ref(ref) for ref in refs):
        return ISSUE_ADVICE
    return SLUG_ADVICE


def read_arguments(argv):
    parser = argparse.ArgumentParser(prog="queue_ticket.py", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("ticket", help="the ticket file to write")
    parser.add_argument("refs", nargs="+", help="GitHub issues, or queue slugs")
    parser.add_argument("--repo", help=f"owner/name that a bare issue number is read in (default ${REPO_ENV})")
    return parser.parse_args(argv)


def main(argv):
    arguments = read_arguments(argv[1:])
    ticket_path = pathlib.Path(arguments.ticket).expanduser()
    if ticket_path.exists() or ticket_path.is_symlink():
        return refuse(f"{ticket_path} already exists; keep it as the ticket, or move it away and rerun",
                      "nothing written.")

    default_repo = arguments.repo or os.environ.get(REPO_ENV)
    try:
        text, owner = queue_ticket_text.build_ticket(ticket_path, arguments.refs, default_repo)
    except plan_format.PlanFormatError as error:
        return refuse(str(error), refusal_advice(error, arguments.refs))

    ticket_path.parent.mkdir(parents=True, exist_ok=True)
    script_utils.write_text_atomically(ticket_path, text)
    print(json.dumps(owner))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
