#!/usr/bin/env python3
"""branch_facts.py: hook that appends agent commits, asks and per-turn usage to the per-branch facts file.

usage: branch_facts.py pre|commit|ask|turn|sweep   (the hook's JSON on stdin)

  pre     PreToolUse Bash: snapshot the branch and remote refs of the cwd repo and of each repo a git call names.
  commit  PostToolUse and PostToolUseFailure Bash: each non-merge commit the call added to a branch is a `commit` fact,
          unless it is a user commit that the call rebased or a commit that came from a remote.
  ask     PostToolUse AskUserQuestion: one `ask` fact.
  turn    Stop, SubagentStop, SessionEnd: the usage of the transcript text past the stored offset, as `turn` facts.
  sweep   SessionStart: registers this session's transcript, then records unprocessed turns from inactive sessions.

Fails open: every mode exits 0. Failures go to stderr and, when the Git directory is known, `_failed.jsonl`.
Writes nothing while the metrics switch is off.
"""
import datetime
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import time
from typing import NamedTuple

TELEMETRY_DIR = pathlib.Path(__file__).resolve().parent
# lib goes first so that `import branch_facts` is the lib module, not this script.
sys.path[:0] = [str(TELEMETRY_DIR.parent / "lib"), str(TELEMETRY_DIR.parent / "tools")]
import branch_facts
import branch_identity
import file_lock
import git_commit_calls
import iso_time
import script_core
import script_utils
import session_registry
import telemetry_enabled
import transcript_lines
from script_state_io import append_jsonl

HEADS_PREFIX = "refs/heads/"
REMOTES_PREFIX = "refs/remotes/"
PRE_DIR = "branch-facts-pre"
OFFSETS_DIR = "branch-facts-offsets"
PRE_MAX_AGE_SECONDS = 86400
LOCK_SECONDS = 5
MAIN_AGENT = "main"
SUBAGENT_STOP = "SubagentStop"
DETACHED_BRANCH = "HEAD"


class HookFailureError(RuntimeError):
    """A fact the hook could not get; the message is the reason that goes to `_failed.jsonl`."""


class TurnSource(NamedTuple):
    """One transcript to read: whose it is, who wrote it, and the mode that reports its failures."""
    session: str
    transcript: str
    agent: str
    include_sidechain: bool
    mode: str


def hook_state_dir(name):
    return pathlib.Path.home() / ".claude" / "state" / name


def now_text():
    return iso_time.utc_millisecond_text(datetime.datetime.now(datetime.timezone.utc))


def fact_base(kind, session):
    return {"at": now_text(), "kind": kind, "session": session}


def report_failure(mode, error, repo=None, branch=None, *, directory=None):
    reason = " ".join((str(error) or type(error).__name__).split())
    sys.stderr.write(f"branch_facts: {mode}: {reason}\n")
    if not repo and not directory:
        return

    entry = {"at": now_text(), "mode": mode, "reason": reason}
    if branch:
        entry["branch"] = branch
    try:
        if directory is not None:
            if not pathlib.Path(directory).parent.is_dir():
                raise HookFailureError(f"Git directory for {directory} is gone")
            append_jsonl(pathlib.Path(directory) / branch_facts.FAILED_NAME, entry)
        else:
            branch_facts.append_failure(repo, entry)
    except (HookFailureError, OSError, branch_facts.BranchFactsError) as write_error:
        sys.stderr.write(f"branch_facts: {mode}: cannot record the failure: {write_error}\n")


def branch_for_failure(repo):
    try:
        return branch_identity.branch_of(repo) if repo else None
    except (branch_identity.BranchUnresolvedError, OSError, ValueError) as error:
        sys.stderr.write(f"branch_facts: cannot resolve branch for {repo}: {error}\n")
        return None


def any_git_call(_words, _directory):
    return True


def command_of(payload):
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return ""

    return tool_input.get("command") or ""


