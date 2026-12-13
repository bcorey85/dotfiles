"""A stub `gh` for the merge gate and land_lane tests. It answers `gh issue list` (the `issues` state),
`gh run list`, `gh run rerun` and the workflow dispatch call from a state file the test writes, and logs every call.
Shared by merge-gate, lane-landing, and GitHub-run tests."""

import json
import os
import pathlib
import stat
import sys

STUB_SOURCE = """#!{python}
import json, os, pathlib, subprocess, sys
folder = pathlib.Path(os.environ["GH_STUB_DIR"])
with (folder / "calls.log").open("a") as log:
    log.write(" ".join(sys.argv[1:]) + "\\n")
with (folder / "cwd.log").open("a") as cwd_log:
    cwd_log.write(os.getcwd() + "\\n")
state = json.loads((folder / "state.json").read_text())
counter_file = folder / "counter.json"
counters = json.loads(counter_file.read_text()) if counter_file.exists() else {{"list": 0, "dispatched": False}}


def save():
    counter_file.write_text(json.dumps(counters))


def with_head(response):
    body = json.dumps(response)
    if "@HEAD" in body:
        body = body.replace("@HEAD", subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip())
    return body


def answer(response, commit):
    if "raw" in response:
        sys.stdout.write(response["raw"])
    else:
        sys.stdout.write(json.dumps(response["runs"]).replace("@COMMIT", commit))
    sys.stderr.write(response.get("stderr", ""))
    save()
    sys.exit(response.get("exit", 0))


arguments = sys.argv[1:]
if arguments[:2] == ["pr", "list"]:
    index = counters.get("pr_list", 0)
    counters["pr_list"] = index + 1
    answers = state.get("pull_requests", [[]])
    sys.stdout.write(with_head(answers[min(index, len(answers) - 1)]))
    save()
    sys.exit(0)
if arguments[:2] == ["repo", "view"] and "default_branch" in state:
    print(state.get("visibility", "PUBLIC") if "visibility" in arguments else state["default_branch"])
    sys.exit(0)
if arguments[:2] == ["api", "--hostname"]:
    endpoint = next((argument for argument in arguments if argument.startswith("repos/")), "")
    if endpoint in state.get("api", {{}}):
        response = state["api"][endpoint]
        if isinstance(response, dict) and "stub_error" in response:
            sys.stderr.write(response["stub_error"])
            sys.exit(1)
        print(with_head(response))
        sys.exit(0)
if arguments[:2] == ["run", "list"]:
    commit = arguments[arguments.index("--commit") + 1]
    counters["list"] += 1
    counters["total_lists"] = counters.get("total_lists", 0) + 1
    for hook_number, command in state.get("hooks", {{}}).items():
        if int(hook_number) == counters["total_lists"]:
            subprocess.run(command, shell=True, check=True)
    sequence = state["after_dispatch"] if counters["dispatched"] and "after_dispatch" in state else state["list"]
    position = counters["list"]
    if "rerun_from" in counters:
        sequence, position = state["after_rerun"], counters["list"] - counters["rerun_from"]
    index = min(position, len(sequence)) - 1
    answer(sequence[index], commit)
if arguments[:2] == ["issue", "view"] and "viewed_issue" in state:
    print(json.dumps(state["viewed_issue"]))
    sys.exit(0)
if arguments[:2] == ["issue", "list"]:
    fields = arguments[arguments.index("--json") + 1].split(",")
    issues = [{{name: issue[name] for name in fields if name in issue}} for issue in state.get("issues", [])]
    sys.stdout.write(json.dumps(issues))
    sys.stderr.write(state.get("issues_stderr", ""))
    sys.exit(state.get("issues_exit", 0))
if arguments[:2] == ["run", "rerun"] and "after_rerun" in state:
    counters["rerun_from"] = counters["list"]
    save()
    sys.exit(0)
if arguments[:2] == ["workflow", "run"]:
    counters["dispatched"] = state.get("dispatch_exit", 0) == 0
    counters["list"] = 0
    save()
    sys.stderr.write(state.get("dispatch_stderr", ""))
    sys.exit(state.get("dispatch_exit", 0))
sys.stderr.write("gh stub: unexpected call " + " ".join(arguments) + "\\n")
sys.exit(64)
"""

GIT_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@t",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@t",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
}
GREEN = {"status": "completed", "conclusion": "success"}
FAILED = {"status": "completed", "conclusion": "failure"}
CANCELLED = {"status": "completed", "conclusion": "cancelled"}
PENDING = {"status": "in_progress", "conclusion": None}


def run_entry(number, outcome, event="push", sha="@COMMIT", attempt=1):
    """One `gh run list` entry. `sha` defaults to the commit the call asked about."""
    return {
        "databaseId": number,
        "headSha": sha,
        "event": event,
        "url": f"https://example.invalid/runs/{number}",
        "attempt": attempt,
        **outcome,
    }


def listing(*entries):
    """A `gh run list` answer holding these entries."""
    return {"runs": list(entries)}


class GhStub:
    """A folder holding the stub `gh`, its state and its call log. `environment()` gives the variables that put it
    first on PATH."""

    def __init__(self, folder):
        self.folder = pathlib.Path(folder)
        self.bin = self.folder / "bin"
        self.bin.mkdir(parents=True, exist_ok=True)
        stub = self.bin / "gh"
        stub.write_text(STUB_SOURCE.format(python=sys.executable))
        stub.chmod(stub.stat().st_mode | stat.S_IXUSR)
        self.set_state(list=[listing()])

    def set_state(self, **state):
        """Replace the state: `list` (the answers of successive `run list` calls; the last repeats),
        `after_dispatch` (the answers once `workflow run` succeeded), `after_rerun` (the answers once `run rerun` ran;
        without it `run rerun` is refused), `dispatch_exit`, `dispatch_stderr` and `hooks`
        ({call number: shell command run during that `run list` call})."""
        (self.folder / "state.json").write_text(json.dumps(state))
        (self.folder / "counter.json").unlink(missing_ok=True)

    def environment(self):
        return {"GH_STUB_DIR": str(self.folder), "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}"}

    def working_folders(self):
        """The folder each call ran in, one per call."""
        log = self.folder / "cwd.log"
        if not log.exists():
            return []
        return log.read_text().splitlines()

    def calls(self):
        log = self.folder / "calls.log"
        if not log.exists():
            return []
        return log.read_text().splitlines()
