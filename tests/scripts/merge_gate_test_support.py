"""Shared checkout, GitHub stub and lane helpers for merge-gate tests."""

import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from gh_stub import GIT_ENV, GREEN, GhStub, listing, run_entry
from toolkit_paths import LIB_DIR, MERGE_GATE_SCRIPT, REPO_ROOT, TOOLS_DIR

SCRIPTS_SOURCE = MERGE_GATE_SCRIPT.resolve().parents[1]
for _folder in (LIB_DIR, TOOLS_DIR, SCRIPTS_SOURCE / "review"):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import review_credit
import script_utils

CHANGE_FILE_HOOK = REPO_ROOT / ".githooks" / "change-file-check"
SCRIPTS_RELATIVE = "claude/.claude/scripts"
GATE_RELATIVE = f"{SCRIPTS_RELATIVE}/tools/merge_gate.py"
SETTINGS_RELATIVE = "claude/.claude/settings.json"
SETTINGS_SOURCE = REPO_ROOT / SETTINGS_RELATIVE
ANCHORED_FILE = "claude/.claude/scripts/anchored.md"
NOTE_PATH = "docs/changes/notes/2026-11-28-x.md"
SIDECAR_HEADER = "# Rule anchors\n\n| hash | file | section | evidence | reason |\n|---|---|---|---|---|\n"
LAUNCH_LOGGER = """import json, runpy, sys
log_file, gate = sys.argv[1], sys.argv[2]
sys.argv = sys.argv[2:]


def log_launch(event, arguments):
    if event == "subprocess.Popen":
        with open(log_file, "a") as log:
            log.write(json.dumps([str(word) for word in arguments[1]]) + "\\n")


sys.addaudithook(log_launch)
runpy.run_path(gate, run_name="__main__")
"""
STUB_GH_QUEUE = """import json, pathlib, sys
folder = pathlib.Path(__file__).resolve().parents[1]
with (folder / "queue-log").open("a") as log:
    log.write(json.dumps(sys.argv[1:]) + "\\n")
print("https://example.invalid/issues/9")
"""
STUB_BUILD_CHANGES = """import os, pathlib, sys
folder = pathlib.Path(__file__).resolve().parents[1]
lane = (folder / "expected-lane").read_text()
(folder / "cwd-log").write_text(os.getcwd())
if sys.argv[1:] != ["--check", "--root", lane + "/docs/changes"]:
    print("unexpected arguments " + repr(sys.argv[1:]))
    sys.exit(1)
code = int((folder / "exit-code").read_text())
if code:
    print("bad kind field in docs/changes/notes/x.md")
sys.exit(code)
"""


def git(folder, *arguments, check=True):
    finished = subprocess.run(["git", "-C", str(folder), *arguments], capture_output=True, text=True)
    if check and finished.returncode != 0:
        raise AssertionError(f"git {' '.join(arguments)} failed in {folder}: {finished.stderr}")
    return finished.stdout.strip()


def write(folder, name, text):
    target = pathlib.Path(folder) / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text)


def build_seed(seed):
    """The seed repository cloned by MergeGateFixture: the scripts folder under test, the change-file hook, the settings
    file, a CI workflow, a sidecar with one anchored file, a note folder and a suite that touches a marker."""
    seed.mkdir()
    git(seed, "init", "-q", "-b", "master")
    shutil.copytree(SCRIPTS_SOURCE, seed / SCRIPTS_RELATIVE, ignore=shutil.ignore_patterns("__pycache__"))
    write(seed, ".githooks/change-file-check", CHANGE_FILE_HOOK.read_text())
    (seed / ".githooks" / "change-file-check").chmod(0o755)
    write(seed, ".githooks/pre-commit", f'python3 "$hooks_dir/../{SCRIPTS_RELATIVE}/tools/callers.py" --staged\n')
    write(seed, SETTINGS_RELATIVE, SETTINGS_SOURCE.read_text())
    write(seed, ANCHORED_FILE, "# Title\nbody\n")
    anchors = subprocess.run(
        [str(seed / SCRIPTS_RELATIVE / "tools" / "rule-anchors.sh"), "list", str(seed / ANCHORED_FILE)],
        capture_output=True,
        text=True,
        cwd=seed,
        check=True,
    )
    anchor_hash = anchors.stdout.split("\t")[0]
    write(
        seed,
        "docs/rule-anchors.md",
        SIDECAR_HEADER + f"| {anchor_hash} | scripts/anchored.md | # Title | judgment | test |\n",
    )
    write(seed, "docs/changes/notes/.gitkeep", "")
    write(seed, "tests/run.sh", 'touch "$SUITE_MARKER"\n')
    write(seed, ".github/workflows/script-tests.yml", "run: bash tests/run.sh\n")
    write(seed, "tests/scripts/other.txt", "1\n")
    write(seed, "tests/scripts/shared.txt", "1\n")
    git(seed, "add", "-A")
    git(seed, "commit", "-qm", "seed")


