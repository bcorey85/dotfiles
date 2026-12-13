import io
import os
import subprocess
import sys
import tempfile
import unittest.mock


def process_exit_code(stopped, output):
    # The exit code a python3 process gives for this SystemExit; a message goes to `output`, as python3 prints it.
    if stopped.code is None:
        return 0
    if isinstance(stopped.code, int):
        return stopped.code
    output.write(f"{stopped.code}\n")
    return 1


def run_hook(run, stdin, cwd, env, args):
    """Calls `run`, a hook's entry point that ends in sys.exit, in this process, with the stdin, cwd and env (in place
    of the whole environment) its own process would get. Returns what subprocess.run would, with `args` as the
    command; `args` is also the hook's sys.argv."""
    stdin_stream = io.TextIOWrapper(io.BytesIO(stdin.encode("utf-8")), encoding="utf-8")
    stdout = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
    stderr = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
    start_dir = os.getcwd()
    returncode = 0
    with (
        unittest.mock.patch.dict(os.environ, env, clear=True),
        unittest.mock.patch.multiple(sys, argv=list(args), stdin=stdin_stream, stdout=stdout, stderr=stderr),
        unittest.mock.patch.object(tempfile, "tempdir", None),
    ):
        os.chdir(cwd)
        try:
            run()
        except SystemExit as exit_request:
            returncode = process_exit_code(exit_request, stderr)
        finally:
            os.chdir(start_dir)
    stdout.flush()
    stderr.flush()
    captured_out = stdout.buffer.getvalue().decode("utf-8")
    captured_err = stderr.buffer.getvalue().decode("utf-8")
    return subprocess.CompletedProcess(args, returncode, captured_out, captured_err)
