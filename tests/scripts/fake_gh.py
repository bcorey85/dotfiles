"""A fake `gh` executable and a committed repo, for tests of lib/ci_run.py and the callers that name a CI run.

The fake is a local script put first on PATH; no test reaches GitHub."""
import json
import os
import pathlib
import shutil
import stat
import subprocess
import tempfile
from unittest import mock

GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.com", "GIT_CONFIG_GLOBAL": "/dev/null",
           "GIT_CONFIG_SYSTEM": "/dev/null"}


def commit_in(repo):
    """Commit every file in `repo` (a git repo already) with a seed file and return the sha."""
    (pathlib.Path(repo) / "seed.txt").write_text("seed\n")
    environment = {**os.environ, **GIT_ENV}
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True, env=environment)
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "seed"], check=True, env=environment)
    found = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], check=True, env=environment,
                           capture_output=True, text=True)
    return found.stdout.strip()


def run_json(status="completed", conclusion="success", head_sha=""):
    return json.dumps({"status": status, "conclusion": conclusion, "headSha": head_sha})


def patch_path(stdout="", stderr="", code=0, sleep=0, calls_file=None):
    """Start a patch that puts a fake `gh` first on PATH: it touches `calls_file` when given, prints `stdout` and
    `stderr`, sleeps, and exits `code`. Returns the patcher (already started; the caller adds
    `addCleanup(patcher.stop)`)."""
    folder = pathlib.Path(tempfile.mkdtemp(prefix="fake-gh-"))
    script = folder / "gh"
    record = f"touch '{calls_file}'\n" if calls_file else ""
    script.write_text("#!/bin/sh\n"
                      f"{record}"
                      f"sleep {sleep}\n"
                      f"printf '%s' '{stdout}'\n"
                      f"printf '%s' '{stderr}' >&2\n"
                      f"exit {code}\n")
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    patcher = mock.patch.dict(os.environ, {"PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"})
    patcher.start()
    return patcher


def patch_path_without_gh():
    """Start a patch whose PATH holds only git, so `gh` cannot start."""
    folder = tempfile.mkdtemp(prefix="no-gh-")
    os.symlink(shutil.which("git"), os.path.join(folder, "git"))
    patcher = mock.patch.dict(os.environ, {"PATH": folder})
    patcher.start()
    return patcher