def write_lane_credit(lane, merge_base=None):
    """Record a review credit of the lane as it stands, in the store review_credit reads."""
    computed = review_credit.code_fingerprint(lane, "origin/master")
    record = {
        "at": "2026-12-06T00:00:00Z",
        "base_ref": "origin/master",
        "by": "test",
        "fingerprint": computed.fingerprint,
        "merge_base": merge_base or computed.merge_base,
    }
    store_path = review_credit.credit_store_path()
    store_path.parent.mkdir(parents=True, exist_ok=True)
    store = {computed.top: [record]}
    script_utils.write_text_atomically(store_path, json.dumps(store) + "\n")


STUB_BUILD_FINDINGS = """import pathlib, sys
folder = pathlib.Path(__file__).resolve().parents[1]
if len(sys.argv) == 1:
    for unbuilt in folder.glob("unbuilt/*"):
        unbuilt.replace(folder / "settled" / unbuilt.name)
    sys.exit(0)
settled = folder / "settled" / sys.argv[2].replace("/", "-")
if not settled.exists():
    sys.stderr.write("components/" + sys.argv[2] + ".md: no page; no finding names it\\n")
    sys.exit(1)
sys.stdout.write(settled.read_text())
"""
AVOID_SETTLED = """Settled for skill/code:

# Settled

## Keep

- An older keep. ([2026-11-01](../../findings/2026-11-01-a.md))

## Avoid

- Do not move it. ([2026-12-06](../../findings/2026-12-06-b.md))

Latest finding: 2026-12-06 NONE
"""


class MergeGateFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.seed = pathlib.Path(temp.name) / "seed"
        with unittest.mock.patch.dict(os.environ, GIT_ENV):
            build_seed(cls.seed)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = pathlib.Path(temp.name)
        self.marker = self.tmp / "suite-ran"
        config_dir = self.tmp / "claude-config"
        (config_dir / "sessions").mkdir(parents=True)
        self.agent_evals = self.tmp / "agent-evals"
        write(self.agent_evals, "bin/build_changes.py", STUB_BUILD_CHANGES)
        write(self.agent_evals, "exit-code", "0")
        write(self.agent_evals, "bin/gh_queue.py", STUB_GH_QUEUE)
        self.gh = GhStub(self.tmp / "gh")
        self.gh.set_state(list=[listing(run_entry(1, GREEN))])
        environment = {
            **GIT_ENV,
            **self.gh.environment(),
            "CLAUDE_CONFIG_DIR": str(config_dir),
            "CLAUDE_CODE_SESSION_ID": "self-id",
            "REVIEW_GATE_DIR": str(self.tmp / "review-gate"),
            "AGENT_EVALS_DIR": str(self.agent_evals),
            "SUITE_MARKER": str(self.marker),
            "MERGE_GATE_RUN_TIMEOUT": "0",
        }
        patcher = unittest.mock.patch.dict(os.environ, environment)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("RULE_ANCHORS", None)
        self.remote = self.tmp / "origin.git"
        git(self.tmp, "clone", "-q", "--bare", str(self.seed), str(self.remote))
        self.main = self.tmp / "main"
        git(self.tmp, "clone", "-q", str(self.remote), str(self.main))
        self.lane = self.tmp / "lane"
        git(self.main, "worktree", "add", "-q", "-b", "lane", str(self.lane))
        self.gate = self.main / GATE_RELATIVE
        write(self.agent_evals, "expected-lane", os.path.realpath(self.lane))

    def origin_master(self):
        return git(self.remote, "rev-parse", "master")

    def lane_head(self):
        return git(self.lane, "rev-parse", "HEAD")

    def run_gate(self, *arguments, lane=None, gate=None):
        argv = [sys.executable, str(gate or self.gate), str(lane or self.lane), *arguments]
        return subprocess.run(argv, capture_output=True, text=True, env=os.environ.copy())

    def run_gate_ok(self, *arguments, lane=None):
        finished = self.run_gate(*arguments, lane=lane)
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        return finished

    def lane_change(self, name, text, change_file=True):
        write(self.lane, name, text)
        git(self.lane, "add", name)
        if change_file:
            write(self.lane, NOTE_PATH, "A note.\n")
            git(self.lane, "add", NOTE_PATH)
        git(self.lane, "commit", "-qm", f"lane {name}")

    def credit_lane(self, merge_base=None):
        write_lane_credit(self.lane, merge_base=merge_base)

    def reset_lane(self):
        git(self.lane, "reset", "-q", "--hard", "origin/master")
        shutil.rmtree(self.tmp / "review-gate", ignore_errors=True)

    def mover(self, name, text):
        """A shell command that pushes one commit to origin master from a fresh clone."""
        clone = self.tmp / f"mover-{name.replace('/', '-')}"
        return (
            f"rm -rf {clone} && git clone -q {self.remote} {clone} && cd {clone} && "
            f"mkdir -p $(dirname {name}) && printf '%s' '{text}' > {name} && "
            f"git add -A && git commit -qm mover && git push -q origin HEAD:master"
        )

    def assert_failed_check(self, finished, name):
        self.assertIn(f"merge_gate: check {name}: FAIL", finished.stdout)

    def assert_nothing_landed(self, finished, code, before):
        self.assertEqual(finished.returncode, code, finished.stdout + finished.stderr)
        self.assertEqual(self.origin_master(), before)
        self.assertFalse(self.marker.exists())

    def ready_lane(self, name="tests/scripts/new.txt"):
        self.lane_change(name, "new\n")
        self.credit_lane()