def ref_snapshot(repo):
    listing = script_core.git_output(repo, "for-each-ref", "refs/heads", "refs/remotes",
                                     "--format=%(refname) %(objectname)")
    if listing is None:
        raise HookFailureError(f"git for-each-ref failed in {repo}")

    snapshot = {"heads": {}, "remotes": {}}
    for line in listing.splitlines():
        ref, sha = line.rsplit(" ", 1)
        group = "heads" if ref.startswith(HEADS_PREFIX) else "remotes"
        snapshot[group][ref] = sha
    return snapshot


def repo_tops(payload):
    """The work tree tops of the cwd and of each directory a git call in the command names."""
    cwd = payload.get("cwd") or os.getcwd()
    directories = [cwd]
    placed = git_commit_calls.git_commit_dirs(command_of(payload), cwd, any_git_call)
    if placed is not None:
        directories.extend(placed.commit_dirs)

    tops = []
    for directory in directories:
        top = script_utils.repo_root(directory)
        if top is not None and str(top) not in tops:
            tops.append(str(top))
    return tops


def snapshot_file(payload):
    tool_use_id = payload.get("tool_use_id")
    if not tool_use_id:
        raise HookFailureError("event has no tool_use_id")

    return hook_state_dir(PRE_DIR) / f"{os.path.basename(tool_use_id)}.json"


def prune_old_snapshots(directory):
    cutoff = time.time() - PRE_MAX_AGE_SECONDS
    for stored in directory.iterdir():
        try:
            if stored.stat().st_mtime < cutoff:
                stored.unlink()
        except OSError as error:
            sys.stderr.write(f"branch_facts: pre: cannot prune {stored}: {error}\n")


def run_pre(payload):
    tops = repo_tops(payload)
    if not tops:
        return

    target = snapshot_file(payload)
    target.parent.mkdir(parents=True, exist_ok=True)
    prune_old_snapshots(target.parent)
    snapshot = {top: ref_snapshot(top) for top in tops}
    script_core.write_text_atomically(target, json.dumps(snapshot))


def rev_list(repo, tip, excluded, *options):
    """The commits reachable from `tip` and from none of `excluded`."""
    arguments = ["rev-list", *options, tip]
    if excluded:
        arguments += ["--not", *excluded]

    output = script_core.git_output(repo, *arguments)
    if output is None:
        raise HookFailureError(f"git rev-list failed for {tip} in {repo}")

    return output.splitlines()


patch_id = branch_facts.patch_id


def removed_patch_ids(repo, old, changed):
    """The patch ids of the commits the call removed from a ref: `<old tip> --not <new tip>`."""
    ids = set()
    for ref, new_sha in changed.items():
        old_sha = old["heads"].get(ref)
        if old_sha is None:
            continue

        for commit in rev_list(repo, old_sha, [new_sha]):
            ids.add(patch_id(repo, commit))
    ids.discard("")
    return ids


def excluded_tips(old, new, changed):
    """Every old branch tip, every old remote tip, and each remote tip the call moved that tracks a branch the call
    did not change (a fetch or pull; a push moves the tracking ref of a branch it changed)."""
    changed_branches = {ref.removeprefix(HEADS_PREFIX) for ref in changed}
    tips = list(old["heads"].values()) + list(old["remotes"].values())
    for ref, sha in new["remotes"].items():
        remote_branch = ref.removeprefix(REMOTES_PREFIX).partition("/")[2]
        if remote_branch not in changed_branches:
            tips.append(sha)
    return list(dict.fromkeys(tips))


def brings_in_commits(subject):
    """Whether a reflog entry moved the branch onto commits made elsewhere: a pull or merge, a reset, or the
    checkout that starts a rebase (its picks re-create local commits, which the patch-id filter handles)."""
    if subject.startswith("pull") and "(pick)" not in subject:
        return True

    return subject.startswith(("merge ", "reset:")) or "(start)" in subject


def rebase_onto(subject):
    action, separator, sha = subject.rpartition(" onto ")
    if separator and ("rebase (finish):" in action or (action.startswith("pull") and "(finish):" in action)):
        return sha
    return None


def creates_merge(subject):
    return (subject.startswith("commit (merge):")
            or subject.partition(": ")[2].startswith("Merge made by "))


