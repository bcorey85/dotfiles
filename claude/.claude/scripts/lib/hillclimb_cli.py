"""Command-line parser and dispatch for tools/hillclimb_reads.py."""

import argparse
import sys

import read_run_store
import transcript_pages


def make_reads_parser(reads):
    parser = argparse.ArgumentParser(
        prog=reads.SCRIPT,
        description=(reads.__doc__ or "") + "\n\n" + reads.HELP_NOTE,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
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
    saving.add_argument(
        "--json",
        action="append",
        metavar="JSON_LINE",
        help="one moment line; repeat it for each moment, in place of stdin",
    )
    checking = commands.add_parser("check", help="exit 0 only when every page was read and each group has a list")
    checking.add_argument("run")
    answering = commands.add_parser("steering", help="save an answer for each marked steering file")
    answering.add_argument("run")
    return parser


def run_cli(reads, verbs, argv=None):
    parser = make_reads_parser(reads)
    args = parser.parse_args(argv)
    try:
        return verbs[args.command](args)
    except reads.UsageError as error:
        parser.error(str(error))
    except (reads.StopError, read_run_store.RunStoreError) as error:
        message = transcript_pages.escape_text(str(error))
        print(f"{reads.SCRIPT}: {message}", file=sys.stderr)
        return reads.STOPPED
