"""A fake `gh` executable and a committed repo, for tests of lib/ci_run.py and the callers that name a CI run.

The fake is a local script put first on PATH; no test reaches GitHub."""
import json
import os
import pathlib
import shutil
import subprocess
import tempfile
from unittest import mock

import stubs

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


def patch_path(test, stdout="", stderr="", code=0, sleep=0, body_prefix="", args_file=None):
    """Start a patch that puts a fake `gh` first on PATH: it runs the shell lines in `body_prefix`,
    writes its arguments one per line to `args_file` when given, prints `stdout` and `stderr`, sleeps, and exits `code`.
    Returns the folder that holds the fake `gh`; `test` stops the patch and removes the folder at cleanup."""
    folder = pathlib.Path(tempfile.mkdtemp(prefix="fake-gh-"))
    test.addCleanup(shutil.rmtree, folder, ignore_errors=True)
    record = ""
    if args_file:
        record += f"printf '%s\\n' \"$@\" > '{args_file}'\n"
    body = (f"{body_prefix}{record}"
            f"sleep {sleep}\n"
            f"printf '%s' '{stdout}'\n"
            f"printf '%s' '{stderr}' >&2\n"
            f"exit {code}")
    stubs.write_stub(folder / "gh", body)
    patcher = mock.patch.dict(os.environ, {"PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"})
    patcher.start()
    test.addCleanup(patcher.stop)
    return folder


def run_list_entry(run_id, workflow="script-tests", status="completed", conclusion="success", sha="abc123def0000"):
    """One object of a `gh run list --json databaseId,workflowName,status,conclusion,headSha` answer."""
    return {"databaseId": run_id, "workflowName": workflow, "status": status, "conclusion": conclusion,
            "headSha": sha}


def patch_path_by_branch(test, answers, code=0, sleep=0, stderr=""):
    """Start a patch that puts a fake `gh` first on PATH that answers `gh run list --branch <name>` with
    `answers[name]` (a list of entries to print as JSON, or a text to print as it is; `[]` for a branch not named).
    It appends its arguments, one call per line, to `calls.log` in its folder, and the two variables that keep gh
    quiet to `env.log`, and whatever it reads on stdin to `stdin.log`; it sleeps, prints `stderr` to stderr and
    exits `code`. Returns the folder."""
    folder = pathlib.Path(tempfile.mkdtemp(prefix="fake-gh-"))
    test.addCleanup(shutil.rmtree, folder, ignore_errors=True)
    for name, answer in answers.items():
        text = answer if isinstance(answer, str) else json.dumps(answer)
        (folder / f"answer-{name}.json").write_text(text)
    body = (f"echo \"$*\" >> '{folder}/calls.log'\n"
            f"cat >> '{folder}/stdin.log'\n"
            f"echo \"$GH_PROMPT_DISABLED $GH_NO_UPDATE_NOTIFIER\" >> '{folder}/env.log'\n"
            "branch=\n"
            "while [ $# -gt 0 ]; do\n"
            "  if [ \"$1\" = --branch ]; then branch=\"$2\"; fi\n"
            "  shift\n"
            "done\n"
            f"sleep {sleep}\n"
            f"printf '%s' '{stderr}' >&2\n"
            f"if [ -f '{folder}'/\"answer-$branch.json\" ]; then cat '{folder}'/\"answer-$branch.json\"; "
            "else echo '[]'; fi\n"
            f"exit {code}")
    stubs.write_stub(folder / "gh", body)
    patcher = mock.patch.dict(os.environ, {"PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"})
    patcher.start()
    test.addCleanup(patcher.stop)
    return folder


def issue_answer(number, title, body="", labels=(), comments=()):
    """The object `gh issue view <n> --json number,title,body,labels,comments,url` prints. `comments` holds
    (login, createdAt, body) tuples."""
    return {"number": number, "title": title, "body": body, "labels": [{"name": name} for name in labels],
            "comments": [{"author": {"login": login}, "createdAt": created_at, "body": text}
                         for login, created_at, text in comments],
            "url": f"https://github.com/acme/widgets/issues/{number}"}


def patch_path_issues(test):
    """Start a patch that puts a fake `gh` first on PATH that answers `gh issue view <n> ...` with the file
    `issue-<n>.json` in the folder it returns, and fails with exit 1 for a number with no file. `test` stops the patch
    and removes the folder at cleanup."""
    folder = pathlib.Path(tempfile.mkdtemp(prefix="fake-gh-"))
    test.addCleanup(shutil.rmtree, folder, ignore_errors=True)
    body = (f"answer='{folder}'/\"issue-$3.json\"\n"
            "if [ -f \"$answer\" ]; then cat \"$answer\"; exit 0; fi\n"
            "echo \"GraphQL: Could not resolve to an Issue with the number of $3.\" >&2\n"
            "exit 1")
    stubs.write_stub(folder / "gh", body)
    patcher = mock.patch.dict(os.environ, {"PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"})
    patcher.start()
    test.addCleanup(patcher.stop)
    return folder


def write_issue(folder, answer):
    (pathlib.Path(folder) / f"issue-{answer['number']}.json").write_text(json.dumps(answer))


def patch_path_without_gh(test):
    """Start a patch whose PATH holds only git, so `gh` cannot start; `test` stops it at cleanup."""
    folder = tempfile.mkdtemp(prefix="no-gh-")
    test.addCleanup(shutil.rmtree, folder, ignore_errors=True)
    os.symlink(shutil.which("git"), os.path.join(folder, "git"))
    patcher = mock.patch.dict(os.environ, {"PATH": folder})
    patcher.start()
    test.addCleanup(patcher.stop)