def pulled_commits(repo, ref, old_sha):
    """The commits integrated or replayed by the call rather than authored on `ref` since `old_sha`."""
    listing = script_core.git_output(repo, "reflog", "show", "--format=%H%x09%gs", ref)
    if listing is None:
        raise HookFailureError(f"git reflog failed for {ref} in {repo}")

    entries = []
    for line in listing.splitlines():
        entry_sha, _tab, subject = line.partition("\t")
        if entry_sha == old_sha:
            break
        entries.append((entry_sha, subject))

    pulled = set()
    previous = old_sha
    for entry_sha, subject in reversed(entries):
        excluded = [previous] if previous else []
        onto = rebase_onto(subject)
        if onto:
            pulled.update(rev_list(repo, onto, excluded))
            # A rebase can replay empty merges, which have no patch id for the removed-commit filter.
            pulled.update(rev_list(repo, entry_sha, [onto], "--merges"))
        elif creates_merge(subject):
            pulled.update(rev_list(repo, f"{entry_sha}^@", excluded))
        elif brings_in_commits(subject):
            pulled.update(rev_list(repo, entry_sha, excluded))
        previous = entry_sha
    return pulled


def record_branch_commits(repo, ref, sha, excluded, removed, session, old_sha):
    branch = ref.removeprefix(HEADS_PREFIX)
    known = {fact.get("sha") for fact in branch_facts.read_facts(repo, branch) if fact.get("kind") == "commit"}
    pulled = pulled_commits(repo, ref, old_sha)
    has_agent_commit = False
    for commit in rev_list(repo, sha, excluded):
        if commit in pulled:
            continue
        if commit in known:
            # A sibling checkout can already have appended this commit to the shared facts file.
            has_agent_commit = True
            continue

        commit_patch_id = patch_id(repo, commit)
        if commit_patch_id in removed:
            continue

        fact = {**fact_base("commit", session), "sha": commit, "patch_id": commit_patch_id}
        branch_facts.append_fact(repo, branch, fact)
        known.add(commit)
        has_agent_commit = True
    return has_agent_commit


def refresh_pushed_branch(repo, ref, sha, old, new):
    branch = ref.removeprefix(HEADS_PREFIX)
    tracking_moved = any(tip == sha and old["remotes"].get(remote) != tip
                         and remote.removeprefix(REMOTES_PREFIX).partition("/")[2] == branch
                         for remote, tip in new["remotes"].items())
    if tracking_moved and script_utils.current_branch(repo) == branch:
        from push_branch import rerun_branch_row

        rerun_branch_row(repo, branch)


def record_commits(repo, old, session):
    new = ref_snapshot(repo)
    changed = {ref: sha for ref, sha in new["heads"].items() if old["heads"].get(ref) != sha}
    if not changed:
        return

    excluded = excluded_tips(old, new, changed)
    removed = removed_patch_ids(repo, old, changed)
    for ref, sha in changed.items():
        branch = ref.removeprefix(HEADS_PREFIX)
        try:
            if record_branch_commits(repo, ref, sha, excluded, removed, session, old["heads"].get(ref)):
                refresh_pushed_branch(repo, ref, sha, old, new)
        except (HookFailureError, branch_facts.BranchFactsError, OSError, subprocess.SubprocessError) as error:
            report_failure("commit", error, repo, branch)


def run_commit(payload):
    stored = snapshot_file(payload)
    if not stored.exists():
        cwd = payload.get("cwd") or os.getcwd()
        if script_utils.repo_root(cwd) is None:
            return

        raise HookFailureError(f"no ref snapshot for tool_use_id {payload.get('tool_use_id')}")

    before = json.loads(stored.read_text(encoding="utf-8"))
    stored.unlink()
    for repo, old in before.items():
        try:
            record_commits(repo, old, payload.get("session_id"))
        except (HookFailureError, branch_facts.BranchFactsError, OSError, subprocess.SubprocessError) as error:
            report_failure("commit", error, repo, branch_for_failure(repo))


def run_ask(payload):
    cwd = payload.get("cwd") or os.getcwd()
    branch = branch_identity.branch_of(cwd)
    branch_facts.append_fact(cwd, branch, fact_base("ask", payload.get("session_id")))


