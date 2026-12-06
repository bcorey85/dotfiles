"""ledger_cli.py: agent-ledger CLI lookup, bounded retry runner, and read_ledger wrapper."""

import os
import shutil
import subprocess
import time

from script_state_io import telemetry_switch_on

# A ledger read whose cache is behind exits 75 at once and starts a worker that catches up. Every caller waits up to
# wait_seconds of pauses between tries (LEDGER_WAIT_SECONDS by default; each try may also run up to
# LEDGER_CALL_TIMEOUT_SECONDS), then reports the read as not done; the ledger never blocks the work.
LEDGER_BUSY_EXIT = 75
LEDGER_NO_CACHE_META = "no cache_meta"
LEDGER_WAIT_SECONDS = 90
LEDGER_BACKOFF_SECONDS = 3
LEDGER_CALL_TIMEOUT_SECONDS = 60
# These two exist so a test need not wait.
LEDGER_BACKOFF_ENV = "LEDGER_READ_BACKOFF_SECONDS"
LEDGER_CALL_TIMEOUT_ENV = "LEDGER_READ_CALL_TIMEOUT_SECONDS"


class LedgerUnreadError(Exception):
    """A ledger read gave no answer. Callers carry on without it and say what was not read."""


class LedgerNotInstalledError(LedgerUnreadError):
    """No `ledger` program is on PATH or in the cargo bin folder."""


class LedgerBusyError(LedgerUnreadError):
    """A ledger read found the cache still behind (exit 75) or timed out on its last try. The message names the
    command, the seconds of pauses and the ledger's own last stderr line."""


def run_retrying(argv, retry_exit_codes, attempts, backoff_seconds, timeout_seconds, sleep=time.sleep, stop_if=None,
                 **run_kwargs):
    """Run argv with captured text output, at most `attempts` times, and return the last CompletedProcess. A run is
    tried again, after sleeping backoff_seconds times the number of runs so far, when its exit code is in
    retry_exit_codes or it does not finish in timeout_seconds. Any other exit code, or a result for which `stop_if`
    returns True, is returned at once. When the last run times out, subprocess.TimeoutExpired is raised; when it exits
    with a retry code, that result is returned."""
    for attempt in range(1, attempts + 1):
        is_last = attempt == attempts
        done = _run_text_or_none_on_timeout(argv, timeout_seconds, is_last, run_kwargs)
        if done is not None and (done.returncode not in retry_exit_codes or is_last or (stop_if and stop_if(done))):
            return done
        sleep(backoff_seconds * attempt)


def _run_text_or_none_on_timeout(argv, timeout_seconds, is_last, run_kwargs):
    """One captured text run of argv: its CompletedProcess, or None on a timeout, which is raised on the last try."""
    try:
        return subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=timeout_seconds,
                              **run_kwargs)
    except subprocess.TimeoutExpired:
        if is_last:
            raise
    return None


def attempts_within(wait_seconds, backoff_seconds):
    """The most tries of a run_retrying loop whose pauses (backoff_seconds times 1, then times 2, ...) add up to no
    more than wait_seconds. Always at least 1."""
    attempts = 1
    waited = 0
    while waited + backoff_seconds * attempts <= wait_seconds:
        waited += backoff_seconds * attempts
        attempts += 1
    return attempts


def ledger_failure_reason(done):
    """The last stderr line of a finished ledger call, or `exited <code>` when it wrote none."""
    stderr_lines = done.stderr.strip().splitlines()
    return stderr_lines[-1] if stderr_lines else f"exited {done.returncode}"


def ledger_bin():
    """The path of the `ledger` program: the first on PATH, else the one `cargo install` puts in
    ${CARGO_HOME:-~/.cargo}/bin. None when neither exists. A hook or a Bash tool call can run without the login
    shell's PATH, so the cargo folder is checked by its path. Same lookup as ledger_bin in lib/_ledger.sh."""
    on_path = shutil.which("ledger")
    if on_path:
        return on_path

    cargo_home = os.environ.get("CARGO_HOME")
    if not cargo_home:
        home = os.environ.get("HOME")
        if not home:
            return None
        cargo_home = os.path.join(home, ".cargo")
    cargo_ledger = os.path.join(cargo_home, "bin", "ledger")
    if os.path.isfile(cargo_ledger) and os.access(cargo_ledger, os.X_OK):
        return cargo_ledger
    return None


def missing_ledger_warning():
    """The line a report shows the user when telemetry is on and no ledger is found: the run's rows went to the
    fallback jsonl files, which the ledger's readers never see. None otherwise."""
    if not telemetry_switch_on() or ledger_bin():
        return None
    return ("No ledger found on PATH or in the cargo bin folder ($CARGO_HOME/bin, default ~/.cargo/bin): this run's "
            "review rows went to the jsonl files under ~/.claude, where the ledger's readers do not see them. "
            "Install the ledger or put its folder on PATH.")


def read_ledger(args, wait_seconds=LEDGER_WAIT_SECONDS):
    """Run `ledger <args>` and return its CompletedProcess for any exit but 75. Exit 75 and a call that does not
    finish in time are tried again, with pauses totalling wait_seconds (each try may also run up to
    LEDGER_CALL_TIMEOUT_SECONDS); 0 means one try. Then LedgerBusyError is raised. Raises
    LedgerNotInstalledError when ledger_bin finds no ledger."""
    ledger = ledger_bin()
    if ledger is None:
        raise LedgerNotInstalledError("ledger not installed")

    backoff = float(os.environ.get(LEDGER_BACKOFF_ENV, LEDGER_BACKOFF_SECONDS))
    timeout = float(os.environ.get(LEDGER_CALL_TIMEOUT_ENV, LEDGER_CALL_TIMEOUT_SECONDS))
    attempts = attempts_within(wait_seconds, LEDGER_BACKOFF_SECONDS)
    waited = round(backoff * attempts * (attempts - 1) / 2)
    command = " ".join(["ledger", *args])
    try:
        done = run_retrying([ledger, *args], (LEDGER_BUSY_EXIT,), attempts, backoff, timeout,
                            stop_if=lambda result: LEDGER_NO_CACHE_META in (result.stderr or ""))
    except subprocess.TimeoutExpired:
        raise LedgerBusyError(f"{command}: no answer within {timeout:g} s per try ({waited} s of pauses)") from None
    if done.returncode != LEDGER_BUSY_EXIT:
        return done

    if LEDGER_NO_CACHE_META in (done.stderr or ""):
        waited = 0
    raise LedgerBusyError(f"{command}: {ledger_failure_reason(done)} ({waited} s of pauses)")
