#!/usr/bin/env python3
"""Record the tree a /code run starts from (kept across the run's phases at one HEAD), and print the phase base (HEAD,
or the kept record's head under --resume).

    python3 ~/.claude/scripts/code/phase_start.py [--new-run | --resume]

Run from the repo root before the phase's coder dispatch. Writes <git dir>/code-phase/start.json, once per call:
{"head": <sha>, "dirty": {<path>: <sha-256 of its bytes, or null when gone>}, "holder": {"session", "cwd"} | null,
"sessions": [<session id>, ...], "started_at": <epoch seconds> | null, "own": [<path>]}. `dirty` lists every file
dirty or untracked now; `holder` is the one live session other than the run's whose transcripts show a write to a
dirty file after the HEAD commit (after the recorded head, for a kept record), leaving out paths the run's own
session wrote (none when no single writer is proven; a kept record looks only over holdable files, those whose
bytes are unchanged and not in `own`);
`sessions` are the run's session ids (a kept record adds the current session id); `own` lists the files earlier
phases of the run named in their hand-offs. code_review_start.py reads it: with a holder recorded, every file dirty
here is held for the whole phase, and one whose bytes changed is named as a tool fault; with no holder, only the
same-bytes files that the one proven writer wrote are held: exactly one other live session is shown by its
transcripts to have written a start-dirty file whose bytes are unchanged and that the run does not own
(lib/dirty_writers.py).
The record is of the run's start, not of each phase: `--new-run` replaces it. Without the flag an existing record
whose head is the current HEAD is kept, so the files an earlier phase of the run left dirty stay the run's own; a file
dirty now that the record lacks, and that no earlier phase's hand-off names, is added to it (another session's edit
first seen at a later phase start). A missing record, or one for another HEAD, is replaced either way. Prints the
HEAD sha, except under --resume (below).
`--resume` is for a run that went on after a stop, where the user may have committed the phase since: when the
kept record's head is an ancestor of HEAD, the record is kept, with the same additions as a same-HEAD start (later
dirty files, handed-off files as own), and its head is printed as the phase base. When a commit since that head ticked
a phase in the `## Phase Status` of a `.md` file (done at HEAD, not done at the kept head), the phase was finished: a
stderr line names the file and the phase number, a new record is written at HEAD, and HEAD is printed. Only the
branch's own commits count (lib/merge_free_base.py leaves out what a merge brought in; on a notes page on which a
merged-in parent conflicts with the base folded so far, a tick from an earlier parent can
count). A changed file whose Phase Status does not parse is named on stderr with its line and the expected form, and
the record is kept. With no record, or a head that is not an ancestor, it prints HEAD as without the flag and says
so on stderr. `--resume` also writes
<run folder>/resume.json (resume_review_gate.record_resume), which the code-fork's stop.md Write reads; a start
without `--resume` removes it.
`--new-run` first checks the lane file of the worktree it runs in (lib/lane_entries.py): when the lane's `reports_to`
session is not a live registry name, it exits non-zero before writing anything and lists the live names. No lane
file, an empty `reports_to`, a name that fits a live auto-named session (`nameSource` derived, `<cwd folder>-<2 hex>`;
the registry stores another suffix than ListAgents shows) or an unreadable lane file passes (the last with a
stderr note).
Before anything is moved, `--resume` exits non-zero when this repo's run folder holds no stop.md and no stop.prev.md
newer than the session's last relayed stop (lib/code_stop_record.py), and that stop is in another run folder: it
names both and the stop's recorded `To go on:` line (`/code resume <repo top>` for a finished stop).
An existing <git dir>/code-phase/stop.md is renamed to stop.prev.md first (review-stop.md stays: review_launch
moves it), and an existing handoff.txt to handoff.prev.txt, so a review start never reads an earlier phase's
hand-off as this phase's; loop-dir goes to loop-dir.prev, so a wait never returns an earlier phase's packet before
this phase's review starts. `--new-run` also renames run-notes.txt to run-notes.prev.txt; `--resume` and a plain
start leave it.
"""
import json
import os
import pathlib
import re
import sys
import time

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(SCRIPTS_DIR / folder) for folder in ("lib", "code")]

import code_stop_record
import code_wait
import dirty_writers
import fix_coder_written
import handoff_files
import lane_entries
import merge_free_base
import plan_format
import resume_review_gate
import script_utils
import session_registry
import stop_file_names
import worktree_snapshot

START_FILE = "start.json"
COMMAND = "python3 ~/.claude/scripts/code/phase_start.py"
CALLER = "phase_start"


