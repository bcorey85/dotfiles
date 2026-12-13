"""Landing, CI and trust-chain tests for the merge gate."""

import contextlib
import importlib
import io
import json
import os
import pathlib
import subprocess
import sys
import unittest
import unittest.mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from gh_stub import CANCELLED, FAILED, GREEN, PENDING, listing, run_entry
from merge_gate_test_support import (
    GATE_RELATIVE,
    LAUNCH_LOGGER,
    NOTE_PATH,
    REPO_ROOT,
    SCRIPTS_RELATIVE,
    SCRIPTS_SOURCE,
    TOOLS_DIR,
    MergeGateFixture,
    git,
    write,
)

# isort: split
import merge_gate_paths
import review_credit


class MergeGateTest(MergeGateFixture):
    # The landing path.

    def test_every_check_green_lands_the_lane(self):
        self.ready_lane()
        finished = self.run_gate_ok()
        head = self.lane_head()
        for name in ("excluded", "verify-branch", "change-file", "kind-fields", "rule-meter", "rule-anchors"):
            self.assertIn(f"merge_gate: check {name}: pass", finished.stdout)
        self.assertIn(
            f"merge_gate: no merge, script-tests.yml green on {head[:7]}; "
            f"script-tests.yml green on master {head[:7]}; pushed {head[:7]} to origin/master",
            finished.stdout,
        )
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
        self.run_gate_ok()
        self.assertEqual(self.origin_master(), self.lane_head())
        self.assertTrue((other_main / "tests/scripts/new.txt").exists())

    def test_a_lane_that_deletes_a_file_lands(self):
        git(self.lane, "rm", "-q", "tests/scripts/other.txt")
        write(self.lane, NOTE_PATH, "A note.\n")
        git(self.lane, "add", NOTE_PATH)
        git(self.lane, "commit", "-qm", "delete other")
        self.credit_lane()
        self.run_gate_ok()
        self.assertEqual(self.origin_master(), self.lane_head())
        self.assertFalse((self.main / "tests/scripts/other.txt").exists())

    def test_a_lane_argument_inside_the_worktree_lands(self):
        self.ready_lane()
        self.run_gate_ok(lane=self.lane / "tests" / "scripts")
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
        blob = subprocess.run(
            ["git", "-C", str(self.lane), "hash-object", "-w", "--stdin"],
            input="evil\n",
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        for step in (
            ["read-tree", "HEAD"],
            ["update-index", "--add", "--cacheinfo", f"100644,{blob},tests/scripts/evil.txt"],
        ):
            subprocess.run(["git", "-C", str(self.lane), *step], env=environment, check=True)
        tree = subprocess.run(
            ["git", "-C", str(self.lane), "write-tree"], env=environment, capture_output=True, text=True, check=True
        ).stdout.strip()
        return git(self.lane, "commit-tree", tree, "-p", "HEAD", "-p", "origin/master", "-m", "evil merge")

    def assert_ref_named_like_the_base_never_reaches_the_base(self, reference):
        self.ready_lane()
        git(self.lane, "update-ref", reference, self.evil_merge_commit())
        self.credit_lane(merge_base=git(self.lane, "merge-base", "HEAD", "refs/remotes/origin/master"))
        self.run_gate_ok()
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
        self.run_gate_ok()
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
        finished = self.run_gate_ok()
        self.assertIn("merge_gate: merged, script-tests.yml green on", finished.stdout)
        self.assertEqual(self.origin_master(), self.lane_head())
        self.assertTrue((self.main / "tests/scripts/elsewhere.txt").exists())

    def record_active_review(self):
        git_dir = pathlib.Path(git(self.lane, "rev-parse", "--absolute-git-dir"))
        write(git_dir, "code-phase/pid", f"{os.getpid()}\n")

    def test_an_active_review_keeps_the_lane_at_its_reviewed_head(self):
        self.ready_lane()
        head = self.lane_head()
        self.advance_lane_upstream()
        before = self.origin_master()
        self.record_active_review()

        finished = self.run_gate()

        self.assertEqual(self.lane_head(), head)
        self.assert_nothing_landed(finished, 1, before)
        self.assertFalse(self.gh.calls())

    def test_the_lane_branch_is_on_origin_before_master_moves(self):
        self.ready_lane()
        head = self.lane_head()
        self.run_gate_ok()
        self.assertEqual(git(self.remote, "rev-parse", "lane"), head)
        self.assertIn(f"--commit {head}", self.gh.calls()[0])

    def test_a_green_run_for_the_merged_sha_lands_after_master_moved_during_the_wait(self):
        self.ready_lane()
        mover = self.mover("tests/scripts/elsewhere.txt", "e")
        self.gh.set_state(
            list=[listing(run_entry(1, GREEN)), listing(run_entry(2, GREEN))],
            hooks={"1": mover},
            after_dispatch=[listing(run_entry(3, GREEN, event="workflow_dispatch"))],
        )
        self.run_gate_ok()
        queries = [call for call in self.gh.calls() if call.startswith("run list ")]
        commits = [call.split("--commit ")[1].split()[0] for call in queries]
        self.assertEqual(len(commits), 3)
        self.assertNotEqual(commits[0], commits[1])
        self.assertEqual(commits[2], commits[1])
        self.assertIn("--branch master", queries[2])
        self.assertIn("--event workflow_dispatch", queries[2])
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
        ancestry = subprocess.run(
            ["git", "-C", str(self.lane), "merge-base", "--is-ancestor", self.lane_head(), self.origin_master()]
        )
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
            "green on another sha": (
                {"list": [listing(run_entry(2, GREEN, sha=other))], "after_dispatch": [listing()]},
                "appeared for",
            ),
            "green pull_request only": (
                {"list": [listing(run_entry(2, GREEN, event="pull_request"))], "after_dispatch": [listing()]},
                "appeared for",
            ),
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
        self.assertIn(
            "has no script-tests run and the gate cannot start one; start it by hand on the lane branch, then rerun",
            finished.stdout,
        )
        self.assertNotIn("the land_lane.py line lands it", finished.stdout)

    def test_a_green_suite_receipt_does_not_land_without_a_run(self):
        self.ready_lane()
        before = self.origin_master()
        tree = subprocess.run(
            [sys.executable, str(TOOLS_DIR / "suite_receipt.py"), "tree", str(self.lane)],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        summary = self.tmp / "summary.json"
        summary.write_text(json.dumps({"tests": 5, "failed_files": []}))
        subprocess.run(
            [
                sys.executable,
                str(TOOLS_DIR / "suite_receipt.py"),
                "record",
                str(self.lane),
                "--tree",
                tree,
                "--exit",
                "0",
                "--scope",
                "full",
                "--summary",
                str(summary),
            ],
            check=True,
        )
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

    def advance_lane_upstream(self):
        git(self.lane, "push", "-q", "-u", "origin", "lane")
        other = self.tmp / "other"
        git(self.tmp, "clone", "-q", "-b", "lane", str(self.remote), str(other))
        write(other, "tests/scripts/unreviewed.txt", "u\n")
        git(other, "add", "-A")
        git(other, "commit", "-qm", "unreviewed")
        git(other, "push", "-q", "origin", "lane")

    def test_an_unreviewed_commit_on_the_lane_upstream_is_pulled_and_fails_verify_branch(self):
        self.ready_lane()
        self.advance_lane_upstream()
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
        finished = self.run_gate_ok()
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
        passing = gate.check_verify_branch(
            review_credit.CreditCheck(matched, {"merge_base": held}, None), head, lane, "origin/master", head
        )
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
        self.assertFalse(
            gate.commits_after_credit(lane, "origin/master", credited, merged),
            "a merge-only difference is not a commit of the lane's own",
        )
        write(self.lane, "tests/scripts/late.txt", "late\n")
        git(self.lane, "add", "tests/scripts/late.txt")
        git(self.lane, "commit", "-qm", "late")
        late = self.lane_head()
        self.assertTrue(gate.commits_after_credit(lane, "origin/master", credited, late))
        self.assertTrue(
            gate.commits_after_credit(lane, "origin/master", late, credited),
            "a credited head that is not an ancestor of the head counts",
        )

    def test_a_commit_a_merge_hook_makes_in_the_lane_fails_verify_branch(self):
        self.ready_lane()
        subprocess.run(self.mover("tests/scripts/elsewhere.txt", "e"), shell=True, check=True)
        hook = self.main / ".git" / "hooks" / "post-merge"
        hook.write_text(
            "#!/bin/sh\nprintf late > tests/scripts/late.txt && git add tests/scripts/late.txt && git commit -qm late\n"
        )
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
                    launched.add(word[len(main_folder) :])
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
        finished = self.run_gate_ok()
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
        code = (
            "import json, pathlib, sys\n"
            "sys.path[:0] = sys.argv[1:4]\n"
            "import merge_gate\n"
            "main = pathlib.Path(sys.argv[4])\n"
            "trusted = merge_gate.trusted_files(main)\n"
            "print(json.dumps(trusted))\n"
        )
        argv = [
            sys.executable,
            "-I",
            "-c",
            code,
            str(SCRIPTS_SOURCE / "lib"),
            str(SCRIPTS_SOURCE / "review"),
            str(SCRIPTS_SOURCE / "tools"),
            str(SCRIPTS_SOURCE.parents[2]),
        ]
        finished = subprocess.run(argv, capture_output=True, text=True, check=True)
        return json.loads(finished.stdout)

    def test_the_helpers_the_gate_launches_or_imports_are_trusted(self):
        trusted = self.trusted_files()
        expected = [
            f"{SCRIPTS_RELATIVE}/tools/repo-name",
            f"{SCRIPTS_RELATIVE}/tools/rule-anchors.sh",
            ".githooks/change-file-check",
        ]
        for name in expected:
            self.assertIn(name, trusted)


if __name__ == "__main__":
    unittest.main()
