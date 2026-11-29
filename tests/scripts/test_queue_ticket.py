import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import plan_format
import queue_ticket_text

SCRIPT = pathlib.Path(os.environ.get("QUEUE_TICKET_SCRIPT") or toolkit_paths.TOOLS_DIR / "queue_ticket.py")
PLAN_CHECK = toolkit_paths.CODE_DIR / "plan_check.py"

SESSION_AUTHOR = "claude-opus-5-5/main"
HUMAN_AUTHOR = "human:brandon"


def queue_item(title, criteria="- first\n- second\n", author=SESSION_AUTHOR, before="", after=""):
    """A queue item: frontmatter, text before the criteria section, the section under `## Done when`, text after."""
    return (f'---\ntype: "QueueItem"\ntitle: {json.dumps(title)}\n'
            f'generated: {json.dumps({"by": author, "at": "2026-11-24"})}\n---\n\n'
            f"{before}## Done when\n{criteria}\n{after}")


class QueueTicketTest(unittest.TestCase):
    def setUp(self):
        home_dir = tempfile.TemporaryDirectory()
        self.addCleanup(home_dir.cleanup)
        self.home = pathlib.Path(home_dir.name)
        self.queue = self.home / "agent-evals" / "queue"
        self.queue.mkdir(parents=True)
        self.plan_folder = self.home / "plans" / "area"
        self.target = self.plan_folder / "00-ticket.md"

    def add_item(self, slug, text):
        (self.queue / f"{slug}.md").write_text(text)

    def run_tool(self, *slugs, target=None):
        env = {**os.environ, "HOME": str(self.home)}
        return subprocess.run([sys.executable, str(SCRIPT), str(target or self.target), *slugs], env=env,
                              capture_output=True, text=True)

    def owner_of_written_ticket(self, folder):
        env = {**os.environ, "HOME": str(self.home)}
        (folder / "spec.md").write_text("# Plan\n")
        done = subprocess.run([sys.executable, str(PLAN_CHECK), "owner", str(folder)], env=env,
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def build(self, *slugs):
        done = self.run_tool(*slugs)
        self.assertEqual(done.returncode, 0, done.stderr)
        return self.target.read_text()

    def assert_stopped_and_nothing_written(self, done, expected_text):
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertTrue(done.stderr.startswith("queue_ticket: "), done.stderr)
        self.assertIn(expected_text, done.stderr)
        self.assertIn("nothing written; fix the item or update ~/agent-evals, then rerun. "
                      "Do not write the ticket by hand.", done.stderr)
        self.assertFalse(self.plan_folder.exists())

    def test_a_ticket_built_from_several_session_items_reads_session(self):
        self.add_item("zeta", queue_item("Zeta item"))
        self.add_item("alpha", queue_item("Alpha item", "- third\n"))

        done = self.run_tool("zeta", "alpha")

        self.assertEqual(done.returncode, 0, done.stderr)
        text = self.target.read_text()
        self.assertEqual(text, "# Zeta item; Alpha item\n\n"
                               "Source: ~/agent-evals/queue/zeta.md\nSource: ~/agent-evals/queue/alpha.md\n\n"
                               "## Zeta item\n\n## Alpha item\n\n"
                               "## Done when\n- first\n- second\n- third\n\n## Comments\n\nnone\n")
        self.assertEqual(done.stdout.count("\n"), 1, done.stdout)
        written_owner = json.loads(done.stdout)
        self.assertEqual(written_owner["owner"], "session")
        self.assertEqual(written_owner["ticket"], str(self.target.resolve()))
        self.assertEqual(self.owner_of_written_ticket(self.plan_folder)["owner"], "session")

    def test_a_ticket_built_from_one_item_carries_its_single_source_line_and_the_authors_owner(self):
        for author, owner in ((SESSION_AUTHOR, "session"), (HUMAN_AUTHOR, "user")):
            with self.subTest(author=author):
                self.add_item("solo", queue_item("Solo", author=author))
                target = self.plan_folder / owner / "00-ticket.md"

                done = self.run_tool("solo", target=target)

                self.assertEqual(done.returncode, 0, done.stderr)
                written = target.read_text()
                self.assertEqual(written.count("Source: "), 1)
                self.assertIn("\n\nSource: ~/agent-evals/queue/solo.md\n\n", written)
                self.assertEqual(json.loads(done.stdout)["owner"], owner)
                self.assertEqual(self.owner_of_written_ticket(target.parent)["owner"], owner)

    def test_a_human_item_keeps_the_ticket_user_whether_it_is_first_or_last(self):
        self.add_item("human", queue_item("Human", author=HUMAN_AUTHOR))
        self.add_item("session-a", queue_item("Session a"))
        self.add_item("session-b", queue_item("Session b"))
        for slugs in (("human", "session-a", "session-b"), ("session-a", "session-b", "human")):
            with self.subTest(slugs=slugs):
                done = self.run_tool(*slugs, target=self.plan_folder / "-".join(slugs) / "00-ticket.md")

                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(json.loads(done.stdout)["owner"], "user")

    def test_the_criteria_read_back_equal_for_every_bullet_style(self):
        styles = {
            "plain": "- plain one\n- plain two\n",
            "wrapped": "- wrapped one\n  carries on\n- wrapped two\n",
            "nested": "- nested one\n  - detail\n- nested two\n",
            "checkbox": "- [ ] box one\n- [x] box two\n",
            "paragraph": "First paragraph\ncontinues here.\n\nSecond paragraph.\n",
        }
        for name, criteria in styles.items():
            self.add_item(name, queue_item(name, criteria))

        text = self.build(*styles)

        read_back = [entry["text"] for entry in plan_format.ticket_criteria(text, "ticket")]
        self.assertEqual(read_back, ["plain one", "plain two", "wrapped one carries on", "wrapped two",
                                     "nested one detail", "nested two", "box one", "box two",
                                     "First paragraph continues here.", "Second paragraph."])
        self.assertNotIn("- [ ]", text)
        self.assertNotIn("- [x]", text)

    def test_each_items_context_before_and_after_its_criteria_is_in_the_ticket_under_its_title(self):
        self.add_item("one", queue_item("Item zeta", before="## Context\nBefore one.\n\n",
                                        after="## Notes\nAfter one.\n"))
        self.add_item("two", queue_item("Item alpha", before="Before two.\n\n", after="## Later\nAfter two.\n"))

        text = self.build("one", "two")

        first, second = text.split("## Item alpha\n")
        self.assertIn("## Item zeta\n## Context\nBefore one.\n\n## Notes\nAfter one.", first)
        self.assertIn("Before two.\n\n## Later\nAfter two.", second)
        self.assertNotIn("type:", text)

    def test_an_item_with_a_second_criteria_heading_or_a_comments_heading_stops(self):
        cases = {
            "second criteria heading": ("## Acceptance\n- extra\n", "second criteria heading"),
            "comments heading": ("## Comments\nnone\n", "comments heading"),
        }
        for name, (after, expected) in cases.items():
            with self.subTest(case=name):
                self.add_item("bad", queue_item("Bad", after=after))

                done = self.run_tool("bad")

                self.assert_stopped_and_nothing_written(done, expected)
                self.assertIn("bad.md:11: ", done.stderr)

    def test_an_existing_ticket_is_refused_and_left_byte_unchanged(self):
        self.add_item("one", queue_item("Item one"))
        self.plan_folder.mkdir(parents=True)
        self.target.write_bytes(b"hand written \xe2\x80\x94 ticket\n")

        done = self.run_tool("one")

        self.assertEqual(done.returncode, 2)
        self.assertIn(f"queue_ticket: {self.target} already exists; keep it as the ticket, or move it away and "
                      "rerun\nnothing written.", done.stderr)
        self.assertEqual(self.target.read_bytes(), b"hand written \xe2\x80\x94 ticket\n")

    def test_a_dangling_symlink_at_the_ticket_path_is_refused_and_left_in_place(self):
        self.add_item("one", queue_item("Item one"))
        self.plan_folder.mkdir(parents=True)
        missing_target = self.plan_folder / "nowhere.md"
        self.target.symlink_to(missing_target)

        done = self.run_tool("one")

        self.assertEqual(done.returncode, 2)
        self.assertIn("already exists", done.stderr)
        self.assertTrue(self.target.is_symlink())
        self.assertEqual(self.target.readlink(), missing_target)
        self.assertFalse(missing_target.exists())

    def test_an_unreadable_second_item_stops_the_run_with_nothing_written_and_no_folder(self):
        self.add_item("good", queue_item("Good"))
        self.add_item("prose", queue_item("Prose", "- bullet\nprose after\n"))
        self.add_item("nocriteria", '---\ntitle: "T"\ngenerated: {"by": "x"}\n---\n\nText.\n')
        self.add_item("nogenerated", '---\ntitle: "T"\n---\n\n## Done when\n- a\n')
        self.add_item("notitle", '---\ngenerated: {"by": "x"}\n---\n\n## Done when\n- a\n')
        self.add_item("jsonless", '---\ntitle: plain words\ngenerated: {"by": "x"}\n---\n\n## Done when\n- a\n')
        self.add_item("emptytitle", '---\ntitle: ""\ngenerated: {"by": "x"}\n---\n\n## Done when\n- a\n')
        self.add_item("numtitle", '---\ntitle: 5\ngenerated: {"by": "x"}\n---\n\n## Done when\n- a\n')
        cases = {
            "title not JSON": ("jsonless", "is not JSON"),
            "title empty": ("emptytitle", "holds no text"),
            "title not a string": ("numtitle", "holds no text"),
            "missing file": ("absent", "does not exist"),
            "prose after bullets": ("prose", "prose in the criteria section"),
            "no criteria heading": ("nocriteria", "no criteria heading"),
            "no generated": ("nogenerated", "no `generated:` frontmatter key"),
            "no title": ("notitle", "no `title:` frontmatter key"),
            "bad slug": ("Bad_Slug", "not the queue form"),
        }
        for name, (slug, expected) in cases.items():
            with self.subTest(case=name):
                done = self.run_tool("good", slug)

                self.assert_stopped_and_nothing_written(done, expected)
                named = slug if name == "bad slug" else f"{slug}.md"
                self.assertIn(named, done.stderr)
                if name.startswith("title") or name == "no title":
                    self.assertIn('expected `title: "<text>"`', done.stderr)
                if slug == "prose":
                    self.assertIn("prose.md:9: ", done.stderr)

    def test_an_existing_ticket_is_refused_before_any_item_is_read(self):
        self.plan_folder.mkdir(parents=True)
        self.target.write_text("kept\n")

        done = self.run_tool("absent")

        self.assertEqual(done.returncode, 2)
        self.assertIn("already exists", done.stderr)
        self.assertNotIn("does not exist", done.stderr)

    def test_an_item_with_a_bare_criteria_heading_stops(self):
        self.add_item("bare", queue_item("Bare", criteria=""))

        done = self.run_tool("bare")

        self.assert_stopped_and_nothing_written(done, "has no criteria")

    def test_a_title_with_a_line_break_reads_as_one_line_in_the_title_and_heading(self):
        self.add_item("broken", queue_item("Two\n  lines"))

        text = self.build("broken")

        self.assertTrue(text.startswith("# Two lines\n"), text)
        self.assertIn("\n## Two lines\n", text)

    def test_check_sources_names_a_ticket_with_no_source_line(self):
        item = queue_ticket_text.QueueItem("~/agent-evals/queue/solo.md", "Solo", "", ("first",))

        with self.assertRaises(plan_format.PlanFormatError) as raised:
            queue_ticket_text.check_sources(self.target, "# Solo\n\n## Done when\n- first\n", [item])

        self.assertIn("missing source ~/agent-evals/queue/solo.md", str(raised.exception))

    def test_a_ticket_built_through_a_symlinked_folder_prints_the_resolved_path(self):
        self.add_item("solo", queue_item("Solo"))
        real_folder = self.home / "real"
        real_folder.mkdir()
        (self.home / "link").symlink_to(real_folder)
        target = self.home / "link" / "00-ticket.md"

        done = self.run_tool("solo", target=target)

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.count("\n"), 1, done.stdout)
        self.assertEqual(json.loads(done.stdout)["ticket"], str((real_folder / "00-ticket.md").resolve()))

    def test_a_missing_item_says_to_pull_the_agent_evals_checkout(self):
        done = self.run_tool("absent")

        self.assert_stopped_and_nothing_written(done, "pull ~/agent-evals")

    def test_a_criterion_that_does_not_read_back_equal_stops(self):
        self.add_item("tricky", queue_item("Tricky", "- [ ] [x] foo\n"))

        done = self.run_tool("tricky")

        self.assert_stopped_and_nothing_written(done, "reads back as `foo`")

    def test_an_item_whose_context_holds_another_queue_path_stops_and_names_that_path(self):
        self.add_item("other", queue_item("Other"))
        self.add_item("mentions", queue_item("Mentions", before="Same fix as ~/agent-evals/queue/other.md.\n\n"))

        done = self.run_tool("mentions")

        self.assert_stopped_and_nothing_written(done, "extra source ~/agent-evals/queue/other.md")

    def test_an_item_that_names_another_queue_item_given_with_it_is_written(self):
        self.add_item("other", queue_item("Other"))
        self.add_item("mentions", queue_item("Mentions", before="Same fix as ~/agent-evals/queue/other.md.\n\n"))

        done = self.run_tool("mentions", "other")

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.target.read_text().count("Source: "), 2)

    def test_indented_text_before_the_first_top_level_criterion_stops(self):
        cases = {
            "indented bullet": "  - lost\n- kept\n",
            "lead text": "  lead text must hold\n- kept\n",
        }
        for name, criteria in cases.items():
            with self.subTest(case=name):
                self.add_item("lead", queue_item("Lead", criteria))

                done = self.run_tool("lead")

                self.assert_stopped_and_nothing_written(done, "before the first top-level criterion")
                self.assertIn("lead.md:", done.stderr)

    def test_an_item_whose_title_is_a_reserved_heading_stops_and_writes_nothing(self):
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
                self.add_item("named", queue_item(title, before=before))

                done = self.run_tool("named")

                self.assert_stopped_and_nothing_written(done, "rename the item")
                self.assertIn("named.md", done.stderr)

    def test_a_slug_given_twice_stops_and_writes_nothing(self):
        self.add_item("one", queue_item("Item one"))

        done = self.run_tool("one", "one")

        self.assert_stopped_and_nothing_written(done, "`one` is given twice")


if __name__ == "__main__":
    unittest.main()
