"""Static checks of the merge gate, including what stops before a suite or push."""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from gh_stub import GREEN, listing, run_entry
from merge_gate_test_support import (
    ANCHORED_FILE,
    AVOID_SETTLED,
    CHANGE_FILE_HOOK,
    GATE_RELATIVE,
    NOTE_PATH,
    SCRIPTS_RELATIVE,
    SETTINGS_RELATIVE,
    STUB_BUILD_FINDINGS,
    MergeGateFixture,
    git,
    write,
)


class MergeGateChecksTest(MergeGateFixture):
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
        self.run_gate_ok()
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
        finished = self.run_gate_ok()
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
        finished = self.run_gate_ok()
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
        finished = self.run_gate_ok()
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
        finished = self.run_gate_ok()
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
        self.run_gate_ok()
        self.assertEqual(self.queue_calls(), [])

    def test_a_hotfix_lane_growing_a_file_over_the_limit_lands_with_the_collapse_issue_opened(self):
        self.put_big_file_on_base()
        self.set_issues([self.claimed_issue(["hotfix", "in-progress"])])
        self.commit_lane_file("src/big.py", "x = 1\n" * 805, "grow big")
        self.credit_lane()
        self.run_gate_ok()
        self.assertEqual(len([call for call in self.queue_calls() if "new" in call]), 1)

    def test_a_hotfix_label_on_the_second_issue_claimed_on_the_branch_lands(self):
        self.put_big_file_on_base()
        second = {**self.claimed_issue(["hotfix", "in-progress"]), "number": 8}
        self.set_issues([self.claimed_issue(["in-progress"]), second])
        self.commit_lane_file("src/big.py", "x = 1\n" * 805, "grow big")
        self.credit_lane()
        self.run_gate_ok()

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

    def assert_blocked_by_settled(self):
        before = self.origin_master()
        finished = self.run_gate()
        self.assert_nothing_landed(finished, 1, before)
        self.assert_failed_check(finished, "settled")
        return finished.stdout

    def test_a_component_settled_avoid_refuses_without_a_recorded_ruling(self):
        self.lane_with_component_note('asked: "2026-12-05: move it"\n')
        self.assertIn("skill/code: settled avoid on 2026-12-06", self.assert_blocked_by_settled())

    def test_a_component_on_hold_refuses_without_a_newer_ruling(self):
        self.lane_with_component_note('asked: "2026-12-05: move it"\n')
        write(self.agent_evals, "settled/skill-code",
              "Settled for skill/code:\n\n# Settled\n\nNothing settled yet.\n\nLatest finding: 2026-12-06 HOLD\n")
        self.assertIn("skill/code: HOLD on 2026-12-06", self.assert_blocked_by_settled())

    def test_an_asked_ruling_dated_after_the_avoid_finding_lands(self):
        self.lane_with_component_note('asked: "2026-12-07: move it anyway"\n')
        finished = self.run_gate_ok()
        self.assertIn("merge_gate: check settled: pass", finished.stdout)

    def test_a_cited_newer_finding_lands(self):
        write(self.agent_evals, "findings/2026-12-07-the-bench-reran.md", "# Finding\n")
        self.lane_with_component_note('proof: ["2026-12-07-the-bench-reran"]\n')
        self.run_gate_ok()

    def test_a_proof_stem_with_no_finding_file_does_not_record_a_newer_finding(self):
        self.lane_with_component_note('proof: ["2099-01-01-x"]\n')
        self.assert_blocked_by_settled()

    def test_component_pages_are_built_before_the_settled_read(self):
        self.lane_with_component_note()
        (self.agent_evals / "settled" / "skill-code").unlink()
        write(self.agent_evals, "unbuilt/skill-code", AVOID_SETTLED)
        self.assert_blocked_by_settled()

    def test_a_failing_settled_read_fails_settled_as_not_checked(self):
        self.lane_with_component_note()
        failing_read = ("import sys\n"
                        "if len(sys.argv) > 1:\n"
                        "    sys.exit('components/skill/code.md: no Settled section')\n")
        write(self.agent_evals, "bin/build_findings.py", failing_read)
        self.assertIn("not checked:", self.assert_blocked_by_settled())

    def test_a_keep_newer_than_the_avoid_lands_with_no_ruling(self):
        self.lane_with_component_note()
        newer_keep = AVOID_SETTLED.replace("An older keep. ([2026-11-01]", "A newer keep. ([2026-12-07]")
        write(self.agent_evals, "settled/skill-code", newer_keep)
        finished = self.run_gate_ok()
        self.assertIn("merge_gate: check settled: pass", finished.stdout)

    def test_a_component_with_no_settled_page_lands(self):
        self.lane_with_component_note()
        (self.agent_evals / "settled" / "skill-code").unlink()
        finished = self.run_gate_ok()
        self.assertIn("merge_gate: check settled: pass", finished.stdout)

    def test_a_missing_build_findings_script_fails_settled_as_not_checked(self):
        self.lane_with_component_note()
        (self.agent_evals / "bin" / "build_findings.py").unlink()
        self.assertIn("not checked:", self.assert_blocked_by_settled())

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


if __name__ == "__main__":
    unittest.main()