class StartRecordError(ValueError):
    """A start record that is missing a field or names another phase base."""


RECORD_SHAPE = ('{"head": <sha>, "dirty": {<path>: <hash>}, "holder": {"session": <text>, "cwd": <text>} | null, '
                '"sessions": [<session id>], "started_at": <epoch seconds> | null, "own": [<path>]}')


def current_holder(repo, own_session_id, dirty, commit="HEAD"):
    """{"session", "cwd"} of the one live session other than `own_session_id` that wrote one of the `dirty` paths of the
    repo after the commit `commit` (HEAD for a new run, the recorded head for a kept record;
    lib/dirty_writers.py), not counting a path that the own session wrote; None when none is proven, the run's own
    session id is unknown or a transcript could not be read.
    Fails open: an unproven holder is no holder."""
    found = current_holder_with_paths(repo, own_session_id, dirty, commit)
    if found is None:
        return None
    return {"session": found["session"], "cwd": found["cwd"]}


def current_holder_with_paths(repo, own_session_id, dirty, commit="HEAD"):
    """`current_holder`'s {"session", "cwd"} plus "paths": the dirty paths that session wrote after `commit`. None
    when no holder is proven. The start record stores `current_holder`, never this."""
    found = dirty_writers.holder_with_paths(repo, dirty, own_session_id, commit)
    if found is None:
        return None
    return {"session": session_registry.holder_label(found.row), "cwd": found.row["cwd"], "paths": found.paths}


def start_record(repo, own_session_id=""):
    """The start record of the repo now: head, dirty, holder (None; main looks it up for a new run), sessions and
    started_at."""
    head = script_utils.head_commit(repo)
    if head is None:
        raise StartRecordError(f"{repo} has no HEAD commit, so the phase has no base")

    root = pathlib.Path(repo)
    codes = worktree_snapshot.status_codes(root)
    dirty = {path: worktree_snapshot.file_hash(root, path) for path in sorted(codes)}
    return {"head": head, "dirty": dirty, "holder": None,
            "sessions": [own_session_id] if own_session_id else [], "started_at": time.time(), "own": []}


def checked_record(record):
    """The six keys of a parsed record, with the defaults of a record written before holder, sessions, started_at and
    own existed. A key of the wrong type raises TypeError."""
    holder = record.get("holder")
    sessions = record.get("sessions", [])
    started_at = record.get("started_at")
    own = record.get("own", [])
    holder_ok = holder is None or (isinstance(holder, dict) and isinstance(holder.get("session"), str)
                                   and isinstance(holder.get("cwd"), str))
    started_ok = started_at is None or (isinstance(started_at, (int, float)) and not isinstance(started_at, bool))
    if not isinstance(record["dirty"], dict):
        raise TypeError("dirty is not an object")
    if not holder_ok:
        raise TypeError("holder is neither null nor an object with text session and cwd")
    if not (isinstance(sessions, list) and all(isinstance(entry, str) for entry in sessions)):
        raise TypeError("sessions is not a list of session ids")
    if not started_ok:
        raise TypeError("started_at is neither null nor a number")
    if not (isinstance(own, list) and all(isinstance(entry, str) for entry in own)):
        raise TypeError("own is not a list of paths")
    return {"head": record["head"], "dirty": record["dirty"], "holder": holder, "sessions": sessions,
            "started_at": started_at, "own": own}


def read_start_record(repo):
    """The start record on disk with its six keys; None when there is no file. A record that does not parse, or holds
    a key of the wrong type, raises StartRecordError."""
    record_file = code_wait.phase_dir(repo) / START_FILE
    if not record_file.is_file():
        return None

    try:
        return checked_record(json.loads(record_file.read_text()))
    except (json.JSONDecodeError, KeyError, TypeError, AttributeError) as error:
        raise StartRecordError(f"{record_file}: {error!r}; expected {RECORD_SHAPE}. "
                               "Re-run phase_start.py before the next coder dispatch.") from error


def base_relates_to_head(repo, base_commit, head):
    """Whether `base_commit` is the recorded head, an ancestor of it (a merge-base), or the current HEAD when the
    recorded head is an ancestor of it (a resume base)."""
    if script_utils.is_ancestor(repo, base_commit, head):
        return True
    if not script_utils.is_ancestor(repo, head, base_commit):
        return False
    return base_commit == script_utils.head_commit(repo)


