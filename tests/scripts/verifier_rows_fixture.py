import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import row_files
import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import verifier_rows

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
REAL_CLAUDE = REPO_ROOT / "claude" / ".claude"
VERIFIER_ROWS_SCRIPT = toolkit_paths.LIB_DIR / "verifier_rows.py"
RESOLVER = pathlib.Path(
    os.environ.get("RESOLVE_TASK_DIR_SCRIPT") or REAL_CLAUDE / "scripts" / "tools" / "resolve-task-dir.sh"
)
FINDER = pathlib.Path(
    os.environ.get("LOG_REVIEW_FINDING_SCRIPT") or REAL_CLAUDE / "skills" / "review" / "log-review-finding"
)
ESCAPER = pathlib.Path(os.environ.get("LOG_ESCAPE_SCRIPT") or REAL_CLAUDE / "scripts" / "telemetry" / "log-escape")
REPO_NAMER = pathlib.Path(os.environ.get("REPO_NAME_SCRIPT") or REAL_CLAUDE / "scripts" / "tools" / "repo-name")

GIT_ENV = {
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null",
}

TICKET = """# LED-9: Thing

## Work

- do it

## Acceptance

- First thing works
- Second thing
  wraps onto a second line
  - nested detail is not its own criterion
- Third thing

---

## Technical Notes

- not a criterion
"""

SPEC = """# Plan

## Contracts

### Success Criteria

#### Manual Verification (human-only, Brandon):

- [ ] Brandon reads the contract

#### Manual Verification:

- [ ] agent can drive this
- [ ] **Manual-verified** (human-only): read the thing
"""

CRITERIA = """# Acceptance Criteria

- **AC1** — First thing works.
- **AC2** — Second thing.
- **AC3** — Third thing.

## Manual only

- **AC3** — needs a real machine.
"""

COMMENTED_TICKET = TICKET + """
## Comments

### Ann — 2026-11-01

Also: the export must keep the header row.

### Bo — 2026-11-02

Looks good.
"""

def done_row(label, text="item", file="src/f.py"):
    return {"item": f"{label}: {text}", "verdict": "done", "file": file, "line": 1, "evidence": "e"}


class RowsBase(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.temp_root = pathlib.Path(temp_dir.name)
        (self.temp_root / "home" / ".claude").mkdir(parents=True)
        self.repo = self.temp_root / "myrepo"
        self.repo.mkdir()
        self.row_env = row_files.install(self.temp_root)
        self.escapes_file = self.temp_root / "escapes.jsonl"
        self.env = {
            **os.environ, **GIT_ENV, **self.row_env, "HOME": str(self.temp_root / "home"),
            "CLAUDE_TOOLKIT_TELEMETRY": "1", "TOOLKIT_STATE_DIR": str(self.temp_root / "state"),
            "REVIEW_ESCAPES_FILE": str(self.escapes_file), "RESOLVE_TASK_DIR_SCRIPT": str(RESOLVER),
            "LOG_REVIEW_FINDING_SCRIPT": str(FINDER), "LOG_ESCAPE_SCRIPT": str(ESCAPER),
            "REPO_NAME_SCRIPT": str(REPO_NAMER)}
        patcher = mock.patch.dict(os.environ, self.env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.git("init", "-q", "-b", "master")
        self.write("README.md", "hello\n")
        self.commit_all("init")
        self.base = self.git("rev-parse", "HEAD").strip()
        self.git("checkout", "-q", "-b", "LED-9-thing")
        self.write("src/a.py", "print(1)\n" * 5)
        self.commit_all("work")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, env=self.env, check=True, capture_output=True,
                              text=True).stdout

    def commit_all(self, message="more"):
        self.git("add", ".")
        self.git("commit", "-q", "--allow-empty", "-m", message)

    def write(self, rel_path, body):
        target = self.repo / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body)
        return target

    def task_dir(self, name="LED-9-thing", ticket=TICKET, spec=SPEC, criteria=CRITERIA):
        if ticket is not None:
            self.write(f"docs/plans/{name}/00-ticket.md", ticket)
        if spec is not None:
            self.write(f"docs/plans/{name}/spec.md", spec)
        if criteria is not None:
            self.write(f"docs/plans/{name}/acceptance-criteria.md", criteria)
        self.commit_all("plan")

    def inputs(self, target="docs/plans/LED-9-thing"):
        return verifier_rows.resolve_inputs(self.repo, target)

    def failing_write_logger(self, real_logger, failing_arg):
        """Delegate checks to the real logger; inject a failure on writes whose arguments contain `failing_arg`."""
        stub = self.temp_root / "failing-logger"
        stub.write_text('case "$*" in\n'
                        f'  *--check*) ;;\n  *"{failing_arg}"*) echo boom >&2; exit 1 ;;\nesac\n'
                        f'exec bash "{real_logger}" "$@"\n')
        return str(stub)

    def reply(self, rows):
        return {"rows": rows}

    def covering_rows(self, inputs, *extra):
        """A `done` row for each id and label of the inputs that `extra` leaves unnamed."""
        named = " ".join(row["item"] for row in extra)
        built = [*extra]
        for name in [*inputs.ids, *inputs.labels]:
            if not re.search(re.escape(name) + r"\b", named):
                built.append(done_row(name))
        return built
