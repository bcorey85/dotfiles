"""branch_facts.py: the per-branch facts file, `<git-common-dir>/branch-facts/<quoted branch>.jsonl`.

Each line is one fact with `at`, `kind` and `session`: a `turn` (agent, start, end, usage per model, version), an `ask`
or a `commit` (full sha, patch id). Hook failures go to `branch-facts/_failed.jsonl`. Facts are appended as JSONL.
`turn_usage` folds transcript records into the usage of one turn."""
import json
import pathlib
import subprocess
import urllib.parse
from collections import defaultdict

import git_reflog
import script_core
from script_state_io import append_jsonl

FACTS_DIR_NAME = "branch-facts"
FAILED_NAME = "_failed.jsonl"
MERGE_PATCH_PREFIX = "merge:"
# (transcript usage key, name in a fact), in comparison order: output_tokens last, as it grows while a response streams.
TURN_USAGE_KEYS = (("input_tokens", "input"), ("cache_creation_input_tokens", "cache_write"),
                   ("cache_read_input_tokens", "cache_read"), ("output_tokens", "output"))
UNKNOWN_MODEL = "unknown"


class BranchFactsError(RuntimeError):
    """The facts file cannot be located or read; the message names the repo or file."""


def facts_dir(repo):
    common = script_core.git_output(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if not common:
        raise BranchFactsError(f"{repo} is not inside a git repository")

    return pathlib.Path(common) / FACTS_DIR_NAME


def facts_path(repo, branch):
    return facts_file(facts_dir(repo), branch)


def facts_file(directory, branch):
    name = urllib.parse.quote(branch, safe="")
    return pathlib.Path(directory) / f"{name}.jsonl"


def append_fact(repo, branch, fact):
    """Appends `fact` to the branch's facts file as one line."""
    append_jsonl(facts_path(repo, branch), fact)


def append_failure(repo, entry):
    """Appends a hook failure (`at`, `mode`, `reason`, and `branch` when known) to `_failed.jsonl`."""
    append_jsonl(facts_dir(repo) / FAILED_NAME, entry)


def facts_in_file(path):
    """The facts in one file, oldest first; [] when it does not exist."""
    if not path.exists():
        return []

    facts = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            fact = json.loads(line)
        except ValueError as error:
            raise BranchFactsError(f"{path}:{number}: not JSON ({error})") from error
        if not isinstance(fact, dict):
            raise BranchFactsError(f"{path}:{number}: expected a JSON object")
        facts.append(fact)
    return facts


def read_facts(repo, branch):
    """The facts of the branch, oldest first; [] when it has no file."""
    return facts_in_file(facts_path(repo, branch))


def patch_id(repo, sha):
    """Stable patch id; a nonempty first-parent merge diff has a distinct key, never used for attribution."""
    diff = subprocess.run(["git", "diff-tree", "--format=%P", "--diff-merges=first-parent", "-p", "--root", sha],
                          cwd=repo, capture_output=True, check=True)
    parents, _, patch = diff.stdout.partition(b"\n")
    done = subprocess.run(["git", "patch-id", "--stable"], input=patch, cwd=repo, capture_output=True,
                          check=True)
    fields = done.stdout.split()
    if not fields:
        return ""

    prefix = MERGE_PATCH_PREFIX if len(parents.split()) > 1 else ""
    return prefix + fields[0].decode()


def merge_replay_keys(repo, tip, *excluded):
    """Group merges by parent count and the author and full message reused by Git's `merge -C`."""
    listing = script_core.git_output(repo, "log", "--no-show-signature", "--merges", "-z",
                                     "--format=%H%x00%P%x00%an%x00%ae%x00%at%x00%B", tip, "--not", *excluded, "--")
    if listing is None:
        raise BranchFactsError(f"git log failed for merge replay from {tip} in {repo}")

    groups = defaultdict(list)
    fields = listing.removesuffix("\0").split("\0") if listing else []
    for index in range(0, len(fields), 6):
        sha, parents, name, email, authored, message = fields[index:index + 6]
        groups[len(parents.split()), name, email, authored, message].append(sha)
    return groups


def carry_merge_ownership(repo, update, onto, owned):
    """Move ownership only between unambiguous removed and replayed merges in this rebase."""
    removed = merge_replay_keys(repo, update.before, update.after)
    if not any(owned.intersection(shas) for shas in removed.values()):
        return

    replayed = merge_replay_keys(repo, update.after, update.before, onto)
    for key, sources in removed.items():
        targets = replayed.get(key, ())
        if len(sources) == len(targets) == 1 and sources[0] in owned:
            owned.remove(sources[0])
            owned.add(targets[0])


def rewritten_merges(repo, ref, missing):
    """Follow missing merge facts through completed rebases of this ref, not through pulls or matching patches."""
    owned = set(missing)
    for update in git_reflog.ref_updates(repo, ref):
        onto = git_reflog.rebase_onto(update.subject)
        if onto and update.before:
            carry_merge_ownership(repo, update, onto, owned)
    return owned - missing


def turn_counts(usage):
    return tuple(int(usage.get(key) or 0) for key, _name in TURN_USAGE_KEYS)


def newest_usage_per_request(records):
    """For each requestId, the (model, counts) of its record with the largest usage tuple. A response streams as
    several records of one requestId whose usage grows, so only the largest counts."""
    best = {}
    for record in records:
        message = record.get("message")
        if not isinstance(message, dict):
            continue

        usage = message.get("usage")
        request = record.get("requestId") or record.get("uuid")
        if not isinstance(usage, dict) or not request:
            continue

        counts = turn_counts(usage)
        held = best.get(request)
        if held is None or counts > held[1]:
            best[request] = (message.get("model") or UNKNOWN_MODEL, counts)
    return best


def turn_usage(lines):
    """{model id: {input, cache_write, cache_read, output}} summed over the requests in the transcript records."""
    totals = {}
    for model, counts in newest_usage_per_request(lines).values():
        entry = totals.setdefault(model, {name: 0 for _key, name in TURN_USAGE_KEYS})
        for (_key, name), count in zip(TURN_USAGE_KEYS, counts, strict=True):
            entry[name] += count
    return totals