def check_record_base(repo, base_commit, record):
    """Raises StartRecordError when the record's head is neither an ancestor nor a descendant of the base."""
    head = record["head"]
    record_file = code_wait.phase_dir(repo) / START_FILE
    if not base_relates_to_head(repo, base_commit, head):
        raise StartRecordError(f"{record_file} records phase base {head}, and {base_commit} is neither an ancestor of "
                               f"it nor the current HEAD it is an ancestor of. Pass --base {head} (a base may be an "
                               "ancestor of the recorded head, or HEAD when the recorded head is an ancestor of it). "
                               f"When phase_start.py did not run before this phase's coder, run `{COMMAND}` first.")


def changed_dirty_files(repo, record):
    """The paths of `record["dirty"]` whose bytes now differ from the recorded hash. A deleted file counts as changed
    unless it was recorded as gone."""
    root = pathlib.Path(repo)
    return sorted(path for path, saved in record["dirty"].items() if worktree_snapshot.file_hash(root, path) != saved)


def handed_off_paths(run_folder):
    """The files the phase that just ended named in its hand-off; [] with no hand-off."""
    handoff_file = run_folder / code_wait.HANDOFF_FILE
    if not handoff_file.is_file():
        return []

    return handoff_files.handoff_entry_paths(handoff_file.read_text())


def with_later_dirty_files(kept, record, handed_off):
    """The kept record plus the files dirty now that it lacks and no phase so far handed off, and the handed-off files
    as the run's own. Every other key of the kept record (head, holder, sessions, started_at) is unchanged."""
    own = sorted({*kept["own"], *handed_off})
    new_dirty = {path: saved for path, saved in record["dirty"].items()
                 if path not in kept["dirty"] and path not in own}
    return {**kept, "dirty": {**kept["dirty"], **new_dirty}, "own": own}


def done_phase_numbers(repo, commit, markdown_path):
    """(the numbers of the phases marked done in the `## Phase Status` of `markdown_path` at `commit`, the failures of
    plan_format.phase_status_entries for that section). A file missing at that commit has no phases."""
    text = script_utils.git_output(repo, "show", f"{commit}:{markdown_path}")
    if text is None:
        return set(), []
    entries, failures = plan_format.phase_status_entries(text.splitlines(), lambda title: None)
    return {entry["number"] for entry in entries if entry["done"]}, failures


def own_tick_base(repo, kept_head):
    """The commit to compare against: `kept_head` with the branches merged in since folded in, so only this branch's
    own commits can tick a phase (a tick from an earlier merged-in parent can count on a notes page on which a merged-in
    parent conflicts with the base folded so far). A merge that cannot be folded in is reported on stderr and
    `kept_head` is used."""
    try:
        return merge_free_base.merge_free_base(repo, kept_head)
    except (merge_free_base.MergeConflictError, merge_free_base.MergeBaseGitError) as error:
        print(f"phase_start: merged-in commits were not left out of the tick check: {error}", file=sys.stderr)
        return kept_head


def changed_status_files(repo, base):
    """The `.md` files that gained or lost a `- [x]` line between `base` and HEAD; [] when none or git fails."""
    changed = script_utils.git_output(repo, "diff", "--name-only", "-G^[-*][[:space:]]+\\[[xX]\\]", base, "HEAD",
                                      "--", "*.md")
    if not changed:
        return []
    return changed.splitlines()


def ticked_since(repo, kept_head):
    """(path, phase number) of the first phase that is done at HEAD and was not done at the merge-free base of
    `kept_head` or at `kept_head` itself (a notes-path plan that conflicts in a fold takes the merged-in parent's side
    in the base, so a tick the branch made before `kept_head` is read from `kept_head`), in a `.md` file the branch's
    own commits changed (a tick from an earlier merged-in parent can count on a notes page on which a merged-in parent
    conflicts with the base folded so far);
    None when no phase was ticked. A changed file whose Phase Status does not parse is named on
    stderr with its line and the expected form, and gives None (the record is kept, never reset on a partial parse)."""
    base = own_tick_base(repo, kept_head)
    first_tick = None
    parse_failed = False
    for markdown_path in changed_status_files(repo, base):
        done_before, failures_before = done_phase_numbers(repo, base, markdown_path)
        done_at_kept_head, failures_kept = set(), []
        if base != kept_head:
            done_at_kept_head, failures_kept = done_phase_numbers(repo, kept_head, markdown_path)
        done_now, failures_now = done_phase_numbers(repo, "HEAD", markdown_path)
        all_failures = failures_before + failures_kept + failures_now
        distinct_failures = {(failure["line"], failure["detail"]) for failure in all_failures}
        for line, detail in sorted(distinct_failures):
            print(f"phase_start: {markdown_path}:{line}: {detail}", file=sys.stderr)
        if distinct_failures:
            parse_failed = True
        newly_done = sorted(done_now - done_before - done_at_kept_head)
        if newly_done and first_tick is None:
            first_tick = markdown_path, newly_done[0]
    if parse_failed:
        return None
    return first_tick


