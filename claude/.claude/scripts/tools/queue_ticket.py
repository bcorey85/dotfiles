#!/usr/bin/env python3
"""queue_ticket.py: write a lane ticket from GitHub issues.

Usage: queue_ticket.py [<ticket path>] <issue>... [--repo owner/name]

With no ticket path, the ticket is `00-ticket.md` in the folder `resolve-task-dir.sh --branch-home` names, which
`resolve-task-dir.sh` with no argument (so `review_driver.py --criteria ''`) resolves.

An issue is a number, an issue url or `owner/name#n`; a bare number is read in --repo, else in $GH_QUEUE_REPO. The
ticket gets one `Source:` line per issue, each issue's text under its title, one criteria list in ref order and the
issue comments. Prints the ticket's owner record as one JSON line; when the issues hold no criteria, stderr names the
step that drafts them. Exit 0 written; exit 2 nothing written (the ticket exists, no branch folder, gh cannot read an
issue, a ref is not an issue or is repeated, or an issue breaks the form)."""
import argparse
import json
import os
import pathlib
import subprocess
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1] / "lib")]
import plan_format
import queue_ticket_text
import script_utils

REPO_ENV = "GH_QUEUE_REPO"
RESOLVER = pathlib.Path(__file__).resolve().parent / "resolve-task-dir.sh"
ISSUE_ADVICE = "nothing written; fix the issue or check gh access, then rerun. Do not write the ticket by hand."
LOGIN_ADVICE = "nothing written; run `gh auth login`, then rerun. Do not write the ticket by hand."


def refuse(reason, advice):
    print(f"queue_ticket: {reason}", file=sys.stderr)
    print(advice, file=sys.stderr)
    return 2


def refusal_advice(error):
    if getattr(error, "needs_login", False):
        return LOGIN_ADVICE
    return ISSUE_ADVICE


def read_arguments(argv):
    parser = argparse.ArgumentParser(prog="queue_ticket.py", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("words", nargs="+", metavar="[ticket] issue",
                        help="the ticket file to write (default: the branch's plan folder), then GitHub issues: a "
                             "number, an issue url or owner/name#n")
    parser.add_argument("--repo", help=f"owner/name that a bare issue number is read in (default ${REPO_ENV})")
    return parser.parse_args(argv)


def branch_ticket_path():
    """The ticket path in the branch's plan folder, or None with the resolver's reason printed."""
    done = subprocess.run(["bash", str(RESOLVER), "--branch-home"], capture_output=True, text=True, check=False)
    if done.returncode != 0:
        print(f"queue_ticket: {done.stderr.strip()}", file=sys.stderr)
        return None
    return pathlib.Path(done.stdout.strip()) / plan_format.TICKET_FILE_NAME


def main(argv):
    arguments = read_arguments(argv[1:])
    words = arguments.words
    if queue_ticket_text.is_issue_ref(words[0]):
        ticket_path = branch_ticket_path()
        if ticket_path is None:
            return refuse("no plan folder for this branch; pass the ticket path", "nothing written.")
        refs = words
    else:
        if len(words) < 2:
            return refuse(f"`{words[0]}` is not a GitHub issue and no issue follows it", "nothing written.")
        ticket_path = pathlib.Path(words[0]).expanduser()
        refs = words[1:]
    if ticket_path.exists() or ticket_path.is_symlink():
        return refuse(f"{ticket_path} already exists; keep it as the ticket, or move it away and rerun",
                      "nothing written.")

    default_repo = arguments.repo or os.environ.get(REPO_ENV)
    try:
        text, owner = queue_ticket_text.build_ticket(ticket_path, refs, default_repo)
    except plan_format.PlanFormatError as error:
        return refuse(str(error), refusal_advice(error))

    ticket_path.parent.mkdir(parents=True, exist_ok=True)
    script_utils.write_text_atomically(ticket_path, text)
    print(json.dumps(owner))
    if owner["owner"] == plan_format.CRITERIA_OWNER_PLAN:
        print(f"queue_ticket: the issues hold no criteria; {plan_format.draft_criteria_step(ticket_path)}",
              file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
