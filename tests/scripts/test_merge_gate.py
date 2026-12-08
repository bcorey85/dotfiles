"""Tests for tools/merge_gate.py: a lane branch lands on master with no user step when every check passes."""
import contextlib
import importlib
import io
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
from gh_stub import CANCELLED, FAILED, GIT_ENV, GREEN, PENDING, GhStub, listing, run_entry
from toolkit_paths import LIB_DIR, MERGE_GATE_SCRIPT, REPO_ROOT, TOOLS_DIR

SCRIPTS_SOURCE = MERGE_GATE_SCRIPT.resolve().parents[1]
for _folder in (LIB_DIR, TOOLS_DIR, SCRIPTS_SOURCE / "review"):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import merge_gate_paths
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
    """The repo every test starts from: the scripts folder under test, the change-file hook, the settings file, a CI
    workflow, a sidecar with one anchored file, a note folder and a suite that touches a marker."""
    seed.mkdir()
    git(seed, "init", "-q", "-b", "master")
    shutil.copytree(SCRIPTS_SOURCE, seed / SCRIPTS_RELATIVE, ignore=shutil.ignore_patterns("__pycache__"))
    write(seed, ".githooks/change-file-check", CHANGE_FILE_HOOK.read_text())
    (seed / ".githooks" / "change-file-check").chmod(0o755)
    write(seed, ".githooks/pre-commit",
          f'python3 "$hooks_dir/../{SCRIPTS_RELATIVE}/tools/callers.py" --staged\n')
    write(seed, SETTINGS_RELATIVE, SETTINGS_SOURCE.read_text())
    write(seed, ANCHORED_FILE, "# Title\nbody\n")
    anchors = subprocess.run([str(seed / SCRIPTS_RELATIVE / "tools" / "rule-anchors.sh"), "list",
                              str(seed / ANCHORED_FILE)], capture_output=True, text=True, cwd=seed, check=True)
    anchor_hash = anchors.stdout.split("\t")[0]
    write(seed, "docs/rule-anchors.md",
          SIDECAR_HEADER + f"| {anchor_hash} | scripts/anchored.md | # Title | judgment | test |\n")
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
    record = {"at": "2026-12-06T00:00:00Z", "base_ref": "origin/master", "by": "test",
              "fingerprint": computed.fingerprint, "merge_base": merge_base or computed.merge_base}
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
"""


class MergeGateTest(unittest.TestCase):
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
        environment = {**GIT_ENV, **self.gh.environment(), "CLAUDE_CONFIG_DIR": str(config_dir),
                       "CLAUDE_CODE_SESSION_ID": "self-id",
                       "REVIEW_GATE_DIR": str(self.tmp / "review-gate"),
                       "AGENT_EVALS_DIR": str(self.agent_evals), "SUITE_MARKER": str(self.marker),
                       "MERGE_GATE_RUN_TIMEOUT": "0"}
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
        return (f"rm -rf {clone} && git clone -q {self.remote} {clone} && cd {clone} && "
                f"mkdir -p $(dirname {name}) && printf '%s' '{text}' > {name} && "
                f"git add -A && git commit -qm mover && git push -q origin HEAD:master")

    def assert_failed_check(self, finished, name):
        self.assertIn(f"merge_gate: check {name}: FAIL", finished.stdout)

    def assert_nothing_landed(self, finished, code, before):
        self.assertEqual(finished.returncode, code, finished.stdout + finished.stderr)
        self.assertEqual(self.origin_master(), before)
        self.assertFalse(self.marker.exists())

    def ready_lane(self, name="tests/scripts/new.txt"):
        self.lane_change(name, "new\n")
        self.credit_lane()

    # The landing path.

    def test_every_check_green_lands_the_lane(self):
        self.ready_lane()
        finished = self.run_gate()
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        head = self.lane_head()
        for name in ("excluded", "verify-branch", "change-file", "kind-fields", "rule-meter",
                     "rule-anchors"):
            self.assertIn(f"merge_gate: check {name}: pass", finished.stdout)
        self.assertIn(f"merge_gate: no merge, script-tests.yml green on {head[:7]}; pushed {head[:7]} to "
                      "origin/master", finished.stdout)
        self.assertEqual(self.origin_master(), head)
        self.assertTrue((self.main / "tests/scripts/new.txt").exists())
        self.assertFalse(self.marker.exists())
        self.assertEqual((self.agent_evals / "cwd-log").read_text(), os.path.realpath(self.lane))

    def test_a_lane_of_another_repo_lands_and_pulls_that_repo(self):
        other_main = self.tmp / "other-main"
        git(self.tmp, "clone", "-q", str(self.remote), str(other_main))
        self.lane = self.tmp / "other-lane"
        git(other_main, "worktree", "add", "-q", "-b", "lane", str(self.lane))
        write(self.agent_evals, "expected-lane", os.path.realpath(self.lane))
        self.ready_lane()
        finished = self.run_gate()
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        self.assertEqual(self.origin_master(), self.lane_head())
        self.assertTrue((other_main / "tests/scripts/new.txt").exists())

    def test_a_lane_that_deletes_a_file_lands(self):
        git(self.lane, "rm", "-q", "tests/scripts/other.txt")
        write(self.lane, NOTE_PATH, "A note.\n")
        git(self.lane, "add", NOTE_PATH)
        git(self.lane, "commit", "-qm", "delete other")
        self.credit_lane()
        finished = self.run_gate()
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        self.assertEqual(self.origin_master(), self.lane_head())
        self.assertFalse((self.main / "tests/scripts/other.txt").exists())

    def test_a_lane_argument_inside_the_worktree_lands(self):
        self.ready_lane()
        finished = self.run_gate(lane=self.lane / "tests" / "scripts")
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        self.assertEqual(self.origin_master(), self.lane_head())

    def test_a_subfolder_lane_that_stops_names_the_lane_top_in_the_user_and_rerun_lines(self):
        self.lane_change(GATE_RELATIVE, (self.main / GATE_RELATIVE).read_text() + "# edit\n")
        self.credit_lane()
        before = self.origin_master()
        subfolder = self.lane / "tests" / "scripts"
        finished = self.run_gate(lane=subfolder)
        self.assert_nothing_landed(finished, 3, before)
        for prefix in ("user: ", "rerun: "):
            line = next(line for line in finished.stdout.splitlines() if f"merge_gate: {prefix}" in line)
            self.assertIn(str(self.lane), line)
            self.assertNotIn(str(subfolder), line)

    def evil_merge_commit(self):
        """A merge commit of the lane HEAD and origin/master whose tree adds an unreviewed file."""
        index_file = self.tmp / "evil-index"
        environment = {**os.environ, "GIT_INDEX_FILE": str(index_file)}
        blob = subprocess.run(["git", "-C", str(self.lane), "hash-object", "-w", "--stdin"], input="evil\n",
                              capture_output=True, text=True, check=True).stdout.strip()
        for step in (["read-tree", "HEAD"], ["update-index", "--add", "--cacheinfo",
                                              f"100644,{blob},tests/scripts/evil.txt"]):
            subprocess.run(["git", "-C", str(self.lane), *step], env=environment, check=True)
        tree = subprocess.run(["git", "-C", str(self.lane), "write-tree"], env=environment, capture_output=True,
                              text=True, check=True).stdout.strip()
        return git(self.lane, "commit-tree", tree, "-p", "HEAD", "-p", "origin/master", "-m", "evil merge")

    def assert_ref_named_like_the_base_never_reaches_the_base(self, reference):
        self.ready_lane()
        git(self.lane, "update-ref", reference, self.evil_merge_commit())
        self.credit_lane(merge_base=git(self.lane, "merge-base", "HEAD", "refs/remotes/origin/master"))
        finished = self.run_gate()
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        self.assertEqual(self.origin_master(), self.lane_head())
        listed = git(self.remote, "ls-tree", "-r", "--name-only", "master")
        self.assertNotIn("tests/scripts/evil.txt", listed)

    def test_a_tag_named_like_the_base_on_a_merge_commit_never_reaches_the_base(self):
        self.assert_ref_named_like_the_base_never_reaches_the_base("refs/tags/origin/master")

    def test_a_branch_named_like_the_base_on_a_merge_commit_never_reaches_the_base(self):
        self.assert_ref_named_like_the_base_never_reaches_the_base("refs/heads/origin/master")

    def assert_ref_named_like_the_base_fails_the_credit_check(self, reference):
        self.ready_lane()
        git(self.lane, "update-ref", reference, self.evil_merge_commit())
        self.credit_lane()
        before = self.origin_master()
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 1, before)
        self.assert_failed_check(finished, "verify-branch")

    def test_a_tag_named_like_the_base_fails_the_credit_check(self):
        self.assert_ref_named_like_the_base_fails_the_credit_check("refs/tags/origin/master")

    def test_a_branch_named_like_the_base_fails_the_credit_check(self):
        self.assert_ref_named_like_the_base_fails_the_credit_check("refs/heads/origin/master")

    def test_a_tag_on_the_lane_head_does_not_hide_a_moved_base(self):
        self.ready_lane()
        git(self.lane, "tag", "origin/master", "HEAD")
        self.credit_lane(merge_base=git(self.lane, "merge-base", "HEAD", "refs/remotes/origin/master"))
        subprocess.run(self.mover("tests/scripts/elsewhere.txt", "e"), shell=True, check=True)
        finished = self.run_gate()
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        self.assertEqual(self.origin_master(), self.lane_head())
        listed = git(self.remote, "ls-tree", "-r", "--name-only", "master")
        self.assertIn("tests/scripts/elsewhere.txt", listed)

    def test_a_tag_named_like_the_base_does_not_replace_it(self):
        self.lane_change(GATE_RELATIVE, (self.main / GATE_RELATIVE).read_text() + "# edit\n")
        self.credit_lane()
        git(self.lane, "tag", "origin/master", "HEAD")
        before = self.origin_master()
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 3, before)
        self.assert_failed_check(finished, "excluded")

    def test_a_moved_base_is_merged_and_the_merge_commit_is_pushed(self):
        self.ready_lane()
        subprocess.run(self.mover("tests/scripts/elsewhere.txt", "e"), shell=True, check=True)
        finished = self.run_gate()
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        self.assertIn("merge_gate: merged, script-tests.yml green on", finished.stdout)
        self.assertEqual(self.origin_master(), self.lane_head())
        self.assertTrue((self.main / "tests/scripts/elsewhere.txt").exists())

    def test_the_lane_branch_is_on_origin_before_master_moves(self):
        self.ready_lane()
        head = self.lane_head()
        finished = self.run_gate()
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        self.assertEqual(git(self.remote, "rev-parse", "lane"), head)
        self.assertIn(f"--commit {head}", self.gh.calls()[0])

    def test_a_green_run_for_the_merged_sha_lands_after_master_moved_during_the_wait(self):
        self.ready_lane()
        mover = self.mover("tests/scripts/elsewhere.txt", "e")
        self.gh.set_state(list=[listing(run_entry(1, GREEN)), listing(run_entry(2, GREEN))], hooks={"1": mover})
        finished = self.run_gate()
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        commits = [call.split("--commit ")[1].split()[0] for call in self.gh.calls() if "run list" in call]
        self.assertEqual(len(commits), 2)
        self.assertNotEqual(commits[0], commits[1])
        self.assertEqual(self.origin_master(), commits[1])
        self.assertEqual(self.origin_master(), self.lane_head())
        self.assertEqual(git(self.remote, "rev-parse", "lane"), commits[1])

    def test_the_old_sha_green_run_does_not_land_the_merged_sha(self):
        self.ready_lane()
        mover = self.mover("tests/scripts/elsewhere.txt", "e")
        self.gh.set_state(list=[listing(run_entry(1, GREEN)), listing(run_entry(2, FAILED))], hooks={"1": mover})
        finished = self.run_gate()
        moved_to = git(self.remote, "log", "-1", "--format=%s", "master")
        self.assertEqual(finished.returncode, 1, finished.stdout + finished.stderr)
        self.assertEqual(moved_to, "mover")
        self.assertNotEqual(self.origin_master(), self.lane_head())
        self.assertIn("suite: the script-tests.yml run ended failure", finished.stdout)

    def test_three_rejected_pushes_stop_with_exit_one(self):
        self.ready_lane()
        hooks = {str(number): self.mover(f"tests/scripts/mover{number}.txt", str(number)) for number in (1, 2, 3)}
        self.gh.set_state(list=[listing(run_entry(1, GREEN))], hooks=hooks)
        finished = self.run_gate()
        self.assertEqual(finished.returncode, 1, finished.stdout + finished.stderr)
        self.assertIn("moved during all 3 attempts", finished.stdout)
        self.assertEqual(git(self.remote, "log", "-1", "--format=%s", "master"), "mover")
        self.assertNotEqual(self.origin_master(), self.lane_head())
        ancestry = subprocess.run(["git", "-C", str(self.lane), "merge-base", "--is-ancestor", self.lane_head(),
                                   self.origin_master()])
        self.assertNotEqual(ancestry.returncode, 0, "the lane HEAD must not be reachable from origin/master")

    def test_a_failing_pull_of_main_after_the_push_exits_four_with_no_rerun_line(self):
        self.ready_lane()
        elsewhere = self.mover("tests/scripts/other.txt", "elsewhere")
        subprocess.run(elsewhere, shell=True, check=True)
        write(self.main, "tests/scripts/other.txt", "local\n")
        git(self.main, "commit", "-qam", "local other")
        finished = self.run_gate()
        self.assertEqual(finished.returncode, 4, finished.stdout + finished.stderr)
        pushed = self.origin_master()
        self.assertIn(f"master pushed {pushed[:7]}; main checkout pull failed: git -C ", finished.stdout)
        self.assertIn("pull --no-rebase --ff-only", finished.stdout)
        self.assertNotIn("rerun:", finished.stdout)
        self.assertEqual(pushed, git(self.lane, "rev-parse", "HEAD"))

    # Paths and exclusions go to the user.

    def test_each_excluded_file_goes_to_the_user(self):
        gate_edit = (self.main / GATE_RELATIVE).read_text() + "# edit\n"
        cases = {"registered hook": (f"{SCRIPTS_RELATIVE}/gates/git_discipline_gate.py", "# edit\n"),
                 "merge_gate.py": (GATE_RELATIVE, gate_edit),
                 "push_branch.py": (f"{SCRIPTS_RELATIVE}/tools/push_branch.py", "# edit\n"),
                 "settings.json": (SETTINGS_RELATIVE, (self.main / SETTINGS_RELATIVE).read_text() + "\n"),
                 "new workflow": (".github/workflows/new.yml", "on: pull_request_target\n"),
                 "new git hook": (".githooks/post-merge", "exit 0\n"),
                 "git hook": (".githooks/change-file-check", CHANGE_FILE_HOOK.read_text() + "# edit\n"),
                 "workflow": (".github/workflows/script-tests.yml", "run: echo skipped\n"),
                 "file a workflow names": ("tests/run.sh", "exit 0\n"),
                 "file a git hook names behind a prefix": (f"{SCRIPTS_RELATIVE}/tools/callers.py", "# edit\n"),
                 "scripts CLAUDE.md prose": (f"{SCRIPTS_RELATIVE}/CLAUDE.md",
                                             (self.main / SCRIPTS_RELATIVE / "CLAUDE.md").read_text() + "Prose.\n")}
        before = self.origin_master()
        for label, (name, text) in cases.items():
            with self.subTest(label=label):
                self.reset_lane()
                self.lane_change(name, text)
                self.credit_lane()
                finished = self.run_gate()
                self.assert_nothing_landed(finished, 3, before)
                self.assert_failed_check(finished, "excluded")

    def test_a_lane_that_deregisters_a_hook_and_edits_it_goes_to_the_user(self):
        hook_script = f"{SCRIPTS_RELATIVE}/gates/git_discipline_gate.py"
        settings = json.loads((self.main / SETTINGS_RELATIVE).read_text())
        for group in settings["hooks"]["PreToolUse"]:
            group["hooks"] = [hook for hook in group["hooks"] if "git_discipline_gate.py" not in hook["command"]]
        self.commit_lane_file(SETTINGS_RELATIVE, json.dumps(settings), "deregister the hook")
        self.lane_change(hook_script, "# edit\n")
        self.credit_lane()
        before = self.origin_master()
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 3, before)
        self.assert_failed_check(finished, "excluded")
        self.assertIn(f"{hook_script}: registered PreToolUse hook", finished.stdout)

    def test_an_owner_lines_only_edit_of_the_scripts_claude_md_lands(self):
        original = (self.main / SCRIPTS_RELATIVE / "CLAUDE.md").read_text()
        bullet = "\n- A new fact: `lib/new_owner.py`\n\n## Data between steps"
        edited = original.replace("\n\n## Data between steps", bullet, 1)
        self.assertNotEqual(original, edited)
        self.lane_change(f"{SCRIPTS_RELATIVE}/CLAUDE.md", edited)
        self.credit_lane()
        finished = self.run_gate()
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        self.assertEqual(self.origin_master(), self.lane_head())

    def test_no_settings_file_at_the_base_goes_to_the_user(self):
        self.ready_lane()
        subprocess.run(f"rm -rf {self.tmp}/rm && git clone -q {self.remote} {self.tmp}/rm && cd {self.tmp}/rm && "
                       f"git rm -q {SETTINGS_RELATIVE} && git commit -qm drop && git push -q origin HEAD:master",
                       shell=True, check=True)
        before = self.origin_master()
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 3, before)
        self.assert_failed_check(finished, "excluded")
        self.assertIn(f"origin/master:{SETTINGS_RELATIVE}", finished.stdout)

    def test_skill_edit_with_rule_meter_counts_passes_rule_meter_and_lands(self):
        note_text = (
            '---\n'
            'type: "Change"\n'
            'kind: "user-rule"\n'
            'evidence: ["rule meter"]\n'
            '---\n\n'
            '## Change\n- `claude/.claude/skills/x/SKILL.md`: the edit.\n\n'
            '## Result\n'
            'SC01 complied in 3 of 3 on runs vs 0 of 3 off runs.\n'
        )
        write(self.lane, "claude/.claude/skills/x/SKILL.md", "# Skill\nbody\n")
        write(self.lane, NOTE_PATH, note_text)
        git(self.lane, "add", "claude/.claude/skills/x/SKILL.md", NOTE_PATH)
        git(self.lane, "commit", "-qm", "lane skill with meter counts")
        self.credit_lane()
        finished = self.run_gate()
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        self.assertIn("merge_gate: check rule-meter: pass", finished.stdout)
        self.assertEqual(self.origin_master(), self.lane_head())

    def test_skill_edit_with_fix_kind_wiring_note_passes_rule_meter_and_lands(self):
        note_text = (
            '---\ntype: "Change"\nkind: "fix"\nevidence: ["tests"]\n---\n\n'
            '## Change\n- `claude/.claude/skills/x/SKILL.md`: wiring.\n\n## Result\nWiring fix.\n'
        )
        write(self.lane, "claude/.claude/skills/x/SKILL.md", "# Skill\nbody\n")
        write(self.lane, NOTE_PATH, note_text)
        git(self.lane, "add", "claude/.claude/skills/x/SKILL.md", NOTE_PATH)
        git(self.lane, "commit", "-qm", "lane skill wiring fix")
        self.credit_lane()
        finished = self.run_gate()
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        self.assertIn("merge_gate: check rule-meter: pass", finished.stdout)
        self.assertEqual(self.origin_master(), self.lane_head())

    def test_skill_edit_with_procedure_proof_run_passes_rule_meter_and_lands(self):
        note_text = (
            '---\n'
            'type: "Change"\n'
            'kind: "user-rule"\n'
            'evidence: ["user rule"]\n'
            'proof: ["2026-12-07-hillclimb-run"]\n'
            '---\n\n'
            '## Change\n- `claude/.claude/skills/x/SKILL.md`: the edit.\n\n'
            '## Result\n'
            'One real run shows the step.\n'
        )
        write(self.lane, "claude/.claude/skills/x/SKILL.md", "# Skill\nbody\n")
        write(self.lane, NOTE_PATH, note_text)
        git(self.lane, "add", "claude/.claude/skills/x/SKILL.md", NOTE_PATH)
        git(self.lane, "commit", "-qm", "lane skill procedure proof run")
        self.credit_lane()
        finished = self.run_gate()
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        self.assertIn("merge_gate: check rule-meter: pass", finished.stdout)
        self.assertEqual(self.origin_master(), self.lane_head())

    def test_skill_edit_with_pending_meter_note_fails_rule_meter(self):
        note_text = (
            '---\n'
            'type: "Change"\n'
            'kind: "user-rule"\n'
            'evidence: ["user rule"]\n'
            'proof: []\n'
            '---\n\n'
            '## Change\n- `claude/.claude/skills/x/SKILL.md`: the edit.\n\n'
            '## Result\n'
            'Pending rule-meter runs.\n'
        )
        write(self.lane, "claude/.claude/skills/x/SKILL.md", "# Skill\nbody\n")
        write(self.lane, NOTE_PATH, note_text)
        git(self.lane, "add", "claude/.claude/skills/x/SKILL.md", NOTE_PATH)
        git(self.lane, "commit", "-qm", "lane skill pending meter")
        self.credit_lane()
        before = self.origin_master()
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 1, before)
        self.assert_failed_check(finished, "rule-meter")
        self.assertIn("a rule edit needs meter evidence", finished.stdout)

    def test_structured_note_with_proof_but_no_meter_counts_fails_rule_meter(self):
        for kind in ("structured", "open"):
            with self.subTest(kind=kind):
                self.reset_lane()
                note_text = (f'---\ntype: "Change"\nkind: "{kind}"\nevidence: ["user rule"]\n'
                             'proof: ["2026-12-07-meter-finding"]\n---\n\n'
                             '## Change\n- `claude/.claude/skills/x/SKILL.md`: the edit.\n\n## Result\nNo counts.\n')
                write(self.lane, "claude/.claude/skills/x/SKILL.md", "# Skill\nbody\n")
                write(self.lane, NOTE_PATH, note_text)
                git(self.lane, "add", "claude/.claude/skills/x/SKILL.md", NOTE_PATH)
                git(self.lane, "commit", "-qm", f"lane {kind} skill with proof only")
                self.credit_lane()
                before = self.origin_master()
                finished = self.run_gate()
                self.assert_nothing_landed(finished, 1, before)
                self.assert_failed_check(finished, "rule-meter")

    def test_a_fix_note_naming_one_skill_does_not_cover_another_skill_edit(self):
        wiring_note = ('---\ntype: "Change"\nkind: "fix"\nevidence: ["tests"]\n---\n\n'
                       '## Change\n- `claude/.claude/skills/a/SKILL.md`: wiring.\n\n## Result\nWiring fix.\n')
        bare_note = ('---\ntype: "Change"\nkind: "structured"\nevidence: ["user rule"]\n---\n\n'
                     '## Change\n- `claude/.claude/skills/b/SKILL.md`: a judgment rule.\n\n## Result\nNo counts.\n')
        other_note_path = "docs/changes/notes/2026-11-28-y.md"
        write(self.lane, "claude/.claude/skills/a/SKILL.md", "# A\nbody\n")
        write(self.lane, "claude/.claude/skills/b/SKILL.md", "# B\nbody\n")
        write(self.lane, NOTE_PATH, wiring_note)
        write(self.lane, other_note_path, bare_note)
        git(self.lane, "add", "claude/.claude/skills", NOTE_PATH, other_note_path)
        git(self.lane, "commit", "-qm", "lane two skills, one note with evidence")
        self.credit_lane()
        before = self.origin_master()
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 1, before)
        self.assert_failed_check(finished, "rule-meter")
        self.assertIn("claude/.claude/skills/b/SKILL.md", finished.stdout)

    def test_rule_prose_fails_rule_meter(self):
        self.lane_change("claude/.claude/skills/x/SKILL.md", "# Skill\nbody\n")
        self.credit_lane()
        before = self.origin_master()
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 1, before)
        self.assert_failed_check(finished, "rule-meter")
        self.assertIn("a rule edit needs meter evidence", finished.stdout)

    # The other checks exit 1.

    def test_verify_branch_fails_with_no_credit(self):
        self.lane_change("tests/scripts/new.txt", "new\n")
        before = self.origin_master()
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 1, before)
        self.assert_failed_check(finished, "verify-branch")
        self.assertIn("run /close-branch", finished.stdout)

    def test_standalone_branch_review_lands_without_close_branch_and_survives_doc_commits(self):
        self.lane_change("tests/scripts/new.txt", "new\n", change_file=False)
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_SESSION_ID"}
        recorded = subprocess.run(
            [sys.executable, str(self.main / SCRIPTS_RELATIVE / "lib" / "review_credit.py"),
             "record", str(self.lane), "--base", "origin/master", "--committed"],
            capture_output=True, text=True, env=env,
        )
        self.assertEqual(recorded.returncode, 0, recorded.stdout + recorded.stderr)
        write(self.lane, NOTE_PATH, "A change note.\n")
        write(self.lane, "docs/changes/index.md", "# Index\n")
        anchors = (self.lane / "docs/rule-anchors.md").read_text()
        write(self.lane, "docs/rule-anchors.md", anchors + "\n")
        git(self.lane, "add", NOTE_PATH, "docs/changes/index.md", "docs/rule-anchors.md")
        git(self.lane, "commit", "-qm", "post-review change note and anchors")
        finished = self.run_gate()
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        self.assertIn("merge_gate: check verify-branch: pass", finished.stdout)
        self.assertEqual(self.origin_master(), self.lane_head())

    def test_standalone_branch_review_fails_after_code_commit_or_unreviewed_base(self):
        self.lane_change("tests/scripts/first.txt", "1\n")
        self.lane_change("tests/scripts/second.txt", "2\n", change_file=False)
        recorded = subprocess.run(
            [sys.executable, str(self.main / SCRIPTS_RELATIVE / "lib" / "review_credit.py"),
             "record", str(self.lane), "--base", "HEAD~1", "--committed"],
            capture_output=True, text=True, env=os.environ.copy(),
        )
        self.assertEqual(recorded.returncode, 0, recorded.stdout + recorded.stderr)
        before = self.origin_master()
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 1, before)
        self.assert_failed_check(finished, "verify-branch")
        self.assertIn("was measured from", finished.stdout)

        recorded = subprocess.run(
            [sys.executable, str(self.main / SCRIPTS_RELATIVE / "lib" / "review_credit.py"),
             "record", str(self.lane), "--base", "origin/master", "--committed"],
            capture_output=True, text=True, env=os.environ.copy(),
        )
        self.assertEqual(recorded.returncode, 0, recorded.stdout + recorded.stderr)
        self.lane_change("tests/scripts/unreviewed.txt", "3\n", change_file=False)
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 1, before)
        self.assert_failed_check(finished, "verify-branch")

    def test_change_file_fails_for_a_toolkit_change_with_no_note(self):
        self.lane_change(f"{SCRIPTS_RELATIVE}/lib/new_helper.py", "X = 1\n", change_file=False)
        self.credit_lane()
        before = self.origin_master()
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 1, before)
        self.assert_failed_check(finished, "change-file")
        self.assertIn("docs/changes/notes", finished.stdout)

    def test_kind_fields_fails_on_the_checker_and_when_it_is_missing(self):
        self.ready_lane()
        before = self.origin_master()
        write(self.agent_evals, "exit-code", "1")
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 1, before)
        self.assert_failed_check(finished, "kind-fields")
        self.assertIn("bad kind field", finished.stdout)
        shutil.rmtree(self.agent_evals / "bin")
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 1, before)
        self.assertIn("not checked:", finished.stdout)

    # The collapse check.

    def commit_lane_file(self, name, text, subject):
        write(self.lane, name, text)
        git(self.lane, "add", name)
        git(self.lane, "commit", "-qm", subject)

    def put_big_file_on_base(self, lines=801):
        self.commit_lane_file("src/big.py", "x = 1\n" * lines, "add big")
        git(self.lane, "push", "-q", "origin", "HEAD:master")

    def set_issues(self, issues, **state):
        self.gh.set_state(list=[listing(run_entry(1, GREEN))], issues=issues, **state)

    def queue_calls(self):
        log = self.agent_evals / "queue-log"
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    def claimed_issue(self, labels):
        return {"number": 7, "title": "the lane's work", "labels": [{"name": name} for name in labels],
                "comments": [{"body": "Claimed. Branch: `lane`."}]}

    def test_growing_a_file_over_the_line_limit_opens_a_collapse_issue_and_refuses(self):
        self.put_big_file_on_base()
        self.set_issues([self.claimed_issue(["in-progress"])])
        self.commit_lane_file("src/big.py", "x = 1\n" * 805, "grow big")
        self.credit_lane()
        before = self.origin_master()
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 1, before)
        self.assert_failed_check(finished, "collapse")
        self.assertIn("src/big.py: +4 net lines", finished.stdout)
        opened = [call for call in self.queue_calls() if "new" in call]
        self.assertEqual(len(opened), 1)
        self.assertIn("Collapse src/big.py", opened[0])

    def test_growing_a_file_with_five_fix_commits_refuses(self):
        self.commit_lane_file("src/small.py", "x = 1\n", "add small")
        git(self.lane, "push", "-q", "origin", "HEAD:master")
        self.set_issues([])
        for number in range(2, 7):
            self.commit_lane_file("src/small.py", "x = 1\n" * number, f"fix: patch {number}")
        self.credit_lane()
        before = self.origin_master()
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 1, before)
        self.assert_failed_check(finished, "collapse")
        self.assertIn("5 fix commits", finished.stdout)

    def test_deleting_more_than_adding_in_a_file_over_the_limit_lands(self):
        self.put_big_file_on_base()
        self.set_issues([])
        self.commit_lane_file("src/big.py", "x = 1\n" * 798 + "y = 2\n", "shrink big")
        self.credit_lane()
        finished = self.run_gate()
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        self.assertEqual(self.queue_calls(), [])

    def test_a_hotfix_lane_growing_a_file_over_the_limit_lands_with_the_collapse_issue_opened(self):
        self.put_big_file_on_base()
        self.set_issues([self.claimed_issue(["hotfix", "in-progress"])])
        self.commit_lane_file("src/big.py", "x = 1\n" * 805, "grow big")
        self.credit_lane()
        finished = self.run_gate()
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        self.assertEqual(len([call for call in self.queue_calls() if "new" in call]), 1)

    def test_a_hotfix_label_on_the_second_issue_claimed_on_the_branch_lands(self):
        self.put_big_file_on_base()
        second = {**self.claimed_issue(["hotfix", "in-progress"]), "number": 8}
        self.set_issues([self.claimed_issue(["in-progress"]), second])
        self.commit_lane_file("src/big.py", "x = 1\n" * 805, "grow big")
        self.credit_lane()
        finished = self.run_gate()
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)

    def open_collapse_issue(self, body="", comments=()):
        return {"number": 11, "title": "Collapse src/big.py", "labels": [], "body": body,
                "comments": [{"body": text} for text in comments]}

    def grow_big_file_against(self, issues):
        self.put_big_file_on_base()
        self.set_issues([self.claimed_issue(["in-progress"]), *issues])
        self.commit_lane_file("src/big.py", "x = 1\n" * 805, "grow big")
        self.credit_lane()
        finished = self.run_gate()
        self.assert_failed_check(finished, "collapse")

    def test_an_open_collapse_issue_with_no_note_for_the_branch_gets_one_progress_note(self):
        self.grow_big_file_against([self.open_collapse_issue()])
        calls = self.queue_calls()
        self.assertEqual([call for call in calls if "new" in call], [])
        progress = [call for call in calls if "progress" in call]
        self.assertEqual(len(progress), 1)
        self.assertEqual(progress[0][progress[0].index("progress") + 1], "11")

    def test_an_open_collapse_issue_with_a_comment_for_the_branch_gets_no_write(self):
        comment = "Branch `lane` grows src/big.py by 4 net lines."
        self.grow_big_file_against([self.open_collapse_issue(comments=[comment])])
        self.assertEqual(self.queue_calls(), [])

    def test_an_open_collapse_issue_whose_body_holds_the_sighting_gets_no_write(self):
        body = "Branch `lane` grows src/big.py by 4 net lines: 805 lines (limit 800), 0 fix commits."
        self.grow_big_file_against([self.open_collapse_issue(body=body)])
        self.assertEqual(self.queue_calls(), [])

    def test_an_open_collapse_issue_naming_the_path_in_its_body_is_not_opened_twice(self):
        self.grow_big_file_against([{**self.open_collapse_issue(body="src/big.py"), "title": "Collapse big.py"}])
        self.assertEqual([call for call in self.queue_calls() if "new" in call], [])

    def test_a_failed_collapse_issue_write_refuses_a_hotfix_lane(self):
        write(self.agent_evals, "bin/gh_queue.py", "import sys\nsys.exit(1)\n")
        self.put_big_file_on_base()
        self.set_issues([self.claimed_issue(["hotfix", "in-progress"])])
        self.commit_lane_file("src/big.py", "x = 1\n" * 805, "grow big")
        self.credit_lane()
        before = self.origin_master()
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 1, before)
        self.assert_failed_check(finished, "collapse")
        self.assertIn("not checked:", finished.stdout)

    def test_an_unreachable_queue_refuses_with_a_named_step(self):
        self.put_big_file_on_base()
        self.set_issues([], issues_exit=1, issues_stderr="network down")
        self.commit_lane_file("src/big.py", "x = 1\n" * 805, "grow big")
        self.credit_lane()
        before = self.origin_master()
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 1, before)
        self.assert_failed_check(finished, "collapse")
        self.assertIn("the open queue issues cannot be read", finished.stdout)

    # The settled check.

    def lane_with_component_note(self, extra_fields=""):
        write(self.agent_evals, "bin/build_findings.py", STUB_BUILD_FINDINGS)
        write(self.agent_evals, "settled/skill-code", AVOID_SETTLED)
        head = '---\ntype: "Change"\nkind: "user-rule"\ncomponents: ["skill/code"]\n'
        note = f"{head}{extra_fields}---\n\n## Result\nx\n"
        write(self.lane, "tests/scripts/new.txt", "new\n")
        write(self.lane, NOTE_PATH, note)
        git(self.lane, "add", "tests/scripts/new.txt", NOTE_PATH)
        git(self.lane, "commit", "-qm", "lane moves onto a component")
        self.credit_lane()

    def test_a_component_settled_avoid_refuses_without_a_recorded_ruling(self):
        self.lane_with_component_note('asked: "2026-12-05: move it"\n')
        before = self.origin_master()
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 1, before)
        self.assert_failed_check(finished, "settled")
        self.assertIn("skill/code: settled avoid on 2026-12-06", finished.stdout)

    def test_an_asked_ruling_dated_after_the_avoid_finding_lands(self):
        self.lane_with_component_note('asked: "2026-12-07: move it anyway"\n')
        finished = self.run_gate()
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        self.assertIn("merge_gate: check settled: pass", finished.stdout)

    def test_a_cited_newer_finding_lands(self):
        write(self.agent_evals, "findings/2026-12-07-the-bench-reran.md", "# Finding\n")
        self.lane_with_component_note('proof: ["2026-12-07-the-bench-reran"]\n')
        finished = self.run_gate()
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)

    def assert_proof_records_no_newer_finding(self, proof):
        self.lane_with_component_note(f'proof: ["{proof}"]\n')
        before = self.origin_master()
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 1, before)
        self.assert_failed_check(finished, "settled")

    def test_a_proof_stem_with_no_finding_file_does_not_record_a_newer_finding(self):
        self.assert_proof_records_no_newer_finding("2099-01-01-x")

    def test_component_pages_are_built_before_the_settled_read(self):
        self.lane_with_component_note()
        (self.agent_evals / "settled" / "skill-code").unlink()
        write(self.agent_evals, "unbuilt/skill-code", AVOID_SETTLED)
        before = self.origin_master()
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 1, before)
        self.assert_failed_check(finished, "settled")

    def test_a_failing_settled_read_fails_settled_as_not_checked(self):
        self.lane_with_component_note()
        failing_read = ("import sys\n"
                        "if len(sys.argv) > 1:\n"
                        "    sys.exit('components/skill/code.md: no Settled section')\n")
        write(self.agent_evals, "bin/build_findings.py", failing_read)
        before = self.origin_master()
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 1, before)
        self.assert_failed_check(finished, "settled")
        self.assertIn("not checked:", finished.stdout)

    def test_a_keep_newer_than_the_avoid_lands_with_no_ruling(self):
        self.lane_with_component_note()
        newer_keep = AVOID_SETTLED.replace("An older keep. ([2026-11-01]", "A newer keep. ([2026-12-07]")
        write(self.agent_evals, "settled/skill-code", newer_keep)
        finished = self.run_gate()
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        self.assertIn("merge_gate: check settled: pass", finished.stdout)

    def test_a_component_with_no_settled_page_lands(self):
        self.lane_with_component_note()
        (self.agent_evals / "settled" / "skill-code").unlink()
        finished = self.run_gate()
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        self.assertIn("merge_gate: check settled: pass", finished.stdout)

    def test_a_missing_build_findings_script_fails_settled_as_not_checked(self):
        self.lane_with_component_note()
        (self.agent_evals / "bin" / "build_findings.py").unlink()
        before = self.origin_master()
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 1, before)
        self.assert_failed_check(finished, "settled")
        self.assertIn("not checked:", finished.stdout)

    def test_rule_anchors_fails_when_the_lane_edits_an_anchored_file(self):
        self.lane_change(ANCHORED_FILE, "# Title\nbody changed\n")
        self.credit_lane()
        before = self.origin_master()
        os.environ["RULE_ANCHORS"] = str(self.tmp / "bogus-sidecar.md")
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 1, before)
        self.assert_failed_check(finished, "rule-anchors")
        self.assertIn("STALE", finished.stdout)

    def test_two_failures_print_both_and_ask_for_no_suite(self):
        self.lane_change(GATE_RELATIVE, (self.main / GATE_RELATIVE).read_text() + "# edit\n")
        before = self.origin_master()
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 3, before)
        self.assert_failed_check(finished, "excluded")
        self.assert_failed_check(finished, "verify-branch")
        self.assertIn("merge_gate: suite: not run (2 checks failed)", finished.stdout)
        self.assertEqual(self.gh.calls(), [])
        self.assertEqual(git(self.remote, "branch", "--list", "lane"), "")

    def assert_pre_check_stop(self, finished, before, *words):
        self.assert_nothing_landed(finished, 1, before)
        for word in words:
            self.assertIn(word, finished.stdout)
        self.assertIn("merge_gate: rerun: ", finished.stdout)
        self.assertEqual(self.gh.calls(), [])

    def test_a_dirty_lane_stops_before_any_check_with_a_rerun_line(self):
        self.ready_lane()
        write(self.lane, "tests/scripts/loose.txt", "loose\n")
        before = self.origin_master()
        finished = self.run_gate()
        self.assert_pre_check_stop(finished, before, "uncommitted changes")
        self.assertNotIn("check excluded", finished.stdout)

    def test_a_local_edit_in_main_to_a_lane_file_stops_before_any_check_with_a_rerun_line(self):
        self.lane_change("tests/scripts/shared.txt", "lane\n")
        self.credit_lane()
        write(self.main, "tests/scripts/shared.txt", "dirty\n")
        before = self.origin_master()
        finished = self.run_gate()
        self.assert_pre_check_stop(finished, before, "shared.txt")
        self.assertNotIn("check excluded", finished.stdout)

    def test_main_on_another_branch_stops_before_any_check_with_a_rerun_line(self):
        self.ready_lane()
        git(self.main, "checkout", "-q", "-b", "side")
        before = self.origin_master()
        finished = self.run_gate()
        self.assert_pre_check_stop(finished, before, "side", "master")
        self.assertNotIn("check excluded", finished.stdout)

    def test_a_merge_conflict_stops_with_a_rerun_line_and_pushes_nothing(self):
        self.ready_lane()
        subprocess.run(self.mover("tests/scripts/new.txt", "other"), shell=True, check=True)
        before = self.origin_master()
        finished = self.run_gate()
        self.assert_pre_check_stop(finished, before, "conflicts in", "tests/scripts/new.txt")

    # The GitHub run.

    def test_each_run_state_but_green_stops_with_exit_one(self):
        self.ready_lane()
        before = self.origin_master()
        other = "1" * 40
        cases = {
            "failed": ({"list": [listing(run_entry(2, FAILED))]}, "ended failure"),
            "cancelled": ({"list": [listing(run_entry(2, CANCELLED))]}, "ended cancelled"),
            "pending": ({"list": [listing(run_entry(2, PENDING))]}, "still in_progress after"),
            "missing after dispatch": ({"list": [listing()], "after_dispatch": [listing()]}, "appeared for"),
            "green on another sha": ({"list": [listing(run_entry(2, GREEN, sha=other))],
                                      "after_dispatch": [listing()]}, "appeared for"),
            "green pull_request only": ({"list": [listing(run_entry(2, GREEN, event="pull_request"))],
                                         "after_dispatch": [listing()]}, "appeared for"),
            "newer failed run": ({"list": [listing(run_entry(2, GREEN), run_entry(3, FAILED))]}, "runs/3"),
            "gh failing": ({"list": [{"runs": [], "exit": 1, "stderr": "HTTP 500"}]}, "HTTP 500"),
            "unreadable output": ({"list": [{"raw": "<html>"}]}, "not the expected JSON"),
        }
        for label, (state, phrase) in cases.items():
            with self.subTest(label=label):
                self.gh.set_state(**state)
                finished = self.run_gate()
                self.assert_nothing_landed(finished, 1, before)
                self.assertIn("merge_gate: suite: ", finished.stdout)
                self.assertIn(phrase, finished.stdout)
                self.assertIn("rerun: ", finished.stdout)

    def test_a_refused_dispatch_goes_to_the_user(self):
        self.ready_lane()
        before = self.origin_master()
        self.gh.set_state(list=[listing()], dispatch_exit=1, dispatch_stderr="no workflow_dispatch")
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 3, before)
        self.assertIn("user: ", finished.stdout)
        self.assertIn("has no script-tests run and the gate cannot start one; start it by hand on the lane "
                      "branch, then rerun", finished.stdout)
        self.assertNotIn("the land_lane.py line lands it", finished.stdout)

    def test_a_green_suite_receipt_does_not_land_without_a_run(self):
        self.ready_lane()
        before = self.origin_master()
        tree = subprocess.run([sys.executable, str(TOOLS_DIR / "suite_receipt.py"), "tree", str(self.lane)],
                              capture_output=True, text=True, check=True).stdout.strip()
        summary = self.tmp / "summary.json"
        summary.write_text(json.dumps({"tests": 5, "failed_files": []}))
        subprocess.run([sys.executable, str(TOOLS_DIR / "suite_receipt.py"), "record", str(self.lane), "--tree",
                        tree, "--exit", "0", "--scope", "full", "--summary", str(summary)], check=True)
        self.gh.set_state(list=[listing()], after_dispatch=[listing()])
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 1, before)
        self.assertIn("appeared for", finished.stdout)
        self.assertIn("merge_gate: suite: ", finished.stdout)

    # Trust, the lane and the arguments.

    def test_a_dirty_trusted_file_in_main_stops_and_is_named(self):
        self.ready_lane()
        before = self.origin_master()
        with (self.main / ".githooks" / "change-file-check").open("a") as hook:
            hook.write("# local edit\n")
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 1, before)
        self.assertIn("files the gate trusts", finished.stdout)
        self.assertIn(".githooks/change-file-check", finished.stdout)

    def test_the_lanes_own_copy_stops_as_a_linked_worktree(self):
        self.ready_lane()
        before = self.origin_master()
        finished = self.run_gate(gate=self.lane / GATE_RELATIVE)
        self.assert_nothing_landed(finished, 1, before)
        self.assertIn("linked worktree", finished.stdout)
        rerun = next(line for line in finished.stdout.splitlines() if "merge_gate: rerun: " in line)
        self.assertIn(str((self.main / GATE_RELATIVE).resolve()), rerun)
        self.assertNotIn(str((self.lane / GATE_RELATIVE).resolve()), rerun)

    def test_an_unreviewed_commit_on_the_lane_upstream_is_pulled_and_fails_verify_branch(self):
        self.ready_lane()
        git(self.lane, "push", "-q", "-u", "origin", "lane")
        other = self.tmp / "other"
        git(self.tmp, "clone", "-q", "-b", "lane", str(self.remote), str(other))
        write(other, "tests/scripts/unreviewed.txt", "u\n")
        git(other, "add", "-A")
        git(other, "commit", "-qm", "unreviewed")
        git(other, "push", "-q", "origin", "lane")
        before = self.origin_master()
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 1, before)
        self.assertTrue((self.lane / "tests/scripts/unreviewed.txt").exists())
        self.assert_failed_check(finished, "verify-branch")
        self.assertIn("run /close-branch", finished.stdout)

    def test_a_clean_merge_of_the_base_left_on_the_lane_keeps_the_credit(self):
        self.ready_lane()
        subprocess.run(self.mover("tests/scripts/elsewhere.txt", "e"), shell=True, check=True)
        git(self.lane, "fetch", "-q", "origin")
        git(self.lane, "merge", "-q", "--no-edit", "origin/master")
        finished = self.run_gate()
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        self.assertIn("merge_gate: check verify-branch: pass", finished.stdout)

    def test_a_review_measured_from_an_unreviewed_base_fails_verify_branch_and_lands_nothing(self):
        self.lane_change("tests/scripts/unreviewed.txt", "unreviewed\n")
        self.lane_change("tests/scripts/reviewed.txt", "reviewed\n", change_file=False)
        self.credit_lane(merge_base=git(self.lane, "rev-parse", "HEAD~1"))
        before = self.origin_master()
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 1, before)
        self.assert_failed_check(finished, "verify-branch")
        self.assertIn("was measured from", finished.stdout)

    def test_a_credit_base_the_remote_base_holds_passes_and_a_missing_one_fails(self):
        self.ready_lane()
        gate = importlib.import_module("merge_gate")
        lane = str(self.lane)
        head = self.lane_head()
        held = git(self.lane, "rev-parse", "origin/master")
        matched = review_credit.CREDIT_MATCHED
        passing = gate.check_verify_branch(review_credit.CreditCheck(matched, {"merge_base": held}, None), head, lane,
                                           "origin/master", head)
        self.assertEqual(passing.details, [])
        for label, base in (("none", None), ("empty", "")):
            with self.subTest(label=label):
                credit = review_credit.CreditCheck(matched, {"merge_base": base}, None)
                failing = gate.check_verify_branch(credit, head, lane, "origin/master", head)
                self.assertEqual(len(failing.details), 1)
                self.assertIn("no base", failing.details[0])

    def test_a_commit_of_its_own_after_the_credit_counts_but_a_merged_in_base_does_not(self):
        self.ready_lane()
        credited = self.lane_head()
        gate = importlib.import_module("merge_gate")
        lane = str(self.lane)
        self.assertFalse(gate.commits_after_credit(lane, "origin/master", credited, credited))
        subprocess.run(self.mover("tests/scripts/elsewhere.txt", "e"), shell=True, check=True)
        git(self.lane, "fetch", "-q", "origin")
        git(self.lane, "merge", "-q", "--no-edit", "origin/master")
        merged = self.lane_head()
        self.assertFalse(gate.commits_after_credit(lane, "origin/master", credited, merged),
                         "a merge-only difference is not a commit of the lane's own")
        write(self.lane, "tests/scripts/late.txt", "late\n")
        git(self.lane, "add", "tests/scripts/late.txt")
        git(self.lane, "commit", "-qm", "late")
        late = self.lane_head()
        self.assertTrue(gate.commits_after_credit(lane, "origin/master", credited, late))
        self.assertTrue(gate.commits_after_credit(lane, "origin/master", late, credited),
                        "a credited head that is not an ancestor of the head counts")

    def test_a_commit_a_merge_hook_makes_in_the_lane_fails_verify_branch(self):
        self.ready_lane()
        subprocess.run(self.mover("tests/scripts/elsewhere.txt", "e"), shell=True, check=True)
        hook = self.main / ".git" / "hooks" / "post-merge"
        hook.write_text("#!/bin/sh\nprintf late > tests/scripts/late.txt && git add tests/scripts/late.txt && "
                        "git commit -qm late\n")
        hook.chmod(0o755)
        before = self.origin_master()
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 1, before)
        self.assert_failed_check(finished, "verify-branch")

    def test_every_script_the_gate_launches_in_a_real_landing_is_excluded_or_in_lib(self):
        self.ready_lane()
        log_file = self.tmp / "launch-log"
        logger = self.tmp / "launch_logger.py"
        write(self.tmp, "launch_logger.py", LAUNCH_LOGGER)
        argv = [sys.executable, str(logger), str(log_file), str(self.gate), str(self.lane)]
        finished = subprocess.run(argv, capture_output=True, text=True, env=os.environ.copy())
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        scripts_folder = os.path.realpath(self.main / SCRIPTS_RELATIVE) + "/"
        main_folder = os.path.realpath(self.main) + "/"
        launched = set()
        for line in log_file.read_text().splitlines():
            for word in json.loads(line):
                if word.startswith(scripts_folder) and not word.startswith(scripts_folder + "lib/"):
                    launched.add(word[len(main_folder):])
        self.assertIn(f"{SCRIPTS_RELATIVE}/tools/rule-anchors.sh", launched)
        protected = merge_gate_paths.protected_paths(REPO_ROOT, "HEAD")
        missing = sorted(name for name in launched if name not in protected)
        self.assertEqual(missing, [], "the gate launched a script a lane can land by itself")

    def test_user_line_carries_the_arguments_of_the_run(self):
        gate = importlib.import_module("merge_gate")
        defaults = gate.read_gate_arguments(["lane"])
        plain = gate.user_line("/tmp/lane", defaults, [gate.EXCLUDED])
        self.assertTrue(plain.endswith(": python3 ~/.claude/scripts/tools/land_lane.py /tmp/lane"), plain)
        asked = gate.read_gate_arguments(["lane", "--base", "release", "--remote", "fork"])
        line = gate.user_line("/tmp/my lane", asked, [gate.EXCLUDED])
        expected = "python3 ~/.claude/scripts/tools/land_lane.py '/tmp/my lane' --base release --remote fork"
        self.assertTrue(line.endswith(f": {expected}"), line)

    def test_print_stop_names_the_real_main_path_for_a_git_step_failure(self):
        gate = importlib.import_module("merge_gate")
        args = gate.read_gate_arguments(["lane"])
        stop = gate.land_lane.GitStepError("git broke")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            gate.print_stop(stop, "/tmp/lane", pathlib.Path("/tmp/the-main"), args)
        self.assertIn("`git -C /tmp/the-main status`", output.getvalue())
        self.assertNotIn("the main checkout", output.getvalue())
        unknown = io.StringIO()
        with contextlib.redirect_stdout(unknown):
            gate.print_stop(stop, "/tmp/lane", None, args)
        rerun = gate.rerun_line("/tmp/lane", args)
        self.assertEqual(unknown.getvalue(), f"merge_gate: git broke\nmerge_gate: {rerun}\n")
        self.assertIn("/tmp/lane --base master --remote origin", rerun)

    def test_a_dirty_repo_name_helper_in_main_stops_and_is_named(self):
        self.ready_lane()
        before = self.origin_master()
        with (self.main / SCRIPTS_RELATIVE / "tools" / "repo-name").open("a") as helper:
            helper.write("# local edit\n")
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 1, before)
        self.assertIn("files the gate trusts", finished.stdout)
        self.assertIn(f"{SCRIPTS_RELATIVE}/tools/repo-name", finished.stdout)

    def test_a_failing_pull_of_the_lane_stops_with_its_exit_code(self):
        gate = importlib.import_module("merge_gate")
        pull_fails = unittest.mock.patch.object(gate.land_lane, "pull_checkout", return_value=7)
        with pull_fails, self.assertRaises(gate.land_lane.LandError) as raised:
            gate.pull_lane(str(self.lane))
        self.assertIn(f"the pull of {self.lane} failed (exit 7)", str(raised.exception))

    def test_a_hook_that_exits_two_reports_a_malformed_diff_stream(self):
        self.ready_lane()
        write(self.main, ".githooks/change-file-check", "#!/bin/sh\necho broken >&2\nexit 2\n")
        git(self.main, "commit", "-qam", "break the hook")
        git(self.main, "push", "-q", "origin", "HEAD:master")
        before = self.origin_master()
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 1, before)
        self.assertIn("malformed diff stream: broken", finished.stdout)

    def test_a_hook_that_exits_one_silently_still_fails_the_change_file_check(self):
        self.ready_lane()
        write(self.main, ".githooks/change-file-check", "#!/bin/sh\nexit 1\n")
        git(self.main, "commit", "-qam", "make the hook fail silently")
        git(self.main, "push", "-q", "origin", "HEAD:master")
        before = self.origin_master()
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 1, before)
        self.assert_failed_check(finished, "change-file")
        self.assertIn("change-file-check exited 1", finished.stdout)

    def test_nothing_to_land_exits_zero_and_pushes_nothing(self):
        before = self.origin_master()
        finished = self.run_gate()
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        self.assertIn("nothing to land", finished.stdout)
        self.assertEqual(self.origin_master(), before)
        self.assertEqual(self.gh.calls(), [])

    def test_a_lane_that_is_the_main_checkout_stops(self):
        before = self.origin_master()
        finished = self.run_gate(lane=self.main)
        self.assert_nothing_landed(finished, 1, before)
        self.assertIn("main checkout", finished.stdout)

    def test_help_exits_zero_and_bad_arguments_exit_two(self):
        helped = subprocess.run([sys.executable, str(self.gate), "--help"], capture_output=True, text=True)
        self.assertEqual(helped.returncode, 0)
        self.assertIn("Usage:", helped.stdout)
        bad = subprocess.run([sys.executable, str(self.gate), "--bogus"], capture_output=True, text=True)
        self.assertEqual(bad.returncode, 2)
        self.assertIn("Usage:", bad.stderr)

    def test_refused_gate_resets_lane_head_to_pre_run_head_after_merging_master(self):
        self.ready_lane()
        pre_run_head = git(self.lane, "rev-parse", "HEAD")
        write(self.main, "other-master-file.txt", "master moved\n")
        git(self.main, "add", "other-master-file.txt")
        git(self.main, "commit", "-qm", "advance master")
        git(self.main, "push", "-q", "origin", "HEAD:master")
        write(self.main, ".githooks/change-file-check", "#!/bin/sh\necho missing change note >&2\nexit 1\n")
        git(self.main, "commit", "-qam", "fail change-file check")
        git(self.main, "push", "-q", "origin", "HEAD:master")
        before = self.origin_master()

        finished = self.run_gate()

        self.assert_nothing_landed(finished, 1, before)
        self.assert_failed_check(finished, "change-file")
        self.assertEqual(git(self.lane, "rev-parse", "HEAD"), pre_run_head)


class TrustChainTest(unittest.TestCase):
    """The helpers the gate launches or imports are checked for local changes before a run."""

    def trusted_files(self):
        code = ("import json, pathlib, sys\n"
                "sys.path[:0] = sys.argv[1:4]\n"
                "import merge_gate\n"
                "main = pathlib.Path(sys.argv[4])\n"
                "trusted = merge_gate.trusted_files(main)\n"
                "print(json.dumps(trusted))\n")
        argv = [sys.executable, "-I", "-c", code, str(SCRIPTS_SOURCE / "lib"), str(SCRIPTS_SOURCE / "review"),
                str(SCRIPTS_SOURCE / "tools"), str(SCRIPTS_SOURCE.parents[2])]
        finished = subprocess.run(argv, capture_output=True, text=True, check=True)
        return json.loads(finished.stdout)

    def test_the_helpers_the_gate_launches_or_imports_are_trusted(self):
        trusted = self.trusted_files()
        expected = [f"{SCRIPTS_RELATIVE}/tools/repo-name",
                    f"{SCRIPTS_RELATIVE}/tools/rule-anchors.sh", ".githooks/change-file-check"]
        for name in expected:
            self.assertIn(name, trusted)


if __name__ == "__main__":
    unittest.main()
