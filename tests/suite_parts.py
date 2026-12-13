#!/usr/bin/env python3
"""Runs the unit suite in parts, and checks that the parts together ran every test once.

  suite_parts.py run I/N REPORT   run part I of N, write REPORT as one line of JSON
  suite_parts.py check            read the JSON object of part reports on stdin; one line per problem, exit 1"""

import collections
import json
import pathlib
import re
import sys
import time

_REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
_LIB_DIR = _REPO_ROOT / "agent-toolkit" / "claude" / ".claude" / "scripts" / "lib"
if not _LIB_DIR.is_dir():
    _LIB_DIR = _REPO_ROOT / "claude" / ".claude" / "scripts" / "lib"
sys.path.insert(0, str(_LIB_DIR))
import parallel_tests
import script_utils

PART_FORM = "I/N with 1 <= I <= N, for example 2/6"
REPORT_FORM = (
    '{"part": I, "of": N, "jobs": [{"file": name, "shard": int, "shards": int, "ran": int, '
    '"total": int or null, "chosen": int or null}]}'
)


def parse_part(spec):
    match = re.fullmatch(r"(\d+)/(\d+)", spec)
    if match is None:
        return None
    index, count = int(match.group(1)), int(match.group(2))
    if not 1 <= index <= count:
        return None
    return index, count


def part_report(index, count, per_file):
    jobs = []
    for test_file in sorted(per_file):
        entry = per_file[test_file]
        processes = zip(entry["shards"], entry["shard_runs"], strict=True)
        for (shard_index, shard_count), (ran, shard_report) in processes:
            shard_report = shard_report or {}
            jobs.append(
                {
                    "file": test_file,
                    "shard": shard_index,
                    "shards": shard_count,
                    "ran": ran,
                    "total": shard_report.get("total"),
                    "chosen": shard_report.get("chosen"),
                }
            )
    return {"part": index, "of": count, "jobs": jobs}


def run_part(spec, report_path):
    part = parse_part(spec)
    if part is None:
        print(f"suite_parts.py: not a part: {spec!r}; expected {PART_FORM}", file=sys.stderr)
        return 2
    index, count = part
    jobs = parallel_tests.build_jobs()[index - 1 :: count]
    wall_started = time.monotonic()
    per_file = parallel_tests.run_jobs(jobs)
    status = parallel_tests.report_results(per_file, wall_started)
    tests_run = sum(entry["count"] for entry in per_file.values())
    if tests_run == 0:
        print(f"suite_parts.py: part {spec} ran no test", file=sys.stderr)
        status = 1
    report = part_report(index, count, per_file)
    report_text = json.dumps(report, separators=(",", ":"))
    pathlib.Path(report_path).write_text(report_text + "\n")
    return status


def is_job_entry(job):
    if not isinstance(job, dict) or not isinstance(job.get("file"), str):
        return False
    required_values = [job.get(key) for key in ("shard", "shards", "ran")]
    optional_values = [job.get(key) for key in ("total", "chosen")]
    required = all(script_utils.is_int(value) for value in required_values)
    optional = all(value is None or script_utils.is_int(value) for value in optional_values)
    return required and optional


def read_report(text):
    try:
        report = json.loads(text)
    except (TypeError, ValueError):
        return None
    if not isinstance(report, dict):
        return None
    if not script_utils.is_int(report.get("part")) or not script_utils.is_int(report.get("of")):
        return None
    jobs = report.get("jobs")
    if not isinstance(jobs, list) or not all(is_job_entry(job) for job in jobs):
        return None
    return report


def part_set_problems(reports):
    if not reports:
        return ["no readable part report"]
    counts = sorted({report["of"] for report in reports})
    if len(counts) > 1:
        return [f"the reports name different part counts: {counts}"]
    problems = []
    seen = collections.Counter(report["part"] for report in reports)
    for part in range(1, counts[0] + 1):
        if seen[part] == 0:
            problems.append(f"part {part} of {counts[0]} has no report")
        if seen[part] > 1:
            problems.append(f"part {part} of {counts[0]} has {seen[part]} reports")
    for report in reports:
        if sum(job["ran"] for job in report["jobs"]) == 0:
            problems.append(f"part {report['part']} ran no test")
    return problems


def job_key(job):
    return job["file"], job["shard"], job["shards"]


def job_problems(reported_jobs):
    # Returns (problems, files whose job list is wrong). The reported jobs must be exactly build_jobs(), each once.
    built_jobs = parallel_tests.build_jobs()
    expected = collections.Counter(built_jobs)
    reported = collections.Counter(job_key(job) for job in reported_jobs)
    problems = []
    bad_files = set()
    for key in sorted(expected.keys() | reported.keys()):
        file_name, shard, shards = key
        label = f"{file_name} process {shard + 1} of {shards}"
        if reported[key] == 0:
            problems.append(f"job missing from the reports: {label}")
        elif key not in expected:
            problems.append(f"job unknown to the job list: {label}")
        elif reported[key] > 1:
            problems.append(f"job reported {reported[key]} times: {label}")
        else:
            continue
        bad_files.add(file_name)
    return problems, bad_files


def file_count_problems(reported_jobs, bad_files):
    # Returns (problems, file count): each file's tests run against its shards' totals, for files with a right job list.
    shard_runs = collections.defaultdict(list)
    for job in sorted(reported_jobs, key=job_key):
        shard_report = None
        if job["total"] is not None and job["chosen"] is not None:
            shard_report = {"total": job["total"], "chosen": job["chosen"]}
        shard_runs[job["file"]].append((job["ran"], shard_report))
    problems = []
    for file_name in sorted(shard_runs):
        if file_name not in bad_files:
            problems += parallel_tests.count_problems(file_name, shard_runs[file_name])
    return problems, len(shard_runs)


def check_reports(outputs):
    # Returns (problems, tests, files, part count) for a {name: report text} object.
    if not isinstance(outputs, dict) or not outputs:
        return ["no part report: expected a JSON object with one report text per part"], 0, 0, 0
    problems = []
    reports = []
    for name in sorted(outputs):
        report = read_report(outputs[name])
        if report is None:
            problems.append(f"output {name!r} is not a part report; expected {REPORT_FORM}")
        else:
            reports.append(report)
    problems += part_set_problems(reports)
    reported_jobs = [job for report in reports for job in report["jobs"]]
    job_list_problems, bad_files = job_problems(reported_jobs)
    problems += job_list_problems
    count_problems, file_count = file_count_problems(reported_jobs, bad_files)
    problems += count_problems
    tests = sum(job["ran"] for job in reported_jobs)
    part_count = reports[0]["of"] if reports else 0
    return problems, tests, file_count, part_count


def check_stdin():
    try:
        outputs = json.loads(sys.stdin.read())
    except ValueError as error:
        print(f"suite_parts.py check: stdin is not JSON ({error}); expected an object of part reports", file=sys.stderr)
        return 1
    problems, tests, files, part_count = check_reports(outputs)
    if problems:
        for problem in problems:
            print(problem, file=sys.stderr)
        return 1
    print(f"{tests} tests in {files} files over {part_count} parts")
    return 0


def main(argv):
    if len(argv) == 3 and argv[0] == "run":
        return run_part(argv[1], argv[2])
    if argv == ["check"]:
        return check_stdin()
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
