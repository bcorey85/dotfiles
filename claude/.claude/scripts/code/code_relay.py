#!/usr/bin/env python3
"""Print the last stop of a /code or /fix fork for the main session to say word for word.

    python3 ~/.claude/scripts/code/code_relay.py

Run from the directory the Skill call ran in, after it returns. The fork writes every stop to a stop file in the run
folder (code_wait.phase_dir) before it hands back: /code to stop.md, /fix to review-stop.md. This prints
the newer one between USER TEXT markers. When stop.prev.md (the stop.md that phase_start moved aside) or
review-stop.prev.md (the review-stop.md that review_launch moved aside) is newer than both stop files, the run wrote
no new stop: it exits 1 and writes nothing, unless that stop is a bounced stop not yet relayed (below).
A stop with a `To go on:` line waits on the user: the rule says to make no other tool call. A stop without one is a
finished run: the rule says to go on with the invoking skill's next step when a skill the main session is running
invoked it, otherwise to make no other tool call. The relayed stop's name and mtime go in
<run folder>/relayed, so a second relay of the same stop exits 1.
Every exit 1 where the run wrote no new stop (no stop file, only a moved-aside stop.prev.md or
review-stop.prev.md, a stop relayed already) prints NO_STOP_RULE on stderr.
A relayed stop.md stop is also recorded for the session (lib/code_stop_record.py, with its `To go on:` line), and
that line gets the repo top after its first `resume` word unless the word right after `resume` is an absolute path.
A stop that waits on the user, in a tree whose source changed after the session's clean review (and no commit since),
is not relayed: the rule sends the main session back through the `To go on:` line to re-run the review round, and
`relayed` stays unwritten. The stop's stamp goes in <run folder>/bounced, so the same stop, relayed again after the
resume wrote no new stop, relays to the user with a first line in the USER TEXT block that says the tree changed
after the converged review. A bounced stop that phase_start has since moved to stop.prev.md, or review_launch to
review-stop.prev.md, relays the same way, from the moved file.
"""

import json
import os
import pathlib
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent),
                str(pathlib.Path(__file__).resolve().parent.parent / "lib")]
import code_stop_record
import code_wait
import iso_time
import review_credit
import script_utils
from stop_file_names import (
    MOVED_ASIDE_STOPS,
    PREVIOUS_STOP_FILES,
    STOP_FILE,
    STOP_FILES,
)

RELAYED_FILE = "relayed"
BOUNCED_FILE = "bounced"
GO_ON_PREFIX = "To go on:"
RESUME_WORD = "resume"
RULE = ("Say the text between the markers as your whole reply, word for word. Make no other tool call before the "
        "user's next message: no search, read, edit or check of the fork's work. A fix goes back through "
        "the stop's `To go on:` line.")
FINISHED_RULE = ("Say the text between the markers word for word. The run is finished: when a skill you are running "
                 "invoked this one, go on with that skill's next step; otherwise make no other tool call.")
RE_REVIEW_FEEDBACK = ("Re-run the review round on the current tree: files changed after the review "
                      "converged.")
RE_REVIEW_RULE = ("Do not say the stop. Run the command on the stop's `To go on:` line below with this feedback, "
                  f"then relay again.\nFeedback: {RE_REVIEW_FEEDBACK}\n")
UNREVIEWED_NOTE = "The tree changed after the converged review; this stop is unreviewed."
NO_STOP_RULE = ("Relay the Skill result in place of a stop. When the Skill result has a `To go on:` line, it waits "
                "on the user: say it word for word as your whole reply and make no other tool call. Otherwise the "
                "run is finished: when a skill you are running invoked this one, go on with that skill's next step; "
                "otherwise say the Skill result word for word and make no other tool call.")


