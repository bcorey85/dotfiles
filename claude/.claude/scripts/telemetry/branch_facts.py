#!/usr/bin/env python3
"""branch_facts.py: hook that appends agent commits, asks and per-turn usage to the per-branch facts file.

usage: branch_facts.py pre|commit|ask|turn|sweep   (the hook's JSON on stdin)

  pre     PreToolUse Bash: snapshot the branch and remote refs of the cwd repo and of each repo a git call names.
  commit  PostToolUse and PostToolUseFailure Bash: each commit that the call added to a branch is a `commit` fact,
          unless it is a user commit that the call rebased or a commit that came from a remote.
  ask     PostToolUse AskUserQuestion: one `ask` fact.
  turn    Stop, SubagentStop, SessionEnd: the usage of the transcript text past the stored offset, as `turn` facts.
  sweep   SessionStart: registers this session's transcript, then records the turns of every other registered
          transcript that grew past its stored offset (a crashed session's last turn).

Fails open: every mode exits 0, and a failure goes to `branch-facts/_failed.jsonl` and one stderr line. Writes
nothing while the metrics switch is off.
"""
import datetime
import json
import os
import pathlib
import subprocess
import sys
import time
from typing import NamedTuple

TELEMETRY_DIR = pathlib.Path(__file__).resolve().parent
# lib goes first so that `import branch_facts` is the lib module, not this script.
sys.path[:0] = [str(TELEMETRY_DIR.parent / "lib")]
import branch_facts
import branch_identity
import file_lock
import git_commit_calls
import iso_time
import script_core
import script_utils
import telemetry_enabled
import transcript_lines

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


def report_failure(mode, error, repo=None, branch=None):
    reason = " ".join((str(error) or type(error).__name__).split())
    sys.stderr.write(f"branch_facts: {mode}: {reason}\n")
    if not repo:
        return

    entry = {"at": now_text(), "mode": mode, "reason": reason}
    if branch:
        entry["branch"] = branch
    try:
        branch_facts.append_failure(repo, entry)
    except (OSError, branch_facts.BranchFactsError) as write_error:
        sys.stderr.write(f"branch_facts: {mode}: cannot record the failure: {write_error}\n")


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


def rev_list(repo, tip, excluded):
    """The non-merge commits reachable from `tip` and from none of `excluded`."""
    arguments = ["rev-list", "--no-merges", tip]
    if excluded:
        arguments += ["--not", *excluded]

    output = script_core.git_output(repo, *arguments)
    if output is None:
        raise HookFailureError(f"git rev-list failed for {tip} in {repo}")

    return output.splitlines()


def patch_id(repo, sha):
    """`git patch-id --stable` of one commit; "" for a commit with no diff."""
    diff = subprocess.run(["git", "diff-tree", "-p", "--root", sha], cwd=repo, capture_output=True, check=True)
    done = subprocess.run(["git", "patch-id", "--stable"], input=diff.stdout, cwd=repo, capture_output=True,
                          check=True)
    fields = done.stdout.split()
    return fields[0].decode() if fields else ""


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


def pulled_commits(repo, ref, old_sha):
    """The commits the call's reflog entries for `ref` brought in from elsewhere since `old_sha`."""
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
        if brings_in_commits(subject):
            pulled.update(rev_list(repo, entry_sha, [previous] if previous else []))
        previous = entry_sha
    return pulled


def record_branch_commits(repo, ref, sha, excluded, removed, session, old_sha):
    branch = ref.removeprefix(HEADS_PREFIX)
    known = {fact.get("sha") for fact in branch_facts.read_facts(repo, branch) if fact.get("kind") == "commit"}
    known |= pulled_commits(repo, ref, old_sha)
    for commit in rev_list(repo, sha, excluded):
        if commit in known:
            continue

        commit_patch_id = patch_id(repo, commit)
        if commit_patch_id in removed:
            continue

        fact = {**fact_base("commit", session), "sha": commit, "patch_id": commit_patch_id}
        branch_facts.append_fact(repo, branch, fact)
        known.add(commit)


def record_commits(repo, old, session):
    new = ref_snapshot(repo)
    changed = {ref: sha for ref, sha in new["heads"].items() if old["heads"].get(ref) != sha}
    if not changed:
        return

    excluded = excluded_tips(old, new, changed)
    removed = removed_patch_ids(repo, old, changed)
    for ref, sha in changed.items():
        record_branch_commits(repo, ref, sha, excluded, removed, session, old["heads"].get(ref))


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
            report_failure("commit", error, repo)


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


def transcript_tail(transcript, offset):
    """The records of the complete lines of `transcript` past `offset`, and the offset after the last of them."""
    with open(transcript, "rb") as handle:
        handle.seek(offset)
        data = handle.read()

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
    """The records by (cwd, gitBranch). Sidechain records and records with no gitBranch (work outside a checkout)
    are left out."""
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


def record_group(source, cwd, git_branch, records):
    fact = turn_fact(source, records)
    if fact is None:
        return

    branch = git_branch
    if git_branch == DETACHED_BRANCH:
        branch = branch_identity.branch_of(cwd)
    branch_facts.append_fact(cwd, branch, fact)


def record_turns(source):
    """Appends the turns in the transcript past its stored offset, then stores the new offset, under the lock."""
    path, lock = locked_offsets(source.session)
    with file_lock.hold_exclusive(lock, LOCK_SECONDS):
        offsets = load_offsets(path)
        tail = transcript_tail(source.transcript, offsets.get(source.transcript, 0))
        groups = group_records(tail.records, source.include_sidechain)
        for (cwd, git_branch), records in groups.items():
            try:
                record_group(source, cwd, git_branch, records)
            except (branch_identity.BranchUnresolvedError, branch_facts.BranchFactsError, OSError) as error:
                report_failure(source.mode, error, cwd, git_branch)
        offsets[source.transcript] = tail.new_offset
        script_core.write_text_atomically(path, json.dumps(offsets))


def run_turn(payload):
    session = payload.get("session_id")
    is_agent = payload.get("hook_event_name") == SUBAGENT_STOP
    transcript = payload.get("agent_transcript_path") if is_agent else payload.get("transcript_path")
    if not session or not transcript:
        raise HookFailureError("event has no session_id or transcript path")

    agent = (payload.get("agent_type") or "agent") if is_agent else MAIN_AGENT
    record_turns(TurnSource(session, transcript, agent, is_agent, "turn"))


def register_transcript(session, transcript):
    path, lock = locked_offsets(session)
    with file_lock.hold_exclusive(lock, LOCK_SECONDS):
        offsets = load_offsets(path)
        offsets.setdefault(transcript, 0)
        script_core.write_text_atomically(path, json.dumps(offsets))


def sweep_session(session, path):
    for transcript, offset in load_offsets(path).items():
        if not os.path.exists(transcript) or os.path.getsize(transcript) <= offset:
            continue

        try:
            record_turns(TurnSource(session, transcript, MAIN_AGENT, False, "sweep"))
        except (OSError, ValueError, file_lock.LockTimeoutError) as error:
            report_failure("sweep", f"{transcript}: {error}")


def run_sweep(payload):
    session = payload.get("session_id")
    transcript = payload.get("transcript_path")
    if not session or not transcript:
        raise HookFailureError("event has no session_id or transcript path")

    register_transcript(session, transcript)
    for path in sorted(hook_state_dir(OFFSETS_DIR).glob("*.json")):
        if path.stem != os.path.basename(session):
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
        report_failure(mode, error, repo)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
