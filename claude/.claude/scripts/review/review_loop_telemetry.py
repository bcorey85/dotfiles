"""Telemetry row writers for review_loop_script.py (metrics, run, and finding rows)."""

import hashlib
import pathlib
import sys
import typing

import loop_transcript
import script_utils
from review_loop_findings import UNLOCATED
from review_loop_fix_induced import fix_induced_tag, previous_fix_ranges

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
SKILLS = SCRIPT_DIR.parent.parent / "skills" / "review"
LOG_TIMEOUT_SECONDS = 60


def log_call(repo, command):
    """(exit code, output) of a skill logger; a logger that cannot run is (1, "")."""
    try:
        code, output = script_utils.run_command(command, repo, timeout=LOG_TIMEOUT_SECONDS)
    except OSError as error:
        key = f"{pathlib.Path(command[0]).name} {command[1]}"
        print(f"review-loop-script: {key} could not run: {error}", file=sys.stderr)
        return 1, ""

    if code != 0:
        key = f"{pathlib.Path(command[0]).name} {command[1]}"
        print(f"review-loop-script: {key} exited {code}: {output}", file=sys.stderr)
    return code, output


def stable_finding_id(session, lane, scope_fields, gate, spot):
    """The ledger id of one finding. The same reviewer filing the same finding again, in a later round or a rerun of
    this review, gets the same id, so its row supersedes the earlier one instead of adding a second. The spot is the
    file and the finding's title plus a `#n` ordinal among same-title findings in that file; the line is left out, so a
    finding whose line moved keeps its id."""
    key = "\0".join([session, lane, *scope_fields, gate, spot])
    return hashlib.sha256(key.encode()).hexdigest()[: loop_transcript.FINDING_ID_HEX_LEN]


class TelemetryRun(typing.NamedTuple):
    """What the telemetry rows of one loop run carry. With `out`, a finding of round two or later gets `fix_induced`
    from the fix diff that the round before it wrote there."""

    session: str
    lane: str
    scope_fields: list
    iter_count: int
    tallies: dict
    run_rows: list
    out: pathlib.Path | None = None


def log_metrics_row(repo, run):
    """Writes the metrics row of the run."""
    tallies = run.tallies
    log_call(
        repo,
        [
            str(SKILLS / "log-review-metrics"),
            f"lane={run.lane}",
            f"iter={run.iter_count}",
            f"fix={tallies['fix']}",
            f"ask={tallies['ask']}",
            f"nit={tallies['nit']}",
            f"blocker={tallies['blocker']}",
            f"fixed={tallies['fixed']}",
            f"skipped_fp={tallies['skipped_fp']}",
            "test_intent_ran=0",
            "culled=0",
            "comment_noise=0",
            f"smells={tallies['smells']}",
            f"result={tallies['result']}",
        ],
    )


def finding_log_command(run, row, finding, fix_ranges):
    """The log-review-finding command of one finding of a run row."""
    path, line = finding["finding"].path, finding["finding"].line
    location = [f"file={path}", f"line={line}"] if path else [f"file={UNLOCATED}"]
    finding_id = stable_finding_id(run.session, run.lane, run.scope_fields, row["gate"], finding["spot"])
    command = [
        str(SKILLS / "log-review-finding"),
        "kind=finding",
        f"finding_id={finding_id}",
        f"lane={run.lane}",
        *run.scope_fields,
        f"iter={row['iter']}",
        f"gate={row['gate']}",
        f"disposition={finding['disposition']}",
        f"class={finding['finding'].finding_class}",
        *location,
        f"actioned={finding['actioned']}",
    ]
    if finding["disposition"] == "fix":
        command.append(f"source={finding['source']}")
    fix_induced = fix_induced_tag(finding.get("fix_induced", ""), row["iter"], path, line, fix_ranges)
    if fix_induced:
        command.append(f"fix_induced={fix_induced}")
    if finding.get("docs_kind"):
        command.append(f"docs_kind={finding['docs_kind']}")
    return command


def log_finding(repo, run, row, finding, fix_ranges):
    """Writes one finding row. Returns its {file, line, finding_id} stop-row entry when it is an ask and the logger
    printed an id, else None."""
    code, output = log_call(repo, finding_log_command(run, row, finding, fix_ranges))
    printed_ids = loop_transcript.PRINTED_FINDING_ID.findall(output)
    if finding["disposition"] != "ask" or code != 0 or not printed_ids:
        return None
    return {"file": finding["finding"].path or UNLOCATED, "line": finding["finding"].line, "finding_id": printed_ids[0]}


def log_row_findings(repo, run, row, fix_ranges):
    """Writes the finding rows of one run row. Returns ({ask text: finding_id}, ask_rows) of its asks."""
    ask_ids, ask_rows = {}, []
    for finding in row["findings"]:
        ask_row = log_finding(repo, run, row, finding, fix_ranges)
        if ask_row:
            ask_ids.setdefault(finding["finding"], ask_row["finding_id"])
            ask_rows.append(ask_row)
    return ask_ids, ask_rows


def write_telemetry(repo, run):
    """Writes the metrics row, and each run and finding row of one TelemetryRun. Returns ({ask text: finding_id},
    ask_rows): the id that log-review-finding printed for each ask row, and the {file, line, finding_id} entries the
    stop row carries. With `run.out`, a finding of round two or later gets `fix_induced` from the fix diff that the
    round before it wrote there."""
    log_metrics_row(repo, run)
    logger = str(SKILLS / "log-review-finding")
    ask_ids, ask_rows = {}, []
    for row in run.run_rows:
        log_call(
            repo,
            [
                logger,
                "kind=run",
                f"lane={run.lane}",
                *run.scope_fields,
                f"iter={row['iter']}",
                f"gate={row['gate']}",
                f"n_findings={len(row['findings'])}",
                f"diff_loc={row['loc']}",
                f"result={row['result']}",
                f"source={row['source']}",
            ],
        )
        fix_ranges = previous_fix_ranges(run.out, row["iter"]) if run.out and row["iter"] > 1 else {}
        row_ask_ids, row_ask_rows = log_row_findings(repo, run, row, fix_ranges)
        for ask, finding_id in row_ask_ids.items():
            ask_ids.setdefault(ask, finding_id)
        ask_rows += row_ask_rows
    return ask_ids, ask_rows