def newest_stop(folder):
    """The stop file of the run folder with the newest mtime. Counts the previous-stop files too: when one is the
    newest, the fork wrote no new stop, and an older stop file must not be relayed as new."""
    stops = [folder / name for name in (*STOP_FILES, *PREVIOUS_STOP_FILES) if (folder / name).is_file()]
    if not stops:
        return None
    return max(stops, key=lambda stop: stop.stat().st_mtime_ns)


def go_on_line(text):
    """The first `To go on:` line of a stop, or None for a finished run."""
    for line in text.splitlines():
        if line.startswith(GO_ON_PREFIX):
            return line
    return None


def with_resume_path(text, repo_top):
    """`text` with the repo top inserted after the first `resume` word of its `To go on:` line, unless the word
    right after `resume` is an absolute path."""
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if not line.startswith(GO_ON_PREFIX):
            continue
        words = line.split(" ")
        if RESUME_WORD not in words:
            return text
        after_resume = words.index(RESUME_WORD) + 1
        next_words = words[after_resume:after_resume + 1]
        if next_words and next_words[0].startswith("/"):
            return text
        words.insert(after_resume, repo_top)
        lines[index] = " ".join(words)
        return "\n".join(lines)
    return text


def credited_after_commit(row, session, committed_at):
    """True when `row` is this session's credit, written at least one second after the HEAD commit."""
    if row.get("by") != session:
        return False
    written = row.get("at")
    if not isinstance(written, str):
        return False
    try:
        written_at = iso_time.parse_iso_timestamp(written).timestamp()
    except ValueError:
        return False
    return written_at >= committed_at + 1


def edited_after_clean_review(repo):
    """True when the session's review credit for `repo` was written after the HEAD commit, and the work tree no longer
    matches a credited one. Fail-open on purpose: no session id, no repo, no commit, no credit row of the session or a
    tree that cannot be fingerprinted means the stop relays as it always has."""
    session = os.environ.get("CLAUDE_CODE_SESSION_ID")
    if not session:
        return False
    top_path = script_utils.repo_root(repo)
    if top_path is None:
        return False

    top = str(top_path)
    committed_at = script_utils.head_commit_time(top)
    if committed_at is None:
        return False
    rows = review_credit.credit_rows(top)
    kept = [row for row in rows if credited_after_commit(row, session, committed_at)]
    if not kept:
        return False
    newest_base_ref = kept[-1].get("base_ref")
    if not isinstance(newest_base_ref, str):
        return False
    # A tree that cannot be fingerprinted never matches, so every stop there would read as edited and bounce once
    # before reaching the user.
    fingerprint = review_credit.code_fingerprint(top, newest_base_ref, target=None)
    if fingerprint is None:
        return False
    checked = review_credit.check_credit(top, target=None)
    return checked.status != review_credit.CREDIT_MATCHED


def is_stamped(stamp_file, stamp):
    return stamp_file.is_file() and stamp_file.read_text().strip() == stamp


def user_text_reply(repo, text, add_unreviewed_note):
    """(0, reply) that relays `text` to the user. The unreviewed note is added only to a stop that waits on the user,
    when `add_unreviewed_note` is set and the tree is still edited after the clean review."""
    waits = go_on_line(text) is not None
    if waits and add_unreviewed_note and edited_after_clean_review(repo):
        text = f"{UNREVIEWED_NOTE}\n\n{text}"
    rule = RULE if waits else FINISHED_RULE
    return 0, f"{rule}\n-----BEGIN USER TEXT-----\n{text}\n-----END USER TEXT-----"


