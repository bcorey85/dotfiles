"""branch_facts.py: the per-branch facts file, `<git-common-dir>/branch-facts/<quoted branch>.jsonl`.

Each line is one fact with `at`, `kind` and `session`: a `turn` (agent, start, end, usage per model, version), an `ask`
or a `commit` (full sha, patch id). Hook failures go to `branch-facts/_failed.jsonl`. `append_fact` writes one line
with a single O_APPEND write, so concurrent hooks never interleave a line. `turn_usage` folds transcript records into
the usage of one turn. Standard library and script_core only."""
import json
import os
import pathlib
import subprocess
import urllib.parse

import script_core

FACTS_DIR_NAME = "branch-facts"
FAILED_NAME = "_failed.jsonl"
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
    name = urllib.parse.quote(branch, safe="")
    return facts_dir(repo) / f"{name}.jsonl"


def append_line(path, entry):
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(entry, separators=(",", ":"), ensure_ascii=False) + "\n"
    descriptor = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        os.write(descriptor, line.encode("utf-8"))
    finally:
        os.close(descriptor)


def append_fact(repo, branch, fact):
    """Appends `fact` to the branch's facts file as one line."""
    append_line(facts_path(repo, branch), fact)


def append_failure(repo, entry):
    """Appends a hook failure (`at`, `mode`, `reason`, and `branch` when known) to `_failed.jsonl`."""
    append_line(facts_dir(repo) / FAILED_NAME, entry)


def facts_in_file(path):
    """The facts in one file, oldest first; [] when it does not exist."""
    if not path.exists():
        return []

    facts = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            facts.append(json.loads(line))
        except ValueError as error:
            raise BranchFactsError(f"{path}:{number}: not JSON ({error})") from None
    return facts


def read_facts(repo, branch):
    """The facts of the branch, oldest first; [] when it has no file."""
    return facts_in_file(facts_path(repo, branch))


def patch_id(repo, sha):
    """`git patch-id --stable` of one commit; "" for a commit with no diff."""
    diff = subprocess.run(["git", "diff-tree", "-p", "--root", sha], cwd=repo, capture_output=True, check=True)
    done = subprocess.run(["git", "patch-id", "--stable"], input=diff.stdout, cwd=repo, capture_output=True,
                          check=True)
    fields = done.stdout.split()
    return fields[0].decode() if fields else ""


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