def offsets_file(session):
    return hook_state_dir(OFFSETS_DIR) / f"{os.path.basename(session)}.json"


def load_offsets(path):
    if not path.exists():
        return {}

    return json.loads(path.read_text(encoding="utf-8"))


def locked_offsets(session):
    """The offsets file of a session and the lock path that guards it; the directory is made."""
    path = offsets_file(session)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path, str(path) + ".lock"


class TurnTail(NamedTuple):
    records: list
    new_offset: int


def transcript_tail(transcript, offset, end=None):
    """The records of the complete lines of `transcript` past `offset`, and the offset after the last of them."""
    with open(transcript, "rb") as handle:
        handle.seek(offset)
        data = handle.read() if end is None else handle.read(end - offset)
    if end is not None and len(data) != end - offset:
        raise HookFailureError(f"{transcript}: pending turn bytes are no longer available")

    last_newline = data.rfind(b"\n")
    if last_newline == -1:
        return TurnTail([], offset)

    complete = data[:last_newline + 1]
    records = []
    for line in complete.split(b"\n"):
        record = transcript_lines.parse_object(line) if line.strip() else None
        if record is not None:
            records.append(record)
    return TurnTail(records, offset + len(complete))


def group_records(records, include_sidechain):
    """Group by (cwd, gitBranch); include sidechain records only from dedicated subagent transcripts."""
    groups = {}
    for record in records:
        if record.get("isSidechain") and not include_sidechain:
            continue

        if not record.get("gitBranch") or not record.get("cwd"):
            continue

        groups.setdefault((record["cwd"], record["gitBranch"]), []).append(record)
    return groups


def turn_fact(source, records):
    usage = branch_facts.turn_usage(records)
    if not usage:
        return None

    stamps = [record["timestamp"] for record in records if record.get("timestamp")]
    versions = [record["version"] for record in records if record.get("version")]
    fact = fact_base("turn", source.session)
    fact.update(agent=source.agent, start=stamps[0] if stamps else None, end=stamps[-1] if stamps else None,
                usage=usage, version=versions[-1] if versions else None)
    return fact


def transcript_checkpoint(offsets, source):
    saved = offsets.get(source.transcript, 0)
    if isinstance(saved, int):
        saved = {"offset": saved, "directories": {}}
        offsets[source.transcript] = saved
    saved.update(agent=source.agent, include_sidechain=source.include_sidechain)
    return saved


def remember_checkout(checkpoint, cwd):
    if not cwd or cwd in checkpoint["directories"] or script_utils.repo_root(cwd) is None:
        return

    checkpoint["directories"][cwd] = str(branch_facts.facts_dir(cwd))
    checkpoint["checkout"] = cwd
    checkpoint["branch"] = branch_for_failure(cwd)


def record_group(source, checkpoint, group, records, replay):
    cwd, git_branch = group
    fact = turn_fact(source, records)
    if fact is None:
        return True

    directory = checkpoint["directories"].get(cwd)
    branch = git_branch if git_branch != DETACHED_BRANCH else None
    try:
        if directory is None:
            raise HookFailureError(f"no Git directory recorded for {cwd}")
        if branch is None:
            branch = branch_identity.branch_of(cwd)
        if not pathlib.Path(directory).parent.is_dir():
            raise HookFailureError(f"Git directory no longer exists for {cwd}: {directory}")
        facts_file = branch_facts.facts_file(directory, branch)
        identity = [source.transcript, checkpoint["offset"], checkpoint["pending"], cwd, git_branch]
        fact["turn_id"] = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
        existing = branch_facts.facts_in_file(facts_file) if replay else []
        if not any(row.get("turn_id") == fact["turn_id"] for row in existing):
            append_jsonl(facts_file, fact)
    except (HookFailureError, branch_identity.BranchUnresolvedError, branch_facts.BranchFactsError, OSError) as error:
        report_failure(source.mode, error, cwd, branch, directory=directory)
        return False
    return True


