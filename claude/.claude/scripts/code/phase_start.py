#!/usr/bin/env python3
"""Record the tree a /code run starts from (kept across the run's phases at one HEAD), and print the phase base (HEAD,
or the kept record's head under --resume).

    python3 ~/.claude/scripts/code/phase_start.py [--new-run | --resume] [--phase PLAN N]

With --phase, bind phase.json to the plan, phase and base for plan_edit.py tick.

Run from the repo root before the phase's coder dispatch. Refuses when another live session holds the checkout
(session_registry.checkout_holder_refusal; linked worktrees are their own checkouts). Writes
<git dir>/code-phase/start.json, once per call:
{"head": <sha>, "dirty": {<path>: <sha-256 of its bytes, or null when gone>}}. `dirty` lists every file dirty or
untracked at the run start.
The record is of the run's start, not of each phase: `--new-run` replaces it. Without the flag an existing record
whose head is the current HEAD is kept, so the files an earlier phase of the run left dirty stay the run's own. A
missing record, or one for another HEAD, is replaced either way. Prints the HEAD sha, except under --resume (below).
`--resume` is for a run that went on after a stop, where the user may have committed the phase since: when the
kept record's head is an ancestor of HEAD, the record is kept and its head is printed as the phase base. When a
commit since that head ticked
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
import argparse
import json
import os
import pathlib
import re
import sys

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(SCRIPTS_DIR / folder) for folder in ("lib", "code")]

import code_stop_record
import code_wait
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


RECORD_SHAPE = '{"head": <sha>, "dirty": {<path>: <hash>}}'


def done_phase_numbers(text):
    entries, failures = plan_format.phase_status_entries(text.splitlines(), lambda title: None)
    done = {entry["number"] for entry in entries if entry["done"]}
    return done, [(failure["line"], failure["detail"]) for failure in failures]


def ignored_plan_statuses(repo):
    """Yield path, done phase numbers and parse failures for each readable ignored plan."""
    root = pathlib.Path(repo)
    plans_dir = root / "docs" / "plans"
    for plan_file in sorted(plans_dir.rglob("*.md")):
        if not plan_file.is_file() or not script_utils.is_git_ignored(plan_file):
            continue
        try:
            text = plan_file.read_text()
        except (OSError, UnicodeDecodeError):
            continue
        done, failures = done_phase_numbers(text)
        yield plan_file.relative_to(root).as_posix(), done, failures


def start_record(repo):
    """The start record of the repo now: head, dirty, and (when docs/plans is git-ignored) plan_done."""
    head = script_utils.head_commit(repo)
    if head is None:
        raise StartRecordError(f"{repo} has no HEAD commit, so the phase has no base")

    root = pathlib.Path(repo)
    codes = worktree_snapshot.status_codes(root)
    dirty = {path: worktree_snapshot.file_hash(root, path) for path in sorted(codes)}
    record = {"head": head, "dirty": dirty}
    if script_utils.is_git_ignored(root / "docs" / "plans" / "probe"):
        record["plan_done"] = {path: sorted(done) for path, done, failures in ignored_plan_statuses(repo)
                               if not failures}
    return record


def checked_record(record):
    """The head and dirty keys (plus optional plan_done) of a parsed record. A key of the wrong type raises
    TypeError."""
    if not isinstance(record["dirty"], dict):
        raise TypeError("dirty is not an object")
    checked = {"head": record["head"], "dirty": record["dirty"]}
    if "plan_done" in record:
        if not isinstance(record["plan_done"], dict):
            raise TypeError("plan_done is not an object")
        checked["plan_done"] = record["plan_done"]
    return checked


def read_start_record(repo):
    """The start record on disk; None when there is no file. A record that does not parse, or holds a key of the wrong
    type, raises StartRecordError."""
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


def status_at(repo, commit, path):
    text = script_utils.git_output(repo, "show", f"{commit}:{path}")
    return done_phase_numbers(text) if text is not None else (set(), [])


def committed_ticks(repo, kept_head):
    """Exclude phases done at either base: a merge fold can replace a plan already ticked at kept_head."""
    base = own_tick_base(repo, kept_head)
    for path in changed_status_files(repo, base):
        newly_done, errors = status_at(repo, "HEAD", path)
        for commit in dict.fromkeys((base, kept_head)):
            prior, failures = status_at(repo, commit, path)
            newly_done.difference_update(prior)
            errors.extend(failures)
        yield path, newly_done, sorted(set(errors))


def ignored_ticks(repo, saved):
    if saved is not None:
        for path, done, failures in ignored_plan_statuses(repo):
            yield path, done.difference(saved.get(path, ())) if not failures else set(), failures


def first_tick_since(changes):
    """Read the whole source even after a tick: a partial parse cannot establish a new base."""
    first_tick = None
    parse_failed = False
    for path, newly_done, errors in changes:
        for line, detail in errors:
            print(f"phase_start: {path}:{line}: {detail}", file=sys.stderr)
            parse_failed = True
        if newly_done and first_tick is None:
            first_tick = path, min(newly_done)
    return None if parse_failed else first_tick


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

    ticked = (first_tick_since(committed_ticks(repo, kept["head"]))
              or first_tick_since(ignored_ticks(repo, kept.get("plan_done"))))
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
            f"{listed}. Ask the session that started this run for the name, then send every ask and the "
            f"result to it.")


def parse_phase_start_args(argv):
    parser = argparse.ArgumentParser(allow_abbrev=False, usage="%(prog)s [--new-run | --resume] [--phase PLAN N]")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--new-run", action="store_true")
    mode.add_argument("--resume", action="store_true")
    parser.add_argument("--phase", nargs=2, metavar=("PLAN", "N"))
    return parser.parse_args(argv)


def prepare_run_folder(repo, is_new_run, is_resume):
    if is_new_run:
        refusal = report_to_refusal(repo)
        if refusal is not None:
            sys.exit(refusal)

    run_folder = code_wait.phase_dir(repo)
    if is_resume:
        refusal = other_run_refusal(run_folder)
        if refusal is not None:
            sys.exit(refusal)

    try:
        record = start_record(repo)
    except StartRecordError as error:
        sys.exit(f"phase_start: {error}")

    script_utils.move_aside(run_folder, stop_file_names.STOP_FILE, stop_file_names.PREVIOUS_STOP_FILE, CALLER)
    script_utils.move_aside(run_folder, code_wait.HANDOFF_FILE, code_wait.PREVIOUS_HANDOFF_FILE, CALLER)
    script_utils.move_aside(run_folder, stop_file_names.LOOP_DIR_FILE, stop_file_names.PREVIOUS_LOOP_DIR_FILE, CALLER)
    script_utils.move_aside(run_folder, code_wait.SCOPE_FILE, code_wait.PREVIOUS_SCOPE_FILE, CALLER)
    if is_new_run:
        script_utils.move_aside(run_folder, stop_file_names.RUN_NOTES_FILE, stop_file_names.PREVIOUS_RUN_NOTES_FILE,
                                CALLER)
    if not is_resume:
        resume_review_gate.clear_resume(run_folder)
    return run_folder, record


def read_kept_record(repo):
    try:
        return read_start_record(repo)
    except StartRecordError as error:
        print(f"phase_start: replacing the bad start record: {error}", file=sys.stderr)
        return None


def main():
    args = parse_phase_start_args(sys.argv[1:])
    is_new_run, is_resume = args.new_run, args.resume

    repo = script_utils.repo_root(pathlib.Path.cwd())
    if repo is None:
        sys.exit(f"phase_start: {pathlib.Path.cwd()} is not inside a git work tree")

    own_session_id = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    holder_refusal = session_registry.checkout_holder_refusal(repo, own_session_id, CALLER)
    if holder_refusal is not None:
        sys.exit(holder_refusal)

    run_folder, record = prepare_run_folder(repo, is_new_run, is_resume)

    kept = read_kept_record(repo)
    base = resume_base(repo, kept) if is_resume else None
    same_run = not is_new_run and kept is not None and kept["head"] == record["head"]
    if base is None:
        base = record["head"]
        if not same_run:
            write_record(repo, record)
    if is_resume:
        record_resume_or_exit(run_folder, repo)
    phase_file = run_folder / "phase.json"
    phase_file.unlink(missing_ok=True)
    (run_folder / "after-coder.json").unlink(missing_ok=True)
    if args.phase:
        plan, phase = args.phase
        script_utils.write_json_atomically(phase_file, {"plan": str(pathlib.Path(plan).resolve()),
                                                        "phase": phase, "base": base})
    print(base)
    return 0


if __name__ == "__main__":
    sys.exit(main())
