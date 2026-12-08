import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

import fake_gh
import stubs
import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import plan_format
import queue_ticket_text

SCRIPT = pathlib.Path(os.environ.get("QUEUE_TICKET_SCRIPT") or toolkit_paths.TOOLS_DIR / "queue_ticket.py")
REPO = "acme/widgets"
ISSUE_ADVICE = "nothing written; fix the issue or check gh access, then rerun. Do not write the ticket by hand."
LOGIN_ADVICE = "nothing written; run `gh auth login`, then rerun. Do not write the ticket by hand."


def issue_body(criteria="- first\n- second\n", before="", after=""):
    """An issue body: text before the criteria, the section under `## Done when`, text after."""
    return f"{before}## Done when\n{criteria}\n{after}"


class IssueTicketTest(unittest.TestCase):
    def setUp(self):
        home_dir = tempfile.TemporaryDirectory()
        self.addCleanup(home_dir.cleanup)
        self.home = pathlib.Path(home_dir.name)
        self.plan_folder = self.home / "plans" / "area"
        self.target = self.plan_folder / "00-ticket.md"
        self.gh_folder = fake_gh.patch_path_issues(self)

    def add_issue(self, number, title, body, labels=(), comments=()):
        fake_gh.write_issue(self.gh_folder, fake_gh.issue_answer(number, title, body, labels, comments))

    def run_tool(self, *refs, target=None, repo=REPO, env_repo=None):
        env = {**os.environ, "HOME": str(self.home)}
        env.pop("GH_QUEUE_REPO", None)
        if env_repo:
            env["GH_QUEUE_REPO"] = env_repo
        command = [sys.executable, str(SCRIPT), str(target or self.target), *refs]
        if repo:
            command += ["--repo", repo]
        return subprocess.run(command, env=env, capture_output=True, text=True)

    def build(self, *refs):
        done = self.run_tool(*refs)
        self.assertEqual(done.returncode, 0, done.stderr)
        return self.target.read_text()

    def assert_stopped_and_nothing_written(self, done, expected_text):
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertTrue(done.stderr.startswith("queue_ticket: "), done.stderr)
        self.assertIn(expected_text, done.stderr)
        self.assertIn(ISSUE_ADVICE, done.stderr)
        self.assertFalse(self.plan_folder.exists())

    def test_the_criteria_read_back_equal_for_every_bullet_style(self):
        styles = {
            "plain": "- plain one\n- plain two\n",
            "wrapped": "- wrapped one\n  carries on\n- wrapped two\n",
            "nested": "- nested one\n  - detail\n- nested two\n",
            "checkbox": "- [ ] box one\n- [x] box two\n",
            "paragraph": "First paragraph\ncontinues here.\n\nSecond paragraph.\n",
        }
        for number, (name, criteria) in enumerate(styles.items(), 1):
            self.add_issue(number, name, issue_body(criteria))

        text = self.build(*(str(number) for number in range(1, len(styles) + 1)))

        read_back = [entry["text"] for entry in plan_format.ticket_criteria(text, "ticket")]
        self.assertEqual(read_back, ["plain one", "plain two", "wrapped one carries on", "wrapped two",
                                     "nested one detail", "nested two", "box one", "box two",
                                     "First paragraph continues here.", "Second paragraph."])
        self.assertNotIn("- [ ]", text)
        self.assertNotIn("- [x]", text)

    def test_each_issues_context_before_and_after_its_criteria_is_in_the_ticket_under_its_title(self):
        self.add_issue(1, "Item zeta", issue_body(before="## Context\nBefore one.\n\n", after="## Notes\nAfter one.\n"))
        self.add_issue(2, "Item alpha", issue_body(before="Before two.\n\n", after="## Later\nAfter two.\n"))

        text = self.build("1", "2")

        first, second = text.split("## Item alpha\n")
        self.assertIn("## Item zeta\n## Context\nBefore one.\n\n## Notes\nAfter one.", first)
        self.assertIn("Before two.\n\n## Later\nAfter two.", second)

    def test_an_issue_with_a_second_criteria_heading_or_a_comments_heading_stops(self):
        cases = {
            "second criteria heading": ("## Acceptance\n- extra\n", "second criteria heading"),
            "comments heading": ("## Comments\nnone\n", "comments heading"),
        }
        for name, (after, expected) in cases.items():
            with self.subTest(case=name):
                self.add_issue(7, "Bad", issue_body(after=after))

                done = self.run_tool("7")

                self.assert_stopped_and_nothing_written(done, expected)
                self.assertIn("acme/widgets#7:5: ", done.stderr)

    def test_an_existing_ticket_is_refused_and_left_byte_unchanged(self):
        self.add_issue(1, "Item one", issue_body())
        self.plan_folder.mkdir(parents=True)
        self.target.write_bytes(b"hand written \xe2\x80\x94 ticket\n")

        done = self.run_tool("1")

        self.assertEqual(done.returncode, 2)
        self.assertIn(f"queue_ticket: {self.target} already exists; keep it as the ticket, or move it away and "
                      "rerun\nnothing written.", done.stderr)
        self.assertEqual(self.target.read_bytes(), b"hand written \xe2\x80\x94 ticket\n")

    def test_a_dangling_symlink_at_the_ticket_path_is_refused_and_left_in_place(self):
        self.add_issue(1, "Item one", issue_body())
        self.plan_folder.mkdir(parents=True)
        missing_target = self.plan_folder / "nowhere.md"
        self.target.symlink_to(missing_target)

        done = self.run_tool("1")

        self.assertEqual(done.returncode, 2)
        self.assertIn("already exists", done.stderr)
        self.assertTrue(self.target.is_symlink())
        self.assertEqual(self.target.readlink(), missing_target)
        self.assertFalse(missing_target.exists())

    def test_an_unreadable_second_issue_stops_the_run_with_nothing_written_and_no_folder(self):
        self.add_issue(1, "Good", issue_body())
        self.add_issue(2, "Prose", issue_body("- bullet\nprose after\n"))
        self.add_issue(3, "   ", issue_body())
        fake_gh.write_issue(self.gh_folder, fake_gh.issue_answer(4, 5, issue_body()))
        cases = {
            "prose after bullets": ("2", REPO, "prose in the criteria section", "acme/widgets#2:3: "),
            "title empty": ("3", REPO, "has an empty title", "acme/widgets#3"),
            "title not text": ("4", REPO, "has no text in `title`", "acme/widgets#4"),
            "gh cannot read it": ("99", REPO, "Could not resolve to an Issue", "acme/widgets#99"),
            "bare number with no repo": ("2", None, "names no repo", "issue `1`"),
        }
        for name, (ref, repo, expected, named) in cases.items():
            with self.subTest(case=name):
                done = self.run_tool("1", ref, repo=repo)

                self.assert_stopped_and_nothing_written(done, expected)
                self.assertIn(named, done.stderr)

    def test_an_existing_ticket_is_refused_before_any_issue_is_read(self):
        self.plan_folder.mkdir(parents=True)
        self.target.write_text("kept\n")

        done = self.run_tool("999")

        self.assertEqual(done.returncode, 2)
        self.assertIn("already exists", done.stderr)
        self.assertNotIn("Could not resolve", done.stderr)

    def test_an_issue_with_a_bare_criteria_heading_stops(self):
        self.add_issue(1, "Bare", issue_body(criteria=""))

        done = self.run_tool("1")

        self.assert_stopped_and_nothing_written(done, "has no criteria")

    def test_a_title_with_a_line_break_reads_as_one_line_in_the_title_and_heading(self):
        self.add_issue(1, "Two\n  lines", issue_body())

        text = self.build("1")

        self.assertTrue(text.startswith("# Two lines\n"), text)
        self.assertIn("\n## Two lines\n", text)

    def test_check_sources_names_an_issue_ticket_with_no_source_line(self):
        item = queue_ticket_text.QueueItem("https://github.com/acme/widgets/issues/7", "Solo", "", ("first",))

        with self.assertRaises(plan_format.PlanFormatError) as raised:
            queue_ticket_text.check_sources(self.target, "# Solo\n\n## Done when\n- first\n", [item])

        self.assertIn("missing source https://github.com/acme/widgets/issues/7", str(raised.exception))

    def test_an_issue_whose_body_holds_another_source_line_stops_and_names_it(self):
        extra = "https://github.com/acme/widgets/issues/9 labels: hitl"
        self.add_issue(1, "Item", issue_body(before=f"Source: {extra}\n\n"))

        done = self.run_tool("1")

        self.assert_stopped_and_nothing_written(done, f"extra source {extra}")

    def test_a_ticket_built_through_a_symlinked_folder_prints_the_resolved_path(self):
        self.add_issue(1, "Solo", issue_body())
        real_folder = self.home / "real"
        real_folder.mkdir()
        (self.home / "link").symlink_to(real_folder)
        target = self.home / "link" / "00-ticket.md"

        done = self.run_tool("1", target=target)

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.count("\n"), 1, done.stdout)
        self.assertEqual(json.loads(done.stdout)["ticket"], str((real_folder / "00-ticket.md").resolve()))

    def test_a_criterion_that_does_not_read_back_equal_stops(self):
        self.add_issue(1, "Tricky", issue_body("- [ ] [x] foo\n"))

        done = self.run_tool("1")

        self.assert_stopped_and_nothing_written(done, "reads back as `foo`")

    def test_indented_text_before_the_first_top_level_criterion_stops(self):
        cases = {
            "indented bullet": "  - lost\n- kept\n",
            "lead text": "  lead text must hold\n- kept\n",
        }
        for name, criteria in cases.items():
            with self.subTest(case=name):
                self.add_issue(1, "Lead", issue_body(criteria))

                done = self.run_tool("1")

                self.assert_stopped_and_nothing_written(done, "before the first top-level criterion")

    def test_an_issue_whose_title_is_a_reserved_heading_stops_and_writes_nothing(self):
        cases = [
            ("Comments", "a context note\n\n"),
            ("Comments", "## Context\nctx\n\n"),
            ("Comments", ""),
            ("Done when", "## Context\nctx\n\n"),
            ("Requirements", "## Context\nctx\n\n"),
            ("Requirements for lanes", ""),
            ("Acceptance", "- stray bullet\n\n"),
        ]
        for title, before in cases:
            with self.subTest(title=title, before=before):
                self.add_issue(1, title, issue_body(before=before))

                done = self.run_tool("1")

                self.assert_stopped_and_nothing_written(done, "rename the item")

    def test_an_issue_given_twice_in_any_spelling_stops_and_writes_nothing(self):
        self.add_issue(7, "Item", issue_body())
        for second in ("7", "acme/widgets#7", "https://github.com/acme/widgets/issues/7"):
            with self.subTest(second=second):
                done = self.run_tool("7", second)

                self.assert_stopped_and_nothing_written(done, "`acme/widgets#7` is given twice")

    def test_a_bare_and_an_inline_done_when_line_each_read_back_as_criteria(self):
        cases = {
            "bare": ("Some context.\n\nDone when:\n- first\n- second\n", ["first", "second"]),
            "inline": ("Some context.\n\n**Done when:** it ships\n- tests pass\n", ["it ships", "tests pass"]),
        }
        for name, (body, expected) in cases.items():
            with self.subTest(case=name):
                self.add_issue(1, "Lifted", body)
                target = self.plan_folder / name / "00-ticket.md"

                done = self.run_tool("1", target=target)

                self.assertEqual(done.returncode, 0, done.stderr)
                text = target.read_text()
                read_back = [entry["text"] for entry in plan_format.ticket_criteria(text, "ticket")]
                self.assertEqual(read_back, expected)
                self.assertIn("## Lifted\nSome context.\n", text)

    def test_a_done_when_followed_by_numbered_star_or_blank_separated_items_keeps_every_item(self):
        cases = {
            "numbered": "Done when:\n1. a\n2. b\n",
            "star": "Done when:\n* a\n* b\n",
            "blank": "Done when: a\n\n- b\n",
            "blank between bullets": "Done when:\n- a\n\n- b\n",
            "blank between numbered": "Done when:\n1. a\n\n2. b\n",
        }
        for name, list_text in cases.items():
            with self.subTest(case=name):
                self.add_issue(1, "Lifted", f"Some context.\n\n{list_text}")
                target = self.plan_folder / name / "00-ticket.md"

                done = self.run_tool("1", target=target)

                self.assertEqual(done.returncode, 0, done.stderr)
                text = target.read_text()
                read_back = [entry["text"] for entry in plan_format.ticket_criteria(text, "ticket")]
                self.assertEqual(read_back, ["a", "b"])
                context = text.split("## Done when")[0]
                self.assertNotIn("- b", context)
                self.assertNotIn("2. b", context)
                self.assertNotIn("* b", context)

    def test_prose_after_a_lifted_done_when_block_reads_back_as_context_not_a_criterion(self):
        self.add_issue(1, "Lifted", "Some context.\n\nDone when:\n- first\n- second\n\nDeletes: nothing.\n")

        text = self.build("1")

        read_back = [entry["text"] for entry in plan_format.ticket_criteria(text, "ticket")]
        self.assertEqual(read_back, ["first", "second"])
        self.assertIn("## Lifted\nSome context.\n", text)
        self.assertIn("Deletes: nothing.", text.split("## Done when")[0])

    def test_a_gh_sign_in_failure_gets_the_login_advice(self):
        login_message = "To get started with GitHub CLI, please run:  gh auth login"
        stubs.write_stub(self.gh_folder / "gh", f"echo '{login_message}' >&2\nexit 1")

        done = self.run_tool("1")

        self.assertEqual(done.returncode, 2)
        self.assertIn(LOGIN_ADVICE, done.stderr)
        self.assertNotIn(ISSUE_ADVICE, done.stderr)
        self.assertFalse(self.plan_folder.exists())

    def test_the_repo_environment_variable_names_the_repo_of_a_bare_number_and_repo_flag_wins(self):
        self.add_issue(1, "Item", issue_body())
        env_only = self.run_tool("1", repo=None, env_repo="acme/widgets")
        self.assertEqual(env_only.returncode, 0, env_only.stderr)
        self.assertIn("Source: https://github.com/acme/widgets/issues/1\n", self.target.read_text())

        flag_wins = self.run_tool("1", target=self.plan_folder / "flag" / "00-ticket.md", repo="acme/widgets",
                                  env_repo="other/repo")
        self.assertEqual(flag_wins.returncode, 0, flag_wins.stderr)
        flag_ticket = (self.plan_folder / "flag" / "00-ticket.md").read_text()
        self.assertIn("Source: https://github.com/acme/widgets/issues/1\n", flag_ticket)
        self.assertNotIn("other/repo", flag_ticket)

    def test_a_ref_that_is_not_an_issue_stops_and_writes_nothing(self):
        self.add_issue(1, "Item", issue_body())

        done = self.run_tool("1", "some-slug")

        self.assert_stopped_and_nothing_written(done, "`some-slug` is not a GitHub issue")
        self.assertIn("`owner/name#n`", done.stderr)

    def test_an_issue_with_no_criteria_writes_no_list_and_the_owner_is_plan(self):
        self.add_issue(7, "Chore", "Just context.\n")

        done = self.run_tool("7")

        self.assertEqual(done.returncode, 0, done.stderr)
        text = self.target.read_text()
        self.assertNotIn("## Done when", text)
        self.assertIn("\nSource: https://github.com/acme/widgets/issues/7\n", text)
        self.assertEqual(json.loads(done.stdout)["owner"], "plan")
        self.assertEqual(plan_format.criteria_owner(self.target)["owner"], "plan")

    def test_refs_alone_write_the_ticket_in_the_branchs_plan_folder_and_name_the_drafting_step(self):
        self.add_issue(7, "Chore", "Just context.\n")
        repo = self.home / "repo"
        env = {**os.environ, "HOME": str(self.home)}
        subprocess.run(["git", "init", "-q", "-b", "fix/thing", str(repo)], env=env, check=True)
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q",
                        "--allow-empty", "-m", "init"], cwd=repo, env=env, check=True)

        done = subprocess.run([sys.executable, str(SCRIPT), "7", "--repo", REPO], cwd=repo, env=env,
                              capture_output=True, text=True)

        self.assertEqual(done.returncode, 0, done.stderr)
        resolver = toolkit_paths.TOOLS_DIR / "resolve-task-dir.sh"
        resolved = subprocess.run(["bash", str(resolver), "--branch-home"], cwd=repo, env=env, check=True,
                                  capture_output=True, text=True)
        folder = pathlib.Path(resolved.stdout.strip())
        self.assertTrue((folder / "00-ticket.md").is_file())
        self.assertIn("spec-criteria", done.stderr)
        self.assertIn(str(folder / "acceptance-criteria.md"), done.stderr)

    def test_labels_are_written_sorted_and_complete_and_hitl_makes_the_owner_the_user(self):
        cases = {
            "hitl": (("method", "hitl", "convergent", "in-progress"), "convergent, hitl, in-progress, method", "user"),
            "session": (("chore", "auto"), "auto, chore", "session"),
        }
        for name, (labels, written, owner) in cases.items():
            with self.subTest(case=name):
                self.add_issue(1, "Labelled", issue_body(), labels=labels)
                target = self.plan_folder / name / "00-ticket.md"

                done = self.run_tool("1", target=target)

                self.assertEqual(done.returncode, 0, done.stderr)
                source = f"Source: https://github.com/acme/widgets/issues/1 labels: {written}\n"
                self.assertIn(source, target.read_text())
                self.assertEqual(plan_format.criteria_owner(target)["owner"], owner)

    def test_an_issues_comments_are_written_under_the_comments_section(self):
        comments = (("pat", "2026-12-01T10:00:00Z", "Looks good."), ("sam", "2026-12-02T11:30:00Z", "Ship it."))
        self.add_issue(1, "Commented", issue_body(), comments=comments)

        text = self.build("1")

        self.assertIn("## Comments\n\n### pat \N{EM DASH} 2026-12-01T10:00:00Z\nLooks good.\n\n"
                      "### sam \N{EM DASH} 2026-12-02T11:30:00Z\nShip it.\n", text)
        self.assertEqual(len(plan_format.ticket_comments(text)), 2)

    def test_headings_inside_a_comment_stay_inside_that_comment(self):
        body = "# Big\nintro\n## Mid\n### Small\nend"
        comments = (("pat", "2026-12-01T10:00:00Z", body), ("sam", "2026-12-02T11:30:00Z", "Ship it."))
        self.add_issue(1, "Headed", issue_body(), comments=comments)

        text = self.build("1")

        read_back = plan_format.ticket_comments(text)
        self.assertEqual(len(read_back), 2)
        self.assertIn("#### Mid", read_back[0]["text"])
        self.assertTrue(read_back[1]["text"].endswith("Ship it."))


class QueueItemContextTest(unittest.TestCase):
    ITEM_PATH = pathlib.Path("acme/widgets#1")

    def assert_item_stops(self, after, expected_text):
        item_text = issue_body(before="## Context\n\nWhy.\n\n", after="\n" + after)

        with self.assertRaises(plan_format.PlanFormatError) as raised:
            queue_ticket_text.item_context(self.ITEM_PATH, item_text)

        self.assertIn(expected_text, str(raised.exception))

    def test_a_lower_level_criteria_heading_in_the_context_is_a_second_criteria_heading(self):
        self.assert_item_stops("## Notes\n\n### Acceptance\n- extra\n", "second criteria heading")

    def test_prose_under_a_later_criteria_heading_stops_the_item(self):
        self.assert_item_stops("## Acceptance\nstray prose\n", "prose in the criteria section is not a list item")


if __name__ == "__main__":
    unittest.main()