def record_turn_batch(source, checkpoint, offsets, path):
    """Persist the range before appending so a retry keeps the same IDs even if the transcript grew."""
    end = checkpoint.get("pending")
    tail = transcript_tail(source.transcript, checkpoint["offset"], end)
    if tail.new_offset == checkpoint["offset"]:
        return False

    groups = group_records(tail.records, source.include_sidechain)
    for cwd, _branch in groups:
        remember_checkout(checkpoint, cwd)
    checkpoint["pending"] = tail.new_offset
    script_core.write_text_atomically(path, json.dumps(offsets))
    recorded = [record_group(source, checkpoint, group, records, end is not None)
                for group, records in groups.items()]
    if not all(recorded):
        return False
    checkpoint["offset"] = checkpoint.pop("pending")
    script_core.write_text_atomically(path, json.dumps(offsets))
    return end is not None


def record_turns(source, cwd=None):
    path, lock = locked_offsets(source.session)
    with file_lock.hold_exclusive(lock, LOCK_SECONDS):
        offsets = load_offsets(path)
        checkpoint = transcript_checkpoint(offsets, source)
        remember_checkout(checkpoint, cwd)
        if record_turn_batch(source, checkpoint, offsets, path):
            record_turn_batch(source, checkpoint, offsets, path)


def run_turn(payload):
    session = payload.get("session_id")
    is_agent = payload.get("hook_event_name") == SUBAGENT_STOP
    transcript = payload.get("agent_transcript_path") if is_agent else payload.get("transcript_path")
    if not session or not transcript:
        raise HookFailureError("event has no session_id or transcript path")

    agent = (payload.get("agent_type") or "agent") if is_agent else MAIN_AGENT
    record_turns(TurnSource(session, transcript, agent, is_agent, "turn"), payload.get("cwd"))


def register_transcript(source, cwd):
    path, lock = locked_offsets(source.session)
    with file_lock.hold_exclusive(lock, LOCK_SECONDS):
        offsets = load_offsets(path)
        remember_checkout(transcript_checkpoint(offsets, source), cwd)
        script_core.write_text_atomically(path, json.dumps(offsets))


def sweep_session(session, path):
    for transcript, checkpoint in load_offsets(path).items():
        saved = checkpoint if isinstance(checkpoint, dict) else {"offset": checkpoint}
        try:
            size = os.path.getsize(transcript)
            if size <= saved["offset"] and "pending" not in saved:
                continue
            source = TurnSource(session, transcript, str(saved.get("agent", MAIN_AGENT)),
                                bool(saved.get("include_sidechain")), "sweep")
            record_turns(source)
        except (HookFailureError, OSError, ValueError, file_lock.LockTimeoutError) as error:
            if isinstance(error, FileNotFoundError) and "pending" not in saved:
                continue
            cwd = saved.get("checkout")
            directory = saved.get("directories", {}).get(cwd)
            report_failure("sweep", f"{transcript}: {error}", cwd, saved.get("branch"), directory=directory)


def run_sweep(payload):
    session = payload.get("session_id")
    transcript = payload.get("transcript_path")
    if not session or not transcript:
        raise HookFailureError("event has no session_id or transcript path")

    register_transcript(TurnSource(session, transcript, MAIN_AGENT, False, "sweep"), payload.get("cwd"))
    live = {row["sessionId"] for row in session_registry.identified_session_rows()}
    for path in sorted(hook_state_dir(OFFSETS_DIR).glob("*.json")):
        if path.stem != os.path.basename(session) and path.stem not in live:
            sweep_session(path.stem, path)


MODES = {"pre": run_pre, "commit": run_commit, "ask": run_ask, "turn": run_turn, "sweep": run_sweep}


def main(argv):
    if len(argv) != 2 or argv[1] not in MODES:
        sys.stderr.write("usage: branch_facts.py pre|commit|ask|turn|sweep\n")
        return 0

    if not telemetry_enabled.telemetry_enabled():
        return 0

    mode = argv[1]
    payload = {}
    try:
        payload = json.loads(sys.stdin.read())
        if not isinstance(payload, dict):
            raise HookFailureError("event is not a JSON object")

        MODES[mode](payload)
    except Exception as error:
        repo = payload.get("cwd") if isinstance(payload, dict) else None
        report_failure(mode, error, repo, branch_for_failure(repo))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