def resume_base(repo, kept):
    """The phase base of a resume: the kept record's head when it is an ancestor of HEAD and no phase was ticked since;
    else None."""
    if kept is None:
        print("phase_start: no start record to resume from; the phase base is HEAD.", file=sys.stderr)
        return None
    if not script_utils.is_ancestor(repo, kept["head"], "HEAD"):
        print(f"phase_start: the start record's head {kept['head']} is not an ancestor of HEAD; the phase base is "
              "HEAD.", file=sys.stderr)
        return None

    ticked = ticked_since(repo, kept["head"])
    if ticked is not None:
        markdown_path, number = ticked
        print(f"phase_start: phase {number} of {markdown_path} was ticked since the start record; starting a new "
              "record at HEAD", file=sys.stderr)
        return None
    return kept["head"]


def other_run_refusal(run_folder):
    """The refusal text when this repo's run folder holds no stop of its own (no stop.md, and no stop.prev.md newer
    than the session's recorded stop) and that recorded stop is in another run folder; None otherwise. Fail-open: no
    session id or no record resumes as before."""
    if (run_folder / stop_file_names.STOP_FILE).is_file():
        return None

    recorded = code_stop_record.last_stop(os.environ.get("CLAUDE_CODE_SESSION_ID"))
    if recorded is None:
        return None
    previous_stop = run_folder / stop_file_names.PREVIOUS_STOP_FILE
    if previous_stop.is_file() and previous_stop.stat().st_mtime > recorded["time"]:
        return None
    if pathlib.Path(recorded["runFolder"]).resolve() == run_folder.resolve():
        return None
    resume_line = recorded["goOn"] or f"/code resume {recorded['repoTop']}"
    return (f"phase_start: --resume found no stop in {run_folder}, and this session's last stop is in "
            f"{recorded['runFolder']}. Resume that run from its repo: {resume_line}")


def holdable_dirty_files(repo, record, own_files):
    """The sorted start-dirty paths of `record` that the no-holder fallback can hold: not in `own_files`, and with
    bytes unchanged since the record."""
    candidates = script_utils.without_paths(sorted(record["dirty"]), own_files)
    return script_utils.without_paths(candidates, changed_dirty_files(repo, record))


def kept_record(repo, kept, own_session_id):
    """`kept` (the record with the later dirty files already added) with this call's additions: this session's id when
    missing, and the holder seen now when the record has none. The holder is looked for over
    `holdable_dirty_files(repo, kept, kept["own"])`. head, dirty and started_at stay as recorded."""
    sessions = list(kept["sessions"])
    if own_session_id and own_session_id not in sessions:
        sessions.append(own_session_id)
    holder = kept["holder"]
    if not holder:
        holdable = holdable_dirty_files(repo, kept, kept["own"])
        holder = current_holder(repo, own_session_id, holdable, kept["head"])
    return {**kept, "holder": holder, "sessions": sessions}


def write_record(repo, record):
    folder = code_wait.phase_dir(repo)
    folder.mkdir(exist_ok=True)
    script_utils.write_text_atomically(folder / START_FILE, json.dumps(record, indent=2) + "\n")


def record_resume_or_exit(run_folder, repo):
    """Writes resume.json after the start record. A git fault there removes any stale resume.json (it would hold an
    older head and tree) and exits non-zero naming what was written, with no base printed."""
    try:
        resume_review_gate.record_resume(run_folder, repo)
    except script_utils.GitCallError as error:
        resume_review_gate.clear_resume(run_folder)
        sys.exit(f"phase_start: the start record was written, but {run_folder / resume_review_gate.RESUME_FILE} was "
                 f"not written, and any older one was removed ({error}). Fix the git fault and re-run "
                 f"`phase_start.py --resume`; the resume has no review check until then.")


def derived_name_match(reports_to):
    """The live registry row whose derived name may be the ListAgents name `reports_to`: a row with nameSource
    `derived` whose cwd folder name plus a dash and two hex characters is `reports_to` (the registry stores another
    suffix than ListAgents shows). None when no row fits."""
    for row in session_registry.live_session_rows():
        cwd = row.get("cwd")
        if row.get("nameSource") != "derived" or not isinstance(cwd, str) or not cwd:
            continue
        if re.fullmatch(re.escape(pathlib.Path(cwd).name) + "-[0-9a-f]{2}", reports_to):
            return row
    return None


