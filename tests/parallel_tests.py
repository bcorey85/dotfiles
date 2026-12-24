#!/usr/bin/env python3
"""Run every tests/scripts/test_*.py file as its own process, `nproc` at a time, slowest first.

  parallel_tests.py                       run the suite, print one line per file and failing output; exit 1 on failure
  parallel_tests.py test_a.py test_b.py   run only the named files from tests/scripts; an unknown name exits non-zero
  parallel_tests.py --worker FILE         (internal) run the tests of FILE

Each process writes how many tests its file holds; the file fails when the process ran a different number. Expected
failures and skips follow unittest: they do not fail the file, and the run prints how many tests were skipped.

With SUITE_SUMMARY_FILE set, the run also writes its test count, file count and failed files there as JSON."""

import concurrent.futures
import fcntl
import functools
import importlib
import json
import os
import pathlib
import re
import signal
import subprocess
import sys
import tempfile
import time
import unittest

# REPO_ROOT overrides the repo that holds tests/scripts, so the bundle copy can run against the installed suite.
REPO_ROOT = pathlib.Path(os.environ.get("REPO_ROOT") or pathlib.Path(__file__).resolve().parent.parent)
SCRIPTS_TESTS = REPO_ROOT / "tests" / "scripts"
# A test process that runs longer than this many seconds is killed and its file reported as failed.
# TEST_FILE_TIMEOUT_SECONDS overrides the limit.
FILE_TIMEOUT_SECONDS = float(os.environ.get("TEST_FILE_TIMEOUT_SECONDS") or 1200)
# How much nicer than the runner each test process runs.
WORKER_NICENESS = 10
# Names the file where a test process writes how many tests the file holds.
TEST_TOTAL_VARIABLE = "PARALLEL_TESTS_TOTAL_FILE"
# tests/run.sh names a file here and turns its counts into the run's suite receipt.
SUMMARY_FILE_VARIABLE = "SUITE_SUMMARY_FILE"
# Slowest files by measured time, started before the rest (the rest start by file size, largest first).
HEAVY_FIRST = [
    "test_herdr_lane_resume.py",
    "test_herdr_worktree_prune_remove.py",
    "test_herdr_worktree_prune_safety.py",
]


def flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from flatten(item)
        else:
            yield item


def run_worker(test_file):
    # Raised niceness is inherited by every process the tests start, so interactive work stays responsive.
    os.nice(WORKER_NICENESS)
    sys.path.insert(0, str(SCRIPTS_TESTS))
    module = importlib.import_module(pathlib.Path(test_file).stem)
    all_tests = list(flatten(unittest.defaultTestLoader.loadTestsFromModule(module)))
    total_file = os.environ.get(TEST_TOTAL_VARIABLE)
    if total_file:
        test_total = len(all_tests)
        pathlib.Path(total_file).write_text(str(test_total))
    suite = unittest.TestSuite(all_tests)
    outcome = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if outcome.wasSuccessful() else 1


def build_jobs(file_names=()):
    # Returns the test file names to run, heaviest first. Given file names, keeps only those files and exits non-zero
    # on a name that is not a test file in SCRIPTS_TESTS. The file name is the last key of the order, so every runner
    # on the same checkout computes the same list.
    files = sorted(SCRIPTS_TESTS.glob("test_*.py"), key=lambda path: (-path.stat().st_size, path.name))
    if file_names:
        file_names = [pathlib.Path(name).name for name in file_names]
        known_names = {path.name for path in files}
        unknown_names = [name for name in file_names if name not in known_names]
        if unknown_names:
            sys.exit(f"parallel_tests.py: not a test file in {SCRIPTS_TESTS}: {' '.join(unknown_names)}")
        files = [path for path in files if path.name in file_names]
    jobs = [path.name for path in files]
    jobs.sort(key=lambda name: HEAVY_FIRST.index(name) if name in HEAVY_FIRST else len(HEAVY_FIRST))
    return jobs


def write_fixed_git_config(config_folder):
    # Writes the one global git config every test process sees; returns its path.
    # The empty file stands in for the machine's global ignore and attributes files.
    config_path = pathlib.Path(config_folder) / "gitconfig"
    empty_path = pathlib.Path(config_folder) / "empty"
    empty_path.write_text("")
    config_path.write_text(
        "[user]\n\tname = ci\n\temail = ci@example.com\n[init]\n\tdefaultBranch = master\n"
        f'[core]\n\texcludesFile = "{empty_path}"\n\tattributesFile = "{empty_path}"\n'
    )
    return config_path


def fixed_git_environment(config_path):
    # Returns the environment for a test process: the fixed config replaces the machine's global and system git config,
    # and config passed through the environment is dropped.
    environment = {
        name: value
        for name, value in os.environ.items()
        if name not in ("GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT")
        and not name.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_"))
    }
    environment["GIT_CONFIG_GLOBAL"] = str(config_path)
    environment["GIT_CONFIG_NOSYSTEM"] = "1"
    return environment


def slot_count():
    # Test files that may run at once across every suite run on this machine; SUITE_SLOT_COUNT overrides nproc.
    return int(os.environ.get("SUITE_SLOT_COUNT") or os.cpu_count() or 1)


def slot_folder():
    # Holds one lock file per slot; SUITE_SLOT_DIR overrides it. Without a runtime dir it falls back to the temp dir.
    configured = os.environ.get("SUITE_SLOT_DIR")
    if configured:
        return pathlib.Path(configured)
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime:
        return pathlib.Path(runtime) / "dotfiles-suite-slots"
    return pathlib.Path(tempfile.gettempdir()) / f"dotfiles-suite-slots-{os.getuid()}"


