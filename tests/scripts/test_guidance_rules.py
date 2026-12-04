"""Checks that each prose rule a toolkit fix added is still in the guidance file the affected agents load."""
import json
import sys
import unittest

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import script_utils


def guidance_text(relative_path):
    return " ".join((toolkit_paths.CLAUDE_DIR / relative_path).read_text().split())


def opencode_agent_text(name):
    return " ".join((toolkit_paths.OPENCODE_AGENTS_DIR / f"{name}.md").read_text().split())


def repo_doc_text(relative_path):
    return " ".join((toolkit_paths.REPO_ROOT / "docs" / relative_path).read_text().split())


class GuidanceRulesTest(unittest.TestCase):
    def test_the_main_session_and_the_coder_loop_over_arrays_in_a_form_zsh_and_bash_both_split(self):
        for relative_path in ("orchestration.md", "skills/coder-core/SKILL.md"):
            with self.subTest(path=relative_path):
                text = guidance_text(relative_path)
                self.assertIn("zsh", text)
                self.assertIn('files=(a b); for f in "${files[@]}"', text)

    def test_a_child_session_in_list_agents_is_not_taken_for_a_rival_worker(self):
        text = guidance_text("orchestration.md")
        self.assertIn("A ListAgents peer named `child of <name>` is a headless step of that session's run, not a "
                      "rival worker", text)

    def test_the_code_fork_acts_on_feedback_the_user_already_gave_on_a_stop(self):
        text = guidance_text("agents/code-fork.md")
        self.assertIn("When the user already gave feedback on the run's last stop in this conversation, apply it and "
                      "never raise that stop again.", text)

    def test_code_stops_end_as_statements_asks_are_decided_and_main_relays_with_no_tool_call(self):
        text = guidance_text("skills/code/SKILL.md")
        self.assertIn("A stop states what stopped and what the user does next; it never ends on a question.", text)
        self.assertIn("Decide each listed ask yourself; never stop on one.", text)
        self.assertIn("phase_asks.py rule", text)
        self.assertNotIn("log-review-finding kind=finding", text)
        self.assertIn("When two paths are both defensible, take the one closer to the plan and name it in the report.",
                      text)
        self.assertNotIn("or when two paths are both defensible", text)
        self.assertIn("say the fork's stop word for word and make no other tool call, or run the `To go on:` line it "
                      "gives", text)
        self.assertNotIn("confirm here", text)
        self.assertNotIn("present it as a STOP", text)
        self.assertIn("Before a step that cannot be undone or that leaves this machine, STOP: name the step and say "
                      "that `/code resume` runs it.", text)
        self.assertNotIn("Ask only before", text)

    def test_a_code_resume_finds_its_plan_and_an_unresolved_task_writes_no_stop_file(self):
        text = guidance_text("skills/code/SKILL.md")
        self.assertIn("`To go on: /code resume <plan path> <your feedback>`, with the plan's absolute path", text)
        self.assertIn("an absolute path right after it names the plan, and that plan's git repo is the repo root", text)
        self.assertIn("run the stop's `To go on:` line with their reply", text)
        self.assertEqual(text.count("no run started, so write no stop file"), 2)
        self.assertNotIn("Exit 4 → STOP", text)

    def test_the_main_session_is_told_to_send_simple_commands_after_enter_worktree(self):
        text = guidance_text("orchestration.md")
        self.assertIn("After `EnterWorktree`, Claude Code's own worktree guard refuses", text)
        self.assertIn("one simple command per call with literal paths", text)

    def test_the_test_intent_reviewer_names_no_shape_list_it_never_gives(self):
        text = guidance_text("agents/test-intent-reviewer.md")
        self.assertNotIn("one of the six", text)
        self.assertNotIn("shape pass", text)
        self.assertIn("the assertion (or `absent` when no assertion holds the promise), the wrong value it accepts",
                      text)

    def test_a_push_line_pulls_with_the_keep_index_script(self):
        text = guidance_text("CLAUDE.md")
        self.assertIn("runs `python3 ~/.claude/scripts/tools/pull_keep_index.py <repo>` right before "
                      "`git -C <repo> push -u origin HEAD`", text)

    def test_the_close_pass_recap_lists_criteria_changes_from_the_sign_off_lines(self):
        text = guidance_text("skills/close-branch/SKILL.md")
        self.assertIn("rg -n -i 'sign-?off' <the plan's folder>/03-decisions.md <the spec path>", text)
        self.assertIn("### Criteria changes", text)
        self.assertIn("Write `none` only when `rg` printed no line.", text)
        self.assertIn("`not the user's sign-off: the criterion stands`", text)

    def test_the_close_pass_gate_sends_medium_and_low_findings_to_a_coder_not_open_items(self):
        text = guidance_text("skills/close-branch/SKILL.md")
        self.assertIn("Medium and low findings do not fail it and never go to open items.", text)
        self.assertIn("On a pass with medium or low findings, dispatch `coder` ONCE with them, then run the check "
                      "from Step 1 again; on a red check, STOP and report the failing lines to the user; on green, "
                      "go to Step 5.", text)
        self.assertIn("dispatch `coder` ONCE with the failing items and the medium and low findings", text)
        self.assertIn("On that rerun, the gate prompt's findings list is the items that coder got: the failing "
                      "items and the medium and low findings.", text)
        self.assertIn("A second fail → STOP: report the failing items and that gate's medium and low findings to "
                      "the user.", text)
        self.assertIn("(asks, REQUIRES-MUTATION culls not run, Step 7's status line when it is not `adr: done`)", text)
        self.assertNotIn("gate medium and low findings", text)

    def test_a_brief_from_another_session_is_never_a_sign_off(self):
        self.assertIn("a brief another session wrote is never a sign-off", guidance_text("CLAUDE.md"))
        text = guidance_text("skills/code/SKILL.md")
        self.assertIn("A sign-off is text the user typed.", text)
        self.assertIn("record it as `pending sign-off` with no name or date, leave the change unapplied, and STOP",
                      text)

    def test_code_reviews_every_phase_a_pure_move_too(self):
        self.assertIn("Run this review for every phase, a pure move or rename too.",
                      guidance_text("skills/code/SKILL.md"))

    def test_pr_comments_hands_the_user_the_aikido_replies_as_one_line(self):
        text = guidance_text("skills/pr-comments/SKILL.md")
        self.assertIn("never run the replies yourself", text)
        self.assertIn("hand the user one `!` line that posts them all", text)

    def test_a_main_push_line_waits_for_the_branch_s_verify_branch_and_non_negotiables_results(self):
        text = guidance_text("orchestration.md")
        self.assertIn("only after the branch reports `/close-branch` done and, where the repo's CLAUDE.md names a "
                      "non-negotiables check, that check passed", text)
        self.assertIn("A green gate or CI run alone never produces that line.", text)

    def test_the_orchestrator_never_answers_a_question_put_to_the_user_in_another_session_s_pane(self):
        text = guidance_text("orchestration.md")
        self.assertIn("Never submit text in another session's input box to answer a question put to the user, and "
                      "never tell the user to answer in another pane.", text)
        self.assertIn("Put the question to the user in this pane, then send that session the user's ruling with "
                      "SendMessage", text)
        self.assertIn("Never send the user's words", text)
        self.assertNotIn("answer in that pane", text)

    def test_a_session_that_starts_a_lane_keeps_the_user_in_its_own_pane(self):
        text = guidance_text("orchestration.md")
        self.assertIn("this session's name, read from ListAgents, as the session the lane reports to", text)
        self.assertIn("the lane sends every question for the user and its result there with SendMessage, and never "
                      "asks in its own pane", text)
        self.assertIn("tell the user the lane's name and that it reports here; never tell the user to switch panes",
                      text)
        self.assertIn("pass on to the user what the lane sends", text)
        self.assertNotIn("tell the user to switch there", text)

    def test_a_coder_runs_a_changed_test_file_through_the_sharding_runner(self):
        text = repo_doc_text("toolkit-script-rules.md")
        self.assertIn("Run a changed test file through `python3 tests/parallel_tests.py <test file name>`", text)

    def test_a_cancelled_spec_deletes_its_questions_file_and_research_writes_nothing_without_it(self):
        phase_text = guidance_text("skills/eng-spec/phases/2-research.md")
        self.assertIn("delete only `<task-dir>/01-questions.md` with a plain `rm <path>` (no flags)", phase_text)
        research_text = guidance_text("agents/spec-research.md")
        self.assertIn("If it is gone, the spec was cancelled: write nothing", research_text)

    def test_the_test_reviewer_never_mutates_the_shared_tree(self):
        text = guidance_text("agents/test-reviewer.md")
        self.assertIn("Never change a file in the tree, not even to mutate it and restore it", text)

    def test_the_test_reviewer_s_cull_step_points_at_the_test_intent_reviewer_s_cull_paragraph(self):
        text = guidance_text("agents/test-reviewer.md")
        step_five = text.split("**Step 5: Cull check", 1)[1].split("## Output Format", 1)[0]
        self.assertIn("test-intent-reviewer.md", step_five)
        self.assertNotIn("Deleting pre-existing tests", text)

    def test_the_code_skill_carries_the_phase_scoped_plan_read_its_step_two_names(self):
        text = guidance_text("skills/code/SKILL.md")
        reading_section = text.split("## Reading a plan", 1)[1].split("## Task", 1)[0]
        self.assertIn("Read it phase-scoped per `## Reading a plan` below.", text)
        self.assertIn("**THREE contiguous ranges, not ten sections**", reading_section)
        self.assertIn("**Whole-plan consumers exempt**", reading_section)
        self.assertFalse((toolkit_paths.CLAUDE_DIR / "skills/_shared/plan-reading.md").exists())

    def test_test_audit_carries_its_finding_log_lane_and_scope(self):
        text = guidance_text("skills/test-audit/SKILL.md")
        self.assertIn("gate=test-intent-reviewer lane=test-audit", text)
        self.assertIn("lane=test-audit scope=branch-exit", text)

    def test_test_audit_logs_a_run_row_even_when_it_finds_nothing(self):
        text = guidance_text("skills/test-audit/SKILL.md")
        self.assertIn("Zero-finding audits still log `kind=run`", text)

    def test_both_spec_criteria_copies_read_code_vocabulary_before_a_criterion_that_names_code(self):
        copies = {
            "claude": guidance_text("agents/spec-criteria.md"),
            "opencode": opencode_agent_text("spec-criteria"),
        }
        for name, text in copies.items():
            with self.subTest(copy=name):
                self.assertIn("before you write a criterion that names code", text)
                self.assertIn("code-vocabulary.md", text)

    def test_spec_criteria_numbers_ids_flat_and_runs_plan_check_before_it_returns(self):
        text = guidance_text("agents/spec-criteria.md")
        raw_text = (toolkit_paths.CLAUDE_DIR / "agents/spec-criteria.md").read_text()
        tools_line = next(line for line in raw_text.splitlines() if line.startswith("tools:"))
        self.assertIn("Bash", [tool.strip() for tool in tools_line.removeprefix("tools:").split(",")])
        self.assertIn("never a lettered sub-id such as `AC1a`", text)
        self.assertIn("plan_check.py check", text)
        self.assertIn("return those rows unedited", text)
        self.assertIn("Never edit `spec.md`", text)

    def test_eng_spec_runs_the_final_plan_check_before_it_reports_the_plan_saved(self):
        text = guidance_text("skills/eng-spec/phases/7-handoff.md")
        self.assertIn("plan_check.py check --final ", text)
        self.assertIn("Exit 1 is an unresolved planning gate", text)

    def test_close_branch_lists_companion_branches_that_have_no_pr(self):
        text = guidance_text("skills/close-branch/SKILL.md")
        self.assertIn("Companion branches: for each other repo", text)
        self.assertIn("gh pr list --repo <owner/name> --head <branch> --state all", text)
        self.assertIn("### Companion branches", text)
        self.assertIn("git ls-remote --heads <remote-url> <branch>", text)
        self.assertIn("— not pushed", text)

    def test_sign_offs_stay_in_the_decision_log_and_out_of_code(self):
        text = guidance_text("CLAUDE.md")
        self.assertIn("Record each sign-off with who and when, only in the plan's decision log", text)
        self.assertIn("never in code, comments, fixtures or commit messages", text)

        coder_text = guidance_text("skills/coder-core/SKILL.md")
        self.assertIn("the user's name, and sign-offs (who and when) are banned", coder_text)

    def test_frontend_style_calls_a_braceless_block_a_lint_error_only_where_eslint_enables_curly(self):
        text = guidance_text("rules/frontend-style.md")
        self.assertIn("eslint config enables `curly`", text)
        self.assertNotIn("will break CI", text)

    def test_review_and_fix_run_in_the_code_fork_and_hand_back_through_the_relay(self):
        for skill in ("review", "fix"):
            text = guidance_text(f"skills/{skill}/SKILL.md")
            self.assertIn("context: fork agent: code-fork model: sonnet", text)
            self.assertIn("python3 ~/.claude/scripts/code/code_relay.py", text)
            self.assertIn("launch --detach", text)
        shared_text = " ".join(guidance_text("skills/_shared/review-fork-run.md").split())
        self.assertIn("<run folder>/review-stop.md", shared_text)
        self.assertIn("`To go on: /<skill> resume <your feedback>`", shared_text)
        self.assertIn("Never call AskUserQuestion.", shared_text)

    def test_no_fork_skill_description_names_the_conversation_as_an_input_source(self):
        fork_skills = []
        for skill_file in sorted((toolkit_paths.CLAUDE_DIR / "skills").glob("*/SKILL.md")):
            text = skill_file.read_text()
            if script_utils.frontmatter_value(text, "context") != "fork":
                continue
            description = script_utils.frontmatter_value(text, "description")
            fork_skills.append(skill_file.parent.name)
            with self.subTest(skill=skill_file.parent.name):
                self.assertNotIn("conversation", description.lower())
        self.assertIn("fix", fork_skills)

    def test_branch_end_skills_run_adr_after_the_pr_and_end_with_status_on_the_plan_folder(self):
        text = guidance_text("skills/close-branch/SKILL.md")
        self.assertIn("adr_flow.py status <plan folder>", text)
        self.assertIn("Once the PR exists", text)
        self.assertNotIn("After the PR exists, `/adr`", text)
        self.assertIn("## Step 7: ADR after the PR", text)

    def test_fix_with_no_findings_no_handoff_and_no_resume_stops_at_once_and_starts_no_loop(self):
        text = guidance_text("skills/fix/SKILL.md")
        self.assertIn("With no findings in args, no handoff and no `resume`:", text)
        self.assertIn("end the run at once", text)
        self.assertIn("start no loop", text)
        self.assertIn("/cc", text)
        self.assertIn("Pass the findings, or the `/review` handoff block, in the args.", text)

    def test_a_code_fork_is_cancelled_with_a_stop_message_and_stops_every_agent_it_dispatched(self):
        skill_text = guidance_text("skills/code/SKILL.md")
        self.assertIn("To cancel a running /code fork, SendMessage it `stop` and wait for its stop; TaskStop the fork "
                      "only after that stop names every agent it dispatched as stopped.", skill_text)
        self.assertIn("If still up, run `python3 ~/.claude/scripts/code/fork_children.py <code-fork id>` and TaskStop "
                      "each agent id named (a launch with no id: rerun once it names one), then the code-fork.",
                      skill_text)
        fork_text = guidance_text("agents/code-fork.md")
        self.assertIn("When a message the user or the outside session sent says stop or cancel, TaskStop every agent "
                      "you dispatched that still runs, then end the run with a stop that names each agent id and "
                      "says it is stopped.", " ".join(fork_text.split()))

    def test_a_queue_item_done_clause_criterion_changes_on_the_orchestrator_s_recorded_ruling(self):
        text = guidance_text("skills/code/SKILL.md")
        self.assertIn("covers ticket ACs and eng-spec criteria", text)
        self.assertIn("a criterion that restates the item's done-clause changes on the orchestrator's ruling when the "
                      "queue item or the brief records it", text)
        self.assertIn("logs it under `## Plan Deviations` with who and the date, and the run goes on", text)

    def test_a_coder_writes_one_off_scripts_in_the_scratchpad(self):
        text = guidance_text("skills/coder-core/SKILL.md")
        self.assertIn("Write a script in your scratchpad directory, never in the repo tree, and run it.", text)
        self.assertNotIn("scratch/scripts/", text)

    def test_code_stops_at_every_phase_end_and_names_the_commit_subject(self):
        text = guidance_text("skills/code/SKILL.md")
        self.assertIn("6. `(risk: low)` with all machine gates green → STOP, block B.", text)
        self.assertIn("The run never commits and never starts the next phase by itself.", text)

        block_text = guidance_text("skills/code/phase-end-block.md")
        for banned in ("! git commit", "AUTO-ADVANCE", "a commit, a write and a confirmation are all reversible"):
            self.assertNotIn(banned, text)
            self.assertNotIn(banned, block_text)
        self.assertIn("2. Stage what you've read, then commit it. `Commit subject: <subject>`.", block_text)
        self.assertIn("All phases complete. Next: read the queue, stage what you've read, then commit it. "
                      "`Commit subject: <subject>`.", block_text)

    def test_the_plan_impact_criteria_rule_has_one_owner_per_side(self):
        coder_text = guidance_text("skills/coder-core/SKILL.md")
        self.assertIn("Write the finding's `acceptance_criteria:` line as PLAN-IMPACT findings below says", coder_text)
        self.assertIn("Then build to the code: the plan follows it.", coder_text)
        self.assertNotIn("the code wins", coder_text)

        reviewer_text = guidance_text("agents/code-reviewer.md")
        preamble = reviewer_text.split("## Review Process", 1)[0]
        self.assertEqual(preamble.count("reviewer-calibration.md"), 1)
        self.assertNotIn("`blocker` only when shipping", reviewer_text)
        self.assertNotIn("**Disposition**", preamble)
        self.assertIn("Verify the Premise Before Flagging", preamble)
        ask_section = reviewer_text.split("### Ask", 1)[1].split("### Plan impact", 1)[0]
        plan_impact_section = reviewer_text.split("### Plan impact", 1)[1].split("### Nit", 1)[0]
        self.assertNotIn("PLAN-IMPACT:", ask_section)
        self.assertIn("PLAN-IMPACT:", plan_impact_section)

        calibration_text = guidance_text("skills/_shared/reviewer-calibration.md")
        self.assertIn("acceptance_criteria: none", calibration_text)
        self.assertIn("`code-reviewer`", calibration_text.split("## Calibration Anchor", 1)[0])
        self.assertIn("optional `kind: reword|cut|narrow` line", calibration_text)

        opencode_text = opencode_agent_text("code-reviewer")
        opencode_ask = opencode_text.split("### Ask", 1)[1].split("### Plan impact", 1)[0]
        opencode_plan_impact = opencode_text.split("### Plan impact", 1)[1].split("### Nit", 1)[0]
        self.assertNotIn("PLAN-IMPACT:", opencode_ask)
        self.assertIn("`PLAN-IMPACT:`", opencode_plan_impact)

    def test_code_reviewer_never_reads_or_works_around_credential_files(self):
        reviewer_text = guidance_text("agents/code-reviewer.md")
        preamble = reviewer_text.split("## Review Process", 1)[0]
        self.assertIn("Never read, grep, or print credential files (`.npmrc`, `.env`, `.pypirc`, `.netrc`", preamble)
        self.assertIn("When a hook blocks a credential read, stop and report the block without working around it.",
                      preamble)

        deny = set(json.loads((toolkit_paths.CLAUDE_DIR / "settings.json").read_text())["permissions"]["deny"])
        for rule in ("Read(**/.npmrc)", "Read(~/.npmrc)", "Read(**/.env)", "Grep(**/.npmrc)", "Grep(**/.env)"):
            self.assertIn(rule, deny)
        self.assertNotIn("Read(**/.env.*)", deny)


if __name__ == "__main__":
    unittest.main()