def report_to_refusal(repo):
    """The stop text when this repo is a lane worktree whose lane file names a report-to session that no live
    registry row carries, listing the live names; None when it is live, the lane names none, the repo is no lane, or
    the lane file cannot be read (a note goes to stderr: the check never blocks on what it cannot read)."""
    try:
        lane = lane_entries.entry_containing(repo)
    except (lane_entries.LaneFileError, OSError) as error:
        print(f"phase_start: report-to session not checked: {error}", file=sys.stderr)
        return None
    if lane is None or not lane["reports_to"]:
        return None
    rows = session_registry.live_session_rows()
    if lane["reports_to"] in session_registry.live_names(rows):
        return None
    if derived_name_match(lane["reports_to"]) is not None:
        print(f"phase_start: report-to session {lane['reports_to']} matches a live auto-named session, so it is "
              "taken as live", file=sys.stderr)
        return None
    listed = session_registry.live_names_text(rows)
    return (f"phase_start: the lane reports to session {lane['reports_to']}, which is not live. Live sessions: "
            f"{listed}. Ask the session that started this run for the name, then send every question and the "
            f"result to it.")


def main():
    flags = ("--new-run", "--resume")
    unknown = [arg for arg in sys.argv[1:] if arg not in flags]
    if unknown:
        sys.exit(f"phase_start: unknown argument {unknown[0]}\nusage: phase_start.py [--new-run | --resume]")
    if "--new-run" in sys.argv[1:] and "--resume" in sys.argv[1:]:
        sys.exit("phase_start: --new-run and --resume exclude each other\nusage: phase_start.py [--new-run | --resume]")

    repo = script_utils.repo_root(pathlib.Path.cwd())
    if repo is None:
        sys.exit(f"phase_start: {pathlib.Path.cwd()} is not inside a git work tree")

    if "--new-run" in sys.argv[1:]:
        refusal = report_to_refusal(repo)
        if refusal is not None:
            sys.exit(refusal)

    run_folder = code_wait.phase_dir(repo)
    if "--resume" in sys.argv[1:]:
        refusal = other_run_refusal(run_folder)
        if refusal is not None:
            sys.exit(refusal)
    handed_off = handed_off_paths(run_folder)
    script_utils.move_aside(run_folder, stop_file_names.STOP_FILE, stop_file_names.PREVIOUS_STOP_FILE, CALLER)
    script_utils.move_aside(run_folder, code_wait.HANDOFF_FILE, code_wait.PREVIOUS_HANDOFF_FILE, CALLER)
    script_utils.move_aside(run_folder, stop_file_names.LOOP_DIR_FILE, stop_file_names.PREVIOUS_LOOP_DIR_FILE, CALLER)
    script_utils.move_aside(run_folder, code_wait.SCOPE_FILE, code_wait.PREVIOUS_SCOPE_FILE, CALLER)
    if "--new-run" in sys.argv[1:]:
        script_utils.move_aside(run_folder, stop_file_names.RUN_NOTES_FILE, stop_file_names.PREVIOUS_RUN_NOTES_FILE,
                                CALLER)
    if "--resume" not in sys.argv[1:]:
        resume_review_gate.clear_resume(run_folder)

    own_session_id = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    if not own_session_id:
        print("phase_start: CLAUDE_CODE_SESSION_ID is not set, so no holder or session is recorded", file=sys.stderr)
    try:
        record = start_record(repo, own_session_id)
    except StartRecordError as error:
        sys.exit(f"phase_start: {error}")

    try:
        kept = read_start_record(repo)
    except StartRecordError as error:
        print(f"phase_start: replacing the bad start record: {error}", file=sys.stderr)
        kept = None
    if "--resume" in sys.argv[1:]:
        base = resume_base(repo, kept)
        if base is not None:
            merged = with_later_dirty_files(kept, record, handed_off)
            write_record(repo, kept_record(repo, merged, own_session_id))
            record_resume_or_exit(run_folder, repo)
            print(base)
            return 0
    same_run = "--new-run" not in sys.argv[1:] and kept is not None and kept["head"] == record["head"]
    if same_run:
        merged = with_later_dirty_files(kept, record, handed_off)
        record = kept_record(repo, merged, own_session_id)
        if record == kept:
            print(record["head"])
            return 0
    else:
        fix_coder_written.clear(repo)
        record["holder"] = current_holder(repo, own_session_id, sorted(record["dirty"]))

    write_record(repo, record)
    if "--resume" in sys.argv[1:]:
        record_resume_or_exit(run_folder, repo)
    print(record["head"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