def findings_counts_line(folder):
    """Applied, skipped, and open counts taken from `<folder>/review-result.json`, or None when absent or unreadable."""
    result_file = folder / code_wait.REVIEW_RESULT_FILE
    if not result_file.is_file():
        return None
    try:
        result = json.loads(result_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(result, dict):
        return None
    applied = len(result.get("fixed") or [])
    skipped = (
        len(result.get("skipped") or [])
        + len(result.get("advisory") or [])
        + len(result.get("rejected") or [])
    )
    open_count = len(result.get("open") or []) + len(result.get("asks") or [])
    return f"Findings (from review record): {applied} applied, {skipped} skipped, {open_count} open"


def with_findings_counts(text, folder):
    """Insert the findings counts line before `To go on:` (or at the end) when `review.out` has a valid packet."""
    counts_line = findings_counts_line(folder)
    if not counts_line or counts_line in text:
        return text
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if line.startswith(GO_ON_PREFIX):
            lines.insert(index, counts_line)
            return "\n".join(lines)
    return f"{text}\n\n{counts_line}"


def relay_bounced_stop(repo, folder, previous_stop, stamp, origin):
    """Relay a stop that was bounced and then moved aside by the resume's phase_start (stop.md) or review_launch
    (review-stop.md), which wrote no new stop. The user still gets the unreviewed note when the tree is still edited.
    Only a stop.md origin gets the resume path and the session record, as in the main path."""
    text = previous_stop.read_text().strip()
    top = script_utils.repo_root(repo) if origin == STOP_FILE else None
    if top is not None:
        text = with_resume_path(text, str(top))
    if origin == STOP_FILE:
        text = with_findings_counts(text, folder)
    script_utils.write_text_atomically(folder / RELAYED_FILE, stamp + "\n")
    if top is not None:
        code_stop_record.record_stop(os.environ.get("CLAUDE_CODE_SESSION_ID"), folder, top, go_on_line(text))
    return user_text_reply(repo, text, add_unreviewed_note=True)


def relay(repo):
    """(exit code, text) for the newest stop file of the run folder of `repo`."""
    folder = code_wait.phase_dir(repo)
    stop = newest_stop(folder)
    if stop is None:
        return 1, f"code_relay: no stop file in {folder}. {NO_STOP_RULE}"
    if stop.name in MOVED_ASIDE_STOPS:
        origin, mover = MOVED_ASIDE_STOPS[stop.name]
        bounced_stamp = f"{origin} {stop.stat().st_mtime_ns}"
        if is_stamped(folder / BOUNCED_FILE, bounced_stamp) and not is_stamped(folder / RELAYED_FILE, bounced_stamp):
            return relay_bounced_stop(repo, folder, stop, bounced_stamp, origin)
        return 1, (f"code_relay: {stop} is the stop {mover} moved aside, so this run wrote no new stop. "
                   f"{NO_STOP_RULE}")

    stamp = f"{stop.name} {stop.stat().st_mtime_ns}"
    relayed = folder / RELAYED_FILE
    if is_stamped(relayed, stamp):
        return 1, f"code_relay: {stop} was relayed already, so this run wrote no new stop. {NO_STOP_RULE}"

    text = stop.read_text().strip()
    top = script_utils.repo_root(repo) if stop.name == STOP_FILE else None
    if top is not None:
        text = with_resume_path(text, str(top))
    if stop.name == STOP_FILE:
        text = with_findings_counts(text, folder)
    go_on = go_on_line(text)
    waits = go_on is not None
    bounced = folder / BOUNCED_FILE
    already_bounced = is_stamped(bounced, stamp)
    # A stop bounced once relays on the next call: a resume that wrote no new stop would bounce it forever.
    if waits and not already_bounced and edited_after_clean_review(repo):
        script_utils.write_text_atomically(bounced, stamp + "\n")
        return 0, RE_REVIEW_RULE + go_on
    script_utils.write_text_atomically(relayed, stamp + "\n")
    if top is not None:
        code_stop_record.record_stop(os.environ.get("CLAUDE_CODE_SESSION_ID"), folder, top, go_on)
    return user_text_reply(repo, text, add_unreviewed_note=already_bounced)


def main(argv):
    if len(argv) != 1:
        sys.exit("usage: python3 ~/.claude/scripts/code/code_relay.py")
    code, text = relay(os.getcwd())
    print(text, file=sys.stdout if code == 0 else sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