def acquire_slot(folder, count):
    # Blocks until one of `count` slot files is flocked; returns its open descriptor. The kernel frees the lock when the
    # process exits, so a crashed run leaks no slot.
    folder.mkdir(parents=True, exist_ok=True)
    while True:
        for number in range(count):
            slot_descriptor = os.open(folder / f"slot-{number}.lock", os.O_CREAT | os.O_WRONLY)
            try:
                fcntl.flock(slot_descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                os.close(slot_descriptor)
                continue
            return slot_descriptor
        time.sleep(0.05)


def run_job(test_file, environment, report_folder):
    slot_descriptor = acquire_slot(slot_folder(), slot_count())
    try:
        return run_job_in_slot(test_file, environment, report_folder)
    finally:
        os.close(slot_descriptor)


def read_test_total(total_path):
    # Returns the test count a test process wrote, or None when it wrote none or broke off mid-write.
    try:
        return int(total_path.read_text())
    except (OSError, ValueError):
        return None


def count_problems(test_file, tests_run, total):
    # Returns one line per way the tests that ran fail to add up to the whole file.
    if total is None:
        return [f"{test_file} wrote no readable count of its tests"]
    if tests_run != total:
        return [f"{test_file}: {tests_run} tests ran, but the file holds {total}"]
    return []


def run_job_in_slot(test_file, environment, report_folder):
    total_path = pathlib.Path(report_folder) / f"{test_file}.total"
    environment = dict(environment, **{TEST_TOTAL_VARIABLE: str(total_path)})
    started = time.monotonic()
    command = [sys.executable, str(pathlib.Path(__file__).resolve()), "--worker", test_file]
    # The worker leads its own process group, so a timeout kills the subprocesses its tests started too.
    process = subprocess.Popen(
        command,
        cwd=str(REPO_ROOT),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=environment,
        start_new_session=True,
    )
    timed_out = False

    try:
        stdout, stderr = process.communicate(timeout=FILE_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        timed_out = True
        os.killpg(process.pid, signal.SIGKILL)
        stdout, stderr = process.communicate()

    seconds = time.monotonic() - started
    output = (stdout or "") + (stderr or "")
    if timed_out:
        output += f"\n{test_file} timed out after {FILE_TIMEOUT_SECONDS:g}s and was killed\n"
    ran = re.search(r"^Ran (\d+) tests?", output, re.MULTILINE)
    test_count = int(ran.group(1)) if ran else 0
    passed = not timed_out and process.returncode == 0 and ran is not None
    return {
        "count": test_count,
        "total": read_test_total(total_path),
        "skipped": skipped_count(output),
        "seconds": seconds,
        "passed": passed,
        "output": output,
    }


def skipped_count(output):
    # The count unittest puts on its last line, such as "OK (skipped=2)" or "FAILED (failures=1, skipped=2)".
    summary = re.search(r"^(?:OK|FAILED) \(.*?\bskipped=(\d+)", output, re.MULTILINE)
    return int(summary.group(1)) if summary else 0


def run_jobs(jobs):
    # Returns {file name: entry} for the jobs.
    workers = slot_count()
    # Importing toolkit_paths sets the guards in this process's environment, which every test process inherits.
    # It comes from this file's own tree: a REPO_ROOT suite need not hold toolkit_paths.
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "scripts"))
    importlib.import_module("toolkit_paths")
    with tempfile.TemporaryDirectory() as config_folder:
        fixed_git_config = write_fixed_git_config(config_folder)
        environment = fixed_git_environment(fixed_git_config)
        job_runner = functools.partial(run_job, environment=environment, report_folder=config_folder)
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            entries = pool.map(job_runner, jobs)
            per_file = dict(zip(jobs, entries, strict=True))
    return per_file


def fail_files_with_count_problems(per_file):
    # A file whose process passed still fails when the tests that ran do not add up to the whole file.
    for test_file, entry in per_file.items():
        problems = count_problems(test_file, entry["count"], entry["total"])
        if problems and entry["passed"]:
            entry["passed"] = False
            entry["output"] = "\n".join(problems)


def report_results(per_file, wall_started):
    # Prints one line per file, the failing output and the total line, writes the summary file when one is named, and
    # returns the exit code.
    total_tests, total_skipped, total_seconds, failed_files = 0, 0, 0.0, []
    for test_file in sorted(per_file):
        entry = per_file[test_file]
        status = "OK" if entry["passed"] else "FAIL"
        skipped_note = f" ({entry['skipped']} skipped)" if entry["skipped"] else ""
        print(f"{test_file:42} {entry['count']:5} tests {entry['seconds']:7.1f}s {status}{skipped_note}")
        total_tests += entry["count"]
        total_skipped += entry["skipped"]
        total_seconds += entry["seconds"]
        if not entry["passed"]:
            failed_files.append(test_file)
    for test_file in failed_files:
        print(f"\n===== {test_file} FAILED =====")
        print(per_file[test_file]["output"])
    wall = time.monotonic() - wall_started
    print(
        f"\n{total_tests} tests in {len(per_file)} files, wall-clock {wall:.1f}s, "
        f"sum of per-file seconds {total_seconds:.1f}s, {total_skipped} skipped, {len(failed_files)} failed"
    )
    summary_file = os.environ.get(SUMMARY_FILE_VARIABLE)
    if summary_file:
        summary = {"tests": total_tests, "files": len(per_file), "failed_files": failed_files}
        pathlib.Path(summary_file).write_text(json.dumps(summary))
    return 1 if failed_files else 0


def main(file_names=()):
    jobs = build_jobs(file_names)
    wall_started = time.monotonic()
    per_file = run_jobs(jobs)
    fail_files_with_count_problems(per_file)
    return report_results(per_file, wall_started)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--worker":
        sys.exit(run_worker(sys.argv[2]))
    sys.exit(main(sys.argv[1:]))
